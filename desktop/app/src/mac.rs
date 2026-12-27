// All macOS code for Monkey Cursor (1.2.3 test build).
//
// The arrow is never hidden or replaced: Punch sits beside it. The overlay is a small
// see-through window, the size of Punch's canvas, that moves with him (a full-screen one
// lags on small Macs). mac.js is the page side. Nothing here needs a permission.
use std::collections::VecDeque;
use std::ffi::{c_void, CString};
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicU8, Ordering::*};
use std::sync::Mutex;
use std::time::Duration;

use block2::RcBlock;
use objc2_app_kit::{NSColor, NSEvent, NSEventMask, NSScreenSaverWindowLevel, NSWindow, NSWindowCollectionBehavior};
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, LogicalPosition, Manager, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder, Wry};

const LOCK_PATH: &str = "/tmp/monkey-cursor-lock-v1";
const WINDOW: (f64, f64) = (640.0, 560.0); // W and H of Punch's canvas in index.html

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGEventCreate(source: *const c_void) -> *mut c_void;
    fn CGEventGetLocation(event: *mut c_void) -> CGPoint;
    fn CFRelease(cf: *const c_void);
    fn CGGetActiveDisplayList(max: u32, displays: *mut u32, count: *mut u32) -> i32;
    fn CGDisplayBounds(display: u32) -> CGRect;
}

#[repr(C)]
#[derive(Clone, Copy)]
struct CGPoint {
    x: f64,
    y: f64,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct CGSize {
    width: f64,
    height: f64,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct CGRect {
    origin: CGPoint,
    size: CGSize,
}
static INPUT: Mutex<VecDeque<(i8, (f64, f64))>> = Mutex::new(VecDeque::new());
static PAUSED: AtomicBool = AtomicBool::new(false);
static ORIGIN: Mutex<(f64, f64)> = Mutex::new((0.0, 0.0)); // top-left of all displays together
static HOTKEYS: AtomicU8 = AtomicU8::new(0); // which quit shortcuts registered

/// Small log in ~/Library/Logs. Never pass pointer positions or anything personal.
fn log(msg: &str) {
    use std::io::Write;
    let Some(home) = std::env::var_os("HOME") else { return };
    let path = std::path::Path::new(&home).join("Library/Logs/MonkeyCursor.log");
    let big = std::fs::metadata(&path).is_ok_and(|m| m.len() > 64 * 1024);
    let mut opt = std::fs::OpenOptions::new();
    opt.create(true);
    if big {
        opt.write(true).truncate(true);
    } else {
        opt.append(true);
    }
    if let Ok(mut f) = opt.open(&path) {
        let secs = std::time::UNIX_EPOCH.elapsed().map(|d| d.as_secs()).unwrap_or(0);
        let _ = writeln!(f, "[punch {secs}] {msg}");
    }
}

/// Logs why Punch is closing or cannot start, and says so on screen: never a silent quit.
fn fail(reason: &str) {
    log(reason);
    let script = format!("display alert \"Monkey Cursor\" message \"{reason}\" giving up after 30");
    let _ = std::process::Command::new("/usr/bin/osascript").args(["-e", &script]).spawn();
}

// ---- displays and pointer (Quartz coordinates: points, origin top-left of the main display) ----
fn origin_of(ds: &[(f64, f64)]) -> (f64, f64) {
    ds.iter().copied().reduce(|a, b| (a.0.min(b.0), a.1.min(b.1))).unwrap_or((0.0, 0.0))
}

/// Asked every frame, so added or removed displays are picked up at once.
fn origin() -> (f64, f64) {
    let mut ids = [0u32; 16];
    let mut count = 0u32;
    let found: Vec<(f64, f64)> = unsafe {
        if CGGetActiveDisplayList(16, ids.as_mut_ptr(), &mut count) != 0 {
            count = 0;
        }
        ids[..count as usize].iter().map(|&id| { let o = CGDisplayBounds(id).origin; (o.x, o.y) }).collect()
    };
    origin_of(&found)
}

fn pointer_pos() -> (f64, f64) {
    unsafe {
        let ev = CGEventCreate(ptr::null());
        if ev.is_null() {
            return (0.0, 0.0);
        }
        let p = CGEventGetLocation(ev);
        CFRelease(ev);
        (p.x, p.y)
    }
}

// ---- passive mouse observation (no permissions, nothing blocked or delayed) ----
fn queue(edge: i8, pos: (f64, f64)) {
    if let Ok(mut edges) = INPUT.lock() {
        // a trackpad sends many wheel events a frame (and momentum): one per direction is enough
        if edge.unsigned_abs() == 100 && edges.back().is_some_and(|e| e.0 == edge) {
            return;
        }
        if edges.len() == 128 {
            edges.pop_front();
        }
        edges.push_back((edge, pos));
    }
}

fn install_mouse_monitor() {
    // Global monitors for mouse events need no permissions on macOS and never alter events.
    let mask = NSEventMask::LeftMouseDown
        | NSEventMask::LeftMouseUp
        | NSEventMask::RightMouseDown
        | NSEventMask::RightMouseUp
        | NSEventMask::OtherMouseDown
        | NSEventMask::OtherMouseUp
        | NSEventMask::ScrollWheel;
    let handler = RcBlock::new(move |ev: std::ptr::NonNull<NSEvent>| {
        let ev = unsafe { ev.as_ref() };
        // NSEventType raw values: left down/up 1/2, right 3/4, wheel 22, other 25/26.
        let edge = match ev.r#type().0 {
            1 => 1i8,
            2 => -1,
            3 => 3,
            4 => -3,
            22 if ev.scrollingDeltaY() > 0.0 => 100, // same sign as the page's "scroll up"
            22 if ev.scrollingDeltaY() < 0.0 => -100,
            25 if ev.buttonNumber() == 2 => 2,
            26 if ev.buttonNumber() == 2 => -2,
            _ => 0,
        };
        if edge != 0 && !PAUSED.load(SeqCst) {
            queue(edge, pointer_pos());
        }
    });
    match NSEvent::addGlobalMonitorForEventsMatchingMask_handler(mask, &handler) {
        Some(m) => {
            std::mem::forget(m); // stays registered for the life of the app
            std::mem::forget(handler);
            log("mouse monitor registered (passive)");
        }
        None => log("mouse monitor unavailable; clicks will not reach Punch"),
    }
}

// ---- system volume (CoreAudio, no permissions): keyboard keys and the menu slider alike ----
#[repr(C)]
struct Property {
    selector: u32,
    scope: u32,
    element: u32,
}
#[link(name = "CoreAudio", kind = "framework")]
extern "C" {
    fn AudioObjectGetPropertyData(id: u32, property: *const Property, q_size: u32, q: *const c_void, size: *mut u32, data: *mut c_void) -> i32;
}

fn read_audio<T: Default>(id: u32, selector: &[u8; 4], scope: &[u8; 4]) -> Option<T> {
    let property = Property { selector: u32::from_be_bytes(*selector), scope: u32::from_be_bytes(*scope), element: 0 };
    let mut value = T::default();
    let mut size = std::mem::size_of::<T>() as u32;
    let status = unsafe { AudioObjectGetPropertyData(id, &property, 0, ptr::null(), &mut size, &mut value as *mut T as *mut c_void) };
    (status == 0).then_some(value)
}

/// (output device, level 0..1, muted)
fn volume() -> Option<(u32, f32, bool)> {
    let device: u32 = read_audio(1, b"dOut", b"glob")?; // 1 = the audio system object
    let level: f32 = read_audio(device, b"vmvc", b"outp")?;
    Some((device, level, read_audio::<u32>(device, b"mute", b"outp").unwrap_or(0) != 0))
}

/// Same rules as Windows: mute 0, up 1, down -1. Unmuting alone and switching output are quiet.
fn volume_say(was: (u32, f32, bool), is: (u32, f32, bool)) -> Option<i8> {
    if was.0 != is.0 {
        None
    } else if is.2 && !was.2 {
        Some(0)
    } else if is.1 > was.1 + 1e-6 {
        Some(1)
    } else if is.1 < was.1 - 1e-6 {
        Some(-1)
    } else {
        None
    }
}

fn volume_loop(app: AppHandle) {
    let mut last = volume();
    log(if last.is_some() { "watching system volume" } else { "system volume not readable yet" });
    loop {
        std::thread::sleep(Duration::from_millis(100));
        let now = volume();
        if let (Some(was), Some(is), false) = (last, now, PAUSED.load(SeqCst)) {
            if let (Some(say), Some(win)) = (volume_say(was, is), app.get_webview_window("main")) {
                log(&format!("volume reaction {say}"));
                let _ = win.eval(&format!("window.__mcVolume && window.__mcVolume({say})"));
            }
        }
        last = now;
    }
}

// ---- Tauri commands called by bridge.js, mac.js and the settings page ----
#[tauri::command]
fn tick(clock: f64, _px: f64, _py: f64, _iw: f64, _ih: f64, _dpr: f64, _run: f64, _moving: f64) -> Vec<f64> {
    let _ = clock;
    let (x, y) = pointer_pos();
    let (ux, uy) = origin();
    if let Ok(mut o) = ORIGIN.lock() {
        *o = (ux, uy);
    }
    // the 1.0s: normal arrow visible beside Punch; page units are points already
    let mut state = vec![x, y, ux, uy, 1.0, 1.0];
    if let Ok(mut edges) = INPUT.lock() {
        if PAUSED.load(SeqCst) {
            edges.clear();
        } else {
            for (edge, (ex, ey)) in edges.drain(..) {
                state.extend([f64::from(edge), ex, ey]);
            }
        }
    }
    let held = NSEvent::pressedMouseButtons() & 1 != 0;
    state.extend([99.0, if held { 1.0 } else { 0.0 }, 0.0]);
    state
}

/// Puts the small window where Punch is (page coordinates).
#[tauri::command]
fn follow(window: WebviewWindow, x: f64, y: f64) {
    let (ox, oy) = ORIGIN.lock().map(|o| *o).unwrap_or_default();
    let _ = window.set_position(LogicalPosition::new(ox + x, oy + y));
}

/// Frames drawn per second, for judging lag from a tester's log.
#[tauri::command]
fn perf(fps: f64) {
    log(&format!("fps {fps:.0}"));
}

#[tauri::command]
fn note(msg: String) {
    let _ = msg; // bridge.js notes carry click positions, so the Mac log drops them
}

// Settings page and update check (same page and wording as Windows; no settings window on Mac yet).
const RELEASES_API: &str = "https://api.github.com/repos/ChungHim5d/monkey-cursor/releases/latest";
const RELEASES_PAGE: &str = "https://github.com/ChungHim5d/monkey-cursor/releases/latest";

fn version(v: &str) -> Option<Vec<u32>> {
    v.trim().trim_start_matches('v').split('.').map(|n| n.parse().ok()).collect()
}

fn newer_release(json: &str) -> Option<String> {
    let tag = json.split_once("\"tag_name\"")?.1.split('"').nth(1)?;
    (version(tag)? > version(env!("CARGO_PKG_VERSION"))?).then(|| tag.trim_start_matches('v').to_string())
}

fn fetch_latest() -> Result<Option<String>, ()> {
    let url = std::env::var("MC_UPDATE_URL").unwrap_or_else(|_| RELEASES_API.to_string());
    let out = std::process::Command::new("/usr/bin/curl")
        .args(["-sfL", "--max-time", "10", "-A", "MonkeyCursor", &url])
        .output()
        .map_err(|_| ())?;
    if !out.status.success() {
        return Err(());
    }
    let body = String::from_utf8_lossy(&out.stdout);
    if !body.contains("\"tag_name\"") {
        return Err(());
    }
    Ok(newer_release(&body))
}

#[tauri::command]
async fn check_update() -> String {
    match tauri::async_runtime::spawn_blocking(fetch_latest).await {
        Ok(Ok(Some(v))) => format!("{{\"status\":\"newer\",\"version\":\"{v}\"}}"),
        Ok(Ok(None)) => "{\"status\":\"newest\"}".to_string(),
        _ => "{\"status\":\"error\"}".to_string(),
    }
}

#[tauri::command]
fn open_release_page() {
    let _ = std::process::Command::new("/usr/bin/open").arg(RELEASES_PAGE).spawn();
}

#[tauri::command]
fn get_settings() -> String {
    format!(
        "{{\"pointer\":\"normal\",\"size\":\"medium\",\"walks\":{{\"drag\":true,\"carry\":true,\"hug\":true}},\"volume\":false,\"autostart\":false,\"blocked\":false,\"when.battery\":false,\"when.present\":false,\"captures\":true,\"captures.note\":\"old\",\"when.typing\":false,\"update.auto\":false,\"version\":\"{}\",\"apps\":[]}}",
        env!("CARGO_PKG_VERSION")
    )
}

#[tauri::command]
fn set_setting() -> String {
    get_settings()
}

#[tauri::command]
fn open_apps() -> Vec<String> {
    Vec::new()
}

#[tauri::command]
fn settings_close() {}

#[tauri::command]
fn settings_drag() {}

// ---- menu bar: Pause/Resume, Quit, version ----
const TRAY_ID: &str = "main";
const TRAY_RUNNING_RGBA: &[u8] = include_bytes!("../icons/tray-running.rgba");
const TRAY_PAUSED_RGBA: &[u8] = include_bytes!("../icons/tray-paused.rgba");

fn tray_image(paused: bool) -> Image<'static> {
    Image::new(if paused { TRAY_PAUSED_RGBA } else { TRAY_RUNNING_RGBA }, 32, 32)
}

/// Only shortcuts that macOS accepted are named.
fn quit_label(registered: u8) -> String {
    let keys: Vec<&str> = [(1, "⌃⌥⇧M"), (2, "⌃⌘⇧M")].iter().filter(|k| registered & k.0 != 0).map(|k| k.1).collect();
    if keys.is_empty() { "Quit".into() } else { format!("Quit ({})", keys.join(" or ")) }
}

fn tray_menu(app: &AppHandle, paused: bool) -> tauri::Result<Menu<Wry>> {
    let toggle = MenuItem::with_id(app, "toggle-pause", if paused { "Resume" } else { "Pause" }, true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", quit_label(HOTKEYS.load(SeqCst)), true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let ver = MenuItem::with_id(app, "version", format!("Monkey Cursor {}", env!("CARGO_PKG_VERSION")), false, None::<&str>)?;
    Menu::with_items(app, &[&toggle, &quit, &sep, &ver])
}

fn set_paused(app: &AppHandle, paused: bool) {
    PAUSED.store(paused, SeqCst);
    if let Ok(mut edges) = INPUT.lock() {
        edges.clear();
    }
    log(if paused { "paused" } else { "resumed" });
    let js = format!("window.__mcSetPaused && window.__mcSetPaused({paused})");
    if let Some(win) = app.get_webview_window("main") {
        if paused {
            let _ = win.eval(&js);
            let _ = win.hide();
        } else {
            let _ = win.show();
            let _ = win.eval(&js);
        }
    }
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_icon(Some(tray_image(paused)));
        if let Ok(menu) = tray_menu(app, paused) {
            let _ = tray.set_menu(Some(menu));
        }
    }
}

/// Single instance: an exclusive lock held for the life of the process.
fn take_lock() -> Result<(), &'static str> {
    unsafe {
        let lock = CString::new(LOCK_PATH).unwrap();
        let fd = libc::open(lock.as_ptr(), libc::O_CREAT | libc::O_RDWR | libc::O_CLOEXEC, 0o600 as libc::c_uint);
        if fd < 0 {
            return Err("Monkey Cursor could not start: its lock file could not be opened.");
        }
        if libc::flock(fd, libc::LOCK_EX | libc::LOCK_NB) != 0 {
            libc::close(fd);
            return Err("Monkey Cursor is already running. Look for Punch in the menu bar.");
        }
        Ok(())
    }
}

// ---- quit shortcuts through Carbon hot keys (no permissions) ----
#[repr(C)]
struct EventTypeSpec {
    event_class: u32,
    event_kind: u32,
}
#[repr(C)]
struct EventHotKeyID {
    signature: u32,
    id: u32,
}

#[link(name = "Carbon", kind = "framework")]
extern "C" {
    fn GetApplicationEventTarget() -> *mut c_void;
    fn InstallEventHandler(
        target: *mut c_void,
        handler: extern "C" fn(*mut c_void, *mut c_void, *mut c_void) -> i32,
        num_types: usize,
        types: *const EventTypeSpec,
        user_data: *mut c_void,
        out_ref: *mut *mut c_void,
    ) -> i32;
    fn RegisterEventHotKey(hot_key_code: u32, modifiers: u32, id: EventHotKeyID, target: *mut c_void, options: u32, out_ref: *mut *mut c_void) -> i32;
}

extern "C" fn hotkey_handler(_call: *mut c_void, _event: *mut c_void, _user: *mut c_void) -> i32 {
    log("quit shortcut pressed; quitting");
    std::process::exit(0);
}

fn install_hotkeys() {
    unsafe {
        // kEventClassKeyboard = 'keyb', kEventHotKeyPressed = 5
        let spec = EventTypeSpec { event_class: 0x6B65_7962, event_kind: 5 };
        let target = GetApplicationEventTarget();
        let mut handler = ptr::null_mut();
        if InstallEventHandler(target, hotkey_handler, 1, &spec, ptr::null_mut(), &mut handler) != 0 {
            log("hotkey handler not installed");
            return;
        }
        // Control 0x1000, Shift 0x0200 and Option 0x0800 or Command 0x0100; key code 0x2E = M
        for (bit, extra) in [(1u8, 0x0800u32), (2, 0x0100)] {
            let mut hot = ptr::null_mut();
            let id = EventHotKeyID { signature: u32::from_be_bytes(*b"MCRS"), id: u32::from(bit) };
            if RegisterEventHotKey(0x2E, 0x1000 | 0x0200 | extra, id, target, 0, &mut hot) == 0 {
                HOTKEYS.fetch_or(bit, SeqCst);
            }
        }
        log(&format!("quit shortcuts: {}", quit_label(HOTKEYS.load(SeqCst))));
    }
}

pub fn run() {
    std::panic::set_hook(Box::new(|info| {
        let at = info.location().map(|l| format!("{}:{}", l.file(), l.line())).unwrap_or_default();
        log(&format!("panic at {at}"));
        if std::thread::current().name() == Some("main") {
            fail("Monkey Cursor hit a problem and closed. See Library/Logs/MonkeyCursor.log.");
        }
    }));
    log(concat!("starting ", env!("CARGO_PKG_VERSION")));
    if let Err(reason) = take_lock() {
        fail(reason);
        return;
    }

    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            tick, follow, perf, note, check_update, open_release_page, get_settings, set_setting, open_apps, settings_close, settings_drag
        ])
        .setup(move |app| {
            let _ = app.handle().set_activation_policy(tauri::ActivationPolicy::Accessory);
            let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Monkey Cursor")
                .inner_size(WINDOW.0, WINDOW.1)
                .decorations(false)
                .transparent(true)
                .always_on_top(true)
                .resizable(false)
                .skip_taskbar(true)
                .shadow(false)
                .focused(false)
                .visible(false)
                .initialization_script(include_str!("mac.js")) // before bridge.js: it paces its frames
                .initialization_script(include_str!("bridge.js"))
                .build()?;
            win.set_ignore_cursor_events(true)?;
            // Above the menu bar and Dock, on every Space, click-through.
            unsafe {
                if let Ok(ptr) = win.ns_window() {
                    let w: &NSWindow = &*(ptr as *mut NSWindow);
                    w.setOpaque(false);
                    w.setBackgroundColor(Some(&NSColor::clearColor()));
                    w.setHasShadow(false);
                    w.setIgnoresMouseEvents(true);
                    w.setLevel(NSScreenSaverWindowLevel);
                    w.setCollectionBehavior(
                        NSWindowCollectionBehavior::CanJoinAllSpaces
                            | NSWindowCollectionBehavior::FullScreenAuxiliary
                            | NSWindowCollectionBehavior::Stationary
                            | NSWindowCollectionBehavior::IgnoresCycle,
                    );
                }
            }
            win.show()?;
            log("overlay shown beside the normal pointer");
            install_hotkeys();
            install_mouse_monitor();
            let menu = tray_menu(app.handle(), false)?;
            TrayIconBuilder::with_id(TRAY_ID)
                .icon(tray_image(false))
                .menu(&menu)
                .tooltip("Monkey Cursor")
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "toggle-pause" => set_paused(app, !PAUSED.load(SeqCst)),
                    "quit" => {
                        log("quit from the menu");
                        app.exit(0);
                    }
                    _ => {}
                })
                .build(app)?;
            let handle = app.handle().clone();
            std::thread::spawn(move || volume_loop(handle));
            Ok(())
        })
        .build(tauri::generate_context!());
    let app = match app {
        Ok(app) => app,
        Err(e) => {
            log(&format!("build error: {e}"));
            fail("Monkey Cursor could not start. See Library/Logs/MonkeyCursor.log.");
            return;
        }
    };

    app.run(|_app, event| {
        if matches!(event, RunEvent::Exit) {
            log("closing");
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_and_update_comparison() {
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.0\"}"), Some("1.3.0".into()));
        assert_eq!(newer_release("{\"tag_name\": \"v1.2.3\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.1.0\"}"), None);
        assert_eq!(newer_release("{}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.10.0\"}"), Some("1.10.0".into()));
    }

    #[test]
    fn origin_covers_every_display() {
        assert_eq!(origin_of(&[(0.0, 0.0), (1440.0, -200.0), (-1280.0, 100.0)]), (-1280.0, -200.0));
        assert_eq!(origin_of(&[]), (0.0, 0.0));
    }

    #[test]
    fn only_one_copy_runs() {
        assert_eq!(take_lock(), Ok(()));
        assert!(take_lock().is_err());
    }

    #[test]
    fn volume_changes_pick_the_reaction() {
        assert_eq!(volume_say((1, 0.5, false), (1, 0.6, false)), Some(1));
        assert_eq!(volume_say((1, 0.5, false), (1, 0.4, false)), Some(-1));
        assert_eq!(volume_say((1, 0.5, false), (1, 0.5, true)), Some(0));
        assert_eq!(volume_say((1, 0.5, true), (1, 0.5, false)), None);
        assert_eq!(volume_say((1, 0.5, false), (2, 0.9, false)), None);
    }

    #[test]
    fn only_working_shortcuts_are_named() {
        assert_eq!(quit_label(0), "Quit");
        assert_eq!(quit_label(2), "Quit (⌃⌘⇧M)");
        assert_eq!(quit_label(3), "Quit (⌃⌥⇧M or ⌃⌘⇧M)");
    }
}
