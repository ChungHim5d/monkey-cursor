// macOS watchdog: restores the normal arrow after Punch quits, crashes, freezes or is force
// quit. Started by Punch as `mc-watch --watch <punch-pid>`. It only ever puts the standard
// arrow back (NSCursor.arrowCursor); it never hides or replaces the pointer itself.
use std::ffi::c_char;
use std::ffi::c_void;
use std::ptr;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

use core_foundation::base::TCFType;
use core_foundation::boolean::CFBoolean;
use core_foundation::string::CFString;
use objc2_app_kit::NSCursor;

#[path = "../../common.rs"]
mod common;

const SHM_NAME: &str = "/monkey-cursor-hb-v1"; // must match app/src/mac.rs
const O_RDWR: i32 = 2;
const PROT_READ: i32 = 1;
const PROT_WRITE: i32 = 2;
const MAP_SHARED: i32 = 1;
const RTLD_DEFAULT: *mut c_void = -2isize as *mut c_void;
const RTLD_LAZY: i32 = 1;

extern "C" {
    fn shm_open(name: *const c_char, oflag: i32, mode: u32) -> i32;
    fn mmap(addr: *mut c_void, len: usize, prot: i32, flags: i32, fd: i32, off: i64) -> *mut c_void;
    fn ftruncate(fd: i32, len: i64) -> i32;
    fn close(fd: i32) -> i32;
    fn kill(pid: i32, sig: i32) -> i32;
    fn dlsym(handle: *mut c_void, symbol: *const c_char) -> *mut c_void;
    fn dlopen(path: *const c_char, mode: i32) -> *mut c_void;
}

static START: OnceLock<Instant> = OnceLock::new();

fn now_ms() -> u64 {
    START.get_or_init(Instant::now).elapsed().as_millis() as u64
}

fn log_line(msg: &str) {
    if let Ok(path) = std::env::var("MC_LOG") {
        use std::io::Write;
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "[watcher] {msg}");
        }
    }
}

type DefaultConnFn = unsafe extern "C" fn() -> u32;
type SetPropFn = unsafe extern "C" fn(u32, u32, *const c_void, *const c_void) -> i32;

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

/// Raw AppKit calls, null-checked so a missing cursor (for example no window server) never
/// panics; the watcher simply retries.
unsafe fn arrow_ptr() -> *mut NSCursor {
    objc2::msg_send![objc2::class!(NSCursor), arrowCursor]
}
unsafe fn system_cursor_ptr() -> *mut NSCursor {
    objc2::msg_send![objc2::class!(NSCursor), currentSystemCursor]
}

/// Puts the normal arrow back. True once macOS reports the arrow is the current cursor.
fn restore() -> bool {
    let _ = allow_background_cursor();
    let arrow = unsafe { arrow_ptr() };
    if arrow.is_null() {
        return false;
    }
    unsafe {
        let _: () = objc2::msg_send![arrow, set];
    }
    for _ in 0..15 {
        std::thread::sleep(Duration::from_millis(20));
        let same = unsafe {
            let cur = system_cursor_ptr();
            cur == arrow || (!cur.is_null() && objc2::msg_send![cur, isEqual: arrow])
        };
        if same {
            return true;
        }
    }
    false
}

pub fn run() {
    let _ = START.set(Instant::now());
    let args: Vec<String> = std::env::args().collect();
    let pid: i32 = args
        .iter()
        .position(|a| a == "--watch" || a == "--pid")
        .and_then(|i| args.get(i + 1))
        .and_then(|s| s.parse().ok())
        .unwrap_or(0);
    if pid == 0 {
        log_line("missing --watch <pid>");
        return;
    }
    unsafe {
        let name = std::ffi::CString::new(SHM_NAME).unwrap();
        let fd = shm_open(name.as_ptr(), O_RDWR, 0);
        if fd < 0 {
            log_line("shared memory not found");
            return;
        }
        let _ = ftruncate(fd, common::HB_SIZE as i64);
        let p = mmap(ptr::null_mut(), common::HB_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        close(fd);
        if p as isize == -1 {
            log_line("cannot map heartbeat");
            return;
        }
        let base = p as *mut u8;
        let read_u32 = |off| ptr::read_volatile(base.add(off) as *const u32);
        let read_u64 = |off| ptr::read_volatile(base.add(off) as *const u64);
        let write_u64 = |off, v| ptr::write_volatile(base.add(off) as *mut u64, v);
        let mut revoked = false;
        let mut announced = false;
        log_line(&format!("ready, watching pid {pid}"));
        loop {
            write_u64(common::OFF_WATCH_TICK, now_ms());
            if read_u64(common::OFF_WATCH_PID) != std::process::id() as u64 {
                write_u64(common::OFF_WATCH_PID, std::process::id() as u64);
            }
            let active = read_u32(common::OFF_ACTIVE) != 0;
            let dead = kill(pid, 0) != 0;
            if dead {
                if active {
                    let mut n = 0;
                    while !restore() {
                        n += 1;
                        std::thread::sleep(Duration::from_millis(common::WATCH_POLL_MS.into()));
                        if n % 40 == 0 {
                            log_line(&format!("restore failing for punch pid {pid}, retrying"));
                        }
                    }
                    ptr::write_volatile(base.add(common::OFF_ACTIVE) as *mut u32, 0);
                    log_line(&format!("punch pid {pid} exited with pointer replaced; restored at tick {}", now_ms()));
                } else {
                    log_line(&format!("punch pid {pid} exited; pointer was not replaced"));
                }
                break;
            }
            if active {
                let tick = read_u64(common::OFF_TICK);
                let age = now_ms().saturating_sub(tick);
                let stalled = age > common::STALL_MS;
                if stalled && !revoked {
                    revoked = true;
                    ptr::write_volatile(base.add(common::OFF_REVOKE) as *mut u32, 1);
                    log_line(&format!("heartbeat stalled {age} ms; revoke set, restoring at tick {}", now_ms()));
                }
                if stalled || revoked {
                    let ok = restore();
                    if ok && !announced {
                        announced = true;
                        log_line(&format!("restored at tick {}", now_ms()));
                    }
                    if !ok && announced {
                        announced = false;
                        log_line("restore failed, retrying");
                    }
                }
            }
            std::thread::sleep(Duration::from_millis(common::WATCH_POLL_MS.into()));
        }
    }
}
