# Monkey Cursor: Windows app (Step D parts 1-3A)

Windows build of the desktop app. The overlay embeds the repo's `index.html`
and draws Punch in a transparent, always-on-top, click-through window covering the
monitor under the mouse. Parts 1-2 add the tray icon and menu (Pause/Resume,
Settings…, Quit), volume, scrolling, loading and left-button drag reactions. Part 3A
adds the settings window (My pointer, Size, Walks, Volume reactions). Step C pointer
replacement, the watcher and the shortcut are unchanged.

## Code layout

`desktop/app/src/main.rs` and `desktop/watcher/src/main.rs` are small cross-platform entry
points. All Windows code for each is in its own `windows.rs` selected by one
`#[cfg(target_os = "windows")]`; `mac.rs` in each is a Step E placeholder that does
nothing and never hides the pointer. Windows crates are `[target.'cfg(windows)'.dependencies]`.

## Build (needs Rust, MSVC Build Tools and the WebView2 runtime; already on this PC)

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

### Part 1 owner checks by hand

1. Run `monkey-cursor.exe --replace`. Find Punch's face in the tray (open the
   hidden icons chevron if needed). Click it: the menu shows Pause, Settings… and Quit
   with Ctrl+Alt+Shift+M.
2. Click **Pause**: the normal arrow returns at once, Punch disappears, and the tray
   icon turns grey with shut eyes. Click it again: the menu now starts with Resume.
3. Click **Resume**: the red-dot pointer and Punch return. Click a button in another
   app: the click lands.
4. Click the icon and choose **Settings…**: the Settings window opens (see the checks
   below); Punch keeps working.
5. Click the icon and choose **Quit**: the normal pointer is back, Punch and the tray
   icon are gone.
6. Repeat with no `--replace` (safe default): Pause hides Punch and keeps the normal
   arrow; Resume brings him back beside the arrow.
7. Pause, then press Ctrl+Alt+Shift+M: the app still quits. Crash, freeze in Resource
   Monitor and sign-out still restore the pointer exactly as in Step C.

## Settings window (part 3, part A)

On a short screen the window shrinks to the work area and the settings scroll under the title bar.
The window is a second Tauri window, built from the approved `docs/app-design.html`
design in light and dark (it follows Windows; `MC_THEME=light|dark` forces a look for
screenshots). Top to bottom it has **My pointer** (Red dot default, or My normal pointer),
**Size** (Small 70%, Medium default, Large 140%), **Walks** (Hug, Drag, Carry; all on by
default; if all are off he hugs) and **Volume reactions** (on by default). **Start with the computer** (off by default). The
"Use my normal pointer when…" switches (part B)
are left out.

- Every change applies at once and is saved immediately; there is no Save button.
- **My pointer → My normal pointer** restores the normal pointer at once; Punch stays
  beside it with no red dot. **Red dot** hides the pointer again only after the same
  safety checks as startup pass. If the watcher revoked after a freeze, Punch stays beside
  the normal pointer and the window says "Restart Monkey Cursor to use the red dot again."
- Size scales Punch around his click point, so clicks stay exact at 70%, 100% and 140%.
- Punch and clicks work normally over the settings window: the overlay stays click-through,
  Punch follows and taps, and real clicks reach the controls underneath.
- Missing or damaged settings files use defaults and never crash.

### Part 3A owner checks by hand

1. Double-click `monkey-cursor.exe` straight from Explorer (no shortcut flags): the
   red dot pointer replaces the arrow and Punch follows it; the tray icon is there.
2. Tray → **Settings…**: the Settings window appears in your Windows light or dark look.
   Click **Settings…** again: no second window appears.
3. Pick **My normal pointer**: your normal arrow is back immediately and Punch follows
   beside it. Pick **Red dot**: the red dot returns immediately.
4. Pick **Small**, **Medium**, **Large**: Punch grows/shrinks at once and clicks still land
   exactly where the dot is.
5. Turn **Drag** and **Carry** off and walk slowly: he hugs the toy. Turn all three off:
   he still hugs. Turn **Volume reactions** off, press a volume key: no call-out; turn it
   on: calls return.
6. Close the Settings window with its ✕: Punch keeps running. Reopen Settings: your
   choices are still selected. Quit from the tray: the normal pointer is back.
7. Start another app that uses Ctrl+Alt+Shift+M, then open the tray menu: the Quit entry
   shows no shortcut hint, and Punch stays beside the normal pointer because the shortcut
   check fails.

### Try this round (about 3 minutes)

1. Double-click `monkey-cursor.exe`. Hover a text box, a web link and a window edge: you
   see Windows' I-beam, hand and resize arrows. On plain space you see the red dot.
2. Settings → **Large**. Walk, shake, scroll and drag left and right: nothing is cut off.
3. Resource Monitor → CPU → right-click `monkey-cursor.exe` → **Suspend Process**, wait
   2 s (normal arrow returns), then **Resume Process**. Open Settings: it says
   "Restart Monkey Cursor to use the red dot again." Quit and start it again: the dot is back.

Automated settings evidence (own temporary settings files, real clicks, on-screen checks,
screenshots `reports/settings-app-light.png` and `reports/settings-app-dark.png`):

    python tests/settings_test.py all

## Owner checks still to do by hand

1. Double-click `monkey-cursor.exe`: the normal arrow stays visible; Punch follows
   beside it. Click a button in another app: the click lands. Press Ctrl+Alt+Shift+M to quit.
2. Run `monkey-cursor.exe --replace`: the arrow disappears and Punch is the pointer.
   Press Ctrl+Alt+Shift+M: the normal arrow is back at once.
3. With `--replace` running, open Task Manager, find *Monkey Cursor* (or
   `monkey-cursor.exe`), right-click **End task** (and once also try **End task** on the
   app group / `taskkill /PID <punch> /T /F` in a terminal). Time until the normal arrow is
   back: must be 2 s or less. The separate `mc-watch.exe` survives the process-tree kill,
   restores the arrow and then exits by itself.
4. Freeze check with `--replace`: in **Resource Monitor** (search "Resource Monitor" in
   Start), CPU tab, right-click `monkey-cursor.exe` and choose **Suspend Process**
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

### Part 2 owner checks by hand

1. Run `monkey-cursor.exe --replace`. Hold down the keyboard's volume-up key for
   about a second: Punch should react once (the "OOH OOH AAAH!" call) and finish shortly
   after you let go, not restart for every step. Hold volume-down the same way ("ooh ooh
   aah…").
2. Press the mute key: he covers his mouth. Press it again to unmute: no animation. Check
   the Windows volume slider and taskbar volume flyout still move normally while he
   reacts.
3. Drag the Windows taskbar volume slider with the mouse: the same reactions follow your
   changes (one reaction while dragging), without the slider lagging or jumping.
4. Click a button in another app during a reaction: the click lands immediately.
5. Pause from the tray, change the volume several times, then Resume: no reaction happens
   while paused or on Resume; the next volume change reacts normally. Quit from the tray
   and confirm the normal pointer is back.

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

### Part 2 owner checks by hand

1. Run `monkey-cursor.exe --replace`. Open a long page (browser or document), put
   the mouse over it and roll the wheel slowly then continuously: the page scrolls
   normally and immediately, while Punch climbs the vine in one continuous climb. Check
   the page does not stutter or miss wheel steps.
2. While still scrolling, roll the wheel the other way: he switches to sliding down at
   once, still on the vine, without dropping to the ground first. Move the mouse while
   scrolling: he and the vine stay at the pointer.
3. Stop scrolling: he stays for about half a second, then comes down and picks the toy up
   again. Scroll again and left-click: the click lands where it should and he drops the
   vine back to the toy at once.
4. Tilt the wheel sideways (or swipe sideways on a touchpad): nothing happens in Punch.
5. Pause from the tray, scroll several times, then Resume: no reaction while paused or on
   Resume; the next scroll reacts normally.
6. Check a touchpad (if available): two-finger scrolling should behave like the wheel.
   Touchpad scrolling has not been verified on this PC.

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

### Part 2 owner checks by hand

1. Run `monkey-cursor.exe --replace`. Drag a file from Desktop/Explorer to a folder
   (test copies only): the file lands where you drop it, while Punch shows the drag pose
   (hand on the dot, toy dragged along, no file drawn).
2. Drag to select text, drag a window by its title bar and drag a slider: each works
   normally; Punch shows the same drag pose while the left button is held and lets go on
   release.
3. Click and double-click things: the click tap works as before and the drag pose never
   appears.
4. Pause while not dragging, try dragging: nothing happens in Punch. Resume: drags work
   again.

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

### Part 2 owner checks by hand

1. Run `monkey-cursor.exe`. Open an app that shows Windows' standard spinner or
   working-in-background pointer. After about 0.3 s of that feedback, the loading ring
   should appear with Punch jogging inside it and the toy on his back. Repeat with
   `--replace` to try the red dot.
2. Let it run for several seconds: the ring and jog stay continuous and do not restart.
   Move the mouse: Punch follows the pointer. Click a button in another app and scroll a
   page: both work immediately; he returns to the wheel afterwards.
3. When the busy pointer ends, the loading reaction finishes shortly after (never less
   than 1 s in total). A quick busy flash under 0.3 s should do nothing.
4. Pause from the tray while busy: the ring stops and the normal pointer returns; Resume
   while still busy starts loading again after about 0.3 s. Quit restores the pointer.
Automated loading evidence uses both standard cursor shapes, Windows launch feedback
and checks of the rendered ring on screen.

    python tests/loading_test.py all

Writes `reports/loading-evidence.log`.

## What this build does not do yet

No "Use my normal pointer when…" switches (part 3 part B),
no Mac
support. The mouse wheel is not forwarded to the page.

## Update check

At startup Punch asks GitHub for the latest release of `ChungHim5d/monkey-cursor` (change
`RELEASES_API` and `RELEASES_PAGE` in `windows.rs` if the repository differs). Only a newer
version shows a dialog: **Download** opens the release page, **Later** closes it.

## Installer (current user, no administrator prompt)

`python desktop/release.py` builds the programs without private paths, checks them
(`tests/check_paths.py`) and runs NSIS. It writes
`target/release/Monkey-Cursor-Setup-1.0.0.exe`, which installs to
`%LOCALAPPDATA%\Programs\Monkey Cursor`. Settings → **Start with the computer** (off by default) adds
this user's Run entry. Uninstalling closes Punch, restores the pointer and removes that entry;
saved settings in `%APPDATA%\MonkeyCursor` are kept.
