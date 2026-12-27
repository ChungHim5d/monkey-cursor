# Monkey Cursor

A cartoon baby macaque, inspired by Punch of Ichikawa City Zoo, who becomes your mouse pointer and takes his plush orangutan everywhere.

![Punch walking, tapping and climbing](docs/demo.gif)

## Install (Windows)

1. Download `Monkey-Cursor-Setup-0.1.0.exe` from the Releases page and run it.
2. It installs for your account only, with no administrator prompt.

**Windows warning:** the installer is not code-signed, so Windows may say "Windows protected your PC". Click **More info**, then **Run anyway**, only if you got the file from this project's Releases page.

To remove it, use Windows Settings → Apps → Installed apps → Monkey Cursor → Uninstall. Your saved choices in `%APPDATA%\MonkeyCursor` are kept.

## Use

- **Pause:** click Punch's face near the clock (it may be under the ^ arrow) and choose **Pause**. **Resume** brings him back.
- **Quit:** the same menu, **Quit**.
- **Emergency shortcut:** **Ctrl + Alt + Shift + M** quits and brings your normal pointer back.
- **Settings:** pointer, size, walks, volume reactions, and **Start with the computer** (off by default).

## Known issues

- Windows only. There is no Mac app yet.
- After fast mouse movement, Punch may not sit before a volume reaction ends.
- A single volume-down after volume-up can show the last word briefly.
- Scrolling during a volume reaction can leave the "OOH" words over the vine until they fade.
- Mute while moving, and touchpad scrolling, are not verified.
- Apps with their own busy pointer may not start the loading ring.

## Try it in a browser

Open `index.html`. There is nothing to install or build.

## Credits and licences

Inspired by the Cat cursor concept by @bitan_builds. All code and art made from scratch.

This is a fan tribute. It is not connected to, or endorsed by, Ichikawa City Zoo.

MIT licence, see [LICENSE](LICENSE). What the Windows app ships, with licences: [docs/LICENCES.md](docs/LICENCES.md).

## Check it

    pip install playwright pillow
    playwright install chromium
    python tests/check.py

It tests mouse, touch and file dragging, then draws every pose to `docs/poses.png`. Building the desktop app: [desktop/README.md](desktop/README.md).
