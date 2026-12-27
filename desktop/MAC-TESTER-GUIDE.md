# Monkey Cursor on Mac: tester guide (1.2.1 test build)

This is an unsigned test build. It is not signed or notarised by Apple, so macOS will warn
the first time. Aim: check Punch on your Mac and make sure your normal arrow always comes back.

## Open the app (unsigned)

1. Download `Monkey-Cursor-1.2.1-universal.dmg` from the GitHub Actions run (Artifacts).
   Open it and drag **Monkey Cursor** to Applications.
2. In Applications, double-click **Monkey Cursor**. macOS blocks it; click **Done**.
   Then open **System Settings → Privacy & Security**, scroll down to the message about
   Monkey Cursor, click **Open Anyway**, and confirm (your password may be asked).
   Command line alternative: `xattr -dr com.apple.quarantine "/Applications/Monkey Cursor.app"`
3. A small Punch face appears in the menu bar. There is no Dock icon and no window to close.
4. **Quit** at any time from the Punch menu. Shortcut: **Control + Option + Shift + M**.

## Six checks

1. **Every display:** move the mouse over each monitor (including one at a different
   scale, if you have one). Punch appears beside the arrow on each screen, never on only one.
2. **Clicks pass through:** with Punch beside the arrow, click buttons, text fields, menus
   and window controls. The app underneath gets the click; nothing is blocked or delayed.
3. **Left, right and middle taps:** left click (Punch taps with the left-side hand), right
   click (right-side hand, no browser-style menu from Punch) and middle click (toy's paw).
4. **Try red dot:** menu → **Try red dot**. The arrow becomes the red dot (white ring, orange
   centre) and Punch follows it. **After 60 seconds the normal arrow must come back by
   itself** and Punch stays beside it. Repeat once; also try moving the mouse fast.
5. **Menu bar:** the menu shows **Try red dot**, **Pause** / **Resume**, **Quit** and the
   version (**Monkey Cursor 1.2.1**). Pause hides Punch and shows the normal arrow; Resume
   brings him back. Try red dot works again after Resume.
6. **No permissions:** open System Settings → Privacy & Security (Accessibility, Input
   Monitoring, Screen Recording). Monkey Cursor should not be listed or need any of them.

## Pointer restoration (most important)

The normal arrow must always return. Check all of these:

- Menu → **Quit**, or **Control + Option + Shift + M**: arrow is back at once.
- While the red dot is showing (within 60 s), press **Command + Option + Esc** → Force Quit
  **monkey-cursor** (or `kill -9` its process). Within about 2 seconds the arrow must return
  by itself (the separate `mc-watch` process does this).
- While the red dot is showing, open Activity Monitor and **Force Quit `mc-watch`**. Punch
  notices, restores the arrow himself and stays beside it.
- If the arrow ever stays missing: wait 60 s, then run `killall mc-watch` and
  `killall monkey-cursor`; macOS also restores the arrow on log out / restart. Please note
  the exact steps and send the log (below).

Punch never hides the arrow and draws a separate dot. If macOS refuses the red dot, Punch
stays beside the normal arrow and the menu is unchanged.

## What to send back

- Which checks passed or failed, macOS version, Mac model (Apple silicon or Intel).
- Log: `~/Library/Logs/MonkeyCursor.log` (Finder → Go → Go to Folder). It holds start, stop
  and error messages only: no mouse positions or personal details.

Not finished / not verified yet on a real Mac: scrolling, volume, loading, drag poses,
settings window, start at login, auto-update install. The GitHub Mac runner only proves the
build and the automated self-test; a person must try it on a real Mac.
