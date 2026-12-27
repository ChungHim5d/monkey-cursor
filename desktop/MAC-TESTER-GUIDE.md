# Monkey Cursor on Mac: tester guide (1.2.3 test build)

This is an unsigned test build. It is not signed or notarised by Apple, so macOS will warn
the first time. Punch sits beside your normal arrow; the arrow is never hidden or replaced.

## Open the app (unsigned)

1. Quit any older Monkey Cursor. Download `Monkey-Cursor-1.2.3-universal.dmg`, open it and
   drag **Monkey Cursor** to Applications.
2. Double-click it. macOS blocks it; click **Done**. Then open **System Settings → Privacy &
   Security**, scroll down to the message about Monkey Cursor, click **Open Anyway** and
   confirm (your password may be asked).
3. A small Punch face appears in the menu bar. There is no Dock icon.

Quit from the menu, or with the shortcut shown next to Quit
(**Control + Option + Shift + M** or **Control + Command + Shift + M**).

## Six hand tests

1. **Lag:** move fast, then slowly, then stop until he sleeps. Is following smooth? In
   Activity Monitor note the CPU % of monkey-cursor, the "Web Content" process and
   WindowServer while moving and while he sleeps.
2. **Clicks:** left, right and middle click on buttons and menus next to Punch. The app under
   him gets the click, and Punch taps.
3. **Scroll:** two-finger scroll up and down, with a flick so it glides. One smooth climb or
   slide, ending a moment after the page stops.
4. **Volume:** volume up, down and mute keys, and the menu bar slider. He reacts each way.
5. **Drag:** hold the left button and drag. He takes the dragging pose and lets go on release.
6. **Quit:** with another app in front, try both shortcuts and the menu. No permission should
   be asked for anywhere.

Also send your Mac model and macOS version, and `~/Library/Logs/MonkeyCursor.log`
(Finder → Go → Go to Folder). It holds start, stop, error and frames-per-second lines only:
no mouse positions or personal details.

Not in this build: settings window, loading animation, start at login, update install.
