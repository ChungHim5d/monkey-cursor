# PLAN

Goal: Punch, a cartoon monkey, replaces the mouse pointer on Windows and Mac.
Rules and approved design: `AGENTS.md`. Read it first.

## Stage 1, design: finalised
The owner said "design finalised" on 2026-12-26.
Any further design change is still made by the designer in `index.html`, one move at a time, and approved by the owner.

| # | Move | Happens when | Starting idea (not approved yet) | Status |
|---|---|---|---|---|
| 1 | Dizzy | the mouse is shaken fast | Approved design: he hugs the toy and spins three times fast, the toy drops flat behind his feet, he sways with spiral eyes (๑) and weak knees, plops onto his bottom, then falls onto the toy with little stars circling his head | APPROVED |
| 2 | Running | the mouse moves fast | Approved design: he runs low like an animal, back level, bounding from both legs onto his free hand, while his other hand drags the toy along the ground behind him | APPROVED |
| 3 | Waking up | the mouse moves after he slept | Approved design: he sits up half-asleep, yawns with both arms stretched right up beside his head, scratches his head, then turns to the toy, picks it up into a hug and stands | APPROVED |
| 4 | Right click | right mouse button | Approved design: he keeps hugging the toy and taps with the hand on the right side of the screen, reaching across in front of the toy. Left click uses the hand on the left side of the screen, with that arm behind the toy and the hand coming round its side. Both hands land exactly on the click point | APPROVED |
| 5 | Middle click | middle mouse button | Approved design: he takes the toy's wrist, lifts its arm and guides its paw onto the click point, then lowers it and lets go, while his other hand holds the toy. The toy's paw lands exactly on the click point | APPROVED |
| 6 | Scrolling | the wheel turns up or down | Approved design: he sets the toy down at the foot of a leafy vine through the click point. Scroll up: he climbs hand over hand. Scroll down: he hops up the vine, then slides down it with his mouth open. The toy sits below looking up at him. When scrolling stops he slides back down and picks it up into a hug | APPROVED |
| 7 | Loading | the computer is busy | Approved design: a loading ring, grey with an orange arc chasing round it, pops up through the click point. He jogs inside it like a hamster in a wheel, with the toy riding on his back and hugging him, until it is over | APPROVED |
| 8 | Volume up, volume down, mute | the volume changes or is muted | Approved design: he lays the toy flat on the ground behind him and sits in front of it. Up: he calls "OOH OOH AAAH!" in growing words. Down: "ooh ooh aah…" in shrinking words. Mute: he covers his mouth with both hands. Then he picks the toy up into a hug | APPROVED |

Status: TODO > ASK OWNER > DESIGNING > SHOW OWNER > APPROVED

### Steps for each move
1. Manager asks the owner how it should look and whether he has a photo of Punch doing it. Wait for the answer.
2. Designer builds that one move, with a button on the page to play it, since phones have no wheel or right click.
3. Designer adds the pose to `tests/check.py`, runs it, and checks `docs/poses.png` for clipping.
4. Manager shows the owner and waits. If he wants changes, go back to step 2.
5. Once he approves: set APPROVED here, add the move to the approved list in `AGENTS.md`, then start the next one.

### Already approved
Punch's soft-limbed body. Drag, carry and hug walks. Left-click tap. Sit. Sleep. Dragging a file. Dizzy. Running. Waking up. Right click. Middle click. Scrolling. Loading. Volume up, volume down and mute.

## Now: Stage 2, desktop app
UNLOCKED on 2026-12-26. Windows first, then Mac.
Punch himself is finished: reuse `update()` and `draw()` from `index.html` and do not redesign him.

| Step | What | Who | Can start when | Status |
|---|---|---|---|---|
| A | Technical plan | planner | now | APPROVED |
| B | How the app looks | designer | now, alongside A | TODO |
| C | Small Windows test | coder | owner approves A | UNLOCKED |
| D | Build the Windows app | coder | owner approves B and C | LOCKED |
| E | Mac version | coder | owner approves D | LOCKED |

Only Step C is open to the coder. B continues independently. Wait for the owner at each approval gate above.

### Step A: technical plan (no code)
Owner approved 2026-12-26. Final name **Monkey Cursor**. Sizes **small, medium and large**. Windows emergency quit **Ctrl+Alt+Shift+M**. Mac shortcut undecided.

1. Use [Tauri](https://v2.tauri.app/reference/javascript/api/namespacewindow/) for Step C only. Its system webview avoids bundling Chromium as [Electron](https://www.electronjs.org/docs/latest/api/browser-window/) does. Both offer transparent windows and click-through controls. Separate native apps would require two implementations. Actual package size, memory advantage and click-through behaviour remain unverified.
2. Aim for pointer replacement. Avoid persistent cursor scheme changes. Keep the normal pointer visible until the independent watcher is ready and the [global shortcut](https://learn.microsoft.com/en-us/windows/desktop/api/winuser/nf-winuser-registerhotkey) registers. If registration conflicts or reliable recovery cannot be demonstrated, show Punch beside the normal pointer. This fallback allows release. Report failed replacement checks explicitly. No shortcut guarantees recovery during a system freeze.
3. Plan passive mouse button and wheel events, system volume and mute changes, and recognised busy cursor shapes. Only animate confirmed file drags. Ignore ambiguous drags. Universal file identification, busy detection and Mac input permissions still need testing.
4. Keep the switch defaults below. Use foreground app identity for chosen apps, power status for battery saver and key activity without recording text for typing. Estimate games and video from full-screen state and app identity. Use available recording, sharing and presentation signals. These are best effort with manual Pause. [Windows capture exclusion](https://learn.microsoft.com/en-gb/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity) can omit the overlay in supported captures but cannot itself restore the local pointer. [Apple advises against relying on window sharing flags](https://developer.apple.com/documentation/appkit/nswindow/sharingtype-swift.enum/none). Universal detection and exclusion are not established.
5. Map the real pointer to `SPOT` using each display's origin and scale. Check app-hidden cursors separately from our own suppression. Avoid injection and input interception. Anti-cheat acceptance and reliable hidden-cursor detection across both platforms are not established.

### Step B: how the app looks (design only)
The designer makes one clickable mock-up, `docs/app-design.html`. It does not touch `index.html`.
Show it to the owner one part at a time and wait for approval of each:
1. **App icon:** Punch's face, still clear at 16 px.
2. **Tray icon and menu** (menu bar on Mac): Pause, Settings, Quit.
3. **Settings window:** his size, which walks he uses, volume reactions, start with the computer, and the switches below.
4. **Welcome screen:** first launch only. Shows how to pause and quit. On Mac it also asks for permissions.
5. **Pointer hints:** a tiny symbol beside his paw when the normal pointer would be a text line, link hand or resize arrow.

Style: minimal, clean, matching Punch's flat rounded look. Light and dark. Not copied from the cat cursor app.

### Switches: "Use my normal pointer when..."
| Switch | Default |
|---|---|
| Playing a full-screen game | OFF |
| Taking a screenshot or recording | OFF |
| Watching full-screen video | ON |
| Sharing the screen or presenting | ON |
| Using apps I choose | empty list |
| On battery saver | ON |
| Typing | OFF |

OFF means Punch stays visible. Always, with no switch:
- Normal pointer on Windows security prompts and the lock screen, and after a crash or freeze.
- Punch hides whenever a game or app hides the pointer itself.

### Step C: small Windows test
**CODE - Coder**. Windows Tauri test only. Put the app and watcher in `desktop/` and checks in `tests/`. Read `AGENTS.md` first. Reuse `index.html` and its unchanged `update()`, `draw()` and `SPOT`. Keep the Step B mock-up and approved art untouched. No full app, settings or Mac work.

Build a transparent, always-on-top, click-through overlay that follows the real mouse. Start with the normal pointer visible. A small separate watcher must detect both process exit and a stalled animation heartbeat, restore the pointer independently and prevent a resumed Punch from hiding it again without a fresh safety check.

Mandatory pass checks. Record observed results and mark missing evidence as untested.
1. Crash Punch and separately freeze it while its process remains alive. Verify the watcher restores the normal pointer in both cases. End Punch in Task Manager and time restoration. It must take **2 seconds or less**.
2. Verify the normal pointer returns after ordinary Quit, after **Ctrl+Alt+Shift+M** and after Windows sign-out and sign-in. Arrange the sign-out check with the owner to protect open work.
3. Click known targets through Punch. The underlying app must receive each click exactly where the paw points. Check changed display scaling, a second monitor, and crossing between differently scaled displays. Record scales and any offset.
4. Report measured memory and CPU use both idle and walking, including the watcher and associated webview processes. State the measurement method. No performance threshold was specified.
5. Run `python tests/check.py` and inspect `docs/poses.png` in all eight directions for clipping.

If recovery fails or is unverified, leave the normal pointer visible beside Punch and report the gap. A visible pointer alone does not prove restoration. Give the owner the test build path and simple steps to launch, click, quit, verify recovery and try the fallback if needed. **Stop for owner review.** D requires approval of both B and C. E requires approval of D.

#### Step C retry and independent recheck
1. **CODE - Coder**. In `tests/desktop_test.py`, reproduce the freeze delay against the current build. Compare target receipt times with Punch absent, running, suspended and resumed in default and `--replace` modes. Time repeated clicks from before dispatch, including during suspension before and after watcher recovery. Pass only if each reaches the target once and promptly, with no repeatable added delay over baseline.
2. In `desktop/app/src/main.rs`, remove the global low-level mouse hook in both modes. Try passive Windows Raw Input for button transitions. Preserve the ordered queue and bridge, logical button swaps, watcher and shortcut. Keep the normal pointer visible if observation fails. Do not fall back to sampled button levels or another blocking hook.
3. Independently repeat the timing and recovery checks on the same build. Verify quick and batched taps for all three buttons, swapped buttons and taps after resume. Distinguish synthetic input from physical mouse and touchpad evidence. Measure both rendered hands and the toy paw at contact without the marker. Reject missing canvas and separate 6 px hand and toy shifts. Check moving and settled contact across displays.
4. Refresh the report with the mandatory checks above, including walking resources, live scaling, Task Manager End task, actual shortcut and owner-coordinated sign-out/sign-in. Label summed working sets separately from private memory. Keep C open pending independent results and owner review.

## Log
One line per finished move: date, move, what was decided.
- 2026-12-26, body redesign: thin stick limbs replaced with soft, chubby ones in his body colour. Face, head, ears and toy unchanged.
- 2026-12-26, dizzy: three quick spins hugging the toy, toy drops behind him, sway, plop, then he falls onto it. Spiral eyes and stars. About 3.6 seconds. Limb shading also softened.
- 2026-12-26, running: low on all fours, pushing with both legs and one hand, the other hand dragging the toy. Starts above about 900 px/s and stops below 400. Never while holding a file.
- 2026-12-26, waking up: sits up, yawns with both arms raised high, scratches his head, picks up the toy. About 3.1 seconds. Plays when the mouse moves once he is fully asleep; a click or tap skips it.
- 2026-12-26, right click: the hand on the right side of the screen taps for right click, the one on the left side for left click. Left and right mean the sides of the screen, not his own. Clipping fixed in both: the left-click arm stays behind the toy, and his belly stays behind it on right click.
- 2026-12-26, middle click: added by the owner before scrolling. Punch holds the toy's wrist and guides its paw to the click point, so the toy never moves by itself.
- 2026-12-26, scrolling: he climbs or slides on a vine and stays on the pointer while the ground sinks away. The owner chose to let him leave the toy at the foot of the vine and fetch it when scrolling stops, about half a second after the last turn of the wheel. A click brings it straight back. Also fixed: tapping during the dizzy spin on a freshly opened page made the toy disappear.
- 2026-12-26, loading: he jogs in a loading ring with the toy on his back. A first version, rocking the toy with music notes, was rejected because the owner wanted a loading symbol. He still follows the pointer, clicks and scrolls while loading. A web page cannot tell when the computer is busy, so for now only the Loading button plays it, for 8 seconds.
- 2026-12-26, volume up, volume down and mute: added by the owner. In a first version the toy sat upright against his side; the owner wanted it lying completely flat, with no clipping. About 2.3 seconds each; a click interrupts it. A web page cannot read the system volume or reliably see the volume keys, so for now only the buttons play them, and the word size shows the direction, not the level.
