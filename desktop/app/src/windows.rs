// All Windows code for Monkey Cursor: transparent, always-on-top, click-through overlay
// that follows the real mouse using index.html's unchanged update()/draw().
//
// Safe by default: the normal pointer stays visible and Punch sits beside it (fallback).
// `--replace` opts in to hiding the normal pointer, and only after the independent watcher
// is ready and Ctrl+Alt+Shift+M is registered; otherwise Punch stays beside the pointer.
#[path = "../../common.rs"]
mod common;

use std::collections::VecDeque;
use std::ffi::c_void;
use std::io::Write;
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicIsize, AtomicPtr, AtomicU32, AtomicU64, Ordering::*};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager, PhysicalPosition, PhysicalSize, RunEvent, WebviewUrl, WebviewWindowBuilder, Wry};
use windows_sys::Win32::Foundation::{CloseHandle, GetLastError, HWND, INVALID_HANDLE_VALUE, POINT, WAIT_OBJECT_0};
use windows_sys::Win32::Graphics::Gdi::{
    CreateBitmap, CreateDIBSection, DeleteObject, GetMonitorInfoW, MonitorFromPoint, BITMAPINFO, BITMAPINFOHEADER, BI_RGB,
    DIB_RGB_COLORS, HBITMAP, MONITORINFO, MONITOR_DEFAULTTONEAREST,
};
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::Memory::{CreateFileMappingW, MapViewOfFile, FILE_MAP_ALL_ACCESS, PAGE_READWRITE};
use windows_sys::Win32::System::Registry::{
    RegDeleteKeyValueW, RegGetValueW, RegSetKeyValueW, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, REG_SZ, RRF_RT_REG_SZ,
};
use windows_sys::Win32::System::SystemInformation::GetTickCount64;
use windows_sys::Win32::System::Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS};
use windows_sys::Win32::Foundation::RECT;
use windows_sys::Win32::Graphics::Gdi::MonitorFromWindow;
use windows_sys::Win32::UI::Shell::{DefSubclassProc, SetWindowSubclass, SHQueryUserNotificationState, QUNS_PRESENTATION_MODE};
use windows_sys::Win32::UI::Input::{RIDEV_REMOVE, RID_HEADER, RIM_TYPEKEYBOARD};
use windows_sys::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED};
use windows_sys::Win32::System::Threading::{CreateEventW, CreateMutexW, GetCurrentProcessId, OpenProcess, QueryFullProcessImageNameW, WaitForSingleObject, PROCESS_QUERY_LIMITED_INFORMATION};
use windows_sys::Win32::UI::HiDpi::GetDpiForMonitor;
use windows_sys::Win32::UI::Input::{
    GetRawInputData, RegisterRawInputDevices, HRAWINPUT, RAWINPUT, RAWINPUTDEVICE, RAWINPUTHEADER, RIDEV_INPUTSINK, RID_INPUT,
    RIM_TYPEMOUSE,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, RegisterHotKey, VK_LBUTTON, VK_MBUTTON, VK_RBUTTON, VK_XBUTTON1, VK_XBUTTON2};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    EnumChildWindows, EnumWindows, GetForegroundWindow, GetWindow, GetWindowLongW, GetWindowThreadProcessId,
    IsWindowVisible, GetWindowRect, GWL_EXSTYLE, GWL_STYLE, GW_OWNER, WS_CAPTION, WS_EX_TOOLWINDOW,
};
use windows::core::{implement, PCWSTR};
use windows::Win32::Foundation::PROPERTYKEY;
use windows::Win32::Media::Audio::Endpoints::{
    IAudioEndpointVolume, IAudioEndpointVolumeCallback, IAudioEndpointVolumeCallback_Impl,
};
use windows::Win32::Media::Audio::{
    eMultimedia, eRender, AUDIO_VOLUME_NOTIFICATION_DATA, DEVICE_STATE, EDataFlow, ERole, IMMDeviceEnumerator,
    IMMNotificationClient, IMMNotificationClient_Impl, MMDeviceEnumerator,
};
use windows::Win32::System::Com::{CoCreateInstance, CoInitializeEx, CLSCTX_ALL, COINIT_MULTITHREADED};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    GetWindowDisplayAffinity, SetWindowDisplayAffinity, WDA_EXCLUDEFROMCAPTURE, WDA_NONE,
    CreateIconIndirect, CreateWindowExW, DefWindowProcW, DestroyIcon, DispatchMessageW, GetCursorInfo, GetCursorPos, GetMessageW,
    GetSystemMetrics, LoadCursorW, OCR_APPSTARTING, OCR_WAIT, RegisterClassW, ShowWindow, CURSORINFO, CURSOR_SHOWING, HCURSOR, ICONINFO, IDC_APPSTARTING, IDC_WAIT, SW_HIDE, SW_SHOWNOACTIVATE, SetSystemCursor, SetWindowPos, SystemParametersInfoW,
    TranslateMessage, HICON, HWND_TOPMOST, OCR_NORMAL, RI_MOUSE_LEFT_BUTTON_DOWN, RI_MOUSE_LEFT_BUTTON_UP, RI_MOUSE_MIDDLE_BUTTON_DOWN,
    RI_MOUSE_MIDDLE_BUTTON_UP, RI_MOUSE_RIGHT_BUTTON_DOWN, RI_MOUSE_RIGHT_BUTTON_UP, RI_MOUSE_WHEEL, SM_SWAPBUTTON, SPI_SETCURSORS,
    SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE, WM_CLOSE, WM_HOTKEY, WM_INPUT, FindWindowExW, WNDCLASSW, MSG,
};

const HOTKEY_MODS: u32 = 0x0001 | 0x0002 | 0x0004 | 0x4000; // Ctrl + Alt + Shift + no-repeat
const HOTKEY_VK: u32 = 0x4D; // M
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
// Scroll turns travel in the same ordered input queue as button edges; these edge codes are
// outside the button range (edges are +-1..+-3). Positive = wheel up (climb).
const SCROLL_UP: i8 = 100;
const SCROLL_DOWN: i8 = -100;

static INPUT: Mutex<VecDeque<(i8, POINT)>> = Mutex::new(VecDeque::new());
static FALLBACK: AtomicBool = AtomicBool::new(true); // safe default: normal pointer stays visible
static REPLACING: AtomicBool = AtomicBool::new(false);
static HOTKEY_OK: AtomicBool = AtomicBool::new(false);
static HB: AtomicPtr<u8> = AtomicPtr::new(ptr::null_mut());
static REVOKE: AtomicIsize = AtomicIsize::new(0);
static READY: AtomicIsize = AtomicIsize::new(0);
static OVERLAY_HWND: AtomicIsize = AtomicIsize::new(0);
static LOG_LAST: AtomicU64 = AtomicU64::new(0);
static LAST_KEY: AtomicU64 = AtomicU64::new(0); // when a key last moved; never which one
static INPUT_HWND: AtomicIsize = AtomicIsize::new(0);
static RAW_OK: AtomicBool = AtomicBool::new(false); // passive Raw Input mouse observation registered
static RAW_FAILED: AtomicBool = AtomicBool::new(false); // reading raw input failed: stop observing, show pointer
static PAUSED: AtomicBool = AtomicBool::new(false); // USER_PAUSED || AUTO_PAUSED: normal pointer, overlay hidden
static USER_PAUSED: AtomicBool = AtomicBool::new(false); // the tray's Pause; wins over the rules below
static AUTO_PAUSED: AtomicBool = AtomicBool::new(false); // a "Use my normal pointer when…" rule matches
static PAUSE_LOCK: Mutex<()> = Mutex::new(());
static REPLACE_LOCK: Mutex<()> = Mutex::new(()); // serialises hide/restore between poll_loop, the tray and settings
static HOTKEY_TRIED: AtomicBool = AtomicBool::new(false); // RegisterHotKey has been attempted
static POINTER_DOT: AtomicBool = AtomicBool::new(true); // saved pointer setting: Red dot (true) or My normal pointer (false)
static FORCE_REPLACE: AtomicBool = AtomicBool::new(false); // --replace test flag
static FORCE_FALLBACK: AtomicBool = AtomicBool::new(false); // --fallback test flag
static CAPTURE_FAILED: AtomicBool = AtomicBool::new(false); // Windows refused to change capture exclusion
static SETTINGS_VER: AtomicU64 = AtomicU64::new(1); // bumped on every settings change so the overlay is told
static SETTINGS: Mutex<Settings> = Mutex::new(Settings::DEFAULT);

// ---- settings: saved immediately, applied at once, defaults if missing or damaged ----
#[derive(Clone, PartialEq)]
struct Settings {
    pointer_dot: bool,
    size: u8, // Punch: 0 small (70%), 1 medium (100%), 2 large (140%)
    walk_drag: bool,
    walk_carry: bool,
    walk_hug: bool,
    volume: bool,
    welcomed: bool, // the welcome window has been shown once
    when_battery: bool,
    when_video: bool, // no switch: nothing tells video apart. Kept so a saved value survives
    when_present: bool,
    in_captures: bool, // show Punch in screenshots and recordings
    when_typing: bool,
    update_auto: bool, // check for a newer release when Monkey Cursor starts
    theme: u8, // 0 follows Windows, 1 light, 2 dark
    apps: Vec<String>, // "Using apps I choose": lower-case program file names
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
    const DEFAULT: Settings = Settings { pointer_dot: true, size: 1, walk_drag: true, walk_carry: true, walk_hug: true, volume: true, welcomed: false, when_battery: true, when_video: true, when_present: true, in_captures: true, when_typing: false, update_auto: true, theme: 0, apps: Vec::new(), character: 1, punch_style: 0, james_size: 1, spider_size: 1, james_look: [0; 7], spider_look: [0; 9], james_walks: [true; 3], spider_walks: [true; 3] };
}

const CHARACTERS: [&str; 3] = ["james", "punch", "spider"];
const STYLES: [&str; 3] = ["original", "new", "paper"];
const SIZES: [&str; 3] = ["small", "medium", "large"];
fn size_index(v: &str) -> Option<u8> { match v { "small" => Some(0), "medium" => Some(1), "large" => Some(2), _ => None } }
fn parse_look(v: &str, n: usize) -> Option<Vec<u8>> {
    let parts: Vec<&str> = v.split(',').map(str::trim).collect();
    if parts.len() != n { return None; }
    parts.iter().map(|p| p.parse::<u8>().ok()).collect()
}
fn set_look(dst: &mut [u8], src: &[u8]) { for (d, s) in dst.iter_mut().zip(src) { *d = *s; } }

fn settings_path() -> PathBuf {
    if let Some(p) = std::env::var_os("MC_SETTINGS") {
        return PathBuf::from(p);
    }
    if let Some(d) = std::env::var_os("APPDATA") {
        return PathBuf::from(d).join("MonkeyCursor").join("settings.txt");
    }
    std::env::temp_dir().join("MonkeyCursor-settings.txt")
}

fn parse_settings(text: &str) -> Settings {
    let mut s = Settings::DEFAULT;
    for line in text.lines().take(256) {
        let Some((k, v)) = line.split_once('=') else { continue; };
        let (k, v) = (k.trim(), v.trim());
        let flag = match v { "1" | "true" | "on" => Some(true), "0" | "false" | "off" => Some(false), _ => None };
        match k {
            "pointer" => if v == "dot" || v == "normal" { s.pointer_dot = v == "dot"; },
            "size" => match v { "small" => s.size = 0, "medium" => s.size = 1, "large" => s.size = 2, _ => {} },
            "walk.drag" => if let Some(b) = flag { s.walk_drag = b; },
            "walk.carry" => if let Some(b) = flag { s.walk_carry = b; },
            "walk.hug" => if let Some(b) = flag { s.walk_hug = b; },
            "volume" => if let Some(b) = flag { s.volume = b; },
            "welcomed" => if let Some(b) = flag { s.welcomed = b; },
            "when.battery" => if let Some(b) = flag { s.when_battery = b; },
            "when.video" => if let Some(b) = flag { s.when_video = b; },
            "when.present" => if let Some(b) = flag { s.when_present = b; },
            "show.captures" => if let Some(b) = flag { s.in_captures = b; },
            "when.typing" => if let Some(b) = flag { s.when_typing = b; },
            "update.auto" => if let Some(b) = flag { s.update_auto = b; },
            "theme" => match v { "light" => s.theme = 1, "dark" => s.theme = 2, _ => {} },
            "app" => add_app(&mut s.apps, v),
            "character" => if let Some(i) = CHARACTERS.iter().position(|c| *c == v) { s.character = i as u8; },
            "punch.style" => if let Some(i) = STYLES.iter().position(|c| *c == v) { s.punch_style = i as u8; },
            "size.james" => if let Some(i) = size_index(v) { s.james_size = i; },
            "size.spider" => if let Some(i) = size_index(v) { s.spider_size = i; },
            "james.look" => if let Some(a) = parse_look(v, 7) { set_look(&mut s.james_look, &a); },
            "spider.look" => if let Some(a) = parse_look(v, 9) { set_look(&mut s.spider_look, &a); },
            "walk.james.lazy" => if let Some(b) = flag { s.james_walks[0] = b; },
            "walk.james.ride" => if let Some(b) = flag { s.james_walks[1] = b; },
            "walk.james.gallop" => if let Some(b) = flag { s.james_walks[2] = b; },
            "walk.spider.walk" => if let Some(b) = flag { s.spider_walks[0] = b; },
            "walk.spider.upright" => if let Some(b) = flag { s.spider_walks[1] = b; },
            "walk.spider.swing" => if let Some(b) = flag { s.spider_walks[2] = b; },
            _ => {}
        }
    }
    s
}

fn load_settings() -> Settings {
    let path = settings_path();
    match std::fs::read_to_string(&path) {
        Ok(text) => {
            let s = parse_settings(&text);
            log(&format!("settings: loaded {} (pointer={})", path.display(), if s.pointer_dot { "dot" } else { "normal" }));
            s
        }
        Err(e) => {
            log(&format!("settings: no readable file at {} ({e}); using defaults", path.display()));
            Settings::DEFAULT
        }
    }
}

fn save_settings(s: &Settings) -> bool {
    let path = settings_path();
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let mut text = format!(
        "pointer={}\nsize={}\nwalk.drag={}\nwalk.carry={}\nwalk.hug={}\nvolume={}\n",
        if s.pointer_dot { "dot" } else { "normal" },
        match s.size { 0 => "small", 1 => "medium", _ => "large" },
        if s.walk_drag { 1 } else { 0 },
        if s.walk_carry { 1 } else { 0 },
        if s.walk_hug { 1 } else { 0 },
        if s.volume { 1 } else { 0 },
    );
    text.push_str(&format!("character={}\n", CHARACTERS[s.character.min(2) as usize]));
    text.push_str(&format!("punch.style={}\n", STYLES[s.punch_style.min(2) as usize]));
    text.push_str(&format!("size.james={}\n", SIZES[s.james_size.min(2) as usize]));
    text.push_str(&format!("size.spider={}\n", SIZES[s.spider_size.min(2) as usize]));
    text.push_str(&format!("james.look={}\n", s.james_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(",")));
    text.push_str(&format!("spider.look={}\n", s.spider_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(",")));
    for (k, v) in ["lazy", "ride", "gallop"].iter().zip(s.james_walks) { text.push_str(&format!("walk.james.{k}={}\n", v as u8)); }
    for (k, v) in ["walk", "upright", "swing"].iter().zip(s.spider_walks) { text.push_str(&format!("walk.spider.{k}={}\n", v as u8)); }
    text.push_str(&format!("when.battery={}\n", s.when_battery as u8));
    text.push_str(&format!("when.video={}\n", s.when_video as u8));
    text.push_str(&format!("when.present={}\n", s.when_present as u8));
    text.push_str(&format!("show.captures={}\n", s.in_captures as u8));
    text.push_str(&format!("when.typing={}\n", s.when_typing as u8));
    text.push_str(&format!("update.auto={}\n", s.update_auto as u8));
    if s.theme == 1 || s.theme == 2 {
        text.push_str(&format!("theme={}\n", if s.theme == 1 { "light" } else { "dark" }));
    }
    if s.welcomed {
        text.push_str("welcomed=1\n");
    }
    for app in &s.apps {
        text.push_str(&format!("app={app}\n"));
    }
    let tmp = path.with_extension("tmp");
    let ok = std::fs::write(&tmp, &text).is_ok() && std::fs::rename(&tmp, &path).is_ok();
    if !ok {
        log(&format!("settings: could not save {}", path.display()));
    }
    ok
}

fn settings_json(s: &Settings) -> String {
    format!(
        "{{\"pointer\":\"{}\",\"size\":\"{}\",\"walks\":{{\"drag\":{},\"carry\":{},\"hug\":{}}},\"volume\":{},\"autostart\":{},\"blocked\":{},\"when.battery\":{},\"when.present\":{},\"captures\":{},\"captures.note\":\"{}\",\"when.typing\":{},\"update.auto\":{},\"theme\":\"{}\",\"version\":\"{}\",\"apps\":[{}],\"character\":\"{}\",\"punchStyle\":\"{}\",\"jamesLook\":[{}],\"spiderLook\":[{}],\"jamesSize\":\"{}\",\"spiderSize\":\"{}\",\"jamesWalks\":{{\"lazy\":{},\"ride\":{},\"gallop\":{}}},\"spiderWalks\":{{\"walk\":{},\"upright\":{},\"swing\":{}}}}}",
        if s.pointer_dot { "dot" } else { "normal" },
        SIZES[s.size.min(2) as usize],
        s.walk_drag, s.walk_carry, s.walk_hug, s.volume, autostart(),
        // the watcher revoked replacement after a freeze: no red dot until Punch is restarted
        unsafe { WaitForSingleObject(REVOKE.load(SeqCst) as _, 0) } == WAIT_OBJECT_0,
        s.when_battery,
        s.when_present,
        s.in_captures || !can_exclude(),
        if !can_exclude() { "old" } else if CAPTURE_FAILED.load(SeqCst) { "failed" } else { "" },
        s.when_typing,
        s.update_auto,
        match s.theme { 1 => "light", 2 => "dark", _ => "system" },
        env!("CARGO_PKG_VERSION"),
        s.apps.iter().map(|a| format!("\"{a}\"")).collect::<Vec<_>>().join(","),
        CHARACTERS[s.character.min(2) as usize],
        STYLES[s.punch_style.min(2) as usize],
        s.james_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
        s.spider_look.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(","),
        SIZES[s.james_size.min(2) as usize],
        SIZES[s.spider_size.min(2) as usize],
        s.james_walks[0], s.james_walks[1], s.james_walks[2],
        s.spider_walks[0], s.spider_walks[1], s.spider_walks[2],
    )
}

fn current_settings() -> Settings {
    SETTINGS.lock().unwrap_or_else(|e| e.into_inner()).clone()
}

fn wants_dot() -> bool {
    FORCE_REPLACE.load(SeqCst) || (!FORCE_FALLBACK.load(SeqCst) && POINTER_DOT.load(SeqCst))
}

fn push_settings_to_overlay(app: &AppHandle) {
    let s = current_settings();
    if let Some(win) = app.get_webview_window("main") {
        let js = format!("window.__mcSettings && window.__mcSettings({})", settings_json(&s));
        if let Err(e) = win.eval(js) {
            log(&format!("settings: overlay update failed: {e}"));
        }
    }
}

fn set_pointer_mode(dot: bool) {
    POINTER_DOT.store(dot, SeqCst);
    if dot {
        if !PAUSED.load(SeqCst) {
            FALLBACK.store(!wants_dot(), SeqCst);
        }
        log(&format!("settings: pointer Red dot; replacing once safety checks pass (allowed={})", wants_dot()));
    } else {
        let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        FALLBACK.store(true, SeqCst);
        let mut restored = true;
        if REPLACING.load(SeqCst) {
            restored = unsafe { disable_replacement() };
            if restored {
                REPLACING.store(false, SeqCst);
            }
        }
        log(&format!("settings: pointer My normal pointer; normal pointer restored={restored}"));
    }
}

fn log(msg: &str) {
    if let Ok(path) = std::env::var("MC_LOG") {
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "[punch {}] {msg}", unsafe { GetTickCount64() });
        }
    }
}

// ---- start with the computer: this user's Run key is the only record, so it is off until switched on ----
const RUN_KEY: &str = "Software\\Microsoft\\Windows\\CurrentVersion\\Run";
const RUN_NAME: &str = "Monkey Cursor"; // installer.nsi removes this value on uninstall

fn autostart() -> bool {
    let ok = unsafe {
        RegGetValueW(HKEY_CURRENT_USER, wide(RUN_KEY).as_ptr(), wide(RUN_NAME).as_ptr(), RRF_RT_REG_SZ,
            ptr::null_mut(), ptr::null_mut(), ptr::null_mut())
    };
    ok == 0
}

fn set_autostart(on: bool) {
    let (key, name) = (wide(RUN_KEY), wide(RUN_NAME));
    let err = unsafe {
        if on {
            let Ok(exe) = std::env::current_exe() else { return };
            let cmd = wide(&format!("\"{}\"", exe.display()));
            RegSetKeyValueW(HKEY_CURRENT_USER, key.as_ptr(), name.as_ptr(), REG_SZ, cmd.as_ptr().cast(), (cmd.len() * 2) as u32)
        } else {
            RegDeleteKeyValueW(HKEY_CURRENT_USER, key.as_ptr(), name.as_ptr())
        }
    };
    log(&format!("start with the computer: on={on} err={err}"));
}

// ---- update check: once at startup; says nothing when offline, on errors or with no release ----
const RELEASES_API: &str = "https://api.github.com/repos/ChungHim5d/monkey-cursor/releases/latest";
const RELEASES_PAGE: &str = "https://github.com/ChungHim5d/monkey-cursor/releases/latest";

/// "v1.2.4" as numbers, so 0.10.0 is newer than 0.9.0. None for anything else.
fn version(v: &str) -> Option<Vec<u32>> {
    v.trim().trim_start_matches('v').split('.').map(|n| n.parse().ok()).collect()
}

/// The release's version, only if it is newer than this build.
fn newer_release(json: &str) -> Option<String> {
    let tag = json.split_once("\"tag_name\"")?.1.split('"').nth(1)?;
    (version(tag)? > version(env!("CARGO_PKG_VERSION"))?).then(|| tag.trim_start_matches('v').to_string())
}

/// Asks GitHub for the latest release. Ok(None) means the newest one is already this build;
/// Err means no answer or no readable release. MC_UPDATE_URL lets tests stand in for GitHub.
fn fetch_latest() -> Result<Option<String>, ()> {
    let url = std::env::var("MC_UPDATE_URL").unwrap_or_else(|_| RELEASES_API.to_string());
    let root = std::env::var_os("SystemRoot").ok_or(())?;
    let curl = PathBuf::from(root).join("System32").join("curl.exe"); // ships with Windows
    let out = std::process::Command::new(curl)
        .args(["-sfL", "--max-time", "10", "-A", "MonkeyCursor", &url])
        .creation_flags(CREATE_NO_WINDOW)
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

/// Settings → Check for updates. Replies with the status for the page to show.
#[tauri::command]
async fn check_update() -> String {
    match tauri::async_runtime::spawn_blocking(fetch_latest).await {
        Ok(Ok(Some(v))) => format!("{{\"status\":\"newer\",\"version\":\"{v}\"}}"),
        Ok(Ok(None)) => "{\"status\":\"newest\"}".to_string(),
        _ => "{\"status\":\"error\"}".to_string(),
    }
}

/// Settings → Download opens the releases page in the browser; never downloads or installs by itself.
#[tauri::command]
fn open_release_page() {
    let _ = std::process::Command::new("explorer.exe").arg(RELEASES_PAGE).spawn();
}

fn update_thread(app: AppHandle) {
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
    let handle = app.clone();
    let _ = app.run_on_main_thread(move || {
        let script = format!("window.__mcUpdate='{new}';");
        open_window(&handle, "update", "update.html", "Monkey Cursor update", 460.0, 200.0, Some(&script), 1.0);
    });
}

// ---- pointer replacement (system cursors replaced in memory, never persisted) ----
// Only the arrow and the two busy pointers become the dot; text, link, resize, move, cross and "no" stay Windows' own.
const CURSORS: [u32; 3] = [OCR_NORMAL, OCR_APPSTARTING, OCR_WAIT];
const DOT_ORANGE: (u32, u32, u32) = (201, 90, 18); // #c95a12
const DOT_PINK: (u32, u32, u32) = (234, 76, 134);  // #ea4c86 for Pan & James
static ACTIVE_DOT_PINK: AtomicBool = AtomicBool::new(false);

unsafe fn set_active(on: bool) {
    let p = HB.load(SeqCst);
    if !p.is_null() {
        if on {
            ptr::write_volatile(p.add(common::OFF_TICK) as *mut u64, GetTickCount64());
        }
        ptr::write_volatile(p.add(common::OFF_ACTIVE) as *mut u32, on as u32);
    }
}

/// The pointer while replaced: a 32x32 colour cursor with the page's click-point dot (white ring,
/// centre colour chosen for the active character), hotspot at its centre. Windows draws it on the
/// cursor plane at the real pointer, so it cannot lag behind the mouse the way a webview/canvas-drawn dot does.
unsafe fn make_dot_cursor(pink: bool) -> HICON {
    let mut bi: BITMAPINFO = std::mem::zeroed();
    bi.bmiHeader = BITMAPINFOHEADER {
        biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32, biWidth: 32, biHeight: -32, biPlanes: 1, biBitCount: 32,
        biCompression: BI_RGB, biSizeImage: 0, biXPelsPerMeter: 0, biYPelsPerMeter: 0, biClrUsed: 0, biClrImportant: 0,
    };
    let mut bits: *mut c_void = ptr::null_mut();
    let color: HBITMAP = CreateDIBSection(ptr::null_mut(), &bi, DIB_RGB_COLORS, &mut bits, ptr::null_mut(), 0);
    if color.is_null() || bits.is_null() {
        return ptr::null_mut();
    }
    let px = bits as *mut u8;
    for y in 0..32 {
        for x in 0..32 {
            // 4x4 supersampled premultiplied BGRA: centre colour to r=3.2, white to r=5, as in index.html's dot
            let (cr, cg, cb) = if pink { DOT_PINK } else { DOT_ORANGE };
            let (mut r, mut g, mut b, mut a) = (0u32, 0u32, 0u32, 0u32);
            for sy in 0..4 {
                for sx in 0..4 {
                    // centred on the centre of pixel (16,16), the hotspot, so the dot centre is the click pixel
                    let fx = x as f32 + (sx as f32 + 0.5) / 4.0 - 16.5;
                    let fy = y as f32 + (sy as f32 + 0.5) / 4.0 - 16.5;
                    let d = (fx * fx + fy * fy).sqrt();
                    if d <= 5.0 {
                        a += 255;
                        if d <= 3.2 {
                            r += cr;
                            g += cg;
                            b += cb;
                        } else {
                            r += 255;
                            g += 255;
                            b += 255;
                        }
                    }
                }
            }
            let o = ((y as usize) * 32 + x as usize) * 4;
            px.add(o).write((b / 16) as u8);
            px.add(o + 1).write((g / 16) as u8);
            px.add(o + 2).write((r / 16) as u8);
            px.add(o + 3).write((a / 16) as u8);
        }
    }
    let mask = CreateBitmap(32, 32, 1, 1, ptr::null());
    let ii = ICONINFO { fIcon: 1, xHotspot: 16, yHotspot: 16, hbmMask: mask, hbmColor: color };
    let cur = CreateIconIndirect(&ii);
    DeleteObject(color as _);
    if !mask.is_null() {
        DeleteObject(mask as _);
    }
    cur
}

unsafe fn enable_replacement() -> bool {
    set_active(true);
    let pink = current_settings().character == 0;
    let mut ok = 0;
    for id in CURSORS {
        let h = make_dot_cursor(pink);
        if h.is_null() {
            continue;
        }
        if SetSystemCursor(h, id) != 0 {
            ok += 1;
        } else {
            DestroyIcon(h);
        }
    }
    if ok == 0 {
        set_active(false);
    } else {
        ACTIVE_DOT_PINK.store(pink, SeqCst);
    }
    log(&format!("dot cursor enabled: colour={} cursors={}/{}", if pink { "pink" } else { "orange" }, ok, CURSORS.len()));
    ok > 0
}

unsafe fn swap_dot_cursor(pink: bool) -> bool {
    let mut ok = 0;
    for id in CURSORS {
        let h = make_dot_cursor(pink);
        if h.is_null() {
            continue;
        }
        if SetSystemCursor(h, id) != 0 {
            ok += 1;
        } else {
            DestroyIcon(h);
        }
    }
    log(&format!("dot cursor swap: colour={} cursors={}/{}", if pink { "pink" } else { "orange" }, ok, CURSORS.len()));
    ok == CURSORS.len()
}

unsafe fn dot_swap_allowed() -> bool {
    let revoked = WaitForSingleObject(REVOKE.load(SeqCst) as _, 0) == WAIT_OBJECT_0;
    let now = GetTickCount64();
    let wp = read_u64(common::OFF_WATCH_PID);
    let wt = read_u64(common::OFF_WATCH_TICK);
    let watcher_alive = wp != 0 && now.saturating_sub(wt) <= common::WATCH_ALIVE_MS;
    REPLACING.load(SeqCst) && !PAUSED.load(SeqCst) && !FALLBACK.load(SeqCst) && wants_dot()
        && !revoked && watcher_alive && HOTKEY_OK.load(SeqCst) && RAW_OK.load(SeqCst) && !RAW_FAILED.load(SeqCst)
}

/// Change the dot colour directly over the existing replaced cursors. Never enables replacement.
fn sync_dot_cursor_color(character: u8) {
    let pink = character == 0;
    let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    if !unsafe { dot_swap_allowed() } || ACTIVE_DOT_PINK.load(SeqCst) == pink {
        return;
    }
    if unsafe { swap_dot_cursor(pink) } {
        ACTIVE_DOT_PINK.store(pink, SeqCst);
        log(&format!("dot cursor colour: {} (swapped directly)", if pink { "pink" } else { "orange" }));
    } else {
        FALLBACK.store(true, SeqCst);
        let restored = unsafe { disable_replacement() };
        if restored {
            REPLACING.store(false, SeqCst);
        }
        log(&format!("dot cursor colour swap failed; fallback normal pointer restored={restored}"));
    }
}

/// Restore first and clear `active` only once Windows confirms, so a failed restore leaves
/// the watcher responsible instead of thinking there is nothing to undo.
unsafe fn disable_replacement() -> bool {
    let ok = SystemParametersInfoW(SPI_SETCURSORS, 0, ptr::null_mut(), 0) != 0;
    if ok {
        set_active(false);
    }
    log(&format!("SPI_SETCURSORS ok={ok} err {}", GetLastError()));
    ok
}

// ---- real mouse and monitor under it ----
unsafe fn read_cursor() -> (i32, i32, i32, i32, i32, i32, f64) {
    let mut p = POINT { x: 0, y: 0 };
    GetCursorPos(&mut p);
    let hmon = MonitorFromPoint(p, MONITOR_DEFAULTTONEAREST);
    let mut mi: MONITORINFO = std::mem::zeroed();
    mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
    GetMonitorInfoW(hmon, &mut mi);
    let (mut dx, mut dy) = (96u32, 96u32);
    let _ = GetDpiForMonitor(hmon, 0, &mut dx, &mut dy);
    let (l, t, w, h) = (mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right - mi.rcMonitor.left, mi.rcMonitor.bottom - mi.rcMonitor.top);
    (p.x, p.y, l, t, w, h, dx as f64 / 96.0)
}

unsafe fn read_u64(off: usize) -> u64 {
    let p = HB.load(SeqCst);
    if p.is_null() { 0 } else { ptr::read_volatile(p.add(off) as *const u64) }
}

/// Passive button observation through Windows Raw Input (WM_INPUT, RIDEV_INPUTSINK).
/// Nothing is ever intercepted or chained, so a suspended Punch cannot delay system input.
/// Raw Input reports the physical buttons; when Windows has left/right swapped (SM_SWAPBUTTON)
/// they are mapped to logical buttons here, the way Windows delivers them to apps.
unsafe fn on_raw_input(lparam: isize, pos: POINT) {
    let hdr = std::mem::size_of::<RAWINPUTHEADER>() as u32;
    // Ask for the header alone first: for a keyboard that is all we ever read, never the key.
    let mut head: RAWINPUTHEADER = std::mem::zeroed();
    let mut head_size = hdr;
    if GetRawInputData(lparam as HRAWINPUT, RID_HEADER, &mut head as *mut _ as *mut c_void, &mut head_size, hdr) == u32::MAX {
        return;
    }
    if head.dwType == RIM_TYPEKEYBOARD {
        LAST_KEY.store(GetTickCount64(), SeqCst);
        return;
    }
    // Paused: the overlay is hidden and click handling is stopped; nothing may queue up
    // for Resume.
    if PAUSED.load(SeqCst) {
        return;
    }
    let mut size = 0u32;
    let ask = GetRawInputData(lparam as HRAWINPUT, RID_INPUT, ptr::null_mut(), &mut size, hdr);
    if ask == u32::MAX || size == 0 {
        if !RAW_FAILED.swap(true, SeqCst) {
            log(&format!("raw input size read failed (err {}); fallback: normal pointer stays visible", GetLastError()));
        }
        return;
    }
    let mut buf: Vec<u64> = vec![0; (size as usize + 7) / 8]; // 8-byte aligned storage for RAWINPUT
    let got = GetRawInputData(lparam as HRAWINPUT, RID_INPUT, buf.as_mut_ptr() as *mut c_void, &mut size, hdr);
    if got == u32::MAX || got == 0 {
        if !RAW_FAILED.swap(true, SeqCst) {
            log(&format!("raw input read failed (err {}); fallback: normal pointer stays visible", GetLastError()));
        }
        return;
    }
    let ri = &*(buf.as_ptr() as *const RAWINPUT);
    if ri.header.dwType != RIM_TYPEMOUSE {
        return;
    }
    let flags = ri.data.mouse.Anonymous.Anonymous.usButtonFlags as u32;
    if flags == 0 {
        return;
    }
    // Logical button indices: 0 = left/primary, 1 = middle, 2 = right/secondary (edge = +-(index+1)).
    let swap = GetSystemMetrics(SM_SWAPBUTTON) != 0;
    let (phys_left, phys_right) = if swap { (2i8, 0i8) } else { (0i8, 2i8) };
    let mut out = [0i8; 6];
    let mut n = 0;
    let mut add = |e: i8| {
        out[n] = e;
        n += 1;
    };
    if flags & RI_MOUSE_LEFT_BUTTON_DOWN != 0 { add(phys_left + 1); }
    if flags & RI_MOUSE_LEFT_BUTTON_UP != 0 { add(-(phys_left + 1)); }
    if flags & RI_MOUSE_RIGHT_BUTTON_DOWN != 0 { add(phys_right + 1); }
    if flags & RI_MOUSE_RIGHT_BUTTON_UP != 0 { add(-(phys_right + 1)); }
    if flags & RI_MOUSE_MIDDLE_BUTTON_DOWN != 0 { add(2); }
    if flags & RI_MOUSE_MIDDLE_BUTTON_UP != 0 { add(-2); }
    // Mouse wheel: passive observation through the same Raw Input (never a hook, never
    // blocking the app's own scrolling). Positive vertical delta is wheel up = climb;
    // negative is wheel down. Horizontal wheel (RI_MOUSE_HWHEEL) is ignored.
    let wheel = if flags & RI_MOUSE_WHEEL != 0 {
        let delta = ri.data.mouse.Anonymous.Anonymous.usButtonData as i16;
        if delta > 0 { Some(SCROLL_UP) } else if delta < 0 { Some(SCROLL_DOWN) } else { None }
    } else {
        None
    };
    if n > 0 || wheel.is_some() {
        if let Ok(mut edges) = INPUT.lock() {
            // Re-check under the queue lock: set_paused sets PAUSED before clearing INPUT,
            // so a click or wheel turn racing with Pause cannot slip in after the clear.
            if PAUSED.load(SeqCst) {
                return;
            }
            if let Some(edge) = wheel {
                if edges.len() == 128 {
                    edges.pop_front();
                }
                edges.push_back((edge, pos));
            }
            for &edge in &out[..n] {
                if edges.len() == 128 {
                    edges.pop_front();
                }
                edges.push_back((edge, pos));
            }
        }
    }
}

// Called by bridge.js once per drawn animation frame. Returns the mouse state for it.
#[tauri::command]
fn tick(clock: f64, px: f64, py: f64, iw: f64, ih: f64, dpr: f64, run: f64, moving: f64) -> Vec<f64> {
    unsafe {
        let p = HB.load(SeqCst);
        if !p.is_null() {
            ptr::write_volatile(p.add(common::OFF_JS_CLOCK) as *mut u64, clock.to_bits());
            ptr::write_volatile(p.add(common::OFF_JS_STAMP) as *mut u64, GetTickCount64());
        }
    }
    // Fresh pointer sample for the chase; edge positions are used only for the burst.
    let (x, y, l, t, _mw, _mh, _scale) = unsafe { read_cursor() };
    let now = unsafe { GetTickCount64() };
    if now.saturating_sub(LOG_LAST.load(Relaxed)) >= 500 {
        LOG_LAST.store(now, Relaxed);
        log(&format!(
            "align phys=({},{}) css=({:.2},{:.2}) viewport={:.1}x{:.1} dpr={} mon=({},{},{},{}) fallback={} replacing={} run={} moving={}",
            x, y, px, py, iw, ih, dpr, l, t, _mw, _mh,
            FALLBACK.load(Relaxed), REPLACING.load(Relaxed), run as i32, moving as i32
        ));
    }
    let mut state = vec![
        x as f64, y as f64, l as f64, t as f64,
        FALLBACK.load(Relaxed) as i32 as f64, dpr,
    ];
    let paused = PAUSED.load(SeqCst);
    if let Ok(mut edges) = INPUT.lock() {
        if paused {
            edges.clear(); // an in-flight tick must not carry old clicks across Pause/Resume
        } else {
            for (edge, point) in edges.drain(..) {
                state.extend([f64::from(edge), f64::from(point.x), f64::from(point.y)]);
            }
        }
    }
    // Sentinel triple (99, left button logically down 0/1, 0) lets the bridge notice a
    // release whose Raw Input up edge was missed. Reads only the button state, never input
    // contents; passive, no hooks.
    let left = unsafe {
        let swap = GetSystemMetrics(SM_SWAPBUTTON) != 0;
        let vk = if swap { VK_RBUTTON } else { VK_LBUTTON };
        if GetAsyncKeyState(vk as i32) as u16 & 0x8000 != 0 { 1.0 } else { 0.0 }
    };
    state.extend([99.0, left, 0.0]);
    state
}

// Click diagnostics from bridge.js: proves a bridged pointerdown started the tap animation.
#[tauri::command]
fn note(msg: String) {
    log(&format!("note {msg}"));
}

fn hotkey_thread() {
    unsafe {
        if RegisterHotKey(ptr::null_mut(), 1, HOTKEY_MODS, HOTKEY_VK) == 0 {
            log(&format!("hotkey Ctrl+Alt+Shift+M not registered (err {}); fallback", GetLastError()));
            HOTKEY_TRIED.store(true, SeqCst);
            return;
        }
        HOTKEY_OK.store(true, SeqCst);
        HOTKEY_TRIED.store(true, SeqCst);
        log("hotkey Ctrl+Alt+Shift+M registered");
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, ptr::null_mut(), 0, 0) > 0 {
            if msg.message == WM_HOTKEY {
                // Restore and exit right here, so the shortcut works even if the poll loop is stuck.
                log("hotkey pressed; quitting");
                FALLBACK.store(true, SeqCst);
                if REPLACING.swap(false, SeqCst) {
                    disable_replacement();
                    log("quit: normal pointer restored");
                }
                std::process::exit(0);
            }
        }
    }
}

// Hidden top-level window so Windows sign-out / shutdown messages reach us: on
// WM_QUERYENDSESSION restore the normal pointer, on WM_ENDSESSION exit cleanly.
unsafe extern "system" fn session_proc(hwnd: HWND, msg: u32, wp: usize, lp: isize) -> isize {
    match msg {
        0x0011 => { // WM_QUERYENDSESSION
            FALLBACK.store(true, SeqCst); // before restoring, so the poll loop cannot hide it again
            if REPLACING.swap(false, SeqCst) {
                disable_replacement();
                log("session ending: normal pointer restored");
            }
            1
        }
        0x0016 => { // WM_ENDSESSION
            if wp != 0 {
                log("session ended: exiting");
                std::process::exit(0);
            }
            0
        }
        _ => DefWindowProcW(hwnd, msg, wp, lp),
    }
}

fn session_thread() {
    unsafe {
        let name = wide("MonkeyCursorSession");
        let wc = WNDCLASSW {
            style: 0, lpfnWndProc: Some(session_proc), cbClsExtra: 0, cbWndExtra: 0,
            hInstance: GetModuleHandleW(ptr::null()), hIcon: ptr::null_mut(), hCursor: ptr::null_mut(), hbrBackground: ptr::null_mut(),
            lpszMenuName: ptr::null(), lpszClassName: name.as_ptr(),
        };
        RegisterClassW(&wc);
        let hwnd = CreateWindowExW(0, name.as_ptr(), name.as_ptr(), 0, 0, 0, 0, 0, ptr::null_mut(), ptr::null_mut(), wc.hInstance, ptr::null());
        // Passive mouse observation: generic desktop / mouse, delivered to this hidden window even
        // when it is not in the foreground (RIDEV_INPUTSINK). No input is captured or blocked.
        let dev = RAWINPUTDEVICE { usUsagePage: 0x01, usUsage: 0x02, dwFlags: RIDEV_INPUTSINK, hwndTarget: hwnd };
        // MC_TEST_NO_RAW lets the tests simulate observation failing to start.
        let force_fail = std::env::var_os("MC_TEST_NO_RAW").is_some();
        if !force_fail && RegisterRawInputDevices(&dev, 1, std::mem::size_of::<RAWINPUTDEVICE>() as u32) != 0 {
            RAW_OK.store(true, SeqCst);
            log("raw input mouse registered (passive)");
        } else {
            RAW_FAILED.store(true, SeqCst);
            log(&format!("raw input registration failed (err {}); fallback: normal pointer stays visible", GetLastError()));
        }
        INPUT_HWND.store(hwnd as isize, SeqCst);
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, ptr::null_mut(), 0, 0) > 0 {
            if msg.message == WM_INPUT {
                // Use the cursor position attached to the posted message, before later pointer movement.
                on_raw_input(msg.lParam, msg.pt);
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
}

// ---- system volume: passive Windows Core Audio notifications ----
// Watches the default output endpoint for master volume / mute changes, whether they come
// from the keyboard's volume keys, the Windows volume slider or the volume flyout. It never
// calls a setter, never intercepts input and never touches the volume bar: it only listens
// to the endpoint's own change notifications (the same ones Windows updates on every step).
#[implement(IAudioEndpointVolumeCallback)]
struct VolumeCallback {
    tx: std::sync::mpsc::Sender<i8>, // 1 = louder, -1 = softer, 0 = muted
    level: AtomicU32,                // f32 bits of the last seen master volume
    muted: AtomicBool,               // last seen mute state
}

impl IAudioEndpointVolumeCallback_Impl for VolumeCallback_Impl {
    fn OnNotify(&self, pnotify: *mut AUDIO_VOLUME_NOTIFICATION_DATA) -> windows::core::Result<()> {
        let Some(data) = (unsafe { pnotify.as_ref() }) else { return Ok(()); };
        let muted = data.bMuted.as_bool();
        let level = data.fMasterVolume;
        if !(0.0..=1.0).contains(&level) {
            return Ok(());
        }
        let prev_level = f32::from_bits(self.level.swap(level.to_bits(), SeqCst));
        let prev_muted = self.muted.swap(muted, SeqCst);
        // Direction comes from the real endpoint state change. Unmuting on its own has no
        // approved animation, so it stays quiet; a volume step while muted still reacts.
        let say = if muted && !prev_muted {
            0
        } else if level > prev_level + 1e-6 {
            1
        } else if level < prev_level - 1e-6 {
            -1
        } else {
            9
        };
        if say != 9 {
            let _ = self.tx.send(say);
        }
        Ok(())
    }
}

#[implement(IMMNotificationClient)]
struct DefaultDeviceWatch {
    changed: Arc<AtomicBool>,
}

impl IMMNotificationClient_Impl for DefaultDeviceWatch_Impl {
    fn OnDeviceStateChanged(&self, _id: &PCWSTR, _state: DEVICE_STATE) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnDeviceAdded(&self, _id: &PCWSTR) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnDeviceRemoved(&self, _id: &PCWSTR) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnDefaultDeviceChanged(&self, flow: EDataFlow, _role: ERole, _id: &PCWSTR) -> windows::core::Result<()> {
        if flow == eRender {
            self.changed.store(true, SeqCst);
        }
        Ok(())
    }
    fn OnPropertyValueChanged(&self, _id: &PCWSTR, _key: &PROPERTYKEY) -> windows::core::Result<()> {
        Ok(())
    }
}

unsafe fn subscribe_volume(
    enumerator: &IMMDeviceEnumerator,
    tx: std::sync::mpsc::Sender<i8>,
) -> Option<(IAudioEndpointVolume, IAudioEndpointVolumeCallback)> {
    let device = match enumerator.GetDefaultAudioEndpoint(eRender, eMultimedia) {
        Ok(d) => d,
        Err(e) => {
            log(&format!("volume: no default output device (0x{:08x}); will retry", e.code().0));
            return None;
        }
    };
    let endpoint: IAudioEndpointVolume = match device.Activate(CLSCTX_ALL, None) {
        Ok(e) => e,
        Err(e) => {
            log(&format!("volume: cannot open output volume (0x{:08x})", e.code().0));
            return None;
        }
    };
    // Baseline from the current endpoint state: startup itself must never react.
    let baseline = endpoint.GetMasterVolumeLevelScalar()
        .and_then(|level| endpoint.GetMute().map(|muted| (level, muted.as_bool())));
    let (level, muted) = match baseline {
        Ok((level, muted)) if (0.0..=1.0).contains(&level) => (level, muted),
        Ok(_) => {
            log("volume: invalid initial level; will retry");
            return None;
        }
        Err(e) => {
            log(&format!("volume: cannot read initial state (0x{:08x}); will retry", e.code().0));
            return None;
        }
    };
    let cb: IAudioEndpointVolumeCallback =
        VolumeCallback { tx, level: AtomicU32::new(level.to_bits()), muted: AtomicBool::new(muted) }.into();
    if let Err(e) = endpoint.RegisterControlChangeNotify(&cb) {
        log(&format!("volume: register failed (0x{:08x}); will retry", e.code().0));
        return None;
    }
    log(&format!("volume: watching system volume (start {level:.3}, muted={muted})"));
    Some((endpoint, cb))
}

fn on_volume_change(app: &AppHandle, say: i8) {
    let word = match say {
        1 => "up",
        -1 => "down",
        _ => "mute",
    };
    if PAUSED.load(SeqCst) {
        log(&format!("volume: detected {word} while paused (ignored)"));
        return;
    }
    log(&format!("volume: detected {word}"));
    if let Some(win) = app.get_webview_window("main") {
        let js = format!("window.__mcVolume && window.__mcVolume({say})");
        if let Err(e) = win.eval(js) {
            log(&format!("volume script failed: {e}"));
        }
    }
}

fn volume_thread(app: AppHandle) {
    unsafe {
        let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
        let enumerator: IMMDeviceEnumerator = match CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL) {
            Ok(e) => e,
            Err(e) => {
                log(&format!("volume: cannot open audio enumerator (0x{:08x}); volume reactions off", e.code().0));
                return;
            }
        };
        let changed = Arc::new(AtomicBool::new(false));
        let watch: IMMNotificationClient = DefaultDeviceWatch { changed: changed.clone() }.into();
        if let Err(e) = enumerator.RegisterEndpointNotificationCallback(&watch) {
            log(&format!("volume: device-change watch failed (0x{:08x})", e.code().0));
        }
        let (tx, rx) = std::sync::mpsc::channel::<i8>();
        let mut sub: Option<(IAudioEndpointVolume, IAudioEndpointVolumeCallback)> = None;
        let mut last_try = Instant::now() - Duration::from_secs(10);
        loop {
            if changed.swap(false, SeqCst) {
                if let Some((ep, cb)) = sub.take() {
                    let _ = ep.UnregisterControlChangeNotify(&cb);
                }
                last_try = Instant::now() - Duration::from_secs(10); // resubscribe at once
            }
            if sub.is_none() && last_try.elapsed() >= Duration::from_secs(2) {
                sub = subscribe_volume(&enumerator, tx.clone());
                if sub.is_none() {
                    last_try = Instant::now();
                }
            }
            match rx.recv_timeout(Duration::from_millis(200)) {
                Ok(say) => on_volume_change(&app, say),
                Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {}
                Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => break,
            }
        }
        let _ = enumerator.UnregisterEndpointNotificationCallback(&watch);
    }
}

// ---- loading: Windows busy pointer (wait / appstarting) ----
// Polls GetCursorInfo passively (50 ms) and compares the shown cursor handle with the two
// stock busy cursors. Starts only after the busy pointer has stayed for ~0.3 s (no flicker),
// then runs one continuous loading reaction until busy ends, and at least 1 s. Never touches
// input, clicks, scrolling or the pointer. Nothing happens while paused.
const BUSY_START_MS: u64 = 300;
const LOADING_MIN_MS: u64 = 1000;
const BUSY_POLL_MS: u64 = 50;
const BUSY_GRACE_MS: u64 = 150;

fn busy_cursor(stock: &[HCURSOR]) -> bool {
    unsafe {
        let mut ci: CURSORINFO = std::mem::zeroed();
        ci.cbSize = std::mem::size_of::<CURSORINFO>() as u32;
        GetCursorInfo(&mut ci) != 0 && (ci.flags & CURSOR_SHOWING) != 0
            && !ci.hCursor.is_null() && stock.contains(&ci.hCursor)
    }
}

fn set_loading(app: &AppHandle, on: bool, why: &str) {
    log(&format!("loading: {} ({why})", if on { "start" } else { "end" }));
    if let Some(win) = app.get_webview_window("main") {
        let js = format!("window.__mcLoading && window.__mcLoading({on})");
        if let Err(e) = win.eval(js) {
            log(&format!("loading script failed: {e}"));
        }
    }
}

fn loading_thread(app: AppHandle) {
    unsafe {
        let stock = [IDC_WAIT, IDC_APPSTARTING].map(|id| LoadCursorW(ptr::null_mut(), id));
        if stock.iter().all(|cursor| cursor.is_null()) {
            log("loading: stock busy cursors unavailable; loading reactions off");
            return;
        }
        log("loading: watching Windows busy pointers (IDC_WAIT, IDC_APPSTARTING)");
        let mut busy_samples = 0;
        let mut last_busy: Option<Instant> = None;
        let mut loading_since: Option<Instant> = None;
        loop {
            std::thread::sleep(Duration::from_millis(BUSY_POLL_MS));
            if PAUSED.load(SeqCst) {
                if loading_since.take().is_some() {
                    log("loading: cancelled by pause");
                }
                busy_samples = 0;
                last_busy = None;
                continue;
            }
            let busy = busy_cursor(&stock);
            let quiet = last_busy.is_none_or(|last| last.elapsed() >= Duration::from_millis(BUSY_GRACE_MS));
            if quiet {
                busy_samples = 0;
            }
            if busy {
                last_busy = Some(Instant::now());
            }
            if let Some(since) = loading_since {
                let elapsed = since.elapsed();
                if !busy && quiet && elapsed >= Duration::from_millis(LOADING_MIN_MS) {
                    loading_since = None;
                    set_loading(&app, false, &format!("busy ended after {:.2}s", elapsed.as_secs_f64()));
                }
            } else if busy {
                // Count only busy samples. A brief arrow blip cannot start the ring by itself.
                busy_samples += 1;
                if (busy_samples - 1) * BUSY_POLL_MS >= BUSY_START_MS {
                    loading_since = Some(Instant::now());
                    set_loading(&app, true, "busy pointer observed for ~0.3 s");
                }
            }
        }
    }
}

// ---- "Use my normal pointer when…": a match behaves like Pause ----
// Reads only the front program's file name, whether it fills its screen, and Windows' own
// signals. Never a window title, the screen or anything typed.
const RULES_POLL_MS: u64 = 200;
const RESUME_AFTER: Duration = Duration::from_secs(1);

/// Covers its whole monitor with no title bar (a maximised window keeps one).
unsafe fn fills_screen(hwnd: HWND) -> bool {
    let mut r: RECT = std::mem::zeroed();
    let mut mi: MONITORINFO = std::mem::zeroed();
    mi.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
    GetWindowRect(hwnd, &mut r) != 0
        && GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), &mut mi) != 0
        && GetWindowLongW(hwnd, GWL_STYLE) as u32 & WS_CAPTION != WS_CAPTION
        && r.left <= mi.rcMonitor.left && r.top <= mi.rcMonitor.top
        && r.right >= mi.rcMonitor.right && r.bottom >= mi.rcMonitor.bottom
}

fn add_app(apps: &mut Vec<String>, name: &str) {
    let name = name.trim().to_lowercase();
    let ok = name.ends_with(".exe") && name.len() <= 100 && apps.len() < 50
        && !name.chars().any(|c| c.is_control() || "\\/\"".contains(c));
    if ok && !apps.contains(&name) {
        apps.push(name);
    }
}

unsafe fn exe_of(pid: u32) -> Option<String> {
    let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
    if process.is_null() {
        return None;
    }
    let mut buf = [0u16; 520];
    let mut len = buf.len() as u32;
    let ok = QueryFullProcessImageNameW(process, 0, buf.as_mut_ptr(), &mut len) != 0;
    CloseHandle(process);
    let path = String::from_utf16_lossy(&buf[..len as usize]);
    ok.then(|| path.rsplit('\\').next().unwrap_or("").to_lowercase())
}

unsafe extern "system" fn hosted_child(hwnd: HWND, lp: isize) -> i32 {
    let found = &mut *(lp as *mut (u32, u32)); // (frame host pid, hosted app pid)
    let mut pid = 0;
    GetWindowThreadProcessId(hwnd, &mut pid);
    if pid != 0 && pid != found.0 {
        found.1 = pid;
        return 0;
    }
    1
}

/// The program that owns a window. Store apps sit inside ApplicationFrameHost, so look inside.
unsafe fn window_exe(hwnd: HWND) -> Option<String> {
    let mut pid = 0;
    GetWindowThreadProcessId(hwnd, &mut pid);
    let exe = exe_of(pid)?;
    if exe != "applicationframehost.exe" {
        return Some(exe);
    }
    let mut found = (pid, 0u32);
    EnumChildWindows(hwnd, Some(hosted_child), &mut found as *mut _ as isize);
    exe_of(found.1)
}

unsafe extern "system" fn list_window(hwnd: HWND, lp: isize) -> i32 {
    let apps = &mut *(lp as *mut Vec<String>);
    let mut cloaked = 0u32;
    DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED as u32, &mut cloaked as *mut u32 as *mut c_void, 4);
    if IsWindowVisible(hwnd) != 0 && cloaked == 0 && GetWindow(hwnd, GW_OWNER).is_null()
        && GetWindowLongW(hwnd, GWL_EXSTYLE) as u32 & WS_EX_TOOLWINDOW == 0
    {
        if let Some(exe) = window_exe(hwnd) {
            if exe != "monkey-cursor.exe" {
                add_app(apps, &exe);
            }
        }
    }
    1
}

/// Program names with a window open now, for the Settings list.
#[tauri::command]
fn open_apps() -> Vec<String> {
    let mut apps: Vec<String> = Vec::new();
    unsafe { EnumWindows(Some(list_window), &mut apps as *mut _ as isize) };
    apps.sort();
    apps
}

fn button_held() -> bool {
    [VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2]
        .iter()
        .any(|&vk| unsafe { GetAsyncKeyState(vk as i32) } as u16 & 0x8000 != 0)
}

/// Some(true): a switched-on rule matches. Some(false): none does. None: cannot tell.
fn rules_match(s: &Settings) -> Option<bool> {
    let hwnd = unsafe { GetForegroundWindow() };
    let front = if hwnd.is_null() { None } else { unsafe { window_exe(hwnd) } };
    let full = front.is_some() && unsafe { fills_screen(hwnd) };
    let mut unknown = false;
    if !s.apps.is_empty() {
        match &front {
            Some(exe) if s.apps.contains(exe) => return Some(true),
            Some(_) => {}
            None => unknown = true,
        }
    }
    if s.when_battery {
        let mut power: SYSTEM_POWER_STATUS = unsafe { std::mem::zeroed() };
        if unsafe { GetSystemPowerStatus(&mut power) } == 0 {
            unknown = true;
        } else if power.SystemStatusFlag == 1 {
            return Some(true);
        }
    }
    if s.when_present {
        if full && front.as_deref() == Some("powerpnt.exe") {
            return Some(true);
        }
        let mut state = 0;
        if unsafe { SHQueryUserNotificationState(&mut state) } != 0 || front.is_none() {
            unknown = true;
        } else if state == QUNS_PRESENTATION_MODE {
            return Some(true);
        }
    }
    // A key in the last moment; the usual one-second wait then applies.
    let key = LAST_KEY.load(SeqCst);
    if s.when_typing && key != 0 && unsafe { GetTickCount64() }.saturating_sub(key) < 2 * RULES_POLL_MS {
        return Some(true);
    }
    (!unknown).then_some(false)
}

/// Keyboard activity is observed only while the Typing switch is on.
fn listen_for_typing(on: bool) -> bool {
    let hwnd = INPUT_HWND.load(SeqCst) as HWND;
    if hwnd.is_null() {
        return false;
    }
    let dev = RAWINPUTDEVICE {
        usUsagePage: 0x01,
        usUsage: 0x06,
        dwFlags: if on { RIDEV_INPUTSINK } else { RIDEV_REMOVE },
        hwndTarget: if on { hwnd } else { ptr::null_mut() },
    };
    let ok = unsafe { RegisterRawInputDevices(&dev, 1, std::mem::size_of::<RAWINPUTDEVICE>() as u32) } != 0;
    log(&format!("rules: keyboard listening on={on} ok={ok}"));
    ok
}

fn rules_thread(app: AppHandle) {
    let mut last_match = Instant::now();
    let mut wanted = false;
    let mut listening = false;
    loop {
        std::thread::sleep(Duration::from_millis(RULES_POLL_MS));
        let s = current_settings();
        if s.when_typing != listening && listen_for_typing(s.when_typing) {
            listening = s.when_typing;
            LAST_KEY.store(0, SeqCst);
        }
        match rules_match(&s) {
            Some(true) => {
                wanted = true;
                last_match = Instant::now();
            }
            Some(false) if last_match.elapsed() >= RESUME_AFTER => wanted = false,
            _ => {}
        }
        // Never swap the pointer in the middle of a click or drag.
        if wanted != AUTO_PAUSED.load(SeqCst) && !button_held() {
            AUTO_PAUSED.store(wanted, SeqCst);
            log(if wanted { "rules: match; normal pointer" } else { "rules: clear" });
            apply_pause(&app);
        }
    }
}

// ---- tray icon and menu: Pause/Resume, Settings… (placeholder), Quit ----
const TRAY_ID: &str = "main";
const TRAY_PX: u32 = 32;
// 32x32 RGBA rendered from the approved symbols in docs/app-design.html (#a-small running,
// #a-paused grey with eyes shut) by tests/make_tray_icons.py.
const TRAY_RUNNING_RGBA: &[u8] = include_bytes!("../icons/tray-running.rgba");
const TRAY_PAUSED_RGBA: &[u8] = include_bytes!("../icons/tray-paused.rgba");

fn tray_image(paused: bool) -> Image<'static> {
    Image::new(if paused { TRAY_PAUSED_RGBA } else { TRAY_RUNNING_RGBA }, TRAY_PX, TRAY_PX)
}

fn tray_menu(app: &AppHandle, paused: bool) -> tauri::Result<Menu<Wry>> {
    let toggle = MenuItem::with_id(app, "toggle-pause", if paused { "Resume" } else { "Pause" }, true, None::<&str>)?;
    let settings = MenuItem::with_id(app, "settings", "Settings…", true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    // The shortcut hint is shown only while Ctrl+Alt+Shift+M is ours; if another program
    // already registered it, the menu says just Quit. The hotkey itself is still the single
    // RegisterHotKey in hotkey_thread.
    let quit_label = if HOTKEY_OK.load(SeqCst) { "Quit\tCtrl+Alt+Shift+M" } else { "Quit" };
    let quit = MenuItem::with_id(app, "quit", quit_label, true, None::<&str>)?;
    Menu::with_items(app, &[&toggle, &settings, &sep, &quit])
}

/// The only way in and out of pause, for the tray and the rules alike.
fn apply_pause(app: &AppHandle) {
    let _g = PAUSE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    set_paused(app, USER_PAUSED.load(SeqCst) || AUTO_PAUSED.load(SeqCst));
}

/// Pause or resume. Pausing puts the normal pointer back first (and sets the
/// fallback flag before restoring, so the poll loop cannot hide it again) and stops the
/// heartbeat. Resuming re-arms replacement only through poll_loop's full safety gates:
/// watcher alive, shortcut registered, raw input working, not revoked by the watcher, and
/// a fresh drawn frame.
fn set_paused(app: &AppHandle, paused: bool) {
    {
        let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        if paused {
            PAUSED.store(true, SeqCst);
            FALLBACK.store(true, SeqCst);
            // Drop clicks already queued (including the click on this menu): nothing is
            // delivered while paused or replayed on Resume.
            if let Ok(mut edges) = INPUT.lock() {
                edges.clear();
            }
            let was_replacing = REPLACING.load(SeqCst);
            let mut restored = true;
            if was_replacing {
                restored = unsafe { disable_replacement() };
                if restored {
                    REPLACING.store(false, SeqCst);
                }
            }
            log(&format!("paused: was_replacing={was_replacing} normal pointer restored={restored}"));
        } else {
            // Clear before clearing PAUSED, so no click from while paused survives Resume.
            if let Ok(mut edges) = INPUT.lock() {
                edges.clear();
            }
            PAUSED.store(false, SeqCst);
            // The pointer setting decides whether FALLBACK clears; poll_loop hides the pointer
            // only after every safety gate passes again.
            FALLBACK.store(!wants_dot(), SeqCst);
            log("resumed");
        }
    }
    // Stop/start the page loop and click handling in bridge.js. Pause runs before hiding;
    // Resume runs after showing with SW_SHOWNOACTIVATE (which never takes keyboard focus
    // from the user's app, and the webview redraws as soon as its window is visible).
    let overlay = app.get_webview_window("main");
    let js_paused = |on: bool| {
        if let Some(win) = overlay.as_ref() {
            let js = format!("window.__mcSetPaused && window.__mcSetPaused({on})");
            if let Err(e) = win.eval(js) {
                log(&format!("overlay pause script failed (paused={on}): {e}"));
            }
        }
    };
    if paused {
        js_paused(true);
    }
    let hwnd = OVERLAY_HWND.load(SeqCst) as HWND;
    if !hwnd.is_null() {
        unsafe { ShowWindow(hwnd, if paused { SW_HIDE } else { SW_SHOWNOACTIVATE }); }
    }
    if !paused {
        js_paused(false);
    }
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        if let Err(e) = tray.set_icon(Some(tray_image(paused))) {
            log(&format!("tray icon update failed: {e}"));
        }
        match tray_menu(app, USER_PAUSED.load(SeqCst)) {
            Ok(m) => {
                if let Err(e) = tray.set_menu(Some(m)) {
                    log(&format!("tray menu update failed: {e}"));
                }
            }
            Err(e) => log(&format!("tray menu build failed: {e}")),
        }
        log(&format!(
            "tray: {} icon, menu {}",
            if paused { "paused (eyes shut, grey)" } else { "running (full colour)" },
            if USER_PAUSED.load(SeqCst) { "Resume, Settings…, Quit" } else { "Pause, Settings…, Quit" }
        ));
    } else {
        log("tray icon not found for update");
    }
}

fn tray_quit(app: &AppHandle) {
    {
        let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        FALLBACK.store(true, SeqCst);
        let mut restored = true;
        if REPLACING.load(SeqCst) {
            restored = unsafe { disable_replacement() };
            if restored {
                REPLACING.store(false, SeqCst);
            }
        }
        // If Windows refused the restore, active stays set and the watcher keeps retrying
        // after this process exits.
        log(&format!("tray quit: normal pointer restored={restored}; exiting"));
    }
    app.remove_tray_by_id(TRAY_ID);
    app.exit(0);
}

// A close request without force (taskkill, the installer) goes to a visible window. While
// paused the only one is tao's hidden-looking event window; closing that stops the event loop
// but leaves the process running, so treat it as Quit.
static APP: std::sync::OnceLock<AppHandle> = std::sync::OnceLock::new();

unsafe extern "system" fn close_quits(hwnd: HWND, msg: u32, wp: usize, lp: isize, _id: usize, _data: usize) -> isize {
    if msg == WM_CLOSE {
        if let Some(app) = APP.get().cloned() {
            std::thread::spawn(move || tray_quit(&app));
            return 0;
        }
    }
    DefSubclassProc(hwnd, msg, wp, lp)
}

/// Main thread only (a window can only be subclassed by the thread that owns it).
unsafe fn guard_event_window(app: &AppHandle) {
    let _ = APP.set(app.clone());
    let class = wide("Tao Thread Event Target");
    let mut hwnd: HWND = ptr::null_mut();
    loop {
        hwnd = FindWindowExW(ptr::null_mut(), hwnd, class.as_ptr(), ptr::null());
        if hwnd.is_null() {
            break;
        }
        let mut pid = 0;
        GetWindowThreadProcessId(hwnd, &mut pid);
        if pid == GetCurrentProcessId() && SetWindowSubclass(hwnd, Some(close_quits), 1, 0) != 0 {
            log("close requests while paused will quit");
        }
    }
}

// ---- show Punch in screenshots and recordings: only his own overlay is ever marked ----
/// Exclusion needs Windows 10 version 2004 (build 19041); older builds would capture a black box.
fn can_exclude() -> bool {
    let mut text = [0u16; 16];
    let mut size = std::mem::size_of_val(&text) as u32;
    let err = unsafe {
        RegGetValueW(HKEY_LOCAL_MACHINE, wide("SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion").as_ptr(),
            wide("CurrentBuildNumber").as_ptr(), RRF_RT_REG_SZ, ptr::null_mut(), text.as_mut_ptr().cast(), &mut size)
    };
    err == 0 && String::from_utf16_lossy(&text).trim_end_matches('\0').parse::<u32>().is_ok_and(|b| b >= 19041)
}

/// Marks the overlay and returns whether Punch now shows in captures. If Windows refuses, he is
/// put back to showing and the answer is what Windows really has.
fn apply_captures(show: bool) -> bool {
    let hwnd = OVERLAY_HWND.load(SeqCst) as HWND;
    if hwnd.is_null() || !can_exclude() {
        return true;
    }
    let ok = unsafe { SetWindowDisplayAffinity(hwnd, if show { WDA_NONE } else { WDA_EXCLUDEFROMCAPTURE }) } != 0;
    let err = if ok { 0 } else { unsafe { GetLastError() } };
    CAPTURE_FAILED.store(!ok, SeqCst);
    let mut shown = show;
    if !ok {
        let mut now = WDA_NONE;
        unsafe {
            SetWindowDisplayAffinity(hwnd, WDA_NONE);
            GetWindowDisplayAffinity(hwnd, &mut now);
        }
        shown = now == WDA_NONE;
    }
    log(&format!("captures: show={show} ok={ok} err={err} shown={shown}"));
    shown
}

// ---- settings and welcome windows (one of each; closing them never quits Punch) ----
fn open_settings(app: &AppHandle) {
    open_window(app, "settings", "settings.html", "Monkey Cursor settings", 864.0, 576.0, None, 0.9);
}

/// The theme every window starts with: MC_THEME for screenshots, else the saved Light/Dark;
/// None follows Windows.
fn saved_theme() -> Option<&'static str> {
    if let Ok(theme) = std::env::var("MC_THEME") {
        if theme == "light" || theme == "dark" {
            return Some(if theme == "light" { "light" } else { "dark" });
        }
    }
    match current_settings().theme {
        1 => Some("light"),
        2 => Some("dark"),
        _ => None,
    }
}

/// First launch only: marked as shown straight away, so it never opens twice.
/// MC_NO_WELCOME keeps it out of the way of the automated tests.
fn show_welcome_once(app: &AppHandle) {
    let mut s = SETTINGS.lock().unwrap_or_else(|e| e.into_inner());
    if s.welcomed || std::env::var_os("MC_NO_WELCOME").is_some() {
        return;
    }
    s.welcomed = true;
    save_settings(&s);
    drop(s);
    open_window(app, "welcome", "welcome.html", "Welcome to Monkey Cursor", 640.0, 576.0, None, 1.0);
}

fn open_window(app: &AppHandle, label: &str, page: &str, title: &str, width: f64, height: f64, init: Option<&str>, zoom: f64) {
    if let Some(w) = app.get_webview_window(label) {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
        log(&format!("{label}: already open; focused the one window"));
        return;
    }
    let mut builder = WebviewWindowBuilder::new(app, label, WebviewUrl::App(page.into()))
        .title(title)
        .inner_size(width, height)
        .decorations(false)
        .resizable(false)
        .center();
    // Never larger than the screen's work area (the page scrolls). MC_MAX_HEIGHT fakes a short screen in tests.
    if let Ok(Some(m)) = app.primary_monitor() {
        let (s, area) = (m.scale_factor(), m.work_area());
        let (aw, mut ah) = (area.size.width as f64 / s, area.size.height as f64 / s);
        if let Some(max) = std::env::var("MC_MAX_HEIGHT").ok().and_then(|v| v.parse::<f64>().ok()) {
            ah = ah.min(max);
        }
        // Keep the window's shape (3:2 for the main window: 864x576) and fit it inside the work area.
        let k = (aw / width).min(ah / height).min(1.0);
        let (w, h) = (width * k, height * k);
        builder = builder.inner_size(w, h).position(
            area.position.x as f64 / s + (aw - w) / 2.0,
            area.position.y as f64 / s + (area.size.height as f64 / s - h) / 2.0,
        );
    }
    // MC_THEME=light|dark forces the look for screenshots; normally it is the saved theme, or Windows.
    if let Some(theme) = saved_theme() {
        builder = builder.initialization_script(&format!("window.__mcTheme='{theme}';"));
    }
    if let Some(script) = init {
        builder = builder.initialization_script(script);
    }
    match builder.build() {
        Ok(w) => {
            // The main screen is laid out at 960x640 CSS pixels inside an 864x576 window (0.9 zoom, ~720px display width).
            if zoom != 1.0 {
                if let Err(e) = w.set_zoom(zoom) {
                    log(&format!("{label}: zoom {zoom} failed: {e}"));
                }
            }
            let _ = w.set_focus();
            log(&format!("{label}: window opened"));
        }
        Err(e) => log(&format!("{label}: window failed to open: {e}")),
    }
}

#[tauri::command]
fn get_settings() -> String {
    settings_json(&current_settings())
}

#[tauri::command]
fn set_setting(app: AppHandle, key: String, value: String) -> String {
    if key == "autostart" {
        set_autostart(value == "true");
        return settings_json(&current_settings());
    }
    let mut pointer: Option<bool> = None;
    let character_changed: bool;
    let changed: bool;
    let snapshot: Settings;
    {
        let mut s = SETTINGS.lock().unwrap_or_else(|e| e.into_inner());
        let before = s.clone();
        let flag = value == "true" || value == "1" || value == "on";
        match key.as_str() {
            "pointer" => if value == "dot" || value == "normal" {
                s.pointer_dot = value == "dot";
                pointer = Some(s.pointer_dot);
            },
            "size" => match value.as_str() { "small" => s.size = 0, "medium" => s.size = 1, "large" => s.size = 2, _ => {} },
            "walk.drag" => s.walk_drag = flag,
            "walk.carry" => s.walk_carry = flag,
            "walk.hug" => s.walk_hug = flag,
            "volume" => s.volume = flag,
            "when.battery" => s.when_battery = flag,
            "when.present" => s.when_present = flag,
            "show.captures" => if can_exclude() { s.in_captures = apply_captures(flag); },
            "when.typing" => s.when_typing = flag,
            "update.auto" => s.update_auto = flag,
            "theme" => if value == "light" || value == "dark" { s.theme = if value == "light" { 1 } else { 2 }; },
            "app.add" => add_app(&mut s.apps, &value),
            "app.remove" => s.apps.retain(|a| *a != value),
            "character" => if let Some(i) = CHARACTERS.iter().position(|c| *c == value) { s.character = i as u8; },
            "punch.style" => if let Some(i) = STYLES.iter().position(|c| *c == value) { s.punch_style = i as u8; },
            "size.james" => if let Some(i) = size_index(&value) { s.james_size = i; },
            "size.spider" => if let Some(i) = size_index(&value) { s.spider_size = i; },
            "james.look" => if let Some(a) = parse_look(&value, 7) { set_look(&mut s.james_look, &a); },
            "spider.look" => if let Some(a) = parse_look(&value, 9) { set_look(&mut s.spider_look, &a); },
            "walk.james.lazy" => s.james_walks[0] = flag,
            "walk.james.ride" => s.james_walks[1] = flag,
            "walk.james.gallop" => s.james_walks[2] = flag,
            "walk.spider.walk" => s.spider_walks[0] = flag,
            "walk.spider.upright" => s.spider_walks[1] = flag,
            "walk.spider.swing" => s.spider_walks[2] = flag,
            _ => {}
        }
        character_changed = before.character != s.character;
        // a failed switch-off leaves the setting as it was, but the window still has to be told why
        changed = *s != before || (key == "show.captures" && CAPTURE_FAILED.load(SeqCst));
        if changed {
            if !save_settings(&s) {
                log("settings: applied in memory but save failed");
            }
        }
        snapshot = s.clone();
    }
    if changed {
        SETTINGS_VER.fetch_add(1, SeqCst);
        if let Some(dot) = pointer {
            set_pointer_mode(dot);
        }
        if character_changed {
            sync_dot_cursor_color(snapshot.character);
        }
        if key == "theme" {
            for label in ["welcome", "update"] {
                if let Some(w) = app.get_webview_window(label) {
                    let _ = w.eval(format!("window.__mcSetTheme && window.__mcSetTheme('{value}')"));
                }
            }
        }
        log(&format!("settings: {key}={value} applied; now {}", settings_json(&snapshot)));
        push_settings_to_overlay(&app);
    }
    settings_json(&snapshot)
}

#[tauri::command]
fn settings_close(window: tauri::WebviewWindow) -> Result<(), String> {
    log(&format!("{}: closed; Punch keeps running", window.label()));
    window.close().map_err(|e| e.to_string())
}

#[tauri::command]
fn settings_drag(window: tauri::WebviewWindow) -> Result<(), String> {
    window.start_dragging().map_err(|e| e.to_string())
}

pub fn run() {
    // Keep the webview painting at full rate while the overlay is never focused.
    if std::env::var_os("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS").is_none() {
        std::env::set_var(
            "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
            "--disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-features=CalculateNativeWinOcclusion",
        );
    }
    // The saved pointer setting decides the startup mode (Red dot by default). `--replace`
    // and `--fallback` force a mode for tests; `--fallback` is the old safe default.
    let args: Vec<String> = std::env::args().collect();
    let replace_flag = args.iter().any(|a| a == "--replace");
    let fallback_flag = args.iter().any(|a| a == "--fallback");
    FORCE_REPLACE.store(replace_flag, SeqCst);
    FORCE_FALLBACK.store(fallback_flag, SeqCst);
    let saved = load_settings();
    POINTER_DOT.store(saved.pointer_dot, SeqCst);
    *SETTINGS.lock().unwrap_or_else(|e| e.into_inner()) = saved;
    let replace = wants_dot();
    FALLBACK.store(!replace, SeqCst);

    // Shared objects the watcher attaches to. Single instance per session.
    let (hmap, revoke, ready);
    unsafe {
        let m = CreateMutexW(ptr::null(), 0, wide(common::SINGLE_NAME).as_ptr());
        if m.is_null() || GetLastError() == 183 {
            log("another instance is already running");
            return;
        }
        revoke = CreateEventW(ptr::null(), 1, 0, wide(common::REVOKE_NAME).as_ptr());
        ready = CreateEventW(ptr::null(), 0, 0, wide(common::READY_NAME).as_ptr());
        hmap = CreateFileMappingW(INVALID_HANDLE_VALUE, ptr::null(), PAGE_READWRITE, 0, common::HB_SIZE as u32, wide(common::HB_NAME).as_ptr());
        if revoke.is_null() || ready.is_null() || hmap.is_null() {
            log("cannot create shared objects");
            return;
        }
        let view = MapViewOfFile(hmap, FILE_MAP_ALL_ACCESS, 0, 0, common::HB_SIZE);
        if view.Value.is_null() {
            log("cannot map heartbeat");
            return;
        }
        HB.store(view.Value as *mut u8, SeqCst);
        REVOKE.store(revoke as isize, SeqCst);
        READY.store(ready as isize, SeqCst);
    }

    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![tick, note, get_settings, set_setting, open_apps, settings_close, settings_drag, check_update, open_release_page])
        .setup(move |app| {
            let (_, _, l, t, w, h, _) = unsafe { read_cursor() };
            let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Monkey Cursor")
                .inner_size(400.0, 300.0)
                .decorations(false)
                .transparent(true)
                .always_on_top(true)
                .resizable(false)
                .skip_taskbar(true)
                .shadow(false)
                .focused(false)
                .visible(false)
                .initialization_script(include_str!("bridge.js"))
                .initialization_script(include_str!("punch_variants.js"))
                .initialization_script(include_str!("pan_james.js"))
                .initialization_script(include_str!("spider_monkey.js"))
                .build()?;
            win.set_position(PhysicalPosition::new(l, t))?;
            win.set_size(PhysicalSize::new(w as u32, h as u32))?;
            win.set_ignore_cursor_events(true)?;
            win.show()?;
            // tauri returns its own pointer-wrapper HWND; both are a single pointer-sized handle.
            let raw: *mut c_void = unsafe { std::mem::transmute(win.hwnd()?) };
            OVERLAY_HWND.store(raw as isize, SeqCst);
            {
                let mut s = SETTINGS.lock().unwrap_or_else(|e| e.into_inner());
                let shown = apply_captures(s.in_captures);
                if can_exclude() && shown != s.in_captures {
                    s.in_captures = shown;
                    save_settings(&s);
                }
            }
            log(&format!("overlay shown on monitor ({l},{t},{w},{h}) click-through; replace={replace}"));

            // Tray icon near the clock: full-colour Punch while running, grey eyes shut when
            // paused. Menu events arrive on the main thread; handle them on a worker thread
            // because tray updates and the Settings message box post back to the event loop.
            // Register the shortcut first so the tray menu knows whether to show its hint.
            std::thread::spawn(hotkey_thread);
            for _ in 0..200 {
                if HOTKEY_TRIED.load(SeqCst) {
                    break;
                }
                std::thread::sleep(Duration::from_millis(5));
            }
            let menu = tray_menu(app.handle(), false)?;
            TrayIconBuilder::with_id(TRAY_ID)
                .icon(tray_image(false))
                .menu(&menu)
                .tooltip("Monkey Cursor")
                .on_menu_event(|app, event| {
                    let id = event.id().as_ref().to_string();
                    let app = app.clone();
                    std::thread::spawn(move || match id.as_str() {
                        "toggle-pause" => {
                            USER_PAUSED.fetch_xor(true, SeqCst);
                            apply_pause(&app);
                        }
                        "settings" => {
                            let handle = app.clone();
                            let _ = app.run_on_main_thread(move || open_settings(&handle));
                        }
                        "quit" => tray_quit(&app),
                        _ => {}
                    });
                })
                .build(app)?;
            log("tray icon added (running)");
            unsafe { guard_event_window(app.handle()) };
            show_welcome_once(app.handle());

            // Start the watcher through its launcher, which detaches the real watcher so it is
            // not a child of Punch and survives `taskkill /T` / ending the process tree.
            let watcher = std::env::current_exe()?.with_file_name("mc-watch.exe");
            match std::process::Command::new(&watcher)
                .arg("--spawn")
                .arg(std::process::id().to_string())
                .creation_flags(CREATE_NO_WINDOW)
                .spawn()
            {
                Ok(mut c) => {
                    log(&format!("watcher launcher pid {}", c.id()));
                    std::thread::spawn(move || { let _ = c.wait(); });
                }
                Err(e) => log(&format!("watcher failed to start: {e}; fallback")),
            }
            std::thread::spawn(session_thread);
            if current_settings().update_auto {
                let update_app = app.handle().clone();
                std::thread::spawn(move || update_thread(update_app));
            } else {
                log("update: automatic check at start is off");
            }
            let volume_app = app.handle().clone();
            std::thread::spawn(move || volume_thread(volume_app));
            let loading_app = app.handle().clone();
            std::thread::spawn(move || loading_thread(loading_app));

            let handle = app.handle().clone();
            std::thread::spawn(move || poll_loop(handle, replace));
            let rules_app = app.handle().clone();
            std::thread::spawn(move || rules_thread(rules_app));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Monkey Cursor");

    app.run(|_app, event| match event {
        RunEvent::ExitRequested { .. } | RunEvent::Exit => {
            let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
            FALLBACK.store(true, SeqCst);
            if REPLACING.swap(false, SeqCst) {
                unsafe { disable_replacement() };
                log("app exit: normal pointer restored");
            }
        }
        _ => {}
    });
}

fn poll_loop(app: tauri::AppHandle, replace: bool) {
    let win = app.get_webview_window("main");
    let started = Instant::now();
    let mut last_rect = (i32::MIN, 0, 0, 0);
    let mut last_js_clock = u64::MAX;
    let mut ready = false;
    let mut last_top = Instant::now() - Duration::from_secs(1);
    let mut last_settings_ver = 0u64;
    if replace {
        log("pointer mode: Red dot (hides the normal pointer once the safety checks pass)");
    } else {
        log("pointer mode: My normal pointer (normal pointer stays visible beside Punch)");
    }
    unsafe {
        let hb = HB.load(SeqCst);
        loop {
            let Some(w) = win.as_ref() else {
                std::thread::sleep(Duration::from_millis(50));
                continue;
            };
            let now = GetTickCount64();
            let (_, _, l, t, mw, mh, _scale) = read_cursor();
            if (l, t, mw, mh) != last_rect {
                if last_rect.0 != i32::MIN {
                    log(&format!("monitor under cursor changed to ({l},{t},{mw},{mh}) scale {_scale:.3}"));
                }
                let _ = w.set_position(PhysicalPosition::new(l, t));
                let _ = w.set_size(PhysicalSize::new(mw as u32, mh as u32));
                last_rect = (l, t, mw, mh);
                last_top = Instant::now() - Duration::from_secs(1); // re-assert topmost after a move
            }

            // Heartbeat: only advances when both a new drawn frame appeared AND this loop saw it.
            // A stuck webview or a stuck poll loop therefore both stop the heartbeat. While
            // paused from the tray the overlay is hidden and the heartbeat stops; the pointer
            // is already back, so the watcher has nothing to restore.
            let paused = PAUSED.load(SeqCst);
            let js_clock = ptr::read_volatile(hb.add(common::OFF_JS_CLOCK) as *const u64);
            let js_stamp = ptr::read_volatile(hb.add(common::OFF_JS_STAMP) as *const u64);
            let fresh_frame = !paused && js_clock != last_js_clock && now.saturating_sub(js_stamp) < 500;
            if fresh_frame {
                last_js_clock = js_clock;
                ptr::write_volatile(hb.add(common::OFF_TICK) as *mut u64, now);
                let ver = SETTINGS_VER.load(Relaxed);
                if ver != last_settings_ver {
                    last_settings_ver = ver;
                    push_settings_to_overlay(&app);
                }
            }

            // Re-raise the overlay above any topmost window that appeared later (menus, Start,
            // Task Manager on top), so the pointer marker never disappears behind it.
            let hwnd = OVERLAY_HWND.load(SeqCst) as HWND;
            if !paused && !hwnd.is_null() && last_top.elapsed() >= Duration::from_millis(250) {
                SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                last_top = Instant::now();
            }

            // Watcher liveness comes from the watcher's own stamp in shared memory.
            let wp = read_u64(common::OFF_WATCH_PID);
            let wt = read_u64(common::OFF_WATCH_TICK);
            let watcher_alive = wp != 0 && now.saturating_sub(wt) <= common::WATCH_ALIVE_MS;
            if watcher_alive && !ready && WaitForSingleObject(READY.load(SeqCst) as _, 0) == WAIT_OBJECT_0 {
                ready = true;
                log(&format!("watcher spawned pid {wp}"));
                log("watcher ready");
            }
            let revoked = WaitForSingleObject(REVOKE.load(SeqCst) as _, 0) == WAIT_OBJECT_0;
            let hotkey_ok = HOTKEY_OK.load(SeqCst);
            // Raw Input is the only way Punch sees button presses now; if it is not working the
            // normal pointer stays visible (no sampled levels, no blocking hook).
            let raw_ok = RAW_OK.load(SeqCst) && !RAW_FAILED.load(SeqCst);

            // Tray Pause/Resume and Quit share REPLACE_LOCK with these transitions, so a
            // pause cannot interleave with hiding the pointer and leave it hidden.
            let _g = REPLACE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
            if PAUSED.load(SeqCst) {
                if REPLACING.load(SeqCst) {
                    // First restore failed: keep retrying (the watcher also restores once
                    // the stalled heartbeat revokes).
                    let ok = disable_replacement();
                    if ok {
                        REPLACING.store(false, SeqCst);
                        log("paused: normal pointer restored on retry");
                    }
                }
            } else if FALLBACK.load(SeqCst) && REPLACING.load(SeqCst) {
                // The pointer setting was switched to My normal pointer while replacing.
                let ok = disable_replacement();
                if ok {
                    REPLACING.store(false, SeqCst);
                    log("pointer setting normal: normal pointer restored");
                }
            } else if !REPLACING.load(SeqCst) {
                if !FALLBACK.load(SeqCst) && !button_held() {
                    if ready && watcher_alive && hotkey_ok && !revoked && raw_ok && fresh_frame {
                        if enable_replacement() {
                            REPLACING.store(true, SeqCst);
                            log("normal pointer hidden (watcher ready, shortcut registered)");
                        } else {
                            FALLBACK.store(true, SeqCst);
                            log("could not replace pointer; fallback: normal pointer stays visible");
                        }
                    } else {
                        let settled = started.elapsed() > Duration::from_millis(1000);
                        let why = if !raw_ok && settled { Some("raw input unavailable") }
                            else if !watcher_alive && settled { Some("watcher not running") }
                            else if !hotkey_ok && started.elapsed() > Duration::from_millis(500) { Some("shortcut not registered") }
                            else if revoked { Some("revoked") }
                            else { None };
                        if let Some(why) = why {
                            FALLBACK.store(true, SeqCst);
                            log(&format!("fallback: normal pointer stays visible ({why})"));
                        }
                    }
                }
            } else if revoked || !watcher_alive || !raw_ok {
                let why = if revoked { "watcher revoked" } else if !watcher_alive { "watcher gone" } else { "raw input failed" };
                FALLBACK.store(true, SeqCst);
                let ok = disable_replacement();
                REPLACING.store(false, SeqCst);
                log(&format!("restored by Punch too ({why}, ok={ok}); fallback: normal pointer visible beside Punch"));
            }
            drop(_g);
            std::thread::sleep(Duration::from_millis(8));
        }
    }
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn update_auto_defaults_on_and_round_trips() {
        assert!(Settings::DEFAULT.update_auto);
        assert!(parse_settings("").update_auto);
        assert!(!parse_settings("update.auto=0").update_auto);
        assert!(parse_settings("update.auto=1").update_auto);
        // the saved file keeps the switch
        let path = std::env::temp_dir().join(format!("mc-settings-test-{}.txt", std::process::id()));
        std::env::set_var("MC_SETTINGS", &path);
        let _ = std::fs::remove_file(&path);
        let mut s = Settings::DEFAULT;
        s.update_auto = false;
        assert!(save_settings(&s));
        assert!(!load_settings().update_auto);
        let _ = std::fs::remove_file(&path);
        std::env::remove_var("MC_SETTINGS");
    }

    #[test]
    fn version_and_update_status_fields() {
        let j = settings_json(&Settings::DEFAULT);
        assert!(j.contains("\"version\":\"1.4.0\""), "{j}");
        assert!(j.contains("\"update.auto\":true"), "{j}");
        assert_eq!(newer_release("{\"tag_name\": \"v1.5.0\"}"), Some("1.5.0".into()));
        assert_eq!(newer_release("{\"tag_name\": \"v1.4.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.3.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.2.0\"}"), None);
        assert_eq!(newer_release("{\"tag_name\": \"v1.1.0\"}"), None);
        assert_eq!(newer_release("{}"), None);
    }
}
