# Monkey Cursor

A cartoon baby macaque, inspired by Punch of Ichikawa City Zoo, who becomes your mouse pointer and takes his plush orangutan everywhere.

Open `index.html` in a browser. There is nothing to install or build.

- Move: he walks, swapping between dragging, carrying and hugging the toy
- Click or tap: he slaps the spot
- Drag the file: one hand holds the file, the other drags the toy
- Leave him alone: he sits after about 2 seconds and sleeps after about 5

Next goal: a desktop app for Windows and Mac. See `AGENTS.md`.

## Check it

    pip install playwright pillow
    playwright install chromium
    python tests/check.py

It tests mouse, touch and file dragging, then draws every pose to `docs/poses.png`.
