// Entry point shared by all platforms. Every Windows-specific line lives in windows.rs;
// other platforms get a small placeholder that does nothing and never hides the normal pointer.
#![cfg_attr(all(not(debug_assertions), target_os = "windows"), windows_subsystem = "windows")]

#[cfg(target_os = "windows")]
#[path = "windows.rs"]
mod platform;

#[cfg(not(target_os = "windows"))]
#[path = "mac.rs"]
mod platform;

fn main() {
    platform::run();
}
