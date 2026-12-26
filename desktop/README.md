# Monkey Cursor: Step C Windows test

Small test of the desktop idea on Windows. The overlay embeds the repo's `index.html`
and draws Punch in a transparent, always-on-top, click-through window covering the
monitor under the mouse.

## Build (needs Rust, MSVC Build Tools and the WebView2 runtime; already on this PC)

    cd desktop
    cargo build --release

Binaries: `desktop/target/release/monkey-cursor-test.exe` and `mc-watch.exe` beside it.
Rebuild after `index.html` changes (it is embedded at compile time).

## Run

Double-click `monkey-cursor-test.exe` (or run it from a terminal).

**Default (safe):** the normal pointer stays visible and Punch follows just beside it
(right and down by about 36 x 10 screen pixels) so the arrow is never lost. Clicks pass
through to the app underneath. **Ctrl+Alt+Shift+M** quits; `taskkill /IM monkey-cursor-test.exe`
(no `/F`) also quits normally.

**Pointer replacement (opt-in):** `monkey-cursor-test.exe --replace`.
Only then is the normal arrow replaced (in memory, never saved), and only after
the separate watcher has started, Ctrl+Alt+Shift+M has registered and passive Windows Raw
Input mouse observation is working; if any of them fails Punch stays beside the visible
arrow. Button presses are read only through Raw Input (WM_INPUT, input-sink), never
through a hook or sampling, so a frozen Punch does not slow down or block real clicks.
While replacing, the pointer itself is the red-dot system cursor (white ring, #c95a12
centre) drawn by Windows at the real mouse position: its centre is the exact click point
for left, right, middle, double-click and drag, moving or still, on every monitor/scale.
It cannot lag, stays visible while Punch sleeps, and is drawn above topmost windows.
Safe mode uses the standard Windows pointer. A click lands at the Windows pointer,
and the desktop burst appears at that location. Punch starts the tap wherever he is
and keeps chasing the current pointer. Chase rate is 30 during a tap or while a
button is held, and 11 otherwise. He holds the contact pose until release. A new
click immediately restarts the tap.

`--fallback` is accepted too and means the safe default.

## Owner checks still to do by hand

1. Double-click `monkey-cursor-test.exe`: the normal arrow stays visible; Punch follows
   beside it. Click a button in another app: the click lands. Press Ctrl+Alt+Shift+M to quit.
2. Run `monkey-cursor-test.exe --replace`: the arrow disappears and Punch is the pointer.
   Press Ctrl+Alt+Shift+M: the normal arrow is back at once.
3. With `--replace` running, open Task Manager, find *Monkey Cursor Test* (or
   `monkey-cursor-test.exe`), right-click **End task** (and once also try **End task** on the
   app group / `taskkill /PID <punch> /T /F` in a terminal). Time until the normal arrow is
   back: must be 2 s or less. The separate `mc-watch.exe` survives the process-tree kill,
   restores the arrow and then exits by itself.
4. Freeze check with `--replace`: in **Resource Monitor** (search "Resource Monitor" in
   Start), CPU tab, right-click `monkey-cursor-test.exe` and choose **Suspend Process**
   (Windows 11 Task Manager has no Suspend item). Within about 2 s the arrow must come
   back while Punch is still listed. Choose **Resume Process**: Punch stays beside the
   normal arrow and does not hide it again. Quit with Ctrl+Alt+Shift+M.
5. Sign-out / sign-in check (do it when no work is open; NOT VERIFIED until the owner
   records it): with `--replace` running, sign out, sign back in, confirm the normal
   pointer is back. A simulated session-end message is tested automatically, not a real sign-out.
6. Until checks 3 and 5 are verified by the owner, leave pointer replacement off (the
   default) and treat it as a trial.

## Automated evidence

    python tests/desktop_test.py all

Moves the real mouse briefly; pointer replacement is only active during the checks that
pass `--replace`, a few seconds each. Writes `reports/desktop-evidence.log` and per-run app
logs `reports/desktop-run-*.log`. It restores the normal pointer and stops its processes on exit.

## What this test does not do

No tray icon, settings, sound or volume reactions, scrolling, loading detection, file-drag
detection or Mac support. The mouse wheel is not forwarded in this test.
