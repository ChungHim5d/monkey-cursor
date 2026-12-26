// Independent watchdog. Punch starts it as `mc-watch.exe --spawn <punch-pid>`: that tiny
// launcher starts the real watcher as an orphaned process (its parent is the launcher,
// which exits at once), so ending Punch's process tree does not end the watcher.
//
// The real watcher (`--pid`) restores the normal Windows pointer when Punch exits (crash
// or Task Manager) or when Punch's animation heartbeat stalls (freeze). It sets a revoke
// event so a resumed Punch cannot hide the pointer again without a fresh start and
// handshake.
#![windows_subsystem = "windows"]

#[path = "../../common.rs"]
mod common;

use std::os::windows::process::CommandExt;
use std::ptr;
use windows_sys::Win32::Foundation::{CloseHandle, GetLastError, WAIT_OBJECT_0};
use windows_sys::Win32::System::Memory::{MapViewOfFile, OpenFileMappingW, UnmapViewOfFile, FILE_MAP_ALL_ACCESS};
use windows_sys::Win32::System::SystemInformation::GetTickCount64;
use windows_sys::Win32::System::Threading::{
    OpenEventW, OpenProcess, SetEvent, Sleep, WaitForSingleObject, CREATE_NEW_PROCESS_GROUP, DETACHED_PROCESS, EVENT_MODIFY_STATE,
    PROCESS_SYNCHRONIZE,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{SystemParametersInfoW, SPI_SETCURSORS};

fn log_line(msg: &str) {
    if let Ok(path) = std::env::var("MC_LOG") {
        use std::io::Write;
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "[watcher] {msg}");
        }
    }
}

/// Reloads the user's normal cursor set from the registry. True only if Windows reports success.
unsafe fn restore() -> bool {
    SystemParametersInfoW(SPI_SETCURSORS, 0, ptr::null_mut(), 0) != 0
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let pid: u32 = args
        .iter()
        .position(|a| a == "--pid" || a == "--spawn")
        .and_then(|i| args.get(i + 1))
        .and_then(|s| s.parse().ok())
        .unwrap_or(0);
    if pid == 0 {
        log_line("missing --pid");
        return;
    }
    if args.iter().any(|a| a == "--spawn") {
        // Start the real watcher detached, so it is not a child of Punch and survives a process-tree kill.
        match std::process::Command::new(std::env::current_exe().unwrap_or_default())
            .arg("--pid")
            .arg(pid.to_string())
            .creation_flags(CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS)
            .spawn()
        {
            Ok(_) => {}
            Err(e) => log_line(&format!("launcher could not start watcher: {e}")),
        }
        return;
    }
    unsafe {
        let w = |s: &str| s.encode_utf16().chain(std::iter::once(0)).collect::<Vec<u16>>();
        let (n_hb, n_rev, n_ready) = (w(common::HB_NAME), w(common::REVOKE_NAME), w(common::READY_NAME));
        let hb = OpenFileMappingW(FILE_MAP_ALL_ACCESS, 0, n_hb.as_ptr());
        let revoke = OpenEventW(EVENT_MODIFY_STATE, 0, n_rev.as_ptr());
        let ready = OpenEventW(EVENT_MODIFY_STATE, 0, n_ready.as_ptr());
        if hb.is_null() || revoke.is_null() || ready.is_null() {
            log_line(&format!("missing shared objects (err {})", GetLastError()));
            return;
        }
        let view = MapViewOfFile(hb, FILE_MAP_ALL_ACCESS, 0, 0, common::HB_SIZE);
        if view.Value.is_null() {
            log_line("cannot map heartbeat");
            return;
        }
        let base = view.Value as *const u8;
        let read_u32 = |off| ptr::read_volatile(base.add(off) as *const u32);
        let read_u64 = |off| ptr::read_volatile(base.add(off) as *const u64);
        let proc_handle = OpenProcess(PROCESS_SYNCHRONIZE, 0, pid);
        let rooted = |msg: &str| format!("{msg} at tick {}", GetTickCount64());
        let mut revoked = false;
        let mut restored = false;
        loop {
            ptr::write_volatile(base.add(common::OFF_WATCH_TICK) as *mut u64, GetTickCount64());
            if read_u64(common::OFF_WATCH_PID) != std::process::id() as u64 {
                ptr::write_volatile(base.add(common::OFF_WATCH_PID) as *mut u64, std::process::id() as u64);
                log_line(&format!("ready, watching pid {pid}"));
                SetEvent(ready);
            }
            let exited = proc_handle.is_null() || WaitForSingleObject(proc_handle, 0) == WAIT_OBJECT_0;
            if exited {
                if read_u32(common::OFF_ACTIVE) != 0 {
                    // Keep trying until Windows confirms the normal cursors are back.
                    let mut n = 0;
                    while !restore() {
                        n += 1;
                        Sleep(common::WATCH_POLL_MS);
                        if n % 40 == 0 {
                            log_line(&format!("restore failing (err {}) for punch pid {pid}, retrying", GetLastError()));
                        }
                    }
                    log_line(&rooted(&format!("punch pid {pid} exited with pointer hidden; restored")));
                } else {
                    log_line(&format!("punch pid {pid} exited; pointer was not hidden"));
                }
                break;
            }
            if read_u32(common::OFF_ACTIVE) != 0 {
                let tick = read_u64(common::OFF_TICK);
                let age = GetTickCount64().saturating_sub(tick);
                let stalled = age > common::STALL_MS;
                if stalled && !revoked {
                    revoked = true;
                    SetEvent(revoke);
                    log_line(&format!("heartbeat stalled {age} ms; revoke set, restoring at tick {}", GetTickCount64()));
                }
                if stalled || revoked {
                    // Keeps restoring until Punch drops active, so a resumed Punch cannot keep it hidden.
                    let ok = restore();
                    if ok && !restored {
                        log_line(&rooted("restored"));
                    }
                    if !ok && restored {
                        log_line(&format!("restore failed (err {})", GetLastError()));
                    }
                    restored = ok;
                }
            }
            Sleep(common::WATCH_POLL_MS);
        }
        UnmapViewOfFile(view);
        if !proc_handle.is_null() {
            CloseHandle(proc_handle);
        }
    }
}
