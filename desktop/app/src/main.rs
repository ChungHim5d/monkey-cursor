// Step C Windows test: transparent, always-on-top, click-through overlay that follows the
// real mouse using index.html's unchanged update()/draw().
//
// Safe by default: the normal pointer stays visible and Punch sits beside it (fallback).
// `--replace` opts in to hiding the normal pointer, and only after the independent watcher
// is ready and Ctrl+Alt+Shift+M is registered; otherwise Punch stays beside the pointer.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

#[path = "../../common.rs"]
mod common;

use std::collections::VecDeque;
use std::ffi::c_void;
use std::io::Write;
use std::os::windows::process::CommandExt;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicIsize, AtomicPtr, AtomicU64, Ordering::*};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, PhysicalPosition, PhysicalSize, RunEvent, WebviewUrl, WebviewWindowBuilder};
use windows_sys::Win32::Foundation::{GetLastError, HWND, INVALID_HANDLE_VALUE, POINT, WAIT_OBJECT_0};
use windows_sys::Win32::Graphics::Gdi::{
    CreateBitmap, CreateDIBSection, DeleteObject, GetMonitorInfoW, MonitorFromPoint, BITMAPINFO, BITMAPINFOHEADER, BI_RGB,
    DIB_RGB_COLORS, HBITMAP, MONITORINFO, MONITOR_DEFAULTTONEAREST,
};
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::Memory::{CreateFileMappingW, MapViewOfFile, FILE_MAP_ALL_ACCESS, PAGE_READWRITE};
use windows_sys::Win32::System::SystemInformation::GetTickCount64;
use windows_sys::Win32::System::Threading::{CreateEventW, CreateMutexW, WaitForSingleObject};
use windows_sys::Win32::UI::HiDpi::GetDpiForMonitor;
use windows_sys::Win32::UI::Input::{
    GetRawInputData, RegisterRawInputDevices, HRAWINPUT, RAWINPUT, RAWINPUTDEVICE, RAWINPUTHEADER, RIDEV_INPUTSINK, RID_INPUT,
    RIM_TYPEMOUSE,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::RegisterHotKey;
use windows_sys::Win32::UI::WindowsAndMessaging::{
    CreateIconIndirect, CreateWindowExW, DefWindowProcW, DestroyIcon, DispatchMessageW, GetCursorPos, GetMessageW, GetSystemMetrics,
    RegisterClassW, ICONINFO,
    SetSystemCursor, SetWindowPos, SystemParametersInfoW, TranslateMessage, HICON, HWND_TOPMOST, OCR_APPSTARTING, OCR_CROSS, OCR_HAND,
    OCR_HELP, OCR_IBEAM, OCR_NO, OCR_NORMAL, OCR_SIZEALL, OCR_SIZENESW, OCR_SIZENWSE, OCR_SIZENS, OCR_SIZEWE, OCR_UP, OCR_WAIT,
    RI_MOUSE_LEFT_BUTTON_DOWN, RI_MOUSE_LEFT_BUTTON_UP, RI_MOUSE_MIDDLE_BUTTON_DOWN, RI_MOUSE_MIDDLE_BUTTON_UP,
    RI_MOUSE_RIGHT_BUTTON_DOWN, RI_MOUSE_RIGHT_BUTTON_UP, SM_SWAPBUTTON, SPI_SETCURSORS, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE,
    WM_HOTKEY, WM_INPUT, WNDCLASSW, MSG,
};

const HOTKEY_MODS: u32 = 0x0001 | 0x0002 | 0x0004 | 0x4000; // Ctrl + Alt + Shift + no-repeat
const HOTKEY_VK: u32 = 0x4D; // M
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

static INPUT: Mutex<VecDeque<(i8, POINT)>> = Mutex::new(VecDeque::new());
static FALLBACK: AtomicBool = AtomicBool::new(true); // safe default: normal pointer stays visible
static REPLACING: AtomicBool = AtomicBool::new(false);
static HOTKEY_OK: AtomicBool = AtomicBool::new(false);
static HB: AtomicPtr<u8> = AtomicPtr::new(ptr::null_mut());
static REVOKE: AtomicIsize = AtomicIsize::new(0);
static READY: AtomicIsize = AtomicIsize::new(0);
static OVERLAY_HWND: AtomicIsize = AtomicIsize::new(0);
static LOG_LAST: AtomicU64 = AtomicU64::new(0);
static RAW_OK: AtomicBool = AtomicBool::new(false); // passive Raw Input mouse observation registered
static RAW_FAILED: AtomicBool = AtomicBool::new(false); // reading raw input failed: stop observing, show pointer

fn log(msg: &str) {
    if let Ok(path) = std::env::var("MC_LOG") {
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "[punch {}] {msg}", unsafe { GetTickCount64() });
        }
    }
}

// ---- pointer replacement (system cursors replaced in memory, never persisted) ----
const CURSORS: [u32; 14] = [
    OCR_NORMAL, OCR_IBEAM, OCR_HAND, OCR_APPSTARTING, OCR_WAIT, OCR_CROSS, OCR_UP, OCR_SIZENWSE, OCR_SIZENESW, OCR_SIZEWE, OCR_SIZENS,
    OCR_SIZEALL, OCR_NO, OCR_HELP,
];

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
/// #c95a12 centre), hotspot at its centre. Windows draws it on the cursor plane at the real pointer,
/// so it cannot lag behind the mouse the way a webview/canvas-drawn dot does.
unsafe fn make_dot_cursor() -> HICON {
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
            // 4x4 supersampled premultiplied BGRA: ORD (#c95a12 = 201,90,18) to r=3.2, white to r=5, as in index.html's dot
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
    let mut ok = 0;
    for id in CURSORS {
        let h = make_dot_cursor();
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
    }
    ok > 0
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
    if n > 0 {
        if let Ok(mut edges) = INPUT.lock() {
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
    if let Ok(mut edges) = INPUT.lock() {
        for (edge, point) in edges.drain(..) {
            state.extend([f64::from(edge), f64::from(point.x), f64::from(point.y)]);
        }
    }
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
            return;
        }
        HOTKEY_OK.store(true, SeqCst);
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

fn main() {
    // Keep the webview painting at full rate while the overlay is never focused.
    if std::env::var_os("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS").is_none() {
        std::env::set_var(
            "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
            "--disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-features=CalculateNativeWinOcclusion",
        );
    }
    // Safe default: normal pointer visible beside Punch. `--replace` opts in to replacing it.
    let replace = std::env::args().any(|a| a == "--replace");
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
        .invoke_handler(tauri::generate_handler![tick, note])
        .setup(move |app| {
            let (_, _, l, t, w, h, _) = unsafe { read_cursor() };
            let win = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Monkey Cursor Test")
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
                .build()?;
            win.set_position(PhysicalPosition::new(l, t))?;
            win.set_size(PhysicalSize::new(w as u32, h as u32))?;
            win.set_ignore_cursor_events(true)?;
            win.show()?;
            // tauri returns its own pointer-wrapper HWND; both are a single pointer-sized handle.
            let raw: *mut c_void = unsafe { std::mem::transmute(win.hwnd()?) };
            OVERLAY_HWND.store(raw as isize, SeqCst);
            log(&format!("overlay shown on monitor ({l},{t},{w},{h}) click-through; replace={replace}"));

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
            std::thread::spawn(hotkey_thread);
            std::thread::spawn(session_thread);

            let handle = app.handle().clone();
            std::thread::spawn(move || poll_loop(handle, replace));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Monkey Cursor Test");

    app.run(|_app, event| match event {
        RunEvent::ExitRequested { .. } | RunEvent::Exit => {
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
    if !replace {
        log("safe default: normal pointer stays visible beside Punch (use --replace to hide it)");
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
            // A stuck webview or a stuck poll loop therefore both stop the heartbeat.
            let js_clock = ptr::read_volatile(hb.add(common::OFF_JS_CLOCK) as *const u64);
            let js_stamp = ptr::read_volatile(hb.add(common::OFF_JS_STAMP) as *const u64);
            if js_clock != last_js_clock && now.saturating_sub(js_stamp) < 500 {
                last_js_clock = js_clock;
                ptr::write_volatile(hb.add(common::OFF_TICK) as *mut u64, now);
            }

            // Re-raise the overlay above any topmost window that appeared later (menus, Start,
            // Task Manager on top), so the pointer marker never disappears behind it.
            let hwnd = OVERLAY_HWND.load(SeqCst) as HWND;
            if !hwnd.is_null() && last_top.elapsed() >= Duration::from_millis(250) {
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

            if !REPLACING.load(SeqCst) {
                if !FALLBACK.load(SeqCst) {
                    if ready && watcher_alive && hotkey_ok && !revoked && raw_ok {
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
            std::thread::sleep(Duration::from_millis(8));
        }
    }
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}
