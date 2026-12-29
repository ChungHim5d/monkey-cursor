// The Red dot pointer on macOS. The system cursor is hidden and a tiny click-through window
// centred on the real mouse shows the dot instead, or, over text, links and edges, a copy of
// the cursor macOS would have shown, at the same hot spot.
//
// The "test-hooks" feature is for the CI test build only, never the DMG: files in /tmp switch
// on a failing hide or a crash.
//
// Getting the normal pointer back:
// - Pause, Quit, the shortcut and every failure below show it again (stop()).
// - A crash or force quit: macOS itself drops a dead process's cursor hiding.
// - A freeze: a second copy of this program (--watch) stops hearing from the main thread and
//   kills Punch, which makes it the force quit case.
// Everything here except watch() runs on the main thread.
use std::cell::RefCell;
use std::ffi::{c_int, c_void};
use std::io::Write;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering::*};

use core_foundation::base::{CFRelease, TCFType};
use core_foundation::boolean::CFBoolean;
use core_foundation::dictionary::{CFDictionaryContainsKey, CFDictionaryRef};
use core_foundation::string::CFString;
use objc2::rc::Retained;
use objc2::{AnyThread, MainThreadMarker, MainThreadOnly};
use objc2_app_kit::{
    NSBackingStoreType, NSBitmapImageRep, NSColor, NSCursor, NSDeviceRGBColorSpace, NSImage, NSImageScaling,
    NSImageView, NSScreenSaverWindowLevel, NSView, NSWindow, NSWindowCollectionBehavior, NSWindowOcclusionState,
    NSWindowSharingType, NSWindowStyleMask,
};
use objc2_foundation::{NSPoint, NSRect, NSSize};

use super::log;

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGMainDisplayID() -> u32;
    fn CGDisplayHideCursor(display: u32) -> i32;
    fn CGDisplayShowCursor(display: u32) -> i32;
    fn CGCursorIsVisible() -> c_int;
    fn CGDisplayIsAsleep(display: u32) -> c_int;
    fn CGSessionCopyCurrentDictionary() -> CFDictionaryRef;
}

/// What the pointer window draws.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Look {
    Dot,
    Copy { w: f64, h: f64, hx: f64, hy: f64 },
}

/// The pointer window never changes size; the hot spot is always at its centre.
const SIDE: f64 = 128.0;

/// "Show Punch in screenshots and recordings": when off, every pointer window is left out of
/// captures too. Kept here so windows made later (after a fallback, Pause or Resume) follow it.
static IN_CAPTURES: AtomicBool = AtomicBool::new(true);

/// Pan & James use the pink dot; the other characters keep Windows' orange.
static DOT_PINK: AtomicBool = AtomicBool::new(false);

fn capture_sharing() -> NSWindowSharingType {
    if IN_CAPTURES.load(SeqCst) { NSWindowSharingType::ReadOnly } else { NSWindowSharingType::None }
}

/// Called for the active character: changes only the dot's centre colour, including a dot already drawn.
pub fn set_dot_pink(pink: bool) {
    DOT_PINK.store(pink, SeqCst);
    STATE.with(|s| {
        if let Ok(mut state) = s.try_borrow_mut() {
            if let Some(shown) = state.shown.as_mut() {
                if shown.look == Look::Dot {
                    if let Some(image) = dot_image() {
                        shown.view.setImage(Some(&image));
                    }
                }
            }
        }
    });
}

fn dot_centre(pink: bool) -> [u32; 4] {
    if pink { [234, 76, 134, 255] } else { [201, 90, 18, 255] }
}

/// Called when the setting changes: updates the pointer window now, if there is one.
pub fn capture(show: bool) {
    IN_CAPTURES.store(show, SeqCst);
    STATE.with(|s| {
        if let Ok(state) = s.try_borrow() {
            if let Some(shown) = state.shown.as_ref() {
                shown.window.setSharingType(capture_sharing());
            }
        }
    });
}

struct Shown {
    window: Retained<NSWindow>,
    view: Retained<NSImageView>,
    look: Look,
    ticks: u64,
    failed_hides: u32,
    unseen: u32,
    no_image: u32,
    mouse: NSPoint,
    still: u64, // ticks since the mouse last moved or a button was down
}

#[derive(Default)]
struct State {
    shown: Option<Shown>,
    watcher: Option<Child>,
    wait: u32,  // ticks before trying again
    fails: u32, // times in a row the dot had to give way to the normal pointer
}

thread_local!(static STATE: RefCell<State> = RefCell::new(State::default()));

/// Whether a test-build switch is on. Always false in the DMG.
pub fn hook(_name: &str) -> bool {
    #[cfg(feature = "test-hooks")]
    return std::path::Path::new("/tmp").join(format!("mc-test-{_name}")).exists();
    #[cfg(not(feature = "test-hooks"))]
    false
}

/// CoreGraphics only lets the front app hide the cursor unless this private switch is on. It is on
/// only while hiding or showing: left on, the arrow AppKit sets for our own pointer window also
/// counts, and replaces the I-beam of the app underneath (seen on Intel and Apple runners).
/// Looked up at run time: without it Punch starts and simply keeps the normal pointer.
fn background_cursor(on: bool) -> bool {
    type Conn = unsafe extern "C" fn() -> u32;
    type SetProp = unsafe extern "C" fn(u32, u32, *const c_void, *const c_void) -> i32;
    unsafe {
        let sky = libc::dlopen(c"/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight".as_ptr(), libc::RTLD_LAZY);
        let find = |name: &std::ffi::CStr| {
            let p = libc::dlsym(libc::RTLD_DEFAULT, name.as_ptr());
            if p.is_null() && !sky.is_null() { libc::dlsym(sky, name.as_ptr()) } else { p }
        };
        let (conn, set) = (find(c"_CGSDefaultConnection"), find(c"CGSSetConnectionProperty"));
        if conn.is_null() || set.is_null() {
            return false;
        }
        let conn: Conn = std::mem::transmute::<*mut c_void, Conn>(conn);
        let set: SetProp = std::mem::transmute::<*mut c_void, SetProp>(set);
        let (key, value) = (CFString::new("SetsCursorInBackground"), CFBoolean::from(on));
        let id = conn();
        set(id, id, key.as_concrete_TypeRef() as *const c_void, value.as_concrete_TypeRef() as *const c_void) == 0
    }
}

/// Hides the system cursor. `again`: our earlier hide is taken back first, so that one show
/// always undoes it.
fn hide_cursor(again: bool) -> bool {
    let allowed = background_cursor(true);
    unsafe {
        if again {
            CGDisplayShowCursor(CGMainDisplayID());
        }
        if allowed && !hook("hide-fails") {
            CGDisplayHideCursor(CGMainDisplayID());
        }
    }
    background_cursor(false);
    allowed
}

fn show_cursor() {
    background_cursor(true);
    unsafe { CGDisplayShowCursor(CGMainDisplayID()) };
    background_cursor(false);
}

/// Our pointer window cannot be seen on a locked or sleeping screen, so the normal one must be.
fn screen_away() -> bool {
    unsafe {
        if CGDisplayIsAsleep(CGMainDisplayID()) != 0 {
            return true;
        }
        let session = CGSessionCopyCurrentDictionary();
        if session.is_null() {
            return true;
        }
        let key = CFString::new("CGSSessionScreenIsLocked");
        let locked = CFDictionaryContainsKey(session, key.as_concrete_TypeRef() as *const c_void) != 0;
        CFRelease(session as *const c_void);
        locked
    }
}

/// The red dot: white ring, #ea4c86 (Pan & James) or #c95a12 centre, centred in 32x32 points.
fn dot_image() -> Option<Retained<NSImage>> {
    let centre = dot_centre(DOT_PINK.load(SeqCst));
    unsafe {
        let rep = NSBitmapImageRep::initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel(
            NSBitmapImageRep::alloc(), std::ptr::null_mut(), 32, 32, 8, 4, true, false, NSDeviceRGBColorSpace, 32 * 4, 32,
        )?;
        let data = rep.bitmapData();
        if data.is_null() {
            return None;
        }
        for y in 0..32usize {
            for x in 0..32usize {
                let mut sum = [0u32; 4];
                for s in 0..16 {
                    let fx = x as f32 + ((s % 4) as f32 + 0.5) / 4.0 - 16.0;
                    let fy = y as f32 + ((s / 4) as f32 + 0.5) / 4.0 - 16.0;
                    let d = (fx * fx + fy * fy).sqrt();
                    if d <= 5.0 {
                        let colour = if d <= 3.2 { centre } else { [255; 4] };
                        for i in 0..4 {
                            sum[i] += colour[i];
                        }
                    }
                }
                for i in 0..4 {
                    *data.add((y * 32 + x) * 4 + i) = (sum[i] / 16) as u8; // premultiplied RGBA
                }
            }
        }
        let image = NSImage::initWithSize(NSImage::alloc(), NSSize::new(32.0, 32.0));
        image.addRepresentation(&rep);
        Some(image)
    }
}

/// What to draw now: the dot in place of the plain arrow, otherwise macOS's own cursor.
/// None when macOS will not say which cursor that is.
#[allow(deprecated)]
fn wanted_look() -> Option<(Look, Option<Retained<NSImage>>, NSPoint)> {
    let current = NSCursor::currentSystemCursor()?;
    let (image, hot) = (current.image(), current.hotSpot());
    let size = image.size();
    if size.width < 1.0 || size.height < 1.0 {
        return None;
    }
    // a current system cursor is never isEqual to arrowCursor, so compare its shape
    let arrow = NSCursor::arrowCursor();
    let (a, ah) = (arrow.image().size(), arrow.hotSpot());
    let near = |x: f64, y: f64| (x - y).abs() < 0.6;
    if near(size.width, a.width) && near(size.height, a.height) && near(hot.x, ah.x) && near(hot.y, ah.y) {
        return Some((Look::Dot, None, NSPoint::new(16.0, 16.0)));
    }
    Some((Look::Copy { w: size.width, h: size.height, hx: hot.x, hy: hot.y }, Some(image), hot))
}

fn apply(shown: &mut Shown) -> bool {
    let Some((look, image, hot)) = wanted_look() else { return false };
    // two shapes can share a size and hot spot (the resize arrows), so a copy is refreshed every time
    if let (true, Some(image)) = (look == shown.look, &image) {
        shown.view.setImage(Some(image));
    }
    if look != shown.look {
        // also covers the dot and every copied cursor shape (I-beam, hand, resize)
        shown.window.setSharingType(capture_sharing());
        let (image, size) = match (look, image) {
            (Look::Copy { w, h, .. }, Some(image)) => (image, NSSize::new(w, h)),
            _ => match dot_image() {
                Some(image) => (image, NSSize::new(32.0, 32.0)),
                None => return false,
            },
        };
        shown.view.setFrame(NSRect::new(NSPoint::new(SIDE / 2.0 - hot.x, SIDE / 2.0 - (size.height - hot.y)), size));
        shown.view.setImage(Some(&image));
        shown.look = look;
        // shapes only: nothing about where the pointer is or what it is over
        log(&format!("pointer drawn: {look:?}"));
    }
    true
}

fn place(shown: &Shown, mouse: NSPoint) {
    let to = NSPoint::new(mouse.x - SIDE / 2.0, mouse.y - SIDE / 2.0);
    if shown.window.frame().origin != to {
        shown.window.setFrameOrigin(to);
    }
}

/// Never two pointers: if anything showed the system cursor it is hidden again, and when that
/// does not work our window goes at once. Over the Dock macOS refuses, so there the normal
/// pointer stays and the dot returns as soon as hiding works again.
fn keep_hidden(shown: &mut Shown, hz: f64) {
    let hidden = || unsafe { CGCursorIsVisible() } == 0 && !hook("hide-fails");
    let mut ok = hidden();
    // every tick at first, then 10 times a second
    if !ok && (shown.failed_hides < 12 || shown.failed_hides % (hz / 10.0).max(1.0) as u32 == 0) {
        hide_cursor(true);
        ok = hidden();
    }
    if ok {
        if !shown.window.isVisible() {
            shown.window.orderFrontRegardless();
        }
        if shown.failed_hides > 12 {
            log("red dot back");
        }
        shown.failed_hides = 0;
        return;
    }
    shown.window.orderOut(None);
    shown.failed_hides += 1;
    if shown.failed_hides == 13 {
        log("macOS keeps its own pointer here (the Dock does); the red dot waits");
    }
}

/// Another app came to the front: check now rather than at the next tick.
pub fn app_switched(hz: f64) {
    STATE.with(|s| {
        if let Ok(mut state) = s.try_borrow_mut() {
            if let Some(shown) = state.shown.as_mut() {
                keep_hidden(shown, hz);
            }
        }
    });
}

fn make_window(mtm: MainThreadMarker) -> (Retained<NSWindow>, Retained<NSImageView>) {
    let frame = NSRect::new(NSPoint::new(0.0, 0.0), NSSize::new(SIDE, SIDE));
    unsafe {
        let window = NSWindow::initWithContentRect_styleMask_backing_defer(
            NSWindow::alloc(mtm), frame, NSWindowStyleMask::Borderless, NSBackingStoreType::Buffered, false,
        );
        window.setReleasedWhenClosed(false);
        window.setOpaque(false);
        window.setBackgroundColor(Some(&NSColor::clearColor()));
        window.setHasShadow(false);
        window.setIgnoresMouseEvents(true);
        window.setLevel(NSScreenSaverWindowLevel + 1); // above Punch
        window.setSharingType(capture_sharing());
        // it sits under the pointer: it must never choose the cursor itself
        window.disableCursorRects();
        window.setCollectionBehavior(
            NSWindowCollectionBehavior::CanJoinAllSpaces
                | NSWindowCollectionBehavior::FullScreenAuxiliary
                | NSWindowCollectionBehavior::Stationary
                | NSWindowCollectionBehavior::IgnoresCycle,
        );
        let view = NSImageView::initWithFrame(NSImageView::alloc(mtm), frame);
        view.setImageScaling(NSImageScaling::ScaleAxesIndependently);
        view.unregisterDraggedTypes();
        for area in view.trackingAreas().iter() {
            view.removeTrackingArea(&area);
        }
        let holder = NSView::initWithFrame(NSView::alloc(mtm), frame);
        holder.addSubview(&view);
        window.setContentView(Some(&holder));
        (window, view)
    }
}

fn start(state: &mut State, mouse: NSPoint, hz: f64) -> Result<(), &'static str> {
    let mtm = MainThreadMarker::new().ok_or("not on the main thread")?;
    let watcher = Command::new(std::env::current_exe().map_err(|_| "no program path")?)
        .arg("--watch")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| "the safety watcher did not start")?;
    let (window, view) = make_window(mtm);
    let mut shown = Shown {
        window, view, look: Look::Copy { w: 0.0, h: 0.0, hx: 0.0, hy: 0.0 },
        ticks: 0, failed_hides: 0, unseen: 0, no_image: 0, mouse, still: 0,
    };
    state.watcher = Some(watcher);
    if !apply(&mut shown) {
        return Err("the current pointer could not be read");
    }
    place(&shown, mouse);
    if !hide_cursor(false) {
        return Err("macOS does not let a background app hide the pointer");
    }
    keep_hidden(&mut shown, hz);
    state.shown = Some(shown);
    Ok(())
}

fn stop(state: &mut State) {
    if let Some(shown) = state.shown.take() {
        shown.window.orderOut(None);
        show_cursor();
        log("normal pointer shown");
    }
    // closing its input tells the watcher to leave
    if let Some(mut watcher) = state.watcher.take() {
        drop(watcher.stdin.take());
        std::thread::spawn(move || { let _ = watcher.wait(); });
    }
}

/// Shows the normal pointer again now.
pub fn restore() {
    STATE.with(|s| {
        if let Ok(mut state) = s.try_borrow_mut() {
            stop(&mut state);
        }
    });
}

/// Called from the refresh timer. `wanted` is the Red dot setting while not paused.
pub fn frame(wanted: bool, mouse: NSPoint, hz: f64, pressed: bool) {
    STATE.with_borrow_mut(|state| {
        let slow = (hz / 10.0).max(1.0) as u64; // about 10 times a second
        if state.shown.is_none() {
            state.wait = state.wait.saturating_sub(1);
            if !wanted {
                (state.wait, state.fails) = (0, 0); // choosing the dot again, or Resume, tries at once
            }
            if !wanted || state.wait > 0 || screen_away() {
                return;
            }
            if let Err(why) = start(state, mouse, hz) {
                give_up(state, why, hz);
            }
            return;
        }
        // asking macOS about the screen costs more than the rest of a tick: ten times a second
        let beat = state.shown.as_ref().is_some_and(|s| s.ticks % slow == 0);
        if !wanted || (beat && screen_away()) {
            stop(state);
            return;
        }
        let watcher_ok = state.watcher.as_mut().is_some_and(|w| {
            // the heartbeat: it stops whenever this main thread does
            (!beat || w.stdin.as_mut().is_some_and(|i| i.write_all(b".").is_ok())) && matches!(w.try_wait(), Ok(None))
        });
        let Some(shown) = state.shown.as_mut() else { return };
        shown.ticks += 1;
        let mut why = (!watcher_ok).then_some("the safety watcher stopped");
        keep_hidden(shown, hz);
        shown.still = if pressed || mouse != shown.mouse { 0 } else { shown.still + 1 };
        shown.mouse = mouse;
        place(shown, mouse);
        // the shape is read 30 times a second while the mouse is in use, 10 once it has rested
        let every = if shown.still > hz as u64 { slow } else { (hz / 30.0).max(1.0) as u64 };
        if shown.ticks % every == 0 {
            shown.no_image = if apply(shown) { 0 } else { shown.no_image + 1 };
            place(shown, mouse);
            if shown.no_image > 3 {
                why = Some("the current pointer could not be read");
            }
        }
        if shown.ticks % slow == 0 && shown.window.isVisible() {
            if shown.ticks % (hz as u64).max(1) < slow {
                shown.window.orderFrontRegardless(); // stay above windows that joined our level
            }
            // half a second in, macOS has had time to report whether our window can be seen
            let seen = shown.window.occlusionState().contains(NSWindowOcclusionState::Visible);
            shown.unseen = if seen || shown.ticks <= hz as u64 / 2 { 0 } else { shown.unseen + 1 };
        }
        if shown.unseen >= 2 {
            why = why.or(Some("the pointer window could not be seen"));
        }
        if let Some(why) = why {
            give_up(state, why, hz);
        }
    });
}

/// The normal pointer now, and another try after 1, 2, 4, then every 8 s: the dot is
/// never off until a restart.
fn give_up(state: &mut State, why: &str, hz: f64) {
    let ran = state.shown.as_ref().map_or(0.0, |s| s.ticks as f64 / hz);
    state.fails = if ran > 10.0 { 1 } else { state.fails + 1 };
    let secs = 1u32 << (state.fails - 1).min(3);
    log(&format!("normal pointer for {secs} s: {why} (dot was on for {ran:.0} s)"));
    stop(state);
    state.wait = (hz * f64::from(secs)) as u32;
}

/// The second process. It only ever does one thing: if the main thread goes quiet, kill Punch,
/// so that macOS gives the normal pointer back.
pub fn watch() {
    let parent = unsafe { libc::getppid() };
    let mut quiet = 0;
    loop {
        let mut input = libc::pollfd { fd: 0, events: libc::POLLIN, revents: 0 };
        let ready = unsafe { libc::poll(&mut input, 1, 700) };
        if ready > 0 {
            let mut bytes = [0u8; 256];
            if unsafe { libc::read(0, bytes.as_mut_ptr() as *mut c_void, bytes.len()) } <= 0 {
                return; // Punch closed the pipe or is gone
            }
            quiet = 0;
            continue;
        }
        // six in a row (4.2 s): a busy Mac held Punch up for over 2 s when a screen recording began,
        // and one long wait alone can be the Mac waking from sleep
        quiet += 1;
        if quiet >= 6 {
            if parent > 1 && unsafe { libc::getppid() } == parent {
                unsafe { libc::kill(parent, libc::SIGKILL) };
                super::fail("Monkey Cursor stopped responding and was closed. Your normal pointer is back.");
            }
            return;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capture_setting_decides_pointer_window_sharing() {
        IN_CAPTURES.store(true, SeqCst);
        assert_eq!(capture_sharing(), NSWindowSharingType::ReadOnly);
        IN_CAPTURES.store(false, SeqCst);
        assert_eq!(capture_sharing(), NSWindowSharingType::None);
        IN_CAPTURES.store(true, SeqCst);
    }

    #[test]
    fn dot_colour_is_pink_for_james_and_orange_for_others() {
        assert_eq!(dot_centre(true), [234, 76, 134, 255]);
        assert_eq!(dot_centre(false), [201, 90, 18, 255]);
    }
}
