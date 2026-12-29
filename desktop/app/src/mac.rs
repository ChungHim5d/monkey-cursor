// macOS code for Monkey Cursor (1.4.0): windows, mouse, volume, menu, settings.
//
// Punch's overlay is a small see-through 640x640 window moved natively at the screen's refresh
// rate; Pan & James get a static full-display window so long drags stay visible. mac.js is the
// page side. The Red dot pointer is in mac_pointer.rs.
use std::collections::VecDeque;
use std::ffi::{c_void, CString};
use std::path::PathBuf;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicU8, Ordering::*};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use block2::RcBlock;
use core_foundation::array::CFArray;
use core_foundation::base::TCFType;
use core_foundation::number::{CFNumber, CFNumberRef};
use core_foundation::string::CFString;
use objc2::runtime::NSObjectProtocol;
use objc2_app_kit::{
    NSApplicationActivationPolicy, NSColor, NSEvent, NSEventMask, NSRunningApplication, NSScreenSaverWindowLevel, NSView, NSWindow,
    NSWindowCollectionBehavior, NSWindowSharingType, NSWorkspace, NSWorkspaceDidActivateApplicationNotification,
};
use objc2_foundation::{
    NSActivityOptions, NSNotification, NSOperationQueue, NSPoint, NSProcessInfo, NSRect, NSRunLoop, NSRunLoopCommonModes, NSSize,
    NSString, NSTimer,
};
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder, Wry};

#[path = "mac_pointer.rs"]
mod pointer;

const LOCK_PATH: &str = "/tmp/monkey-cursor-lock-v1";
const WINDOW: (f64, f64) = (640.0, 560.0); // W and H of Punch's canvas in index.html; the follow timer keeps using this offset
const OVERLAY: (f64, f64) = (640.0, 640.0); // taller small window: Spider Large's top and bottom scroll poses fit
const WIDE_PAD: f64 = 64.0; // extra page room around all displays for Pan & James' full-screen drag window
const WIDE_DY: f64 = -16.0; // align the wide window click point with the small window (pointer + (36, -6))
const MAC_VERSION: &str = env!("CARGO_PKG_VERSION"); // same version as Windows (Cargo.toml)
const CHARACTERS: [&str; 3] = ["james", "punch", "spider"];
const STYLES: [&str; 3] = ["original", "new", "paper"];
const SIZES: [&str; 3] = ["small", "medium", "large"];

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGEventCreate(source: *const c_void) -> *mut c_void;
    fn CGEventGetLocation(event: *mut c_void) -> CGPoint;
    fn CFRelease(cf: *const c_void);
    fn CGGetActiveDisplayList(max: u32, displays: *mut u32, count: *mut u32) -> i32;
    fn CGDisplayBounds(display: u32) -> CGRect;
    fn CGMainDisplayID() -> u32;
    fn CGDisplayCopyDisplayMode(display: u32) -> *mut c_void;
    fn CGDisplayModeGetRefreshRate(mode: *mut c_void) -> f64;
    fn CGWindowListCopyWindowInfo(option: u32, relative_to_window: u32) -> *const c_void;
    fn CFDictionaryGetValue(the_dict: *const c_void, key: *const c_void) -> *const c_void;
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
static PAUSED: AtomicBool = AtomicBool::new(false); // manual or a rule: normal pointer, overlay hidden
static USER_PAUSED: AtomicBool = AtomicBool::new(false); // the menu's own Pause
static AUTO_PAUSED: AtomicBool = AtomicBool::new(false); // a "Use my normal pointer when…" rule matches
static ORIGIN: Mutex<(f64, f64)> = Mutex::new((0.0, 0.0)); // top-left of all displays together
static WIDE_ORIGIN: Mutex<(f64, f64)> = Mutex::new((0.0, 0.0)); // top-left of the full-display Pan & James window
static WIDE_ACTIVE: AtomicBool = AtomicBool::new(false); // the wide window is showing an active Pan & James drag
static WIDE_READY: AtomicBool = AtomicBool::new(false); // the wide page has installed its engines
static WIDE_PENDING: Mutex<Option<(f64, f64)>> = Mutex::new(None); // drag started before the wide page was ready
static WIDE_EDGES: Mutex<VecDeque<(i8, (f64, f64))>> = Mutex::new(VecDeque::new()); // copy of input edges for the wide window
static HOTKEYS: AtomicU8 = AtomicU8::new(0); // which quit shortcuts registered
static CLICKED: AtomicU64 = AtomicU64::new(0); // when a button last went down, ms since start
static SETTINGS_CHANGED: AtomicBool = AtomicBool::new(true); // tell the overlay
static SETTINGS: Mutex<Settings> = Mutex::new(Settings::DEFAULT);

fn now_ms() -> u64 {
    static START: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();
    START.get_or_init(Instant::now).elapsed().as_millis() as u64 + 1000
}

// ---- settings: the same page, names and values as Windows; only what works on Mac ----
#[derive(Clone, PartialEq, Debug)]
struct Settings {
    pointer_dot: bool,
    size: u8, // Punch: 0 small, 1 medium, 2 large
    walk_drag: bool,
    walk_carry: bool,
    walk_hug: bool,
    volume: bool,
    theme: u8, // 0 follows the system, 1 light, 2 dark
    in_captures: bool, // show Punch in screenshots and recordings
    update_auto: bool, // check for a newer release when Monkey Cursor starts
    when_battery: bool, // macOS Low Power Mode
    when_present: bool, // Keynote or PowerPoint slide show
    apps: Vec<String>, // "Using apps I choose": lower-case .app names
    character: u8, // 0 Pan & James, 1 Punch, 2 Spider Monkey
    punch_style: u8, // 0 Original, 1 New, 2 Paper
    james_size: u8,
    spider_size: u8,
    james_look: [u8; 7], // Face, Mouth, Ears, Eyes, Hair, Skin, Fur
    spider_look: [u8; 9], // Type, Face, Face colour, Mouth, Ears, Eyes, Eye colour, Hair, Fur
    james_walks: [bool; 3], // lazy, ride, gallop
    spider_walks: [bool; 3], // walk, upright, swing
}

impl Settings {
    // the normal pointer until the red dot has been tried on real Macs; Original Punch on migration
    const DEFAULT: Settings = Settings {
        pointer_dot: false, size: 1, walk_drag: true, walk_carry: true, walk_hug: true, volume: true, theme: 0,
        in_captures: true, update_auto: true, when_battery: true, when_present: true, apps: Vec::new(),
        character: 1, punch_style: 0, james_size: 1, spider_size: 1, james_look: [0; 7], spider_look: [0; 9],
        james_walks: [true; 3], spider_walks: [true; 3],
    };

    fn set(&mut self, key: &str, value: &str) {
        let flag = match value { "1" | "true" | "on" => Some(true), "0" | "false" | "off" => Some(false), _ => None };
        match (key, value) {
            ("pointer", "dot" | "normal") => self.pointer_dot = value == "dot",
            ("size", "small") => self.size = 0,
            ("size", "medium") => self.size = 1,
            ("size", "large") => self.size = 2,
            ("walk.drag", _) => if let Some(b) = flag { self.walk_drag = b },
            ("walk.carry", _) => if let Some(b) = flag { self.walk_carry = b },
            ("walk.hug", _) => if let Some(b) = flag { self.walk_hug = b },
            ("volume", _) => if let Some(b) = flag { self.volume = b },
            ("theme", "light") => self.theme = 1,
            ("theme", "dark") => self.theme = 2,
            ("show.captures", _) => if let Some(b) = flag { self.in_captures = b },
            ("update.auto", _) => if let Some(b) = flag { self.update_auto = b },
            ("when.battery", _) => if let Some(b) = flag { self.when_battery = b },
            ("when.present", _) => if let Some(b) = flag { self.when_present = b },
            ("app", _) => add_app(&mut self.apps, value),
            ("character", _) => if let Some(i) = CHARACTERS.iter().position(|c| *c == value) { self.character = i as u8; },
            ("punch.style", _) => if let Some(i) = STYLES.iter().position(|c| *c == value) { self.punch_style = i as u8; },
            ("size.james", _) => if let Some(i) = size_index(value) { self.james_size = i; },
            ("size.spider", _) => if let Some(i) = size_index(value) { self.spider_size = i; },
            ("james.look", _) => if let Some(a) = parse_look(value, 7) { for (d, s) in self.james_look.iter_mut().zip(a) { *d = s; } },
            ("spider.look", _) => if let Some(a) = parse_look(value, 9) { for (d, s) in self.spider_look.iter_mut().zip(a) { *d = s; } },
            ("walk.james.lazy", _) => if let Some(b) = flag { self.james_walks[0] = b },
            ("walk.james.ride", _) => if let Some(b) = flag { self.james_walks[1] = b },
            ("walk.james.gallop", _) => if let Some(b) = flag { self.james_walks[2] = b },
            ("walk.spider.walk", _) => if let Some(b) = flag { self.spider_walks[0] = b },
            ("walk.spider.upright", _) => if let Some(b) = flag { self.spider_walks[1] = b },
            ("walk.spider.swing", _) => if let Some(b) = flag { self.spider_walks[2] = b },
            _ => {}
        }
    }

    fn pointer_name(&self) -> &'static str { if self.pointer_dot { "dot" } else { "normal" } }
    fn size_name(&self) -> &'static str { SIZES[usize::from(self.size.min(2))] }
    fn theme_name(&self) -> &'static str { ["system", "light", "dark"][usize::from(self.theme.min(2))] }

    fn to_file(&self) -> String {
        let mut text = format!(
            "pointer={}\nsize={}\nwalk.drag={}\nwalk.carry={}\nwalk.hug={}\nvolume={}\ncharacter={}\npunch.style={}\nsize.james={}\nsize.spider={}\njames.look={}\nspider.look={}\n",
            self.pointer_name(), self.size_name(), self.walk_drag, self.walk_carry, self.walk_hug, self.volume,
            CHARACTERS[usize::from(self.character.min(2))], STYLES[usize::from(self.punch_style.min(2))],
            SIZES[usize::from(self.james_size.min(2))], SIZES[usize::from(self.spider_size.min(2))],
            self.james_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
            self.spider_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
        );
        for (k, v) in ["lazy", "ride", "gallop"].iter().zip(self.james_walks) {
            text.push_str(&format!("walk.james.{k}={v}\n"));
        }
        for (k, v) in ["walk", "upright", "swing"].iter().zip(self.spider_walks) {
            text.push_str(&format!("walk.spider.{k}={v}\n"));
        }
        text.push_str(&format!(
            "theme={}\nshow.captures={}\nupdate.auto={}\nwhen.battery={}\nwhen.present={}\n",
            self.theme_name(), self.in_captures, self.update_auto, self.when_battery, self.when_present
        ));
        for app in &self.apps {
            text.push_str(&format!("app={app}\n"));
        }
        text
    }

    fn from_file(text: &str) -> Settings {
        let mut s = Settings::DEFAULT;
        for (key, value) in text.lines().filter_map(|l| l.split_once('=')) {
            s.set(key.trim(), value.trim());
        }
        s
    }

    fn to_json(&self) -> String {
        let apps: Vec<String> = self.apps.iter().map(|a| format!("\"{a}\"")).collect();
        format!(
            "{{\"pointer\":\"{}\",\"size\":\"{}\",\"walks\":{{\"drag\":{},\"carry\":{},\"hug\":{}}},\"volume\":{},\"autostart\":{},\"blocked\":false,\"when.battery\":{},\"when.present\":{},\"captures\":{},\"captures.note\":\"\",\"when.typing\":false,\"update.auto\":{},\"theme\":\"{}\",\"version\":\"{}\",\"apps\":[{}],\"character\":\"{}\",\"punchStyle\":\"{}\",\"jamesLook\":[{}],\"spiderLook\":[{}],\"jamesSize\":\"{}\",\"spiderSize\":\"{}\",\"jamesWalks\":{{\"lazy\":{},\"ride\":{},\"gallop\":{}}},\"spiderWalks\":{{\"walk\":{},\"upright\":{},\"swing\":{}}}}}",
            self.pointer_name(), self.size_name(), self.walk_drag, self.walk_carry, self.walk_hug, self.volume, autostart(),
            self.when_battery, self.when_present, self.in_captures, self.update_auto, self.theme_name(), MAC_VERSION,
            apps.join(","),
            CHARACTERS[usize::from(self.character.min(2))], STYLES[usize::from(self.punch_style.min(2))],
            self.james_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
            self.spider_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
            SIZES[usize::from(self.james_size.min(2))], SIZES[usize::from(self.spider_size.min(2))],
            self.james_walks[0], self.james_walks[1], self.james_walks[2],
            self.spider_walks[0], self.spider_walks[1], self.spider_walks[2],
        )
    }
}

fn size_index(v: &str) -> Option<u8> { match v { "small" => Some(0), "medium" => Some(1), "large" => Some(2), _ => None } }
fn parse_look(v: &str, n: usize) -> Option<Vec<u8>> {
    let parts: Vec<&str> = v.split(',').map(str::trim).collect();
    if parts.len() != n { return None; }
    parts.iter().map(|p| p.parse::<u8>().ok()).collect()
}
fn dot_pink(character: u8) -> bool { character == 0 }

fn settings_path() -> Option<PathBuf> {
    Some(PathBuf::from(std::env::var_os("HOME")?).join("Library/Application Support/MonkeyCursor/settings.txt"))
}

fn current_settings() -> Settings {
    SETTINGS.lock().unwrap_or_else(|e| e.into_inner()).clone()
}

// ---- start with the computer: a Login Item plist is the only record, so it is off until switched on ----
const AGENT_LABEL: &str = "com.monkeycursor.app";

fn agent_path() -> Option<PathBuf> {
    Some(PathBuf::from(std::env::var_os("HOME")?).join("Library/LaunchAgents").join(format!("{AGENT_LABEL}.plist")))
}

fn autostart() -> bool {
    agent_path().is_some_and(|p| p.is_file())
}

/// launchd loads ~/Library/LaunchAgents at the next login. Loading it now would start a second Punch.
fn write_agent() -> bool {
    let (Some(path), Ok(exe)) = (agent_path(), std::env::current_exe()) else { return false };
    let exe = exe.to_string_lossy().replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;");
    let plist = format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n<plist version=\"1.0\">\n<dict>\n  <key>Label</key><string>{AGENT_LABEL}</string>\n  <key>ProgramArguments</key><array><string>{exe}</string></array>\n  <key>RunAtLoad</key><true/>\n</dict>\n</plist>\n"
    );
    path.parent().is_some_and(|d| std::fs::create_dir_all(d).is_ok()) && std::fs::write(&path, plist).is_ok()
}

fn set_autostart(on: bool) {
    let ok = if on {
        write_agent()
    } else {
        match agent_path() {
            Some(path) => std::fs::remove_file(&path).is_ok() || !path.exists(),
            None => false,
        }
    };
    log(&format!("start with the computer: on={on} ok={ok}"));
}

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
        if (1..=3).contains(&edge) {
            CLICKED.store(now_ms(), SeqCst);
        }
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

// ---- "Use my normal pointer when…": a match behaves like Pause ----
// Reads only the front app's name, Low Power Mode, and whether Keynote or PowerPoint has a
// window covering a whole display. Never keystrokes, window titles or the screen.
const RULES_POLL_MS: u64 = 200;
const RESUME_AFTER: Duration = Duration::from_secs(1);
const KEYNOTE_BUNDLE: &str = "com.apple.iWork.Keynote";
const POWERPOINT_BUNDLE: &str = "com.microsoft.Powerpoint";

fn add_app(apps: &mut Vec<String>, name: &str) {
    let name = name.trim().to_lowercase();
    let ok = name.ends_with(".app") && name.len() <= 100 && apps.len() < 50
        && !name.chars().any(|c| c.is_control() || "/\\\":".contains(c));
    if ok && !apps.contains(&name) {
        apps.push(name);
    }
}

fn app_file_name(app: &NSRunningApplication) -> Option<String> {
    if let Some(name) = app.bundleURL().and_then(|u| u.lastPathComponent()) {
        let name = name.to_string().to_lowercase();
        if !name.is_empty() {
            return Some(name);
        }
    }
    app.localizedName().map(|n| format!("{}.app", n.to_string().to_lowercase()))
}

fn active_displays() -> Vec<(f64, f64, f64, f64)> {
    let mut ids = [0u32; 16];
    let mut count = 0u32;
    unsafe {
        if CGGetActiveDisplayList(16, ids.as_mut_ptr(), &mut count) != 0 {
            count = 0;
        }
        ids[..count as usize].iter().map(|&id| {
            let r = CGDisplayBounds(id);
            (r.origin.x, r.origin.y, r.size.width, r.size.height)
        }).collect()
    }
}

fn cf_number(dict: *const c_void, key: &str) -> Option<f64> {
    if dict.is_null() {
        return None;
    }
    let key = CFString::new(key);
    let value = unsafe { CFDictionaryGetValue(dict, key.as_concrete_TypeRef() as *const c_void) };
    if value.is_null() {
        None
    } else {
        unsafe { CFNumber::wrap_under_get_rule(value as CFNumberRef) }.to_f64()
    }
}

fn fills_any_display(x: f64, y: f64, w: f64, h: f64, displays: &[(f64, f64, f64, f64)]) -> bool {
    displays.iter().any(|&(dx, dy, dw, dh)| x <= dx + 1.0 && y <= dy + 1.0 && x + w >= dx + dw - 1.0 && y + h >= dy + dh - 1.0)
}

/// Some(true): an on-screen window of this app fills a whole display (Keynote/PowerPoint slide show).
fn slideshow_fills_display(pid: i32) -> Option<bool> {
    let ptr = unsafe { CGWindowListCopyWindowInfo(1, 0) }; // kCGWindowListOptionOnScreenOnly
    if ptr.is_null() {
        return None;
    }
    let list = unsafe { CFArray::<*const c_void>::wrap_under_create_rule(ptr as _) };
    let displays = active_displays();
    let mut found = false;
    for w in list.get_all_values() {
        if cf_number(w, "kCGWindowOwnerPID").map(|p| p as i32) != Some(pid) {
            continue;
        }
        let bounds = {
            let key = CFString::new("kCGWindowBounds");
            unsafe { CFDictionaryGetValue(w, key.as_concrete_TypeRef() as *const c_void) }
        };
        let (Some(x), Some(y), Some(wd), Some(ht)) = (
            cf_number(bounds, "X"), cf_number(bounds, "Y"), cf_number(bounds, "Width"), cf_number(bounds, "Height"),
        ) else { continue };
        if fills_any_display(x, y, wd, ht, &displays) {
            found = true;
            break;
        }
    }
    Some(found)
}

fn low_power_mode() -> Option<bool> {
    let info = NSProcessInfo::processInfo();
    if info.respondsToSelector(objc2::sel!(isLowPowerModeEnabled)) {
        Some(info.isLowPowerModeEnabled()) // macOS 12 and newer
    } else {
        Some(false) // older macOS has no Low Power Mode; not an unknown reading
    }
}

/// Some(true): a switched-on rule matches. Some(false): none does. None: cannot tell (no change).
fn rules_decide(s: &Settings, front: Option<&str>, low_power: Option<bool>, slideshow: Option<bool>) -> Option<bool> {
    let mut unknown = false;
    if !s.apps.is_empty() {
        match front {
            Some(name) if s.apps.iter().any(|a| a == name) => return Some(true),
            Some(_) => {}
            None => unknown = true,
        }
    }
    if s.when_battery {
        match low_power {
            Some(true) => return Some(true),
            Some(false) => {}
            None => unknown = true,
        }
    }
    if s.when_present {
        match slideshow {
            Some(true) => return Some(true),
            Some(false) => {}
            None => unknown = true,
        }
    }
    (!unknown).then_some(false)
}

fn rules_match(s: &Settings) -> Option<bool> {
    let workspace = NSWorkspace::sharedWorkspace();
    let front_app = workspace.frontmostApplication();
    let front = front_app.as_ref().and_then(|a| app_file_name(a));
    let low_power = if s.when_battery { low_power_mode() } else { Some(false) };
    let slideshow = if s.when_present {
        match front_app.as_ref() {
            None => None,
            Some(app) => {
                let bundle = app.bundleIdentifier().map(|b| b.to_string());
                if bundle.as_deref() == Some(KEYNOTE_BUNDLE) || bundle.as_deref() == Some(POWERPOINT_BUNDLE) {
                    slideshow_fills_display(app.processIdentifier())
                } else {
                    Some(false)
                }
            }
        }
    } else {
        Some(false)
    };
    rules_decide(s, front.as_deref(), low_power, slideshow)
}

// ---- the native refresh timer: moves Punch's window and the pointer window, not JavaScript ----
/// The same easing index.html uses for a mouse: fast while clicking, gentle otherwise.
fn follow_step(at: (f64, f64), to: (f64, f64), dt: f64, clicking: bool) -> (f64, f64) {
    let k = 1.0 - (-dt * if clicking { 30.0 } else { 11.0 }).exp();
    let next = (at.0 + (to.0 - at.0) * k, at.1 + (to.1 - at.1) * k);
    if (to.0 - next.0).hypot(to.1 - next.1) < 0.5 { to } else { next }
}

fn refresh_rate() -> f64 {
    unsafe {
        let mode = CGDisplayCopyDisplayMode(CGMainDisplayID());
        if mode.is_null() {
            return 60.0;
        }
        let hz = CGDisplayModeGetRefreshRate(mode);
        CFRelease(mode);
        if hz >= 30.0 { hz } else { 60.0 } // built-in panels report 0
    }
}

fn start_timer(win: WebviewWindow, app: AppHandle) {
    let hz = refresh_rate();
    let Ok(ptr) = win.ns_window() else {
        log("no overlay window to move");
        return;
    };
    // the overlay lives as long as the app
    let punch: &'static NSWindow = unsafe { &*(ptr as *const NSWindow) };
    let at = std::cell::Cell::new(None::<(f64, f64)>);
    let last = std::cell::Cell::new(Instant::now());
    let rule_wanted = std::cell::Cell::new(false);
    let rule_last = std::cell::Cell::new(Instant::now());
    let rule_check = std::cell::Cell::new(Instant::now() - Duration::from_secs(1));
    let block = RcBlock::new(move |_: std::ptr::NonNull<NSTimer>| {
        let gap = last.replace(Instant::now()).elapsed().as_secs_f64();
        if gap > 1.0 {
            log(&format!("held up for {gap:.1} s"));
        }
        let dt = gap.min(0.05);
        let pressed = NSEvent::pressedMouseButtons() != 0;
        // "Use my normal pointer when…" every 200 ms; swapped only between mouse presses
        let now = Instant::now();
        if now.duration_since(rule_check.get()) >= Duration::from_millis(RULES_POLL_MS) {
            rule_check.set(now);
            match rules_match(&current_settings()) {
                Some(true) => {
                    rule_wanted.set(true);
                    rule_last.set(now);
                }
                Some(false) if now.duration_since(rule_last.get()) >= RESUME_AFTER => rule_wanted.set(false),
                _ => {}
            }
            if rule_wanted.get() != AUTO_PAUSED.load(SeqCst) && !pressed {
                AUTO_PAUSED.store(rule_wanted.get(), SeqCst);
                log(if rule_wanted.get() { "rules: match; normal pointer" } else { "rules: clear" });
                apply_pause(&app);
            }
        }
        let paused = PAUSED.load(SeqCst);
        if pointer::hook("crash") {
            // the test build only: a real bad memory write on the main thread
            unsafe { ptr::write_volatile(16 as *mut u8, 0) };
        }
        pointer::frame(!paused && current_settings().pointer_dot, NSEvent::mouseLocation(), hz, pressed);
        if paused {
            return;
        }
        // the window sits so that SPOT in index.html is just beside the pointer (bridge.js BESIDE)
        let (x, y) = pointer_pos();
        let to = (x + 36.0 - 254.0, y + 10.0 - 226.0);
        let clicking = pressed || now_ms() - CLICKED.load(SeqCst) < 500;
        let from = at.get();
        let next = follow_step(from.unwrap_or(to), to, dt, clicking);
        if from != Some(next) {
            at.set(Some(next));
            let main_height = unsafe { CGDisplayBounds(CGMainDisplayID()) }.size.height;
            punch.setFrameOrigin(NSPoint::new(next.0, main_height - next.1 - WINDOW.1));
        }
    });
    unsafe {
        let timer = NSTimer::timerWithTimeInterval_repeats_block(1.0 / hz, true, &block);
        NSRunLoop::mainRunLoop().addTimer_forMode(&timer, NSRunLoopCommonModes); // also while a menu is open
    }
    // App Nap would slow the timer, and the watcher would take that for a freeze
    let activity = NSProcessInfo::processInfo().beginActivityWithOptions_reason(
        NSActivityOptions::UserInitiatedAllowingIdleSystemSleep,
        &NSString::from_str("Following the pointer"),
    );
    std::mem::forget(activity);
    let switched = RcBlock::new(move |_: std::ptr::NonNull<NSNotification>| pointer::app_switched(hz));
    unsafe {
        let observer = NSWorkspace::sharedWorkspace().notificationCenter().addObserverForName_object_queue_usingBlock(
            Some(NSWorkspaceDidActivateApplicationNotification), None, Some(&NSOperationQueue::mainQueue()), &switched,
        );
        std::mem::forget(observer);
    }
    log(&format!("following at {hz:.0} Hz"));
}

// ---- overlay windows: the small moving window and one full-display window for Pan & James ----
fn setup_overlay_window(win: &WebviewWindow) {
    unsafe {
        if let Ok(ptr) = win.ns_window() {
            let w: &NSWindow = &*(ptr as *mut NSWindow);
            w.setOpaque(false);
            w.setBackgroundColor(Some(&NSColor::clearColor()));
            w.setHasShadow(false);
            w.setIgnoresMouseEvents(true);
            w.disableCursorRects();
            if let Some(view) = w.contentView() {
                deafen(&view);
            }
            w.setLevel(NSScreenSaverWindowLevel);
            w.setCollectionBehavior(
                NSWindowCollectionBehavior::CanJoinAllSpaces
                    | NSWindowCollectionBehavior::FullScreenAuxiliary
                    | NSWindowCollectionBehavior::Stationary
                    | NSWindowCollectionBehavior::IgnoresCycle,
            );
        }
    }
}

fn set_window_capture(win: &WebviewWindow, show: bool) {
    if let Ok(ptr) = win.ns_window() {
        let w: &NSWindow = unsafe { &*(ptr as *const NSWindow) };
        w.setSharingType(if show { NSWindowSharingType::ReadOnly } else { NSWindowSharingType::None });
    }
}

fn union_bounds() -> (f64, f64, f64, f64) {
    let ds = active_displays();
    if ds.is_empty() {
        let r = unsafe { CGDisplayBounds(CGMainDisplayID()) };
        return (r.origin.x, r.origin.y, r.size.width, r.size.height);
    }
    let min_x = ds.iter().map(|d| d.0).fold(f64::INFINITY, f64::min);
    let min_y = ds.iter().map(|d| d.1).fold(f64::INFINITY, f64::min);
    let max_x = ds.iter().map(|d| d.0 + d.2).fold(f64::NEG_INFINITY, f64::max);
    let max_y = ds.iter().map(|d| d.1 + d.3).fold(f64::NEG_INFINITY, f64::max);
    (min_x, min_y, max_x - min_x, max_y - min_y)
}

/// Pan & James get a static window over all displays, so a long drag can leave James visible
/// where he was put down. It does not use or change the pointer follow timer.
fn ensure_wide(app: &AppHandle) -> Option<WebviewWindow> {
    if let Some(win) = app.get_webview_window("wide") {
        return Some(win);
    }
    WIDE_READY.store(false, SeqCst);
    let (x, y, w, h) = union_bounds();
    let (ox, oy, ww, hh) = (x - WIDE_PAD, y - WIDE_PAD, w + 2.0 * WIDE_PAD, h + 2.0 * WIDE_PAD);
    if let Ok(mut o) = WIDE_ORIGIN.lock() {
        *o = (ox, oy);
    }
    let init = format!("window.__mcWide=true;window.__mcInitial={};", current_settings().to_json());
    let built = WebviewWindowBuilder::new(app, "wide", WebviewUrl::App("index.html".into()))
        .title("Monkey Cursor")
        .inner_size(ww, hh)
        .decorations(false)
        .transparent(true)
        .always_on_top(true)
        .resizable(false)
        .skip_taskbar(true)
        .shadow(false)
        .focused(false)
        .visible(false)
        .initialization_script(&init)
        .initialization_script(include_str!("mac.js"))
        .initialization_script(include_str!("bridge.js"))
        .initialization_script(include_str!("punch_variants.js"))
        .initialization_script(include_str!("pan_james.js"))
        .initialization_script(include_str!("spider_monkey.js"))
        .build();
    match built {
        Ok(win) => {
            let _ = win.set_ignore_cursor_events(true);
            setup_overlay_window(&win);
            set_window_capture(&win, current_settings().in_captures);
            unsafe {
                if let Ok(ptr) = win.ns_window() {
                    let nsw: &NSWindow = &*(ptr as *const NSWindow);
                    let main_height = CGDisplayBounds(CGMainDisplayID()).size.height;
                    nsw.setFrame_display(
                        NSRect::new(NSPoint::new(ox, main_height - (oy + hh)), NSSize::new(ww, hh)),
                        true,
                    );
                }
            }
            log("wide window created for Pan & James drags");
            Some(win)
        }
        Err(e) => {
            log(&format!("wide window failed: {e}"));
            None
        }
    }
}

/// Closes the full-display drag view and restores the small moving overlay, if it was open.
fn end_wide_drag(app: &AppHandle) {
    let was = WIDE_ACTIVE.swap(false, SeqCst);
    if let Ok(mut pending) = WIDE_PENDING.lock() {
        *pending = None;
    }
    if let Ok(mut edges) = WIDE_EDGES.lock() {
        edges.clear();
    }
    if let Some(wide) = app.get_webview_window("wide") {
        let _ = wide.hide();
    }
    if let Some(main) = app.get_webview_window("main") {
        let _ = main.eval("window.__mcWideOverlay && window.__mcWideOverlay(false)");
    }
    if was {
        log("wide drag off");
    }
}

fn show_active_overlay(app: &AppHandle) {
    let show = !PAUSED.load(SeqCst) && app.get_webview_window("settings").is_none();
    let james = current_settings().character == 0;
    if !show || !james {
        end_wide_drag(app);
    }
    if let Some(main) = app.get_webview_window("main") {
        if show {
            let _ = main.show();
        } else {
            let _ = main.hide();
        }
    }
    if james && show {
        let _ = ensure_wide(app); // loaded and kept hidden until a Pan & James drag needs the whole display
        if let Some(wide) = app.get_webview_window("wide") {
            if !WIDE_ACTIVE.load(SeqCst) {
                let _ = wide.hide();
            }
        }
    } else if let Some(wide) = app.get_webview_window("wide") {
        let _ = wide.hide();
    }
}

fn push_settings(app: &AppHandle) {
    let js = format!("window.__mcSettings && window.__mcSettings({})", current_settings().to_json());
    for label in ["main", "wide"] {
        if let Some(win) = app.get_webview_window(label) {
            let _ = win.eval(&js);
        }
    }
}

// ---- Tauri commands called by bridge.js, mac.js and the settings page ----
#[tauri::command]
fn tick(window: WebviewWindow, clock: f64, _px: f64, _py: f64, _iw: f64, _ih: f64, _dpr: f64, _run: f64, _moving: f64) -> Vec<f64> {
    let _ = clock;
    let wide = window.label() == "wide";
    if !wide && SETTINGS_CHANGED.swap(false, SeqCst) {
        let json = current_settings().to_json();
        let _ = window.eval(&format!("window.__mcSettings && window.__mcSettings({json})"));
    }
    let held = NSEvent::pressedMouseButtons() & 1 != 0;
    if wide {
        let (x, y) = pointer_pos();
        let (ox, oy) = WIDE_ORIGIN.lock().map(|o| *o).unwrap_or((0.0, 0.0));
        let active = WIDE_ACTIVE.load(SeqCst);
        let mut state = vec![x - ox, y - oy + WIDE_DY, 0.0, 0.0, 1.0, 1.0];
        if let Ok(mut edges) = WIDE_EDGES.lock() {
            if PAUSED.load(SeqCst) || !active {
                edges.clear();
            } else {
                for (edge, (ex, ey)) in edges.drain(..) {
                    state.extend([f64::from(edge), ex - ox, ey - oy + WIDE_DY]);
                }
            }
        }
        state.extend([99.0, if held { 1.0 } else { 0.0 }, 0.0]);
        return state;
    }
    let (x, y) = pointer_pos();
    let (ux, uy) = origin();
    if let Ok(mut o) = ORIGIN.lock() {
        *o = (ux, uy);
    }
    // the 1.0s: Punch stands beside the pointer (dot or arrow); page units are points already
    let mut state = vec![x, y, ux, uy, 1.0, 1.0];
    let wide_active = WIDE_ACTIVE.load(SeqCst);
    if let Ok(mut edges) = INPUT.lock() {
        if PAUSED.load(SeqCst) {
            edges.clear();
        } else {
            for (edge, (ex, ey)) in edges.drain(..) {
                state.extend([f64::from(edge), ex, ey]);
                if wide_active {
                    if let Ok(mut copies) = WIDE_EDGES.lock() {
                        if copies.len() < 128 {
                            copies.push_back((edge, (ex, ey)));
                        }
                    }
                }
            }
        }
    }
    state.extend([99.0, if held { 1.0 } else { 0.0 }, 0.0]);
    state
}

fn start_wide_drag(app: &AppHandle, dx: f64, dy: f64) -> bool {
    if current_settings().character != 0 || PAUSED.load(SeqCst) || app.get_webview_window("settings").is_some() {
        return false;
    }
    let Some(wide) = ensure_wide(app) else { return false; };
    let (px, py) = pointer_pos();
    let (ox, oy) = WIDE_ORIGIN.lock().map(|o| *o).unwrap_or((0.0, 0.0));
    if let Ok(mut edges) = WIDE_EDGES.lock() {
        edges.clear();
    }
    WIDE_ACTIVE.store(true, SeqCst);
    let js = format!("window.__mcDragInit && window.__mcDragInit({}, {}, {dx}, {dy})", px - ox, py - oy);
    let _ = wide.eval(&js);
    if let Some(main) = app.get_webview_window("main") {
        let _ = main.eval("window.__mcWideOverlay && window.__mcWideOverlay(true)");
    }
    let _ = wide.show();
    log("wide drag on");
    true
}

#[tauri::command]
fn wide_ready(app: AppHandle) {
    WIDE_READY.store(true, SeqCst);
    log("wide overlay ready for Pan & James drags");
    let pending = WIDE_PENDING.lock().ok().and_then(|mut p| p.take());
    if let Some((dx, dy)) = pending {
        start_wide_drag(&app, dx, dy);
    }
}

#[tauri::command]
fn wide_drag(app: AppHandle, on: bool, dx: f64, dy: f64) {
    if !on {
        end_wide_drag(&app);
        return;
    }
    if current_settings().character != 0 || PAUSED.load(SeqCst) || app.get_webview_window("settings").is_some() {
        return;
    }
    if let Ok(mut pending) = WIDE_PENDING.lock() {
        if WIDE_READY.load(SeqCst) {
            drop(pending);
            start_wide_drag(&app, dx, dy);
        } else {
            *pending = Some((dx, dy));
            drop(pending);
            let _ = ensure_wide(&app);
            log("wide drag: waiting for overlay ready");
        }
    }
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

// Settings page and update check (same page and wording as Windows).
const RELEASES_API: &str = "https://api.github.com/repos/ChungHim5d/monkey-cursor/releases/latest";
const RELEASES_PAGE: &str = "https://github.com/ChungHim5d/monkey-cursor/releases/latest";

fn version(v: &str) -> Option<Vec<u32>> {
    v.trim().trim_start_matches('v').split('.').map(|n| n.parse().ok()).collect()
}

fn newer_release(json: &str) -> Option<String> {
    let tag = json.split_once("\"tag_name\"")?.1.split('"').nth(1)?;
    (version(tag)? > version(MAC_VERSION)?).then(|| tag.trim_start_matches('v').to_string())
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

/// Once at startup (when "Check for updates when Monkey Cursor starts" is on): says nothing
/// when offline, on errors or with no release. Same dialog and wording as Windows.
fn update_thread() {
    let new = match fetch_latest() {
        Ok(Some(new)) => new,
        Ok(None) => {
            log("update: nothing newer");
            return;
        }
        Err(()) => {
            log("update: no answer (offline or no release)");
            return;
        }
    };
    log(&format!("update: {new} available"));
    let script = format!(
        "display dialog \"Monkey Cursor {new} is available\" with title \"Monkey Cursor update\" buttons {{\"Later\", \"Open download page\"}} default button \"Later\""
    );
    let pressed = std::process::Command::new("/usr/bin/osascript")
        .args(["-e", &script])
        .output()
        .map(|out| String::from_utf8_lossy(&out.stdout).into_owned())
        .unwrap_or_default();
    let download = pressed.contains("button returned:Open download page");
    log(&format!("update: dialog answered download={download}"));
    if download {
        open_release_page();
    }
}

// ---- show Punch in screenshots and recordings: his overlay and the red dot pointer window ----
// Only this app's own windows are hidden; they stay visible on screen.
fn apply_captures(app: &AppHandle, show: bool) {
    for label in ["main", "wide"] {
        if let Some(win) = app.get_webview_window(label) {
            set_window_capture(&win, show);
        }
    }
    pointer::capture(show);
    log(&format!("captures: show={show}"));
}

#[tauri::command]
fn get_settings() -> String {
    current_settings().to_json()
}

#[tauri::command]
fn set_setting(app: AppHandle, key: String, value: String) -> String {
    if key == "autostart" {
        set_autostart(value == "true");
        return get_settings();
    }
    let (before, after) = {
        let mut s = SETTINGS.lock().unwrap_or_else(|e| e.into_inner());
        let before = s.clone();
        match key.as_str() {
            "app.add" => add_app(&mut s.apps, &value),
            "app.remove" => s.apps.retain(|a| *a != value),
            _ => s.set(&key, &value),
        }
        (before, s.clone())
    };
    if after != before {
        SETTINGS_CHANGED.store(true, SeqCst);
        if let Some(path) = settings_path() {
            let saved = path.parent().is_some_and(|d| std::fs::create_dir_all(d).is_ok()) && std::fs::write(&path, after.to_file()).is_ok();
            if !saved {
                log("settings: could not save");
            }
        }
        if key == "show.captures" {
            apply_captures(&app, after.in_captures);
        }
        push_settings(&app);
        if before.character != after.character {
            pointer::set_dot_pink(dot_pink(after.character));
            show_active_overlay(&app);
        }
    }
    get_settings()
}

#[tauri::command]
fn open_apps() -> Vec<String> {
    let mut apps: Vec<String> = NSWorkspace::sharedWorkspace().runningApplications().iter()
        .filter(|a| a.activationPolicy() == NSApplicationActivationPolicy::Regular)
        .filter_map(|a| app_file_name(&a))
        .filter(|n| n != "monkey cursor.app")
        .collect();
    apps.sort();
    apps.dedup();
    apps
}

#[tauri::command]
fn settings_close(window: WebviewWindow) {
    let _ = window.close();
}

#[tauri::command]
fn settings_drag(window: WebviewWindow) {
    let _ = window.start_dragging();
}

fn open_settings(app: &AppHandle) {
    // a menu bar app has to ask to come to the front
    let _ = app.show();
    if let Some(window) = app.get_webview_window("settings") {
        let _ = window.set_focus();
        return;
    }
    // Typing needs Input Monitoring/Accessibility on macOS, so that row is left out;
    // the other rows use Mac wording and the .app chooser.
    let mut script = String::from(
        "addEventListener('DOMContentLoaded',()=>{\n\
        const s=document.createElement('style');s.textContent='label:has(#when-typing){display:none!important}';document.head.appendChild(s);\n\
        const p=document.querySelector('#when-present')?.closest('label')?.querySelector('small');if(p)p.textContent='A Keynote or PowerPoint slide show.';\n\
        const b=document.querySelector('#when-battery')?.closest('label')?.querySelector('span');if(b)b.textContent='Low Power Mode';\n\
        const f=document.querySelector('#apps-browse');if(f)f.accept='.app';\n\
        const d=document.querySelector('#download');if(d)d.textContent='Open download page';\n\
        });",
    );
    let theme = current_settings().theme;
    if theme != 0 {
        script += &format!("window.__mcTheme='{}';", current_settings().theme_name());
    }
    let built = WebviewWindowBuilder::new(app, "settings", WebviewUrl::App("settings.html".into()))
        .title("Monkey Cursor settings")
        .inner_size(864.0, 576.0)
        .decorations(false)
        .resizable(false)
        .center()
        .initialization_script(&script)
        .build();
    match built {
        Ok(window) => {
            let _ = window.set_zoom(0.9); // as on Windows
            let _ = window.set_focus();
            // Punch would cover the sheet controls as he follows the pointer; the page shows him instead
            end_wide_drag(app);
            for label in ["main", "wide"] {
                if let Some(win) = app.get_webview_window(label) {
                    let _ = win.hide();
                }
            }
            log("settings opened");
        }
        Err(e) => log(&format!("settings window failed: {e}")),
    }
}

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
    let settings = MenuItem::with_id(app, "settings", "Settings…", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", quit_label(HOTKEYS.load(SeqCst)), true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let ver = MenuItem::with_id(app, "version", format!("Monkey Cursor {MAC_VERSION}"), false, None::<&str>)?;
    Menu::with_items(app, &[&toggle, &settings, &quit, &sep, &ver])
}

/// The only way in and out of pause, for the menu and the rules alike.
fn apply_pause(app: &AppHandle) {
    set_paused(app, USER_PAUSED.load(SeqCst) || AUTO_PAUSED.load(SeqCst));
}

fn set_paused(app: &AppHandle, paused: bool) {
    PAUSED.store(paused, SeqCst);
    if paused {
        pointer::restore(); // at once, not on the next timer tick
    }
    if let Ok(mut edges) = INPUT.lock() {
        edges.clear();
    }
    log(if paused { "paused" } else { "resumed" });
    let js = format!("window.__mcSetPaused && window.__mcSetPaused({paused})");
    for label in ["main", "wide"] {
        if let Some(win) = app.get_webview_window(label) {
            let _ = win.eval(&js);
        }
    }
    if paused {
        end_wide_drag(app);
        for label in ["main", "wide"] {
            if let Some(win) = app.get_webview_window(label) {
                let _ = win.hide();
            }
        }
    } else {
        show_active_overlay(app); // not over the settings window, which shows its own live preview
    }
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_icon(Some(tray_image(paused)));
        if let Ok(menu) = tray_menu(app, USER_PAUSED.load(SeqCst)) {
            let _ = tray.set_menu(Some(menu));
        }
    }
}

/// WebKit sets the arrow whenever its view hears the mouse, and with SetsCursorInBackground
/// that replaces the I-beam of the app underneath. Punch never needs those events (bridge.js
/// is fed by `tick`), so his window stops listening.
fn deafen(view: &NSView) {
    for area in view.trackingAreas().iter() {
        view.removeTrackingArea(&area);
    }
    for child in view.subviews().iter() {
        deafen(&child);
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
    pointer::restore();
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
    if std::env::args().any(|a| a == "--watch") {
        pointer::watch();
        return;
    }
    std::panic::set_hook(Box::new(|info| {
        let at = info.location().map(|l| format!("{}:{}", l.file(), l.line())).unwrap_or_default();
        log(&format!("panic at {at}"));
        if std::thread::current().name() == Some("main") {
            fail("Monkey Cursor hit a problem and closed. See Library/Logs/MonkeyCursor.log.");
        }
    }));
    log(&format!("starting {MAC_VERSION}"));
    if let Err(reason) = take_lock() {
        fail(reason);
        return;
    }
    if let Some(text) = settings_path().and_then(|p| std::fs::read_to_string(p).ok()) {
        *SETTINGS.lock().unwrap_or_else(|e| e.into_inner()) = Settings::from_file(&text);
    }
    pointer::set_dot_pink(dot_pink(current_settings().character));
    if autostart() {
        write_agent(); // keeps the Login Item pointing at this copy if the app was moved
    }

    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            tick, perf, note, check_update, open_release_page, get_settings, set_setting, open_apps, settings_close, settings_drag,
            wide_drag, wide_ready
        ])
        .setup(move |app| {
            let _ = app.handle().set_activation_policy(tauri::ActivationPolicy::Accessory);
            let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Monkey Cursor")
                .inner_size(OVERLAY.0, OVERLAY.1)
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
                .initialization_script(include_str!("punch_variants.js"))
                .initialization_script(include_str!("pan_james.js"))
                .initialization_script(include_str!("spider_monkey.js"))
                .build()?;
            win.set_ignore_cursor_events(true)?;
            // Above the menu bar and Dock, on every Space, click-through.
            setup_overlay_window(&win);
            win.show()?;
            log("overlay shown beside the normal pointer");
            apply_captures(app.handle(), current_settings().in_captures);
            install_hotkeys();
            install_mouse_monitor();
            if let Some(win) = app.get_webview_window("main") {
                start_timer(win, app.handle().clone());
            }
            if std::env::args().any(|a| a == "--settings") {
                open_settings(app.handle());
            }
            let menu = tray_menu(app.handle(), false)?;
            TrayIconBuilder::with_id(TRAY_ID)
                .icon(tray_image(false))
                .menu(&menu)
                .tooltip("Monkey Cursor")
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "toggle-pause" => {
                        USER_PAUSED.fetch_xor(true, SeqCst);
                        apply_pause(app);
                    }
                    "settings" => open_settings(app),
                    "quit" => {
                        log("quit from the menu");
                        pointer::restore();
                        app.exit(0);
                    }
                    _ => {}
                })
                .build(app)?;
            if current_settings().update_auto {
                std::thread::spawn(update_thread);
            } else {
                log("update: automatic check at start is off");
            }
            let handle = app.handle().clone();
            std::thread::spawn(move || volume_loop(handle));
            if current_settings().character == 0 {
                show_active_overlay(app.handle());
            }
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

    app.run(|app, event| match event {
        RunEvent::WindowEvent { label, event: tauri::WindowEvent::Destroyed, .. } if label == "settings" => {
            show_active_overlay(app);
        }
        RunEvent::Exit => {
            pointer::restore();
            log("closing");
        }
        _ => {}
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_and_update_comparison() {
        assert_eq!(MAC_VERSION, "1.4.0");
        assert_eq!(newer_release("{\"tag_name\": \"v1.5.0\"}"), Some("1.5.0".into()));
        assert_eq!(newer_release("{\"tag_name\": \"v1.4.1\"}"), Some("1.4.1".into()));
        assert_eq!(newer_release("{\"tag_name\": \"v1.4.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.3\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.2\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.1\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.2.9\"}"), None);
        assert_eq!(newer_release("{}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.10.0\"}"), Some("1.10.0".into()));
    }

    #[test]
    fn migrated_1_3_0_settings_open_as_original_punch_and_keep_old_choices() {
        let old = "pointer=dot\nsize=large\nwalk.drag=0\nwalk.carry=1\nwalk.hug=1\nvolume=0\ntheme=dark\nshow.captures=0\nupdate.auto=0\nwhen.battery=0\nwhen.present=0\napp=textedit.app\n";
        let s = Settings::from_file(old);
        assert!(s.pointer_dot && s.size == 2 && !s.walk_drag && s.walk_carry && s.walk_hug && !s.volume);
        assert!(s.theme == 2 && !s.in_captures && !s.update_auto && !s.when_battery && !s.when_present);
        assert_eq!(s.apps, vec!["textedit.app".to_string()]);
        assert_eq!(s.character, 1);
        assert_eq!(s.punch_style, 0);
        assert_eq!((s.james_size, s.spider_size), (1, 1));
        assert_eq!((s.james_look, s.spider_look), ([0; 7], [0; 9]));
        assert!(s.james_walks.iter().all(|w| *w) && s.spider_walks.iter().all(|w| *w));
        let j = s.to_json();
        assert!(j.contains("\"version\":\"1.4.0\""), "{j}");
        assert!(j.contains("\"character\":\"punch\",\"punchStyle\":\"original\""), "{j}");
        assert!(j.contains("\"jamesSize\":\"medium\",\"spiderSize\":\"medium\""), "{j}");
    }

    #[test]
    fn picker_settings_round_trip_and_json() {
        let mut s = Settings::DEFAULT;
        for (k, v) in [
            ("character", "james"), ("punch.style", "paper"), ("size.james", "large"), ("size.spider", "small"),
            ("james.look", "1,2,3,4,5,6,0"), ("spider.look", "1,2,3,4,5,6,7,8,9"),
            ("walk.james.lazy", "false"), ("walk.james.gallop", "off"), ("walk.spider.upright", "0"),
        ] {
            s.set(k, v);
        }
        let back = Settings::from_file(&s.to_file());
        assert_eq!(back, s);
        assert_eq!(back.character, 0);
        assert_eq!(back.punch_style, 2);
        assert_eq!((back.james_size, back.spider_size), (2, 0));
        assert_eq!(back.james_look, [1, 2, 3, 4, 5, 6, 0]);
        assert_eq!(back.spider_look, [1, 2, 3, 4, 5, 6, 7, 8, 9]);
        assert_eq!(back.james_walks, [false, true, false]);
        assert_eq!(back.spider_walks, [true, false, true]);
        let j = back.to_json();
        assert!(j.contains("\"character\":\"james\",\"punchStyle\":\"paper\""), "{j}");
        assert!(j.contains("\"jamesLook\":[1,2,3,4,5,6,0],\"spiderLook\":[1,2,3,4,5,6,7,8,9]"), "{j}");
        assert!(j.contains("\"jamesSize\":\"large\",\"spiderSize\":\"small\""), "{j}");
        assert!(j.contains("\"jamesWalks\":{\"lazy\":false,\"ride\":true,\"gallop\":false}"), "{j}");
        assert!(j.contains("\"spiderWalks\":{\"walk\":true,\"upright\":false,\"swing\":true}"), "{j}");
        // bad values are ignored, not a crash
        let bad = Settings::from_file("character=horse\npunch.style=pixel\nsize.james=huge\njames.look=1,2\nwalk.spider.swing=maybe\n");
        assert_eq!((bad.character, bad.punch_style, bad.james_size), (1, 0, 1));
        assert_eq!(bad.james_look, [0; 7]);
        assert!(bad.spider_walks[2]);
    }

    #[test]
    fn mac_pointer_dot_is_pink_only_for_pan_and_james() {
        assert!(dot_pink(0));
        assert!(!dot_pink(1));
        assert!(!dot_pink(2));
    }

    #[test]
    fn settings_round_trip_and_default_to_the_normal_pointer() {
        assert!(!Settings::from_file("").pointer_dot);
        let mut s = Settings::DEFAULT;
        for (k, v) in [("pointer", "dot"), ("size", "large"), ("walk.drag", "false"), ("volume", "false"), ("theme", "dark")] {
            s.set(k, v);
        }
        assert_eq!(Settings::from_file(&s.to_file()), s);
        s.set("pointer", "nonsense");
        assert!(s.pointer_dot);
        assert!(s.to_json().contains("\"pointer\":\"dot\",\"size\":\"large\""));
    }

    #[test]
    fn captures_and_startup_update_default_on_and_round_trip() {
        assert!(Settings::DEFAULT.in_captures && Settings::DEFAULT.update_auto);
        assert!(Settings::from_file("").in_captures && Settings::from_file("").update_auto);
        assert!(!Settings::from_file("show.captures=0\nupdate.auto=0\n").in_captures);
        assert!(Settings::from_file("show.captures=0").update_auto); // only captures changes
        let mut s = Settings::DEFAULT;
        s.set("show.captures", "false");
        s.set("update.auto", "false");
        assert_eq!(Settings::from_file(&s.to_file()), s);
        let j = s.to_json();
        assert!(j.contains("\"captures\":false,\"captures.note\":\"\",\"when.typing\":false,\"update.auto\":false"), "{j}");
        let j = Settings::DEFAULT.to_json();
        assert!(j.contains("\"captures\":true,\"captures.note\":\"\",\"when.typing\":false,\"update.auto\":true"), "{j}");
    }

    #[test]
    fn following_closes_in_and_stops_on_the_target() {
        let mut p = (0.0, 0.0);
        let first = follow_step(p, (100.0, 0.0), 1.0 / 60.0, false);
        assert!(first.0 > 10.0 && first.0 < 30.0);
        assert!(follow_step(p, (100.0, 0.0), 1.0 / 60.0, true).0 > first.0);
        for _ in 0..120 {
            p = follow_step(p, (100.0, 0.0), 1.0 / 60.0, false);
        }
        assert_eq!(p, (100.0, 0.0));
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
    #[test]
    fn mac_apps_are_app_bundles_only() {
        let mut apps = Vec::new();
        add_app(&mut apps, " TextEdit.app ");
        add_app(&mut apps, "textedit.app");
        add_app(&mut apps, "notepad.exe");
        add_app(&mut apps, "bad/name.app");
        assert_eq!(apps, vec!["textedit.app".to_string()]);
    }

    #[test]
    fn rules_decide_matches_and_waits_on_unknowns() {
        let mut s = Settings::DEFAULT;
        assert_eq!(rules_decide(&s, Some("finder.app"), Some(false), Some(false)), Some(false));
        // Low Power Mode on by default; off here so apps and presenting are tested alone
        s.when_battery = false;
        assert_eq!(rules_decide(&s, Some("finder.app"), Some(false), Some(false)), Some(false));
        // chosen app matches; another app does not
        s.apps = vec!["textedit.app".into()];
        assert_eq!(rules_decide(&s, Some("textedit.app"), Some(false), Some(false)), Some(true));
        assert_eq!(rules_decide(&s, Some("finder.app"), Some(false), Some(false)), Some(false));
        // cannot tell what is in front: no change
        assert_eq!(rules_decide(&s, None, Some(false), Some(false)), None);
        // presenting rule (default on): Keynote/PowerPoint slide show
        let mut p = Settings::DEFAULT;
        p.when_battery = false;
        assert_eq!(rules_decide(&p, Some("keynote.app"), Some(false), Some(true)), Some(true));
        assert_eq!(rules_decide(&p, Some("keynote.app"), Some(false), Some(false)), Some(false));
        assert_eq!(rules_decide(&p, Some("keynote.app"), Some(false), None), None);
        // low power mode on matches; unknown low power with a rule on is no change
        let b = Settings::DEFAULT;
        assert_eq!(rules_decide(&b, Some("finder.app"), Some(true), Some(false)), Some(true));
        assert_eq!(rules_decide(&b, Some("finder.app"), None, Some(false)), None);
    }

    #[test]
    fn low_power_mode_reading_is_always_available() {
        // macOS 11 and older report false, never "cannot tell", so other rules can still clear
        assert!(low_power_mode().is_some());
    }

    #[test]
    fn full_display_window_matches_its_display_only() {
        let displays = [(0.0, 0.0, 1920.0, 1080.0), (-1280.0, -200.0, 1280.0, 1024.0)];
        assert!(fills_any_display(0.0, 0.0, 1920.0, 1080.0, &displays));
        assert!(fills_any_display(-1280.0, -200.0, 1280.0, 1024.0, &displays));
        assert!(!fills_any_display(100.0, 100.0, 1200.0, 800.0, &displays));
    }

    #[test]
    fn settings_round_trip_keeps_rules_and_apps() {
        let mut s = Settings::DEFAULT;
        s.set("when.battery", "false");
        s.set("when.present", "0");
        s.set("app", "TextEdit.app");
        let back = Settings::from_file(&s.to_file());
        assert_eq!(back, s);
        assert!(!back.when_battery && !back.when_present);
        assert_eq!(back.apps, vec!["textedit.app".to_string()]);
        let j = back.to_json();
        assert!(j.contains("\"when.battery\":false,\"when.present\":false"), "{j}");
        assert!(j.contains("\"when.typing\":false"), "{j}");
        assert!(j.contains("\"apps\":[\"textedit.app\"]"), "{j}");
    }

}
