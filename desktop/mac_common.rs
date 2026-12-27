// Shared by the Mac app (app/src/mac.rs) and the watcher (watcher/src/mac.rs).

pub const SHM_NAME: &str = "/monkey-cursor-hb-v1";

/// Milliseconds on a system-wide clock, so app and watcher can compare each other's stamps.
pub fn now_ms() -> u64 {
    let mut t = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_UPTIME_RAW, &mut t) };
    t.tv_sec as u64 * 1000 + t.tv_nsec as u64 / 1_000_000
}

/// Small log in ~/Library/Logs. Never pass pointer positions or anything personal.
pub fn log_line(who: &str, msg: &str) {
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
        let _ = writeln!(f, "[{who} {}] {msg}", now_ms());
    }
}
