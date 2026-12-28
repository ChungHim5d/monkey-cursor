# Monkey Cursor on Mac: tester guide (1.2.19 test build)

This is an unsigned test build. It is not signed or notarised by Apple, so macOS will warn
the first time. You start with your normal pointer; the red dot is a choice in Settings.

## Open the app (unsigned)

1. Quit any older Monkey Cursor. Download `Monkey-Cursor-1.2.19-universal.dmg`, open it and
   drag **Monkey Cursor** to Applications.
2. Double-click it. macOS blocks it; click **Done**. Then open **System Settings → Privacy &
   Security**, scroll down to the message about Monkey Cursor, click **Open Anyway** and
   confirm (your password may be asked).
3. A small Punch face appears in the menu bar: **Pause**, **Settings…**, **Quit**.

**If your pointer ever goes missing:** press **Control + Command + Shift + M** (quits Punch),
or Force Quit **monkey-cursor** with Command + Option + Esc. macOS then shows the pointer.

## Hand tests

1. **Red dot:** Settings → Pointer → **Red dot**. One pointer only, its centre clicking
   exactly where you aim.
2. **Shapes:** hover over text, a link and a window edge. The usual Mac shape shows and
   clicks land at the same spot.
3. **Smoothness:** move fast and slowly. No shaking; say if the dot or Punch stutters.
4. **Switching:** work across apps, full screen, Mission Control, lock and unlock. Never two
   pointers and never none. Over the Dock the normal pointer may show (macOS insists); the dot
   comes back by itself when you leave it.
5. **Way out:** with the red dot on, try Pause, Quit, the shortcut and Force Quit. The normal
   pointer comes straight back each time.
6. **Settings:** pointer, size, walks, volume reactions, theme, start with the computer,
   screenshots and updates take effect and stay after reopening. Punch's overlay hides while
   the Settings window is open so he does not cover its controls; the page previews him instead.
7. **Screenshots off:** Settings → turn off **Show Punch in screenshots and recordings**. Take a
   screenshot (try Cmd+Shift+3 and Cmd+Shift+5). Punch and the red dot should be missing from
   the picture but both still on screen; turn it back on and both should return. This only
   keeps pictures tidy, not a security feature. Screen recordings were not tested; say if
   they differ.
8. **Use my normal pointer when…:** open Settings → **Using apps I choose**, pick a running app
   from "Open now" or browse for a `.app`. Bring that app to the front: the normal pointer
   should show and Punch pause; switch to another app: the red dot and Punch should return
   after about a second. In a Keynote or PowerPoint slide show the same should happen
   automatically (not tested on this build). Turn on Low Power Mode in System Settings →
   Battery: Punch should pause with the normal pointer and resume when it is turned off.
   Typing is not offered on Mac.

Send your Mac model, macOS version and `~/Library/Logs/MonkeyCursor.log` (Finder → Go → Go to
Folder). It holds start, stop, error, frame rate and pointer shape lines: no mouse positions
or personal details.

Not in this build: pausing for certain apps, loading animation, update install. Start with
the computer adds a Login Item for you; check that Punch opens at your next login.
