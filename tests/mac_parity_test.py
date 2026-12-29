"""Focused Mac 1.4.0 integration checks that can run on this PC (headless pages only).

Usage: python tests/mac_parity_test.py
Covers the Mac page-side overlay (mac.js + bridge.js + the four shared engines) with a fake
Tauri tick, the shared Settings picker/dialog with the Mac initialization script extracted
from mac.rs, Mac-saved settings JSON opening, one dot and pink/orange burst, Spider Large
edge geometry, and Pan & James dragging in the 640x640 small window and the full-display
window. Log: reports/mac-parity-part1.log (MC_TEST_LOG).
"""
import ast, base64, io, json, os, re, sys, time
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "mac-parity-part1.log"))
LOG = Path(os.environ["MC_TEST_LOG"]); LOG.parent.mkdir(parents=True, exist_ok=True)
LOG.write_text("", encoding="utf-8")
PASS = 0; FAIL = 0

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f: f.write(line + "\n")

def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + " " + name + (": " + str(detail) if detail else ""))

SRC = ROOT / "desktop" / "app" / "src"
MAC_JS = (SRC / "mac.js").read_text(encoding="utf-8")
BRIDGE_JS = (SRC / "bridge.js").read_text(encoding="utf-8")
VARIANT_JS = (SRC / "punch_variants.js").read_text(encoding="utf-8")
PAN_JS = (SRC / "pan_james.js").read_text(encoding="utf-8")
SPIDER_JS = (SRC / "spider_monkey.js").read_text(encoding="utf-8")
MAC_RS = (SRC / "mac.rs").read_text(encoding="utf-8")
POINTER_RS = (SRC / "mac_pointer.rs").read_text(encoding="utf-8")

STUB = r"""
window.__mcSim = {x: 900, y: 600, edges: [], held: 0};
window.__mcCalls = [];
window.__TAURI__ = {core: {invoke: (cmd, args) => {
  if (cmd === 'tick') {
    const s = window.__mcSim, out = [s.x, s.y, 0, 0, 1, 1];
    for (const e of s.edges) out.push(e[0], e[1], e[2]);
    s.edges.length = 0;
    out.push(99, s.held, 0);
    return Promise.resolve(out);
  }
  window.__mcCalls.push([cmd, args || null]);
  if (window.__mcReject === cmd) return Promise.reject(new Error('rejected'));
  return Promise.resolve('');
}}};
"""
STUB_WIDE = STUB.replace("[s.x, s.y, 0, 0, 1, 1]", "[s.x, s.y - 16, 0, 0, 1, 1]").replace("out.push(e[0], e[1], e[2]);", "out.push(e[0], e[1], e[2] - 16);")

BASE = {
    "pointer": "normal", "size": "medium", "walks": {"drag": True, "carry": True, "hug": True},
    "volume": True, "autostart": False, "blocked": False, "when.battery": True, "when.present": True,
    "captures": True, "captures.note": "", "when.typing": False, "update.auto": True,
    "theme": "light", "version": "1.4.0", "apps": [],
    "character": "punch", "punchStyle": "original", "jamesLook": [0] * 7, "spiderLook": [0] * 9,
    "jamesSize": "medium", "spiderSize": "medium",
    "jamesWalks": {"lazy": True, "ride": True, "gallop": True},
    "spiderWalks": {"walk": True, "upright": True, "swing": True},
}

def merge(extra):
    s = json.loads(json.dumps(BASE))
    s.update(extra or {})
    return s

PAGE_CLICK = r"""
([kind, style, size]) => {
  const rect = cv.getBoundingClientRect();
  let lx, ly;
  if (kind === 'james') { lx = __mcPanJames.ANCHOR[0]; ly = __mcPanJames.ANCHOR[1]; }
  else if (kind === 'spider') { lx = 344; ly = 326; }
  else if (style === 'original') { lx = 254; ly = 226; }
  else if (size === 'large') { lx = 267; ly = 231; }
  else { lx = 157; ly = 131; }
  return {x: rect.left + lx, y: rect.top + ly, rect: [rect.left, rect.top, rect.right, rect.bottom],
    cw: cv.width, ch: cv.height, cssw: cv.style.width, cssh: cv.style.height,
    burst: window.__mcBurstPink === true, desktop: window.monkeyCursorDesktop === true};
}
"""

ANCHOR_PIXELS = r"""
([x, y, r]) => {
  const rect = cv.getBoundingClientRect(), k = cv.width / rect.width;
  const ctx = cv.getContext('2d');
  const cx = Math.round((x - rect.left) * k), cy = Math.round((y - rect.top) * k), rr = Math.ceil(r * k);
  const d = ctx.getImageData(Math.max(0, cx - rr), Math.max(0, cy - rr), rr * 2 + 1, rr * 2 + 1).data;
  let white = 0, centre = 0, alpha = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] > 30) alpha++;
    if (d[i + 3] > 180 && d[i] > 240 && d[i + 1] > 240 && d[i + 2] > 240) white++;
    if (d[i + 3] > 180 && ((Math.abs(d[i] - 201) <= 16 && Math.abs(d[i + 1] - 90) <= 16 && Math.abs(d[i + 2] - 18) <= 16) ||
        (Math.abs(d[i] - 234) <= 16 && Math.abs(d[i + 1] - 76) <= 16 && Math.abs(d[i + 2] - 134) <= 16))) centre++;
  }
  return {white, centre, alpha};
}
"""

BURST_PIXELS = r"""
() => {
  const b = [...document.querySelectorAll('canvas')].find(c => c !== cv);
  if (!b || b.style.display === 'none') return {shown: false, pink: 0, orange: 0};
  const d = b.getContext('2d').getImageData(0, 0, b.width, b.height).data;
  let pink = 0, orange = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] < 30) continue;
    if (d[i] > 180 && d[i + 1] < 130 && d[i + 2] > 80) pink++;
    if (d[i] > 150 && d[i + 1] >= 50 && d[i + 1] < 140 && d[i + 2] < 70) orange++;
  }
  return {shown: true, pink, orange};
}
"""

DRAG_DOG = r"""
() => {
  const j = __mcPanJames, s = j.S;
  const dx = (j.dog.x - j.pet.x) * s, dy = (j.dog.y - j.pet.y) * s;
  const ax = 254, ay = innerHeight - 350;
  const px = ax + dx, py = ay + dy;   // Mac click anchor plus the dog's offset from Pan
  const rect = cv.getBoundingClientRect(), k = cv.width / rect.width;
  const x0 = Math.max(0, Math.floor((px - 110 * s - rect.left) * k)), x1 = Math.min(cv.width, Math.ceil((px + 110 * s - rect.left) * k));
  const y0 = Math.max(0, Math.floor((py - 180 * s - rect.top) * k)), y1 = Math.min(cv.height, Math.ceil((py + 45 * s - rect.top) * k));
  let pix = 0, colour = 0;
  if (x1 > x0 && y1 > y0) {
    const d = cv.getContext('2d').getImageData(x0, y0, x1 - x0, y1 - y0).data;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 20) {
      pix++;
      const r = d[i], gg = d[i + 1], b = d[i + 2];
      if ((Math.abs(r - 61) <= 25 && Math.abs(gg - 101) <= 25 && Math.abs(b - 156) <= 25) ||
          (Math.abs(r - 207) <= 25 && Math.abs(gg - 227) <= 25 && Math.abs(b - 246) <= 25) ||
          (Math.abs(r - 234) <= 25 && Math.abs(gg - 76) <= 25 && Math.abs(b - 134) <= 25)) colour++;
    }
  }
  return {tug: !!j.tug, dog: [px, py], inside: px >= 0 && px <= innerWidth && py >= 0 && py <= innerHeight, pix, colour, S: s};
}
"""

EDGE_BOUNDS = r"""
() => {
  const rect = cv.getBoundingClientRect(), k = cv.width / rect.width;
  const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, n = 0;
  for (let y = 0; y < cv.height; y++) for (let x = 0; x < cv.width; x++) if (d[(y * cv.width + x) * 4 + 3] > 20) {
    const sx = rect.left + (x + .5) / k, sy = rect.top + (y + .5) / k;
    if (sx < x0) x0 = sx; if (sx > x1) x1 = sx; if (sy < y0) y0 = sy; if (sy > y1) y1 = sy; n++;
  }
  return {x0, y0, x1, y1, n, w: innerWidth, h: innerHeight};
}
"""

WIDE_DOG = r"""
() => {
  const j = __mcPanJames, s = j.S;
  const px = j.dog.x * s, py = j.dog.y * s;
  const rect = cv.getBoundingClientRect(), k = cv.width / rect.width;
  const x0 = Math.max(0, Math.floor((px - 110 * s - rect.left) * k)), x1 = Math.min(cv.width, Math.ceil((px + 110 * s - rect.left) * k));
  const y0 = Math.max(0, Math.floor((py - 180 * s - rect.top) * k)), y1 = Math.min(cv.height, Math.ceil((py + 45 * s - rect.top) * k));
  let pix = 0, colour = 0;
  if (x1 > x0 && y1 > y0) {
    const d = cv.getContext('2d').getImageData(x0, y0, x1 - x0, y1 - y0).data;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 20) {
      pix++;
      const r = d[i], gg = d[i + 1], b = d[i + 2];
      if ((Math.abs(r - 61) <= 25 && Math.abs(gg - 101) <= 25 && Math.abs(b - 156) <= 25) ||
          (Math.abs(r - 207) <= 25 && Math.abs(gg - 227) <= 25 && Math.abs(b - 246) <= 25) ||
          (Math.abs(r - 234) <= 25 && Math.abs(gg - 76) <= 25 && Math.abs(b - 134) <= 25)) colour++;
    }
  }
  return {tug: !!j.tug, dog: [px, py], inside: px >= 0 && px <= innerWidth && py >= 0 && py <= innerHeight, pix, colour,
    room: cv.width >= innerWidth && cv.height >= innerHeight, S: s};
}
"""

def load_mac_settings_script():
    m = re.search(r'let mut script = String::from\(\s*("(?:[^"\\]|\\.)*")\s*,?\s*\);', MAC_RS, re.S)
    if not m:
        return None
    # Rust and Python share escapes here; strip the Rust line continuations, then decode.
    raw = re.sub(r'\\\s*\r?\n\s*', '', m.group(1))
    return ast.literal_eval(raw)

def overlay_tests(pw):
    log("== Mac overlay page: mac.js + bridge.js + Punch variants + Pan & James + Spider ==")
    b = pw.chromium.launch()
    pg = b.new_page(viewport={"width": 640, "height": 640})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    pg.add_init_script(STUB)
    for js in (MAC_JS, BRIDGE_JS, VARIANT_JS, PAN_JS, SPIDER_JS):
        pg.add_init_script(js)
    pg.goto((ROOT / "index.html").as_uri())
    pg.wait_for_function("() => window.__mcMacDraw === true && window.__mcMacUpdate === true && window.__mcMacSettings === true")
    pg.wait_for_timeout(350)
    def set_settings(extra=None):
        pg.evaluate("s => window.__mcSettings(s)", merge(extra))
        pg.wait_for_timeout(320)
    def click_reset(x=900, y=600):
        pg.evaluate("([x, y]) => { const s = window.__mcSim; s.x = x; s.y = y; s.held = 0; }", [x, y])
        pg.wait_for_timeout(250)

    # desktop flag and anchor/geometry for every look
    cases = [
        ("Punch Original", {"character": "punch", "punchStyle": "original", "size": "medium"}, "punch", "original", "medium"),
        ("Punch New", {"character": "punch", "punchStyle": "new", "size": "medium"}, "punch", "new", "medium"),
        ("Punch Paper", {"character": "punch", "punchStyle": "paper", "size": "medium"}, "punch", "paper", "medium"),
        ("Punch New Large", {"character": "punch", "punchStyle": "new", "size": "large"}, "punch", "new", "large"),
        ("Pan & James", {"character": "james", "jamesSize": "medium"}, "james", "", "medium"),
        ("Spider Monkey", {"character": "spider", "spiderSize": "medium"}, "spider", "", "medium"),
    ]
    anchors = {}
    for name, extra, kind, style, size in cases:
        set_settings(extra)
        r = pg.evaluate(PAGE_CLICK, [kind, style, size])
        anchors[name] = r
        ok = (r["desktop"] and abs(r["x"] - 254) < 1 and abs(r["y"] - 290) < 1)
        check(f"{name}: click point pinned to window anchor (254,290), desktop one-dot mode", ok,
              f"click=({r['x']:.1f},{r['y']:.1f}) canvas={r['cssw']}x{r['cssh']} desktop={r['desktop']}")

    # one dot: no engine-drawn dot at the click point (desktop=true suppresses every own dot)
    for name, extra, kind, style, size in cases:
        set_settings(extra)
        r = pg.evaluate(PAGE_CLICK, [kind, style, size])
        dots = pg.evaluate(ANCHOR_PIXELS, [r["x"], r["y"], 6])
        check(f"{name}: no second dot at click point", dots["white"] == 0 and dots["centre"] == 0, dots)

    # persisted look/size/walk fields reach each engine
    set_settings({"character": "james", "jamesSize": "large", "jamesLook": [1, 2, 2, 2, 3, 2, 1],
                  "jamesWalks": {"lazy": False, "ride": True, "gallop": False}})
    r = pg.evaluate("""() => ({pick: Object.assign({}, __mcPanJames.pick), S: __mcPanJames.S,
        modes: __mcPanJames.walkModes})""")
    check("Pan & James saved look, size and walks applied on Mac",
          r["pick"] == {"Face": 1, "Mouth": 2, "Ears": 2, "Eyes": 2, "Hair": 3, "Skin": 2, "Fur": 1}
          and abs(r["S"] - 1.1 * 1.4) < 1e-3 and r["modes"] == ["ride"], r)
    set_settings({"character": "spider", "spiderSize": "small", "spiderLook": [1, 2, 3, 4, 2, 3, 5, 8, 2],
                  "spiderWalks": {"walk": True, "upright": False, "swing": False}})
    r = pg.evaluate("""() => ({pick: Object.assign({}, __mcSpider.pick), SZ: __mcSpider.SZ})""")
    check("Spider Monkey saved look and size applied on Mac",
          r["pick"] == {"Type": 1, "Face": 2, "Face colour": 3, "Mouth": 4, "Ears": 2, "Eyes": 3,
                        "Eye colour": 5, "Hair": 8, "Fur": 2} and abs(r["SZ"] - 1.3 * 0.7) < 1e-3, r)
    set_settings({"character": "james"})
    r = pg.evaluate("() => ({styles: __mcPanJames.walkModes, burst: window.__mcBurstPink})")
    check("switching back to Pan & James restores his controls", r["styles"] == ["lazy", "ride", "gallop"] and r["burst"], r)
    set_settings({"character": "punch", "punchStyle": "original"})
    r = pg.evaluate("() => ({cw: cv.width, ch: cv.height, burst: window.__mcBurstPink, w: cv.style.width})")
    check("switching back to Original Punch restores canvas geometry", r["cw"] == 640 * min(1, 3) or r["cw"] >= 640, r)

    # burst colour follows the active character (pink James, orange others)
    for name, extra, pink in [
        ("Punch Original", {"character": "punch", "punchStyle": "original"}, False),
        ("Pan & James", {"character": "james"}, True),
        ("Spider Monkey", {"character": "spider"}, False),
    ]:
        set_settings(extra)
        click_reset()
        pg.evaluate("() => { const s = window.__mcSim; s.edges.push([1, s.x, s.y], [-1, s.x, s.y]); }")
        pg.wait_for_timeout(120)
        got = pg.evaluate(BURST_PIXELS)
        good = got["shown"] and ((got["pink"] > 0 and got["orange"] == 0) if pink else (got["orange"] > 0 and got["pink"] == 0))
        check(f"{name}: one desktop burst in the right colour", good, got)

    # Pan & James drag: stationary James stays visible inside the Mac window for long drags in 4 directions
    set_settings({"character": "james", "jamesSize": "medium"})
    pg.evaluate("() => { window.__mcCalls.length = 0; }")
    drag_bad = []
    for label, dx, dy in [("left", -200, 0), ("right", 200, 0), ("up", 0, -200), ("down", 0, 200)]:
        jx, jy = 900, 600
        click_reset(jx, jy)
        pg.evaluate("([x, y]) => { const s = window.__mcSim; s.held = 1; s.edges.push([1, x, y]); }", [jx, jy])
        pg.wait_for_timeout(60)
        pg.evaluate("([x, y, h]) => { const s = window.__mcSim; s.x = x; s.y = y; s.held = h; }", [jx + dx, jy + dy, 1])
        pg.wait_for_timeout(220)
        r = pg.evaluate(DRAG_DOG)
        ok = r["tug"] and r["inside"] and r["colour"] >= 25 and r["pix"] >= 120
        if not ok: drag_bad.append((label, r))
        check(f"Pan & James drag {label} 200 px: stationary James visible and unclipped", ok, r)
        pg.evaluate("() => { const s = window.__mcSim; s.held = 0; s.edges.push([-1, s.x, s.y]); }")
        pg.wait_for_timeout(120)
    wh = pg.evaluate("() => window.__mcCalls.filter(c => c[0] === 'wide_drag' && c[1] && c[1].on === true)")
    check("small-window Pan & James drag asks for the wide drag view once per drag", len(wh) == 4, len(wh))

    # B: during a wide drag the hidden small page stops painting, keeps state and release, then resumes
    set_settings({"character": "james", "jamesSize": "medium"})
    pg.evaluate("""() => {
      window.__mcDrawCount = 0;
      const j = __mcPanJames;
      if (!j.__mcDrawWrapped) {
        const orig = j.draw;
        j.draw = function () { window.__mcDrawCount++; return orig.apply(this, arguments); };
        j.__mcDrawWrapped = true;
      }
      window.__mcCalls.length = 0;
      const s = window.__mcSim; s.x = 900; s.y = 600; s.held = 0; s.edges.length = 0;
    }""")
    pg.wait_for_timeout(200)
    pg.evaluate("() => { const s = window.__mcSim; s.held = 1; s.edges.push([1, s.x, s.y]); }")
    pg.wait_for_timeout(80)
    pg.evaluate("() => { const s = window.__mcSim; s.x = 980; s.y = 640; }")
    pg.wait_for_timeout(220)
    on_calls = pg.evaluate("() => window.__mcCalls.filter(c => c[0] === 'wide_drag' && c[1] && c[1].on === true).length")
    pg.evaluate("() => { window.__mcWideOverlay(true); window.__mcDrawCount = 0; }")
    pg.wait_for_timeout(200)
    hidden = pg.evaluate("""() => ({draws: window.__mcDrawCount, x: __mcPanJames.pet.x,
      tug: !!__mcPanJames.tug, hidden: document.documentElement.style.visibility})""")
    pg.evaluate("() => { const s = window.__mcSim; s.x = 1060; s.y = 660; }")
    pg.wait_for_timeout(200)
    moved = pg.evaluate("() => ({draws: window.__mcDrawCount, x: __mcPanJames.pet.x, y: __mcPanJames.pet.y})")
    pg.evaluate("() => { const s = window.__mcSim; s.held = 0; s.edges.push([-1, s.x, s.y]); }")
    pg.wait_for_timeout(220)
    released = pg.evaluate("""() => ({draws: window.__mcDrawCount, tug: !!__mcPanJames.tug,
      x: __mcPanJames.pet.x,
      off: window.__mcCalls.some(c => c[0] === 'wide_drag' && c[1] && c[1].on === false)})""")
    pg.evaluate("() => { window.__mcWideOverlay(false); window.__mcDrawCount = 0; }")
    pg.wait_for_timeout(200)
    resumed = pg.evaluate("""() => ({draws: window.__mcDrawCount, hidden: document.documentElement.style.visibility,
      x: __mcPanJames.pet.x, tug: !!__mcPanJames.tug})""")
    check("drag start asks for the wide view once", on_calls == 1, on_calls)
    check("hidden small window during wide drag does not paint", hidden["draws"] == 0 and hidden["hidden"] == "hidden" and hidden["tug"], hidden)
    check("hidden small window still updates, notices the release and resumes painting without a jump",
          moved["draws"] == 0 and moved["x"] > hidden["x"]
          and released["draws"] == 0 and not released["tug"] and released["off"]
          and resumed["draws"] > 0 and resumed["hidden"] == "" and not resumed["tug"]
          and abs(resumed["x"] - released["x"]) < 40,
          {"hidden": hidden, "moved": moved, "released": released, "resumed": resumed})
    # Spider Large edge geometry: all scroll pose pixels must stay inside the 640x640 window
    set_settings({"character": "spider", "spiderSize": "large"})
    edge_bad = []
    for label, way in [("scroll up", -1), ("scroll down", 1)]:
        pg.evaluate("([way]) => { window.__spiderWheel = new WheelEvent('wheel', {deltaY: way * 100, bubbles: true}); dispatchEvent(window.__spiderWheel); }", [way])
        for _ in range(12):
            pg.wait_for_timeout(40)
            bb = pg.evaluate(EDGE_BOUNDS)
            if bb["n"] and (bb["x0"] < .01 or bb["y0"] < .01 or bb["x1"] > bb["w"] - .01 or bb["y1"] > bb["h"] - .01):
                edge_bad.append((label, bb))
        pg.wait_for_timeout(350)
    check("Spider Large scroll poses stay inside the 640x640 Mac window without clipping", not edge_bad, edge_bad[:2])

    # pause releases frames and fresh Resume restarts pointer feed
    set_settings({"character": "punch", "punchStyle": "original"})
    pg.evaluate("() => window.__mcSetPaused(true)")
    before = pg.evaluate("clock")
    pg.wait_for_timeout(200)
    during = pg.evaluate("clock")
    pg.evaluate("() => window.__mcSetPaused(false)")
    pg.wait_for_timeout(250)
    after = pg.evaluate("clock")
    check("Pause holds the page and Resume continues", during - before < .05 and after - during > .1,
          f"before={before:.2f} during={during:.2f} after={after:.2f}")

    # look/burst switching must not break when changing to each look in turn
    for extra in [{"character": "james"}, {"character": "spider"}, {"character": "punch", "punchStyle": "paper"},
                  {"character": "punch", "punchStyle": "new"}, {"character": "punch", "punchStyle": "original"}]:
        set_settings(extra)
    check("overlay headless run has no JavaScript errors", not errors, errors[:3])
    b.close()

def early_drag_tests(pw):
    log("== Mac early drag before mac.js init finishes, rejected request retry and a later drag ==")
    b = pw.chromium.launch()
    pg = b.new_page(viewport={"width": 640, "height": 640})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    initial = merge({"character": "james", "jamesSize": "medium"})
    pg.add_init_script(STUB)
    for js in (MAC_JS, BRIDGE_JS, VARIANT_JS, PAN_JS, SPIDER_JS):
        pg.add_init_script(js)
    # Pan & James settings arrive before mac.js's deferred integrate() (startup race)
    pg.add_init_script("addEventListener('DOMContentLoaded', () => { window.__mcRace = window.__mcMacDraw !== true;"
                       " window.__mcSettings(" + json.dumps(initial) + "); });")
    pg.goto((ROOT / "index.html").as_uri())
    pg.wait_for_function("() => window.__mcMacDraw === true && window.__mcMacSettings === true")
    pg.wait_for_timeout(300)
    race = pg.evaluate("() => window.__mcRace")
    def drag(x, y, hold=220):
        pg.evaluate("([x,y]) => { const s = __mcSim; s.x = x; s.y = y; s.held = 0; s.edges.length = 0; }", [x, y])
        pg.wait_for_timeout(80)
        pg.evaluate("([x,y]) => { const s = __mcSim; s.held = 1; s.edges.push([1, x, y]); }", [x, y])
        pg.wait_for_timeout(80)
        pg.evaluate("([x,y]) => { const s = __mcSim; s.x = x + 80; s.y = y + 40; }", [x, y])
        pg.wait_for_timeout(hold)
    def release():
        pg.evaluate("() => { const s = __mcSim; s.held = 0; s.edges.push([-1, s.x, s.y]); }")
        pg.wait_for_timeout(180)
    def count(on):
        return pg.evaluate("(on) => __mcCalls.filter(c => c[0] === 'wide_drag' && c[1] && c[1].on === on).length", on)
    drag(900, 600)
    on1 = count(True)
    release()
    off1 = count(False)
    check("early drag after startup settings race asks for the wide view and release asks to return",
          race and on1 == 1 and off1 == 1, {"race": race, "on": on1, "off": off1})
    pg.evaluate("() => { __mcCalls.length = 0; window.__mcReject = 'wide_drag'; }")
    drag(760, 560)
    attempts = count(True)
    release()
    pg.evaluate("() => { window.__mcReject = null; }")
    pg.wait_for_timeout(200)
    pg.evaluate("() => { __mcCalls.length = 0; }")
    drag(820, 580)
    on2 = count(True)
    release()
    off2 = count(False)
    check("a rejected wide request is retried and never blocks a later drag in the same session",
          attempts >= 2 and on2 == 1 and off2 == 1, {"attempts": attempts, "on": on2, "off": off2})
    check("early drag headless run has no JavaScript errors", not errors, errors[:3])
    b.close()

def wide_tests(pw):
    log("== Mac full-display Pan & James window: long drags in all four directions stay visible ==")
    b = pw.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    initial = merge({"character": "james", "jamesSize": "medium", "jamesLook": [1, 2, 2, 2, 3, 2, 1],
                     "jamesWalks": {"lazy": True, "ride": True, "gallop": True}})
    pg.add_init_script(STUB_WIDE)
    pg.add_init_script("window.__mcWide = true; window.__mcInitial = " + json.dumps(initial) + ";")
    for js in (MAC_JS, BRIDGE_JS, VARIANT_JS, PAN_JS, SPIDER_JS):
        pg.add_init_script(js)
    pg.goto((ROOT / "index.html").as_uri())
    pg.wait_for_function("() => window.__mcMacDraw === true && window.__mcMacSettings === true")
    pg.wait_for_timeout(600)
    ready = pg.evaluate("() => window.__mcCalls.some(c => c[0] === 'wide_ready')")
    r = pg.evaluate("""() => {
      const rect = cv.getBoundingClientRect(), j = __mcPanJames;
      return {active: window.__mcBurstPink === true, pick: Object.assign({}, j.pick),
        click: [rect.left + j.ANCHOR[0], rect.top + j.ANCHOR[1]]};
    }""")
    good = (ready and r["active"] and r["pick"]["Face"] == 1 and r["pick"]["Hair"] == 3
            and abs(r["click"][0] - (900 + 36)) < 1.5 and abs(r["click"][1] - (600 - 6)) < 1.5)
    check("wide window applies initial Mac settings, signals ready and aligns click point with small window", good, r)
    drag_bad = []
    for label, dx, dy in [("left", -520, 0), ("right", 520, 0), ("up", 0, -320), ("down", 0, 320)]:
        jx, jy = 640, 400
        pg.evaluate("([x, y]) => { const s = window.__mcSim; s.x = x; s.y = y; s.held = 0; s.edges.length = 0; window.__mcCalls.length = 0; }", [jx, jy])
        pg.wait_for_timeout(200)
        pg.evaluate("([x, y]) => window.__mcDragInit(x, y, 0, 0)", [jx, jy])
        pg.wait_for_timeout(60)
        pg.evaluate("([x, y]) => { const s = window.__mcSim; s.x = x; s.y = y; s.held = 1; }", [jx + dx, jy + dy])
        pg.wait_for_timeout(360)
        r = pg.evaluate(WIDE_DOG)
        ok = r["tug"] and r["inside"] and r["room"] and r["colour"] >= 25 and r["pix"] >= 120
        if not ok: drag_bad.append((label, r))
        check(f"wide Pan & James long drag {label} ({abs(dx) + abs(dy)} px): James visible and unclipped", ok, r)
        pg.evaluate("() => { const s = window.__mcSim; s.held = 0; s.edges.push([-1, s.x, s.y]); }")
        pg.wait_for_timeout(160)
        off = pg.evaluate("() => window.__mcCalls.some(c => c[0] === 'wide_drag' && c[1] && c[1].on === false)")
        check(f"wide long drag {label}: release ends drag and asks to return to the small window", off and not pg.evaluate("() => !!__mcPanJames.tug"), off)
    check("wide overlay headless run has no JavaScript errors", not errors, errors[:3])
    b.close()

def settings_page_tests(pw):
    log("== Mac Settings page: hidden/wording options, Mac 1.3.0 migration UI and picker save keys ==")
    script = load_mac_settings_script()
    check("Mac settings initialization script extracted from mac.rs", bool(script) and "when-typing" in script, "")
    backend = r"""
    window.__mcState = __INITIAL__;
    window.__mcCalls = [];
    window.__TAURI__ = {core: {invoke: (cmd, args) => {
      const st = window.__mcState;
      if (cmd === 'get_settings') return Promise.resolve(JSON.stringify(st));
      if (cmd === 'set_setting') {
        window.__mcCalls.push([args.key, args.value]);
        const k = args.key, v = args.value;
        if (k === 'character') st.character = v;
        else if (k === 'punch.style') st.punchStyle = v;
        else if (k === 'size') st.size = v;
        else if (k === 'size.james') st.jamesSize = v;
        else if (k === 'size.spider') st.spiderSize = v;
        else if (k === 'james.look') st.jamesLook = v.split(',').map(Number);
        else if (k === 'spider.look') st.spiderLook = v.split(',').map(Number);
        else if (k.startsWith('walk.james.')) st.jamesWalks[k.slice(11)] = v === 'true';
        else if (k.startsWith('walk.spider.')) st.spiderWalks[k.slice(12)] = v === 'true';
        else if (k.startsWith('walk.')) st.walks[k.slice(5)] = v === 'true';
        else if (k === 'pointer') st.pointer = v;
        else if (k === 'volume') st.volume = v === 'true';
        else if (k === 'autostart') st.autostart = v === 'true';
        else if (k === 'theme') st.theme = v;
        else if (k === 'show.captures') st.captures = v === 'true';
        else if (k === 'update.auto') st['update.auto'] = v === 'true';
        else if (k.startsWith('when.')) st[k] = v === 'true';
        else if (k === 'app.add') { if (!st.apps.includes(v)) st.apps.push(v); }
        else if (k === 'app.remove') st.apps = st.apps.filter(a => a !== v);
        return Promise.resolve(JSON.stringify(st));
      }
      if (cmd === 'open_apps') return Promise.resolve([]);
      if (cmd === 'check_update') return new Promise(() => {});
      return Promise.resolve('');
    }}};
    """
    initial = merge({
        "pointer": "normal", "size": "large", "walks": {"drag": False, "carry": True, "hug": True},
        "volume": False, "theme": "dark", "apps": ["TextEdit.app"],
    })
    b = pw.chromium.launch()
    pg = b.new_page(viewport={"width": 960, "height": 640})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    pg.add_init_script("window.__INITIAL__ = " + json.dumps(initial) + ";" + backend)
    if script:
        pg.add_init_script(script)
    pg.goto((SRC / "settings.html").as_uri())
    pg.wait_for_timeout(600)
    # Mac words and hidden typing
    r = pg.evaluate("""() => {
      const vis = el => !!el && el.getBoundingClientRect().width > 0 && getComputedStyle(el).display !== 'none';
      const typing = document.querySelector('#when-typing');
      const dl = document.querySelector('#download');
      const b = document.querySelector('#when-battery')?.closest('label')?.querySelector('span');
      const p = document.querySelector('#when-present')?.closest('label')?.querySelector('small');
      const f = document.querySelector('#apps-browse');
      return {typing: vis(typing ? typing.closest('label') : null), download: dl ? dl.textContent : '',
        battery: b ? b.textContent : '', present: p ? p.textContent : '', accept: f ? f.accept : '',
        version: document.querySelector('#version').textContent,
        who: document.querySelector('main').dataset.who,
        style: document.querySelector('main').dataset.punchStyle,
        size: document.querySelector('#size-large').checked,
        dragOff: !document.querySelector('#walk-drag').checked,
        pointerNormal: document.querySelector('#ptr-normal').checked,
        theme: document.documentElement.dataset.theme};
    }""")
    check("Mac settings hides Typing pause row", not r["typing"], r)
    check("Mac settings words update button as Open download page and keeps Mac wording",
          r["download"] == "Open download page" and r["battery"] == "Low Power Mode"
          and "Keynote or PowerPoint" in r["present"] and r["accept"] == ".app", r)
    check("Mac saved 1.4.0 data opens as Original Punch with old choices kept",
          r["version"] == "Version 1.4.0" and r["who"] == "punch" and r["style"] == "original"
          and r["size"] and r["dragOff"] and r["pointerNormal"] and r["theme"] == "dark", r)

    # Picker interactions send the same key names as Windows and persist
    pg.locator(".pics label").filter(has_text="Paper").first.click()
    pg.wait_for_timeout(150)
    pg.locator("#next").click()
    pg.wait_for_timeout(900)
    pg.wait_for_timeout(200)
    calls = pg.evaluate("() => window.__mcCalls")
    keys = {k: v for k, v in calls}
    r2 = pg.evaluate("""() => ({state: JSON.parse(JSON.stringify(window.__mcState)),
      who: document.querySelector('main').dataset.who})""")
    check("Mac picker saves Punch style and switches to the next character",
          keys.get("punch.style") == "paper" and keys.get("character") in ("james", "spider"),
          {"calls": calls, "state": r2["state"], "who": r2["who"]})

    # Direct simulated picker save for all per-character fields
    pg.evaluate("""async () => {
      await window.__mcSavePicker('james.look', '1,2,3,4,5,6,0');
      await window.__mcSavePicker('spider.look', '1,2,3,4,5,6,7,8,9');
      await window.__mcSavePicker('size.james', 'large');
      await window.__mcSavePicker('size.spider', 'small');
      await window.__mcSavePicker('walk.james.lazy', 'false');
      await window.__mcSavePicker('walk.spider.swing', 'false');
    }""")
    pg.wait_for_timeout(300)
    calls = pg.evaluate("() => window.__mcCalls")
    keys = {k: v for k, v in calls}
    check("Mac picker save keys match shared Settings (looks, sizes, walks)",
          keys.get("james.look") == "1,2,3,4,5,6,0" and keys.get("spider.look") == "1,2,3,4,5,6,7,8,9"
          and keys.get("size.james") == "large" and keys.get("size.spider") == "small"
          and keys.get("walk.james.lazy") == "false" and keys.get("walk.spider.swing") == "false", keys)
    check("Mac settings page headless run has no JavaScript errors", not errors, errors[:3])
    b.close()

def main():
    log("== Mac parity part 1 checks (headless on this PC) ==")
    geom = re.search(r"const OVERLAY: \(f64, f64\) = \(([\d.]+), ([\d.]+)\);", MAC_RS)
    anchor = re.search(r"const anchor = \(\) => \[254, innerHeight - (\d+)\];", MAC_JS)
    check("Mac window geometry constants match the page anchor (640x640, bottom margin 350)",
          bool(geom and anchor and float(geom.group(1)) == 640 and float(geom.group(2)) == 640 and anchor.group(1) == "350"),
          f"overlay={geom.groups() if geom else None} anchor={anchor.group(1) if anchor else None}")
    with sync_playwright() as pw:
        overlay_tests(pw)
        early_drag_tests(pw)
        wide_tests(pw)
        settings_page_tests(pw)
    log(f"TOTAL: {PASS} passed, {FAIL} failed")
    sys.exit(1 if FAIL else 0)

if __name__ == "__main__":
    main()
