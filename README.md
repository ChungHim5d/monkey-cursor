<p align="center">
  <img src="desktop/app/icons/128x128.png" width="96" height="96" alt="Monkey Cursor icon">
</p>

<h1 align="center">Monkey Cursor</h1>

<p align="center">
  A cartoon baby macaque who becomes your mouse pointer and takes his plush orangutan everywhere.<br>
  Made in memory of Punch.
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/badge/version-1.4.0-c95a12" alt="Version 1.4.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows-0078D6" alt="Platform: Windows">
  <img src="https://img.shields.io/badge/built%20with-Rust%20%2B%20Tauri%202-24C8DB" alt="Built with Rust and Tauri 2">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-3f7d3a" alt="Licence: MIT"></a>
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download for Windows</b></a> &nbsp;·&nbsp; <a href="../../releases/latest"><b>Download for Mac</b></a>
</p>

<p align="center">
  <img src="docs/demo.gif" width="500" alt="Punch walking, tapping, climbing a vine and dragging his toy">
</p>

## Acknowledgement and dedication

**The original idea is not mine.** It comes from **Cat cursor**, created by [@bitan_builds](https://x.com/bitan_builds), and all credit for the idea goes to him. If you like Punch, please visit and support his work: **[try Cat cursor](https://cat-cursor-xi.vercel.app)** and [follow him on X](https://x.com/bitan_builds).

I made Monkey Cursor for fun and to learn. The code and drawings here are my project's own, made from scratch.

**Most of all, it is here to remember Punch**, the beloved little monkey. I visited him once, and I still can't believe it was the only chance I would ever have. I hope everyone who loves him will keep him in their hearts, and that seeing him follow along each day, with his orangutan never far away, brings back a smile.

*This is an unofficial fan tribute. It is not connected to, or endorsed by, Ichikawa City Zoo or @bitan_builds.*

## What Punch does

![Eight of Punch's moves: dragging his toy, carrying it, running, tapping, climbing, loading, volume up and sleeping](docs/moves.gif)

| When you... | Punch... |
|---|---|
| Move the mouse | Follows, and hugs, drags or carries his toy |
| Move it fast | Runs, pulling the toy behind him |
| Shake it | Gets dizzy and falls onto his toy |
| Left-click or right-click | Taps the spot with his hand |
| Middle-click | Taps with the toy's paw |
| Hold the left button and drag | Holds on with one hand and brings the toy with the other |
| Scroll | Climbs up or slides down a vine |
| Change the volume | Calls "OOH OOH AAAH!", or covers his mouth on mute |
| Wait for Windows to load | Jogs inside the loading ring |
| Stop for a while | Sleeps on his toy, then yawns when you come back |

## Characters and styles

Open **Settings** to choose a character with the arrows on either side of the name:

- **Punch** is the default, in three styles: **Original**, **New**, and **Paper**. Punch has the Hug, Drag and Carry walks.
- **Pan & James** lets you change Pan's face, mouth, ears, eyes, hair, skin and fur. James himself stays the same. Pan has Won’t walk, Ride and Gallop walks.
- **Spider Monkey** lets you change the type, face, face colour, mouth, ears, eyes, eye colour, hair and fur. Spider Monkey has the Walk, Upright and Swing walks.

Each character keeps its own size, look and walk switches. **Surprise me** picks a random look for the current character, and **Back to default** resets it. All three follow the pointer and react to clicks, dragging, scrolling, volume and loading; the red dot is pink for Pan & James.

## Install

### Windows

1. Download `Monkey-Cursor-Setup-1.4.0.exe` from the [latest release](../../releases/latest).
2. Run it. It installs for your account only, with no administrator prompt.
3. Press **Start** in the welcome window.

**Windows may show "Windows protected your PC"**, because the installer is not code-signed. If you downloaded it from this project's Releases page, choose **More info**, then **Run anyway**.

**Requirements:** Windows 11 and the Microsoft WebView2 runtime, which Windows 11 already includes. Windows 10 has not been tested.

**To uninstall:** Windows Settings → Apps → Installed apps → Monkey Cursor → Uninstall. Your normal pointer comes back.

### Mac

1. Download `Monkey-Cursor-1.4.0-universal.dmg` from the [latest release](../../releases/latest). It covers both Intel and Apple-chip Macs.
2. Open the DMG and drag **Monkey Cursor** to Applications.
3. This build is not notarized by Apple. The first time you open it, macOS blocks it; go to **System Settings → Privacy & Security** and choose **Open Anyway**.

## Use

Click Punch's face near the clock to open his menu. If you can't see him, click the small **^** arrow first.

| To... | Do this |
|---|---|
| Get your normal pointer back for a while | Menu → **Pause**, then **Resume** |
| Change how he looks and behaves | Menu → **Settings…** |
| Close Monkey Cursor | Menu → **Quit** |
| Close it from the keyboard | **Ctrl + Alt + Shift + M** |

### Settings

<p align="center">
  <img src="docs/settings.png" width="500" alt="Monkey Cursor Settings: when to use the normal pointer, Light or Dark theme, screenshots, and updates with the version number">
</p>

| Setting | Choices |
|---|---|
| **Character** | **Punch** (Original, New or Paper), **Pan & James**, or **Spider Monkey** |
| **Pointer** | **Red dot:** your character replaces your arrow, and the dot marks where you click. **My normal pointer:** your arrow stays and your character follows beside it. |
| **Size** | Small, Medium or Large, kept separately for each character |
| **Walks** | Each character has its own walk switches |
| **Volume reactions** | On or off, in the Settings sheet behind the gear |
| **Start with the computer** | Off unless you turn it on, in the Settings sheet behind the gear |
| **Theme** | Light or Dark |
| **Show your character in screenshots and recordings** | On unless you turn it off. Off: you still see them, but they are left out of the picture |
| **Check for updates** | Shows the version number and whether a newer version exists. **Check for updates when Monkey Cursor starts** is on unless you turn it off |

### Use my normal pointer when…

While one of these applies, Punch takes a break just as with **Pause**. He comes back about a second after they all end. Your own **Pause** always wins.

| Switch | Starts as | What counts |
|---|---|---|
| **Presenting** | On | A PowerPoint slide show, or Windows presentation mode |
| **Using apps I choose** | None chosen | An app you picked is in front. Pick from the open apps or **Browse** |
| **On battery saver** | On | Windows battery saver is on |
| **Typing** | Off | You are pressing keys |

## Your pointer stays safe

- **Windows draws the red dot itself.** Its centre is the exact click point, even when Punch is still catching up.
- **Your clicks go straight through.** Punch only sits on top of the screen and never blocks the app underneath.
- **A second small program watches over your pointer.** If Monkey Cursor quits, crashes or freezes, it brings your normal pointer back.
- **Nothing is changed permanently.** Your Windows pointer settings are never overwritten.
- **Other pointers stay as they are**, such as the text, link and resize pointers.

## Privacy

- No account, adverts, analytics or tracking.
- Monkey Cursor notices mouse movement, buttons and scrolling only to animate Punch. It does not save or send them.
- For **Use my normal pointer when…** it checks which app is in front, whether that app fills the screen, and Windows' battery saver and presentation signals. It never reads window titles, the screen or web pages. Only the names of the apps you choose are saved.
- **Show your character in screenshots and recordings** off asks Windows to leave the character's own window out of captures. It is there to keep your pictures tidy. It is not a security or privacy feature: a camera, or software that reads the screen another way, can still see them.
- With **Typing** on, it notices that a key moved, never which one. With Typing off it does not listen to what you type in other apps.
- It makes one kind of request itself: at startup, it asks GitHub whether a newer version exists. It never downloads or installs an update by itself.
- Your settings are kept in `%APPDATA%\MonkeyCursor\settings.txt`. They stay there after you uninstall, and you can delete them.

## Known issues

- Punch may not sit down for a volume reaction if the mouse has just moved fast.
- Turning the volume down straight after turning it up can briefly show the last word.
- Scrolling during a volume reaction can leave the words on screen until they fade.
- Apps that use their own busy pointer may not start the loading ring.
- Touchpad scrolling, and muting while moving, have not been fully tested.
- Leaving Punch out of captures needs Windows 10 version 2004 or newer. Teams, Zoom and OBS have not been tested.
- The red dot is the Windows pointer, not part of Punch's window, so that switch does not affect it. Screenshots usually leave the pointer out; screen recordings usually include it.
- There are no switches for full-screen video, full-screen games, screen sharing or screen recording, because Windows gives no dependable sign of them. Use **Pause**, or add the app under **Using apps I choose**.
- Battery saver and Windows presentation mode have not been tested switched on.
- On Mac, the new characters use more CPU than Punch did in 1.3.0.

Found something else? [Open an issue](../../issues) and say what you were doing when it happened.

## For developers

**Try Punch without installing:** download this repository and open `index.html` in a browser.

**Build the Windows app** with Rust, the MSVC Build Tools, Python and [NSIS](https://nsis.sourceforge.io):

```powershell
python desktop/release.py    # builds the programs and the installer
```

**Check the drawing and movement:**

```powershell
pip install playwright pillow
playwright install chromium
python tests/check.py
```

| Path | Contains |
|---|---|
| `index.html` | Punch himself: all his art and movement, in one file |
| `desktop/app/` | The Windows app: overlay, tray menu, settings and welcome windows |
| `desktop/watcher/` | The small program that brings your pointer back |
| `desktop/installer.nsi` | Installer and uninstaller |
| `tests/` | Automated checks |
| `docs/` | Design, plan, pictures and licences |

More detail is in [`desktop/README.md`](desktop/README.md). Please read [`AGENTS.md`](AGENTS.md) before changing the design or the pointer code.

## Licence

[MIT](LICENSE) © 2026 Chung Him Au-Yeung. Licences for the third-party parts are listed in [`docs/LICENCES.md`](docs/LICENCES.md).
