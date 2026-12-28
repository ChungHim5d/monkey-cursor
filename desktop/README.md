# Monkey Cursor for Windows

Windows build of the desktop app. The overlay embeds the repo's `index.html`
and draws Punch in a transparent, always-on-top, click-through window covering the
monitor under the mouse. Parts 1-2 add the tray icon and menu (Pause/Resume,
Settings…, Quit), volume, scrolling, loading and left-button drag reactions. Part 3A
adds the settings window (My pointer, Size, Walks, Volume reactions). Step C pointer
replacement, the watcher and the shortcut are unchanged.

## Code layout

`desktop/app/src/main.rs` and `desktop/watcher/src/main.rs` are small cross-platform entry
points. All Windows code for each is in its own `windows.rs` selected by one
`#[cfg(target_os = "windows")]`; `mac.rs` in each holds the Mac work (see below). Windows crates are `[target.'cfg(windows)'.dependencies]`.

## Build (needs Rust, MSVC Build Tools and the WebView2 runtime)

    cd desktop
    cargo build --release

Binaries: `desktop/target/release/monkey-cursor.exe` and `mc-watch.exe` beside it.
Rebuild after `index.html` changes (it is embedded at compile time).

Do not hand out these binaries: they hold this PC's folder paths. Use `release.py` (below).
After a dependency or toolchain change run `python tests/make_licences.py`.

## Run

Double-click `monkey-cursor.exe` (or run it from a terminal). A normal double-click
now starts in **Red dot** mode (the saved default), with all the same safety checks as
`--replace`: the normal arrow is replaced (in memory, never saved) only after the separate
watcher has started, Ctrl+Alt+Shift+M has registered and passive Windows Raw Input mouse
observation is working. The watcher restores the pointer on Quit, the shortcut, crash,
freeze or a process-tree kill. If any safety check fails, Punch stays beside the visible
normal pointer. **Ctrl+Alt+Shift+M** quits; `taskkill /IM monkey-cursor.exe` (no `/F`)
also quits normally.

`--replace` still forces Red dot for tests and `--fallback` forces the safe
beside-pointer mode (normal pointer always visible, Punch 36 x 10 screen pixels to its
right and below) regardless of the saved setting. Clicks pass through to the app
underneath in both modes. Button presses are read only through Raw Input (WM_INPUT, input-sink), never
through a hook or sampling, so a frozen Punch does not slow down or block real clicks.
Only Windows' arrow and its two busy pointers are replaced; the text I-beam, link hand, resize,
move, precision cross and "not allowed" pointers stay Windows' own.
While replacing, the arrow is the red-dot system cursor (white ring, #c95a12
centre) drawn by Windows at the real mouse position: its centre is the exact click point
for left, right, middle, double-click and drag, moving or still, on every monitor/scale.
It cannot lag, stays visible while Punch sleeps, and is drawn above topmost windows.
Safe mode uses the standard Windows pointer. A click lands at the Windows pointer,
and the desktop burst appears at that location. Punch starts the tap wherever he is
and keeps chasing the current pointer. Chase rate is 30 during a tap or while a
button is held, and 11 otherwise. He holds the contact pose until release. A new
click immediately restarts the tap.

Saving settings: `%APPDATA%\MonkeyCursor\settings.txt`, one `key=value` per line.
Tests override the path with the `MC_SETTINGS` environment variable so the owner's real
saved settings are never read or changed. A missing or damaged file falls back to the
defaults (Red dot, Medium, all three walks on, Volume reactions on) and never crashes.

## Tray icon and menu (part 1)

Punch's face sits in the notification area near the clock (in the hidden icons
overflow on Windows 11 until you drag it out). Clicking it opens the menu, in the
order approved in `docs/app-design.html`: **Pause**, **Settings…**, separator,
**Quit** with the Ctrl+Alt+Shift+M hint. While paused the icon is grey with his eyes
shut and the first item reads **Resume**.

- **Pause:** restores your normal pointer (in `--replace` mode) and hides Punch; the
  tray icon and this program stay running. While paused his animation loop and click
  handling stop completely: clicks and movement made while paused are ignored and never
  replay. It keeps the normal pointer even during a later freeze, because nothing is
  hidden while paused.
- **Resume:** shows Punch again, starting fresh from the current pointer position. In
  `--replace` mode the normal pointer is hidden
  again only after the same safety checks as startup (watcher alive, shortcut
  registered, Raw Input working, not revoked by the watcher after a freeze, and the
  animation drawing fresh frames). If the watcher revoked earlier, Punch stays beside
  the normal pointer instead.
- **Settings…:** opens the approved Settings window (see below). Only one settings
  window can be open; choosing Settings… again brings the same window forward. Closing it
  does not quit Punch. The Quit shortcut hint is hidden from the menu while another
  program owns Ctrl+Alt+Shift+M.
- **Quit:** restores your normal pointer, removes the tray icon, closes Monkey Cursor
  and lets the watcher exit. If Windows refuses the restore, the watcher keeps trying
  after exit, as with a crash.

## Settings window (part 3, part A)

On a short screen the window shrinks to the work area and the settings scroll under the title bar.
The window is a second Tauri window, built from the approved `docs/app-design.html`
design in light and dark (it follows Windows; `MC_THEME=light|dark` forces a look for
screenshots). Top to bottom it has **My pointer** (Red dot default, or My normal pointer),
**Size** (Small 70%, Medium default, Large 140%), **Walks** (Hug, Drag, Carry; all on by
default; if all are off he hugs) and **Volume reactions** (on by default). **Start with the computer** (off by default). See "Use my normal
pointer when…" below.

- Every change applies at once and is saved immediately; there is no Save button.
- **My pointer → My normal pointer** restores the normal pointer at once; Punch stays
  beside it with no red dot. **Red dot** hides the pointer again only after the same
  safety checks as startup pass. If the watcher revoked after a freeze, Punch stays beside
  the normal pointer and the window says "Restart Monkey Cursor to use the red dot again."
- Size scales Punch around his click point, so clicks stay exact at 70%, 100% and 140%.
- Punch and clicks work normally over the settings window: the overlay stays click-through,
  Punch follows and taps, and real clicks reach the controls underneath.
- Missing or damaged settings files use defaults and never crash.

Automated settings evidence (own temporary settings files, real clicks, on-screen checks,
screenshots `reports/settings-app-light.png` and `reports/settings-app-dark.png`):

    python tests/settings_test.py all

## Automated evidence

    python tests/desktop_test.py all

Moves the real mouse briefly; pointer replacement is only active during the checks that
pass `--replace`, a few seconds each. Writes `reports/desktop-evidence.log` and per-run app
logs `reports/desktop-run-*.log`. It restores the normal pointer and stops its processes on exit.

## Tray icon artwork

`desktop/app/icons/tray-running.rgba` (full colour) and `tray-paused.rgba` (grey, eyes
shut) are 32x32 RGBA renders of the approved `#a-small` and `#a-paused` symbols in
`docs/app-design.html`, made by `python tests/make_tray_icons.py`. Re-run that script if
the approved symbols change; `tests/tray_test.py icons` checks they still match.

## Automated tray evidence

    python tests/tray_test.py all

Drives the real tray popup menu with synthetic mouse clicks; writes
`reports/tray-evidence.log` and restores the pointer and stops its processes on exit.

## Volume reactions (part 2, volume only)

Punch listens passively to the default Windows output device through Windows Core Audio
endpoint change notifications. It reacts to real system volume up, down and mute changes
from the keyboard's volume keys, the Windows volume slider or flyout, or any other app
that changes the system volume. It never hooks or blocks keys, never calls any volume or
mute setter, and never moves or changes the Windows volume bar.

The three approved animations from `index.html` are reused unchanged: volume up calls
"OOH OOH AAAH!" with each word bigger, volume down "ooh ooh aah…" with each word smaller,
mute covers his mouth with both hands. Unmuting on its own has no approved animation and
stays quiet.

A held key or rapid repeated changes make one reaction. Punch holds the last word
with his mouth open and finishes about 0.3 seconds after the changes stop. A sustained
change in direction switches the words within the same reaction. Mute takes over
immediately. Punch keeps chasing the pointer, showing the words while moving. When
the pointer stops during the reaction, he sits and finishes. A mute while moving can
show when he stops within two seconds.

There is no reaction at app start. Pause cancels the reaction and ignores further
changes until Resume.

Automated volume evidence (changes the real system volume briefly and restores it):

    python tests/volume_test.py all

Writes `reports/volume-evidence.log`.

## Scrolling reactions (part 2, scrolling only)

Punch watches vertical mouse wheel input passively through the same Windows Raw Input
that already observes buttons (RIDEV_INPUTSINK). Every wheel turn is forwarded to the
approved vine animation in `index.html` through its own `startScroll`, so the approved
art and timing are unchanged. Nothing is hooked, blocked, delayed or sent to another
window: scrolling still goes straight to the app under the pointer. Sideways wheel
(HWHEEL) is ignored.

- Continuous wheel or touchpad scrolling is one continuous climb or slide: the page keeps
  `pet.scroll` under its 0.5-second hang instead of restarting the animation per step.
- Reversing direction switches at once (climb up vs slide down with open mouth) without
  first returning to the ground.
- About 0.5 s after the last scroll he comes back down to the toy and picks it up. A click
  brings him back immediately.
- While he scrolls he still follows the pointer; the ground and vine move instead.
- While paused nothing reacts or queues up, an active scroll is cancelled, and Resume
  starts fresh.

Automated scrolling evidence (uses synthetic wheel input, takes on-screen screenshots into
`reports/scroll-*.png` and leaves no settings changed):

    python tests/scroll_test.py all

Writes `reports/scroll-evidence.log`.

## Drag reaction (left-button drags)

Owner rule: react to ANY left-button drag (the earlier confirmed-file-drag-only rule was
cancelled). Punch watches the same passive Raw Input buttons and the pointer position, plus
a passive button-up sample used only to notice a missed release; nothing is hooked or
intercepted, and the real drag/drop is never blocked, delayed or changed.

- Starts only while the left button is held and the pointer has moved more than about 12
  physical px from where it was pressed. Normal clicks and double-clicks never trigger it.
- Uses the approved file-drag pose: one hand on the red dot, the other dragging the toy.
  No file is drawn (the file element stays hidden). He stays near the dot at chase speed 30
  while the button is held.
- Right and middle clicks during a drag do not reach Punch, so the pose stays.
- On release the pose ends and he picks the toy back up. If the release edge is missed,
  Windows' button-up state is noticed and he lets go within a couple of frames.
- Nothing happens while paused; Pause cancels the pose and Resume starts fresh.

Automated evidence (real OLE file/text drags, window move, slider, clicks, pose pixels):

    python tests/drag_test.py all

Writes `reports/drag-evidence.log` and screenshots `reports/drag-live-*.png`.
The tests compile `tests/ole_drag_helper.cs` with the built-in .NET Framework csc.

## Loading reaction (part 2, loading only)

Punch checks the cursor Windows reports about every 50 ms. It recognises the standard
busy cursor (IDC_WAIT) and working-in-background cursor (IDC_APPSTARTING), including when
Windows draws the red dot for them. The check is read-only.

- Starts after about 0.3 s of observed busy-pointer samples, so a quick flash does not
  flicker the ring on and off.
- Then runs one continuous loading reaction (the approved ring with the orange arc, Punch
  jogging inside it with the toy on his back) until the busy pointer ends and for at least
  1 s. Brief arrow blips fall within a 150 ms grace period. The reaction keeps going past
  8 s while busy remains.
- He still follows the pointer; clicks still land immediately and exactly; scrolling still
  works and returns to the wheel afterwards.
- While paused nothing reacts or queues up; a reaction in progress is cancelled, and
  Resume starts fresh after the busy pointer has stayed about 0.3 s again.

Apps can use a custom cursor or give busy feedback without changing the cursor.
Coverage for those cases is unverified.

Automated loading evidence uses both standard cursor shapes, Windows launch feedback
and checks of the rendered ring on screen.

    python tests/loading_test.py all

Writes `reports/loading-evidence.log`.

## Use my normal pointer when…

`rules_thread` in `app/src/windows.rs` looks every 200 ms; a match behaves like the tray's
Pause, and Punch returns 1 s after all matches end. No swap happens while a mouse button is
held, and a signal that cannot be read changes nothing. Switches: presenting
(PowerPoint slide show or Windows presentation mode), chosen apps, battery saver, typing
(keyboard Raw Input, header only, registered only while the switch is on).

Left out, no dependable Windows signal: full-screen video, full-screen games, screen sharing, screen recording.

No Mac support. The mouse wheel is not forwarded to the page.

## Show Punch in screenshots and recordings

`apply_captures` in `app/src/windows.rs` sets `SetWindowDisplayAffinity` on the overlay only:
`WDA_EXCLUDEFROMCAPTURE` when off, `WDA_NONE` when on. It runs when the overlay is created and
when the switch moves. Below build 19041 it is never called. Saved as `show.captures`; the old
`when.shot` line is ignored.

## Update check

Settings ends with **Monkey Cursor** and the real version, **Check for updates** and
**Check for updates when Monkey Cursor starts** (on by default, saved as `update.auto`).
Check for updates shows **Checking…**, then **You have the newest version.**, or
**Version X is available.** with **Download**, which opens the release page, or
**Could not check. Try again later.** At startup, when the switch is on, Punch asks GitHub
for the latest release of `ChungHim5d/monkey-cursor` (change `RELEASES_API` and
`RELEASES_PAGE` in `windows.rs` if the repository differs). Only a newer version shows a
dialog: **Download** opens the release page, **Later** closes it.

## Installer (current user, no administrator prompt)

`python desktop/release.py` builds the programs without private paths, checks them
(`tests/check_paths.py`) and runs NSIS. It writes
`target/release/Monkey-Cursor-Setup-1.2.0.exe`, which installs to
`%LOCALAPPDATA%\Programs\Monkey Cursor`. Settings → **Start with the computer** (off by default) adds
this user's Run entry. Uninstalling closes Punch, restores the pointer and removes that entry;
saved settings in `%APPDATA%\MonkeyCursor` are kept.

## Mac test build (1.2.19)

Mac code: `app/src/mac.rs` (windows, native following, mouse, volume, menu, settings),
`app/src/mac_pointer.rs` (red dot and its safety) and `app/src/mac.js` (page side).

- Punch's 640x560 see-through window is moved by a timer at the screen's refresh rate.
- **Red dot** (off by default) hides the system cursor, using the private
  `SetsCursorInBackground` switch, and draws the dot, or a copy of macOS's current cursor,
  in a tiny click-through window at the mouse.
- The switch is on only while hiding or showing: left on, our window's arrow replaces the I-beam.
- Pause, Quit and failures show the cursor again; after a failure the dot is retried within 8 s.
- macOS does not let anyone hide its cursor over the Dock: there the normal pointer shows and
  the dot returns on leaving.
- After a crash or force quit macOS shows the cursor; a frozen app is killed by a second copy of the program (`--watch`).
- **Show Punch in screenshots and recordings** off sets `sharingType` to None on Punch's window
  and on the red dot pointer window (macOS draws the dot as a window; Windows' dot is the
  system cursor). Both stay visible on screen. On again restores ReadOnly at once, including
  pointer windows made later and every copied cursor shape. Only this app's windows are
  affected; it keeps pictures tidy and is not a security or privacy feature. Verified only
  with `screencapture -x`; other capture tools and recordings are not verified.
- While the Settings window is open Punch's overlay is hidden so he does not cover the sheet
  controls; the Settings page shows its own live preview. Closing Settings brings him back.
- **Start with the computer** writes `~/Library/LaunchAgents/com.monkeycursor.app.plist`;
  **Check for updates when Monkey Cursor starts** asks GitHub once at startup and shows a
  Download / Later dialog when a newer release exists.
- **Use my normal pointer when…**: a matching rule shows the normal pointer and pauses Punch
  (red dot off, overlay hidden; the tray icon shows paused). It resumes about 1 s after all
  rules end, never while a mouse button is held. Manual Pause is kept: if Pause was chosen,
  Punch stays paused after the rule ends until Resume. Uncertain readings change nothing.
  - **Presenting** (on): Keynote or PowerPoint has an on-screen window covering a whole
    display (its slide show). Full-screen editing of the same app also matches. Uses only the
    window list; the Keynote/PowerPoint case is not verified on this build.
  - **Using apps I choose**: the front app's `.app` name matches a chosen bundle; running apps
    come from `NSWorkspace`, and Browse picks `.app` bundles.
  - **Low Power Mode** (on): `NSProcessInfo.isLowPowerModeEnabled` (macOS 12 and newer).
  - **Typing** is left out on Mac: noticing keys in other apps needs Input Monitoring or
    Accessibility permission, which this build does not ask for. Keystrokes are never read.

Build (needs a Mac with Rust; one universal DMG, ad-hoc signing only):

    sh desktop/mac-release.sh

The `mac-test` branch builds it and tests it on GitHub's Intel and Apple-chip runners
(`.github/workflows/mac-test.yml`, `tests/mac_app_test.sh`).
