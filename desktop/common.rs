// Shared between the Punch overlay (app) and its watchdog (watcher), so both agree on
// the names, the shared-memory layout and the stall limit.
#![allow(dead_code)]

pub const HB_NAME: &str = "Local\\MonkeyCursorTest_HB_v1";
pub const REVOKE_NAME: &str = "Local\\MonkeyCursorTest_Revoke_v1";
pub const READY_NAME: &str = "Local\\MonkeyCursorTest_Ready_v1";
pub const SINGLE_NAME: &str = "Local\\MonkeyCursorTest_Instance_v1";

pub const HB_SIZE: usize = 64;
pub const OFF_ACTIVE: usize = 0; // u32: Punch has hidden the normal pointer
pub const OFF_TICK: usize = 8; // u64: heartbeat, written by Punch's poll thread once per new drawn frame
pub const OFF_WATCH_TICK: usize = 16; // u64: watcher's own liveness stamp
pub const OFF_WATCH_PID: usize = 24; // u64: real watcher process id
pub const OFF_JS_CLOCK: usize = 32; // f64 bits: animation clock reported by bridge.js
pub const OFF_JS_STAMP: usize = 40; // u64: when bridge.js last ran
pub const OFF_REVOKE: usize = 48; // u32 on macOS: watcher restored the pointer after a stall or crash

pub const STALL_MS: u64 = 1500; // no drawn frame for this long counts as frozen
pub const WATCH_POLL_MS: u32 = 50;
pub const WATCH_ALIVE_MS: u64 = 500; // watcher stamp older than this means it is gone
