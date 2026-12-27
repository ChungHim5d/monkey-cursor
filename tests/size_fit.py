"""No move at any size may reach the edge of his canvas (it would be cut off). Usage: python tests/size_fit.py"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIRS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]

# Every frame's ink box is merged per move. He is far from the screen edges, so the words are not pushed inwards.
RUN = """([name, setup, each, frames]) => {
  const box = window.__box || (window.__box = {});
  Object.assign(pet, {x: 2000, y: 2000, vx: 0, vy: 0});
  goal.x = 2000; goal.y = 2000; goal.slow = false;
  eval(setup);
  for (let i = 0; i < frames; i++) {
    eval(each); update(1 / 60);
    if (i % 3) continue;
    draw();
    const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height;
    let [l, t, r, b] = box[name] || [w, h, 0, 0];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 8) {
      if (x < l) l = x; if (x + 1 > r) r = x + 1; if (y < t) t = y; if (y + 1 > b) b = y + 1;
    }
    box[name] = [l, t, r, b];
  }
}"""


def moves():
    reset = ("grab = null; got = false; stroll = 0; idle = 0; Object.assign(pet, {dizzy: 9, wake: 9, scroll: 9, voice: 9, load: 0, tap: 9, "
             "rest: 0, lay: 0, say: 0, high: 0, set: 0, vine: 0, slide: 0, daze: 0, running: false});")
    out = [("idle", "", "", 60)]
    for k, (dx, dy) in enumerate(DIRS):
        go = f"goal.x = pet.x + {dx} * 60; goal.y = pet.y + {dy} * 60;"
        for how in ("hug", "drag", "carry"):
            out.append((f"walk {how} {k}", f"__mcSettings({{walks: {{hug: {str(how == 'hug').lower()}, drag: {str(how == 'drag').lower()}, carry: {str(how == 'carry').lower()}}}}});", go, 90))
        out.append((f"run {k}", "", f"goal.x = pet.x + {dx} * 500; goal.y = pet.y + {dy} * 500;", 90))
        out.append((f"file drag {k}", "grab = [38, 20]; got = true;", f"goal.x = pet.x + {dx} * 30; goal.y = pet.y + {dy} * 30;", 120))
        out.append((f"file run {k}", "grab = [38, 20]; got = true;", f"goal.x = pet.x + {dx} * 300; goal.y = pet.y + {dy} * 300;", 60))
        out.append((f"loading walk {k}", "pet.load = 30;", go, 60))
    out += [("dizzy", "startDizzy();", "", 600), ("sleep and wake", "idle = 5;", "", 120), ("wake", "idle = 5; pet.rest = pet.lay = 1; pet.wake = 0;", "", 260),
            ("loading", "pet.load = 30;", "", 240), ("climb", "startScroll(1);", "if (i % 15 === 0) startScroll(1);", 260),
            ("slide", "startScroll(-1);", "if (i % 15 === 0) startScroll(-1);", 260), ("slide home", "startScroll(1);", "", 240)]
    out += [(f"tap {p}", f"startTap({p});", "", 40) for p in (-1, 0, 1)]
    out += [(f"voice {s}", f"startVoice({s});", "", 300) for s in (1, -1, 0)]
    return [(n, reset + s, e, f) for n, s, e, f in out]


def boxes(browser, url, size):
    """{move: [left, top, right, bottom]} of the ink in canvas pixels (DPR 1)."""
    page = browser.new_page(viewport={"width": 900, "height": 600})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "#film")
    page.wait_for_timeout(200)
    page.evaluate("s => __mcSettings({size: s})", size)
    for move in moves():
        page.evaluate(RUN, list(move))
    out = page.evaluate("window.__box")
    out_size[:] = page.evaluate("[cv.width, cv.height]")
    page.close()
    return out, errors


out_size = [0, 0]


def main():
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in ("small", "medium", "large"):
            found, errors = boxes(browser, (ROOT / "index.html").as_uri(), size)
            w, h = out_size
            cut = [k for k, (l, t, r, b) in found.items() if l <= 0 or t <= 0 or r >= w or b >= h]
            ok = ok and not cut and not errors and len(found) == len(moves())
            print(("PASS" if not cut and not errors else "FAIL") + f" {size}: {len(found)} moves, canvas {w}x{h}, cut off: {cut[:8]} errors: {errors[:2]}")
        browser.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
