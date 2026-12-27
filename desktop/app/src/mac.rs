// All macOS code for Monkey Cursor (1.2.0 test build).
//
// Default is My normal pointer: the arrow stays visible and Punch sits beside it.
// "Try red dot" in the menu bar asks macOS to draw a red-dot system cursor instead of the
// arrow (never a hidden arrow with a separate dot). Replacement is only kept if macOS
// confirms it is showing the dot, it is restored automatically after 60 seconds, and a
// separate watcher (mc-watch) restores the arrow after quit, crash, freeze or force quit.
#[path = "../../common.rs"]
mod common;

use std::collections::VecDeque;
use std::ffi::{c_char, c_int, c_void, CString};
use std::path::PathBuf;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicPtr, AtomicU64, Ordering::*};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use block2::RcBlock;
use core_foundation::base::TCFType;
use core_foundation::boolean::CFBoolean;
use core_foundation::string::CFString;
use objc2::rc::Retained;
use objc2::{AnyThread, MainThreadMarker};
use objc2_app_kit::{
    NSCursor, NSApplication, NSEvent, NSEventMask, NSImage, NSBitmapImageRep, NSColor, NSDeviceRGBColorSpace, NSWindow,
    NSWindowCollectionBehavior, NSScreenSaverWindowLevel,
};
use objc2_foundation::{NSPoint, NSSize};
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, Wry};

// ---- shared state with the watcher (POSIX shared memory; same name in watcher/src/mac.rs) ----
const SHM_NAME: &str = "/monkey-cursor-hb-v1";
const LOCK_NAME: &str = "/monkey-cursor-lock-v1";
const RED_DOT_LIMIT_MS: u64 = 60_000; // the red dot always returns to the normal arrow after this

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGEventCreate(source: *const c_void) -> *mut c_void;
    fn CGEventGetLocation(event: *mut c_void) -> CGPoint;
    fn CFRelease(cf: *const c_void);
    fn CGGetActiveDisplayList(max: u32, displays: *mut u32, count: *mut u32) -> i32;
    fn CGDisplayBounds(display: u32) -> CGRect;
}

extern "C" {
    fn shm_open(name: *const c_char, oflag: c_int, mode: u32) -> c_int;
    fn shm_unlink(name: *const c_char) -> c_int;
    fn ftruncate(fd: c_int, len: i64) -> c_int;
    fn mmap(addr: *mut c_void, len: usize, prot: c_int, flags: c_int, fd: c_int, off: i64) -> *mut c_void;
    #[link_name = "open"]
    fn c_open(path: *const c_char, oflag: c_int, ...) -> c_int;
    fn flock(fd: c_int, op: c_int) -> c_int;
    fn close(fd: c_int) -> c_int;
    fn dlsym(handle: *mut c_void, symbol: *const c_char) -> *mut c_void;
    fn dlopen(path: *const c_char, mode: c_int) -> *mut c_void;
}

const O_RDWR: c_int = 2;
const O_CREAT: c_int = 0o100;
const PROT_READ: c_int = 1;
const PROT_WRITE: c_int = 2;
const MAP_SHARED: c_int = 1;
const LOCK_EX: c_int = 2;
const LOCK_NB: c_int = 4;
const RTLD_DEFAULT: *mut c_void = -2isize as *mut c_void;
const RTLD_LAZY: c_int = 1;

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
#[derive(Clone, Copy)]
struct Display {
    x: f64,
    y: f64,
    w: f64,
    h: f64,
}

static INPUT: Mutex<VecDeque<(i8, (f64, f64))>> = Mutex::new(VecDeque::new());
static FALLBACK: AtomicBool = AtomicBool::new(true); // normal arrow visible beside Punch
static REPLACING: AtomicBool = AtomicBool::new(false);
static PAUSED: AtomicBool = AtomicBool::new(false);
static USER_PAUSED: AtomicBool = AtomicBool::new(false);
static REPLACE_LOCK: Mutex<()> = Mutex::new(());
static HB: AtomicPtr<u8> = AtomicPtr::new(ptr::null_mut());
static UNION_ORIGIN: OnceLock<(f64, f64)> = OnceLock::new();
static DISPLAYS: OnceLock<Vec<Display>> = OnceLock::new();
static TRY_RED_DOT: AtomicBool = AtomicBool::new(false);
static HOTKEY_OK: AtomicBool = AtomicBool::new(false);
static START: OnceLock<Instant> = OnceLock::new();
static LOG_LAST: AtomicU64 = AtomicU64::new(0);
static MESSAGE: Mutex<Vec<String>> = Mutex::new(Vec::new());

fn now_ms() -> u64 {
    START.get_or_init(Instant::now).elapsed().as_millis() as u64
}

fn log(msg: &str) {
    if let Ok(path) = std::env::var("MC_LOG") {
        use std::io::Write;
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "[punch {}] {msg}", now_ms());
        }
    }
}

// ---- displays and pointer (Quartz coordinates: points, origin top-left of the main display) ----
fn displays() -> &'static Vec<Display> {
    DISPLAYS.get_or_init(|| unsafe {
        let mut ids = [0u32; 16];
        let mut count = 0u32;
        if CGGetActiveDisplayList(16, ids.as_mut_ptr(), &mut count) != 0 {
            return Vec::new();
        }
        ids[..count as usize]
            .iter()
            .map(|&id| {
                let b = CGDisplayBounds(id);
                Display { x: b.origin.x, y: b.origin.y, w: b.size.width, h: b.size.height }
            })
            .collect()
    })
}

fn union_of(ds: &[Display]) -> (f64, f64, f64, f64) {
    if ds.is_empty() {
        return (0.0, 0.0, 1920.0, 1080.0);
    }
    let (mut x0, mut y0, mut x1, mut y1) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
    for d in ds {
        x0 = x0.min(d.x);
        y0 = y0.min(d.y);
        x1 = x1.max(d.x + d.w);
        y1 = y1.max(d.y + d.h);
    }
    (x0, y0, x1 - x0, y1 - y0)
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

// ---- private CoreGraphics lookups: only used to let a background app set the cursor ----
type DefaultConnFn = unsafe extern "C" fn() -> u32;
type SetPropFn = unsafe extern "C" fn(u32, u32, *const c_void, *const c_void) -> i32;

/// Asks CoreGraphics for permission to change the cursor while Punch is not the front app.
/// Returns false if the private symbols are unavailable; callers then keep the normal arrow.
/// The symbols are looked up at run time (also trying SkyLight, where newer macOS keeps them),
/// so a Mac without them still starts and simply never replaces the pointer.
fn allow_background_cursor() -> bool {
    unsafe {
        let mut a = dlsym(RTLD_DEFAULT, c"_CGSDefaultConnection".as_ptr());
        let mut b = dlsym(RTLD_DEFAULT, c"CGSSetConnectionProperty".as_ptr());
        if a.is_null() || b.is_null() {
            let h = dlopen(c"/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight".as_ptr(), RTLD_LAZY);
            if !h.is_null() {
                if a.is_null() {
                    a = dlsym(h, c"_CGSDefaultConnection".as_ptr());
                }
                if b.is_null() {
                    b = dlsym(h, c"CGSSetConnectionProperty".as_ptr());
                }
            }
        }
        if a.is_null() || b.is_null() {
            return false;
        }
        let default_conn: DefaultConnFn = std::mem::transmute(a);
        let set_prop: SetPropFn = std::mem::transmute(b);
        let cid = default_conn();
        let key = CFString::new("SetsCursorInBackground");
        let val = CFBoolean::true_value();
        set_prop(cid, cid, key.as_concrete_TypeRef() as *const c_void, val.as_concrete_TypeRef() as *const c_void) == 0
    }
}

static RED_PTR: AtomicU64 = AtomicU64::new(0); // address of the dot NSCursor we set (kept alive)

/// Raw AppKit calls, null-checked: a missing cursor (for example with no window server)
/// returns null instead of panicking, so the normal pointer path can never crash Punch.
unsafe fn arrow_ptr() -> *mut NSCursor {
    objc2::msg_send![objc2::class!(NSCursor), arrowCursor]
}
unsafe fn system_cursor_ptr() -> *mut NSCursor {
    objc2::msg_send![objc2::class!(NSCursor), currentSystemCursor]
}
unsafe fn set_cursor_ptr(p: *mut NSCursor) {
    let _: () = objc2::msg_send![p, set];
}

/// Same cursor: identical pointer or AppKit reports them equal.
unsafe fn same_cursor(a: *mut NSCursor, b: *mut NSCursor) -> bool {
    a == b || (!a.is_null() && !b.is_null() && objc2::msg_send![a, isEqual: b])
}

/// True while macOS reports the cursor at `addr` as the one currently shown.
fn showing(addr: usize) -> bool {
    addr != 0 && unsafe { same_cursor(system_cursor_ptr(), addr as *mut NSCursor) }
}

/// Builds the 32x32 red-dot system cursor (white ring, #c95a12 centre, centre hotspot) as an
/// NSCursor, the same shape Windows draws in red-dot mode. Original code; returns None on failure.
fn make_dot_cursor() -> Option<Retained<NSCursor>> {
    unsafe {
        let cs = NSDeviceRGBColorSpace;
        let rep = NSBitmapImageRep::initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel(
            NSBitmapImageRep::alloc(), ptr::null_mut(), 32, 32, 8, 4, true, false, cs, 32 * 4, 32,
        )?;
        let data = rep.bitmapData();
        if data.is_null() {
            return None;
        }
        for y in 0..32 {
            for x in 0..32 {
                let (mut r, mut g, mut b, mut a) = (0u32, 0u32, 0u32, 0u32);
                for sy in 0..4 {
                    for sx in 0..4 {
                        let fx = x as f32 + (sx as f32 + 0.5) / 4.0 - 16.5;
                        let fy = y as f32 + (sy as f32 + 0.5) / 4.0 - 16.5;
                        let d = (fx * fx + fy * fy).sqrt();
                        if d <= 5.0 {
                            a += 255;
                            if d <= 3.2 {
                                r += 201;
                                g += 90;
                                b += 18;
                            } else {
                                r += 255;
                                g += 255;
                                b += 255;
                            }
                        }
                    }
                }
                let o = ((y as usize) * 32 + x as usize) * 4;
                // premultiplied RGBA, 8 bits per channel
                *data.add(o) = (r / 16) as u8;
                *data.add(o + 1) = (g / 16) as u8;
                *data.add(o + 2) = (b / 16) as u8;
                *data.add(o + 3) = (a / 16) as u8;
            }
        }
        let image = NSImage::initWithSize(NSImage::alloc(), NSSize { width: 32.0, height: 32.0 });
        image.addRepresentation(&rep);
        let cursor = NSCursor::initWithImage_hotSpot(NSCursor::alloc(), &image, NSPoint { x: 16.0, y: 16.0 });
        Some(cursor)
    }
}

/// Sets the red dot and confirms macOS is showing it. False leaves the normal arrow.
fn set_red_dot() -> bool {
    if !allow_background_cursor() {
        return false;
    }
    let Some(cur) = make_dot_cursor() else { return false; };
    let addr = Retained::as_ptr(&cur) as *const NSCursor as usize;
    unsafe { set_cursor_ptr(addr as *mut NSCursor) };
    std::mem::forget(cur); // kept alive for as long as it may be the system cursor
    for _ in 0..15 {
        std::thread::sleep(Duration::from_millis(20));
        if showing(addr) {
            RED_PTR.store(addr as u64, SeqCst);
            return true;
        }
    }
    restore_arrow();
    false
}

/// Puts the normal arrow back and confirms it, trying briefly.
fn restore_arrow() -> bool {
    let _ = allow_background_cursor();
    let arrow = unsafe { arrow_ptr() };
    if arrow.is_null() {
        return false;
    }
    let addr = arrow as usize;
    unsafe { set_cursor_ptr(arrow) };
    let mut ok = false;
    for _ in 0..15 {
        std::thread::sleep(Duration::from_millis(20));
        if showing(addr) {
            ok = true;
            break;
        }
    }
    RED_PTR.store(0, SeqCst);
    ok
}

// ---- passive mouse observation (no permissions, nothing blocked or delayed) ----
fn button_held() -> bool {
    NSEvent::pressedMouseButtons() & 1 != 0
}

fn install_mouse_monitor() {
    // Global monitors for mouse events need no permissions on macOS and never alter events.
    let mask = NSEventMask::LeftMouseDown
        | NSEventMask::LeftMouseUp
        | NSEventMask::RightMouseDown
        | NSEventMask::RightMouseUp
        | NSEventMask::OtherMouseDown
        | NSEventMask::OtherMouseUp;
    let handler = RcBlock::new(move |ev: std::ptr::NonNull<NSEvent>| {
        let ev = unsafe { ev.as_ref() };
        // NSEventType raw values: left down/up 1/2, right 3/4, other 25/26.
        let edge = match ev.r#type().0 {
            1 => 1i8,
            2 => -1,
            3 => 3,
            4 => -3,
            25 if ev.buttonNumber() == 2 => 2,
            26 if ev.buttonNumber() == 2 => -2,
            _ => 0,
        };
        if edge != 0 && !PAUSED.load(SeqCst) {
            let pos = pointer_pos();
            if let Ok(mut edges) = INPUT.lock() {
                if edges.len() == 128 {
                    edges.pop_front();
                }
                edges.push_back((edge, pos));
            }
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

// ---- Tauri commands called by bridge.js and the settings page ----
#[tauri::command]
fn tick(clock: f64, _px: f64, _py: f64, _iw: f64, _ih: f64, _dpr: f64, _run: f64, _moving: f64) -> Vec<f64> {
    unsafe {
        let p = HB.load(SeqCst);
        if !p.is_null() {
            ptr::write_volatile(p.add(common::OFF_JS_CLOCK) as *mut u64, clock.to_bits());
            ptr::write_volatile(p.add(common::OFF_JS_STAMP) as *mut u64, now_ms());
        }
    }
    let (x, y) = pointer_pos();
    let (ux, uy) = *UNION_ORIGIN.get_or_init(|| {
        let (x0, y0, _, _) = union_of(displays());
        (x0, y0)
    });
    let now = now_ms();
    if now.saturating_sub(LOG_LAST.load(Relaxed)) >= 500 {
        LOG_LAST.store(now, Relaxed);
        log(&format!("align ptr=({x:.1},{y:.1}) origin=({ux:.1},{uy:.1}) fallback={} replacing={}", FALLBACK.load(Relaxed), REPLACING.load(Relaxed)));
    }
    let mut state = vec![x, y, ux, uy, FALLBACK.load(Relaxed) as i32 as f64, 1.0];
    let paused = PAUSED.load(SeqCst);
    if let Ok(mut edges) = INPUT.lock() {
        if paused {
            edges.clear();
        } else {
            for (edge, (ex, ey)) in edges.drain(..) {
                state.extend([f64::from(edge), ex, ey]);
            }
        }
    }
    state.extend([99.0, if button_held() { 1.0 } else { 0.0 }, 0.0]);
    state
}

#[tauri::command]
fn note(msg: String) {
    log(&format!("note {msg}"));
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

// ---- menu bar: Try red dot, Pause/Resume, Quit, version ----
const TRAY_ID: &str = "main";
const TRAY_RUNNING_RGBA: &[u8] = include_bytes!("../icons/tray-running.rgba");
const TRAY_PAUSED_RGBA: &[u8] = include_bytes!("../icons/tray-paused.rgba");

fn tray_image(paused: bool) -> Image<'static> {
    Image::new(if paused { TRAY_PAUSED_RGBA } else { TRAY_RUNNING_RGBA }, 32, 32)
}

fn tray_menu(app: &AppHandle, paused: bool) -> tauri::Result<Menu<Wry>> {
    let try_dot = MenuItem::with_id(app, "try-dot", "Try red dot", true, None::<&str>)?;
    let toggle = MenuItem::with_id(app, "toggle-pause", if paused { "Resume" } else { "Pause" }, true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_label = if HOTKEY_OK.load(SeqCst) { "Quit\t⌃⌥⇧M" } else { "Quit" };
    let quit = MenuItem::with_id(app, "quit", quit_label, true, None::<&str>)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let ver = MenuItem::with_id(app, "version", format!("Monkey Cursor {}", env!("CARGO_PKG_VERSION")), false, None::<&str>)?;
    Menu::with_items(app, &[&try_dot, &toggle, &sep, &quit, &sep2, &ver])
}

fn update_tray(app: &AppHandle, paused: bool) {
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_icon(Some(tray_image(paused)));
        if let Ok(m) = tray_menu(app, USER_PAUSED.load(SeqCst)) {
            let _ = tray.set_menu(Some(m));
        }
    }
}

fn set_paused(app: &AppHandle, paused: bool) {
    let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    if paused {
        PAUSED.store(true, SeqCst);
        if let Ok(mut edges) = INPUT.lock() {
            edges.clear();
        }
        if REPLACING.swap(false, SeqCst) {
            let ok = restore_arrow();
            FALLBACK.store(true, SeqCst);
            set_active(false);
            log(&format!("paused: normal pointer restored={ok}"));
        } else {
            log("paused");
        }
    } else {
        if let Ok(mut edges) = INPUT.lock() {
            edges.clear();
        }
        PAUSED.store(false, SeqCst);
        log("resumed");
    }
    drop(_g);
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
    update_tray(app, paused);
}

fn quit(app: &AppHandle) {
    let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let mut restored = true;
    if REPLACING.swap(false, SeqCst) {
        restored = restore_arrow();
    }
    FALLBACK.store(true, SeqCst);
    set_active(false);
    log(&format!("quit: normal pointer restored={restored}"));
    app.remove_tray_by_id(TRAY_ID);
    app.exit(0);
}

// ---- shared memory with the watcher ----
fn set_active(on: bool) {
    let p = HB.load(SeqCst);
    if !p.is_null() {
        unsafe { ptr::write_volatile(p.add(common::OFF_ACTIVE) as *mut u32, on as u32) };
    }
}

unsafe fn read_u64(off: usize) -> u64 {
    let p = HB.load(SeqCst);
    if p.is_null() { 0 } else { ptr::read_volatile(p.add(off) as *const u64) }
}

fn create_shared() -> bool {
    unsafe {
        let name = CString::new(SHM_NAME).unwrap();
        let _ = shm_unlink(name.as_ptr());
        let fd = shm_open(name.as_ptr(), O_CREAT | O_RDWR, 0o600);
        if fd < 0 || ftruncate(fd, common::HB_SIZE as i64) != 0 {
            return false;
        }
        let p = mmap(ptr::null_mut(), common::HB_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        close(fd);
        if p as isize == -1 {
            return false;
        }
        // single instance: an exclusive lock held for the life of the process
        let lock_path = CString::new(format!("/tmp{}", LOCK_NAME)).unwrap();
        let lfd = c_open(lock_path.as_ptr(), O_CREAT | O_RDWR, 0o600u32);
        if lfd < 0 || flock(lfd, LOCK_EX | LOCK_NB) != 0 {
            return false;
        }
        HB.store(p as *mut u8, SeqCst);
        true
    }
}

// ---- quit shortcut: Control+Option+Shift+M through Carbon hot keys (no permissions) ----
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
    log("hotkey pressed; quitting");
    let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    FALLBACK.store(true, SeqCst);
    if REPLACING.swap(false, SeqCst) {
        restore_arrow();
    }
    set_active(false);
    std::process::exit(0);
}

fn install_hotkey() {
    unsafe {
        // kEventClassKeyboard = 'keyb', kEventHotKeyPressed = 5
        let spec = EventTypeSpec { event_class: 0x6B65_7962, event_kind: 5 };
        let target = GetApplicationEventTarget();
        let mut handler = ptr::null_mut();
        if InstallEventHandler(target, hotkey_handler, 1, &spec, ptr::null_mut(), &mut handler) != 0 {
            log("hotkey handler not installed");
            return;
        }
        // Control 0x1000 | Option 0x0800 | Shift 0x0200; key code 0x2E = M
        let mut hot = ptr::null_mut();
        let id = EventHotKeyID { signature: u32::from_be_bytes(*b"MCRS"), id: 1 };
        if RegisterEventHotKey(0x2E, 0x1000 | 0x0800 | 0x0200, id, target, 0, &mut hot) == 0 {
            HOTKEY_OK.store(true, SeqCst);
            log("hotkey Control+Option+Shift+M registered");
        } else {
            log("hotkey Control+Option+Shift+M not registered");
        }
    }
}

// ---- poll thread: heartbeat, red-dot limits and safety gates ----
fn poll_loop(_app: AppHandle) {
    let mut last_js_clock = u64::MAX;
    let mut want_dot = false;
    let mut deadline: u64 = 0;
    let mut try_since: Option<u64> = None;
    log("pointer mode: My normal pointer (default)");
    loop {
        std::thread::sleep(Duration::from_millis(8));
        let hb = HB.load(SeqCst);
        if hb.is_null() {
            continue;
        }
        let now = now_ms();
        let paused = PAUSED.load(SeqCst);
        let js_clock = unsafe { ptr::read_volatile(hb.add(common::OFF_JS_CLOCK) as *const u64) };
        let js_stamp = unsafe { ptr::read_volatile(hb.add(common::OFF_JS_STAMP) as *const u64) };
        let fresh = !paused && js_clock != last_js_clock && now.saturating_sub(js_stamp) < 500;
        if fresh {
            last_js_clock = js_clock;
            unsafe { ptr::write_volatile(hb.add(common::OFF_TICK) as *mut u64, now) };
        }
        let wp = unsafe { read_u64(common::OFF_WATCH_PID) };
        let wt = unsafe { read_u64(common::OFF_WATCH_TICK) };
        let watcher_alive = wp != 0 && now.saturating_sub(wt) <= common::WATCH_ALIVE_MS;
        let revoked = unsafe { ptr::read_volatile(hb.add(common::OFF_REVOKE) as *const u32) } != 0;
        if TRY_RED_DOT.swap(false, SeqCst) {
            want_dot = true;
            try_since = Some(now);
        }
        let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        if paused {
            continue;
        }
        if REPLACING.load(SeqCst) {
            if revoked || !watcher_alive {
                FALLBACK.store(true, SeqCst);
                let ok = restore_arrow();
                REPLACING.store(false, SeqCst);
                set_active(false);
                want_dot = false;
                log(&format!("restored by Punch too ({} , ok={ok}); normal pointer visible beside Punch", if revoked { "watcher revoked" } else { "watcher gone" }));
            } else if now >= deadline {
                let ok = restore_arrow();
                REPLACING.store(false, SeqCst);
                set_active(false);
                FALLBACK.store(true, SeqCst);
                want_dot = false;
                log(&format!("red dot auto-restored after 60 s (ok={ok}); normal pointer back"));
            }
        } else if want_dot {
            if try_since.is_some_and(|t| now.saturating_sub(t) > 2000) && !watcher_alive {
                want_dot = false;
                try_since = None;
                log("watcher not running; red dot not tried, normal pointer stays visible");
            } else if watcher_alive && fresh && !revoked && !button_held() {
                try_since = None;
                set_active(true); // before changing, so the watcher can always put the arrow back
                if set_red_dot() {
                    REPLACING.store(true, SeqCst);
                    FALLBACK.store(false, SeqCst);
                    deadline = now + RED_DOT_LIMIT_MS;
                    log("red dot active for up to 60 s (watcher ready, shortcut checked)");
                } else {
                    restore_arrow();
                    set_active(false);
                    FALLBACK.store(true, SeqCst);
                    want_dot = false;
                    log("could not replace pointer; My normal pointer stays visible");
                }
            }
        }
    }
}

fn spawn_watcher() {
    let Ok(exe) = std::env::current_exe() else { return };
    let watcher: PathBuf = exe.with_file_name("mc-watch");
    match std::process::Command::new(&watcher)
        .arg("--watch")
        .arg(std::process::id().to_string())
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .spawn()
    {
        Ok(mut c) => {
            log(&format!("watcher started pid {}", c.id()));
            std::thread::spawn(move || { let _ = c.wait(); });
        }
        Err(e) => log(&format!("watcher failed to start: {e}; red dot stays off")),
    }
}

/// Self-test for the Mac runner: tries the red dot, checks macOS reports it, restores the
/// arrow, checks that too, and prints one line per result. Exits 0 only if both confirm.
fn self_test() -> ! {
    let _ = START.set(Instant::now());
    // Give AppKit a normal application connection first, as the real app does.
    let _mtm = MainThreadMarker::new();
    if let Some(mtm) = _mtm {
        let _ = NSApplication::sharedApplication(mtm);
    }
    let arrow = unsafe { arrow_ptr() };
    let before = unsafe { system_cursor_ptr() };
    log(&format!("self-test: arrow_ptr_null={} current_null={}", arrow.is_null(), before.is_null()));
    let set = set_red_dot();
    let restored = restore_arrow();
    let now_is_arrow = !arrow.is_null() && unsafe { system_cursor_ptr() == arrow };
    {
        use std::io::Write;
        let mut out = std::io::stdout();
        let cur_now = unsafe { system_cursor_ptr() };
        let _ = writeln!(out, "ARROW_NULL={} SET_RED_DOT={set} RESTORED={restored} ARROW_SHOWING={now_is_arrow} CURRENT_NULL={}", arrow.is_null(), cur_now.is_null());
        let _ = out.flush();
    }
    std::process::exit(if set && restored && now_is_arrow { 0 } else { 1 });
}

pub fn run() {
    if std::env::args().any(|a| a == "--self-test") {
        self_test();
    }
    let _ = START.set(Instant::now());
    if !create_shared() {
        log("another instance is already running, or shared memory failed");
        return;
    }
    let ds = displays();
    let (ux, uy, uw, uh) = union_of(ds);
    UNION_ORIGIN.set((ux, uy)).ok();
    let _ = MESSAGE.lock().map(|mut m| m.clear());

    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            tick, note, check_update, open_release_page, get_settings, set_setting, open_apps, settings_close, settings_drag
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            let _ = handle.set_activation_policy(tauri::ActivationPolicy::Accessory);
            let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Monkey Cursor")
                .inner_size(uw, uh)
                .position(ux, uy)
                .decorations(false)
                .transparent(true)
                .always_on_top(true)
                .resizable(false)
                .skip_taskbar(true)
                .shadow(false)
                .focused(false)
                .visible(false)
                .initialization_script(include_str!("bridge.js"))
                .build()?;
            win.set_ignore_cursor_events(true)?;
            // Above the menu bar and Dock, on every display and every Space, click-through.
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
            log(&format!("overlay shown on every display at ({ux},{uy}) size {uw}x{uh}; normal pointer default"));
            install_hotkey();
            install_mouse_monitor();
            let menu = tray_menu(app.handle(), false)?;
            TrayIconBuilder::with_id(TRAY_ID)
                .icon(tray_image(false))
                .menu(&menu)
                .tooltip("Monkey Cursor")
                .on_menu_event(|app, event| {
                    let id = event.id().as_ref().to_string();
                    let app = app.clone();
                    std::thread::spawn(move || match id.as_str() {
                        "try-dot" => {
                            TRY_RED_DOT.store(true, SeqCst);
                            log("menu: Try red dot");
                        }
                        "toggle-pause" => {
                            USER_PAUSED.fetch_xor(true, SeqCst);
                            set_paused(&app, USER_PAUSED.load(SeqCst));
                        }
                        "quit" => quit(&app),
                        _ => {}
                    });
                })
                .build(app)?;
            spawn_watcher();
            let poll_app = app.handle().clone();
            std::thread::spawn(move || poll_loop(poll_app));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Monkey Cursor");

    app.run(|_app, event| {
        if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
            let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
            FALLBACK.store(true, SeqCst);
            if REPLACING.swap(false, SeqCst) {
                restore_arrow();
                set_active(false);
                log("app exit: normal pointer restored");
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_and_update_comparison() {
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.0\"}"), Some("1.3.0".into()));
        assert_eq!(newer_release("{\"tag_name\": \"v1.2.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.1.0\"}"), None);
        assert_eq!(newer_release("{}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.10.0\"}"), Some("1.10.0".into()));
    }

    #[test]
    fn overlay_covers_every_display() {
        let ds = [
            Display { x: 0.0, y: 0.0, w: 1440.0, h: 900.0 },
            Display { x: 1440.0, y: -200.0, w: 1920.0, h: 1080.0 },
            Display { x: -1280.0, y: 100.0, w: 1280.0, h: 800.0 },
        ];
        assert_eq!(union_of(&ds), (-1280.0, -200.0, 4640.0, 1100.0));
        assert_eq!(union_of(&[]), (0.0, 0.0, 1920.0, 1080.0));
    }

    #[test]
    fn dot_cursor_is_built() {
        assert!(make_dot_cursor().is_some(), "could not build the red-dot NSCursor");
    }
}
