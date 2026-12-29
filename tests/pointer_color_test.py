"""Regression checks for desktop click-point dots/bursts, pink James pointer, and Settings wording.

Usage: python tests/pointer_color_test.py [headless|real|all]
Log: reports/pointer-color-test.log (override with MC_TEST_LOG).
"""
import os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "pointer-color-test.log"))
_LOG = Path(os.environ["MC_TEST_LOG"]); _LOG.parent.mkdir(parents=True, exist_ok=True); _LOG.write_text("", encoding="utf-8")

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg); print(line, flush=True)
    with _LOG.open("a", encoding="utf-8") as f: f.write(line + "\n")

PASS = 0; FAIL = 0
def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + f" {name}" + (f": {detail}" if detail else ""))

SRC = ROOT / "desktop" / "app" / "src"
BRIDGE_JS = (SRC / "bridge.js").read_text(encoding="utf-8")
CHAR_JS = [(SRC / n).read_text(encoding="utf-8") for n in ("punch_variants.js", "pan_james.js", "spider_monkey.js")]
URL = (ROOT / "index.html").as_uri() + "#film"
BASE = {"character": "punch", "punchStyle": "original", "jamesLook": [0]*7, "spiderLook": [0]*9,
        "jamesSize": "medium", "spiderSize": "medium", "jamesWalks": {"lazy": True, "ride": True, "gallop": True},
        "spiderWalks": {"walk": True, "upright": True, "swing": True}, "size": "medium",
        "walks": {"drag": True, "carry": True, "hug": True}, "volume": True, "theme": "light", "version": "1.4.0", "apps": []}
LOOKS = [
    ("Punch Original", {"character": "punch", "punchStyle": "original"}, "orange", [254, 226]),
    ("Punch New", {"character": "punch", "punchStyle": "new"}, "orange", [157, 131]),
    ("Punch Paper", {"character": "punch", "punchStyle": "paper"}, "orange", [157, 131]),
    ("Pan & James", {"character": "james"}, "pink", [240, 270]),
    ("Spider Monkey", {"character": "spider"}, "orange", [344, 326]),
]
STATES = ("still", "moving", "clicking", "asleep")
FIXTURE = "window.__TAURI__ = {core:{invoke: () => new Promise(() => {})}};"

HK = "() => { const d = Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype, 'strokeStyle'); if (!d || window.__strokeHooked) return; window.__strokeHooked = true; Object.defineProperty(CanvasRenderingContext2D.prototype, 'strokeStyle', {configurable: true, get: d.get, set(v) { const c = this.canvas; if (c && c.id === 'pet' && typeof v === 'string' && /^rgba\\((234,76,134|246,190,40|201,90,18),/.test(v)) window.__burstStrokes.push(v); d.set.call(this, v); }}); }"

SIM = """([base, extra, state, clickLocal]) => {
  window.__burstStrokes = [];
  const ev = (t, x, y, e = {}) => document.body.dispatchEvent(new PointerEvent(t, Object.assign({bubbles: true, pointerType: 'mouse', clientX: x, clientY: y}, e)));
  ev('pointermove', 450, 300, {buttons: 0});
  __mcSettings(Object.assign({}, base, {character: 'punch', punchStyle: 'original'}));
  ev('pointermove', 450, 300, {buttons: 0});
  __mcSettings(Object.assign({}, base, extra));
  for (let i = 0; i < 60; i++) { ev('pointermove', 450, 300, {buttons: 0}); update(1 / 60); }
  let px = 450;
  if (state === 'moving') for (let i = 0; i < 80; i++) { px += 1.6; ev('pointermove', px, 300, {buttons: 0}); update(1 / 60); }
  else if (state === 'clicking') { ev('pointerdown', 450, 300, {button: 0, buttons: 1}); for (let i = 0; i < 12; i++) update(1 / 60); }
  else if (state === 'asleep') for (let i = 0; i < 520; i++) update(1 / 60);
  window.__burstStrokes = [];
  draw();
  const cssW = parseFloat(getComputedStyle(cv).width) || cv.width, k = cv.width / cssW;
  const cx = Math.round(clickLocal[0] * k), cy = Math.round(clickLocal[1] * k), rad = Math.ceil(6 * k);
  const ctx = cv.getContext('2d'), img = ctx.getImageData(Math.max(0, cx - rad), Math.max(0, cy - rad), rad * 2 + 1, rad * 2 + 1).data;
  let orange = 0, pink = 0, white = 0;
  for (let y = 0; y <= rad * 2; y++) for (let x = 0; x <= rad * 2; x++) {
    const o = (y * (rad * 2 + 1) + x) * 4, r = img[o], g = img[o + 1], b = img[o + 2], a = img[o + 3];
    if (a > 200 && r === 201 && g === 90 && b === 18) orange++;
    if (a > 200 && r === 234 && g === 76 && b === 134) pink++;
    if (a > 200 && r > 240 && g > 240 && b > 240) white++;
  }
  return {orange, pink, white, cx, cy, cw: cv.width, ch: cv.height, strokes: window.__burstStrokes.slice(), active: window.__mcPanJames ? (document.querySelector('main') ? 'x' : 'x') : 'x'};
}"""

BURST_FIXTURE = """window.__tickN=0; window.__phase=0; window.__armed=false;
window.__TAURI__ = {core:{invoke:(c,a) => {
  if (c === 'note') return Promise.resolve();
  if (c !== 'tick') return Promise.resolve();
  const s = [450, 300, 0, 0, 0, 1];
  if (window.__armed && window.__phase === 0) { window.__phase = 1; s.push(1, 450, 300); }
  else if (window.__phase === 1) { window.__phase = 2; s.push(-1, 450, 300); }
  return Promise.resolve(s);
}}};"""

def headless():
    from playwright.sync_api import sync_playwright
    log("== headless character layer: no own dot/burst for all 5 looks in all states (desktop=true) ==")
    errors = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, extra, want_color, click_local in LOOKS:
            for state in STATES:
                pg = b.new_page(viewport={"width": 900, "height": 600})
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
                pg.add_init_script(FIXTURE); pg.add_init_script(BRIDGE_JS)
                for s in CHAR_JS: pg.add_init_script(s)
                pg.goto(URL); pg.wait_for_timeout(350)
                pg.evaluate(HK)
                r = pg.evaluate(SIM, [BASE, extra, state, click_local])
                pg.close()
                own_dot = r["orange"] + r["pink"]
                good_dot = own_dot == 0
                detail = f"own_dot_pixels={own_dot} orange={r['orange']} pink={r['pink']} white={r['white']} at=({r['cx']},{r['cy']}) canvas={r['cw']}x{r['ch']}"
                if state == "clicking":
                    good = good_dot and len(r["strokes"]) == 0
                    detail += f" own_burst_strokes={len(r['strokes'])}"
                else:
                    good = good_dot
                check(f"layer acyclic dot/burst: {name} [{state}]", good, detail)
        b.close()
    check("headless page errors", not errors, str(errors[:3]))

    log("== headless bridge app burst: one app burst, pink for James and orange for the other four looks ==")
    b_err = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, extra, want_color, _ in LOOKS:
            pg = b.new_page(viewport={"width": 900, "height": 600})
            pg.on("pageerror", lambda e: b_err.append(str(e)))
            pg.add_init_script(BURST_FIXTURE); pg.add_init_script(BRIDGE_JS)
            for sc in CHAR_JS: pg.add_init_script(sc)
            pg.goto(URL); pg.wait_for_timeout(350)
            pg.evaluate("""([base, extra]) => { __mcSettings(Object.assign({}, base, {character: 'punch', punchStyle: 'original'})); __mcSettings(Object.assign({}, base, extra)); for (let i = 0; i < 20; i++) update(1 / 60); draw(); window.__armed = true; }""", [BASE, extra])
            try: pg.wait_for_function("window.__phase === 2", timeout=4000)
            except Exception: pass
            r = pg.evaluate("""() => { for (let i = 0; i < 12; i++) update(1 / 60); draw();
              const extra = [...document.querySelectorAll('canvas')].filter(c => c.id !== 'pet');
              let pink = 0, orange = 0, total = 0;
              for (const c of extra) {
                if (!c.width || !c.height) continue;
                const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                for (let i = 0; i < d.length; i += 4) {
                  if (d[i + 3] < 8) continue; total++;
                  if (Math.abs(d[i] - 234) <= 3 && Math.abs(d[i + 1] - 76) <= 3 && Math.abs(d[i + 2] - 134) <= 3) pink++;
                  if (Math.abs(d[i] - 201) <= 3 && Math.abs(d[i + 1] - 90) <= 3 && Math.abs(d[i + 2] - 18) <= 3) orange++;
                }
              }
              return {phase: window.__phase, canvases: extra.length, pink, orange, total};
            }""")
            pg.close()
            ok = (r["phase"] == 2 and r["canvases"] == 1 and r["total"] > 0 and
                  ((want_color == "pink" and r["pink"] > 0 and r["orange"] == 0) or
                   (want_color == "orange" and r["orange"] > 0 and r["pink"] == 0)))
            check(f"bridge app burst: {name} is {'pink' if want_color == 'pink' else 'orange'} and single", ok, str(r))
        b.close()
    check("headless bridge burst page errors", not b_err, str(b_err[:3]))

    log("== headless Settings: wording, fit, pink James preview dot/Red-dot icon ==")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for theme in ("light", "dark"):
            for (vw, vh) in ((960, 640), (667, 444)):
                pg = b.new_page(viewport={"width": vw, "height": vh}, color_scheme=theme, reduced_motion="reduce")
                perrs = []
                pg.on("pageerror", lambda e: perrs.append(str(e)))
                pg.goto((SRC / "settings.html").as_uri()); pg.wait_for_timeout(250)
                ui = []
                for target in ("punch", "james", "spider"):
                    if target == "james": pg.evaluate("document.querySelector('#prev').click()"); pg.wait_for_function("document.querySelector('main').dataset.who === 'james'")
                    elif target == "spider": pg.evaluate("document.querySelector('#prev').click()"); pg.wait_for_function("document.querySelector('main').dataset.who === 'spider'")
                    pg.wait_for_timeout(80)
                    r = pg.evaluate("""() => {
                      const fill = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).fill : null; };
                      const main = document.querySelector('main');
                      return {who: main.dataset.who,
                        tipFill: fill('.tip .dot circle:last-child'), iconFill: fill('.point label #ptr-dot ~ svg circle:last-child'),
                        tipVisible: getComputedStyle(document.querySelector('.tip .dot')).display !== 'none',
                        redLabel: document.querySelector('.point label:has(#ptr-dot)').innerText.trim(),
                        mainText: main.innerText, mainScroll: [main.scrollWidth, main.clientWidth, main.scrollHeight, main.clientHeight]};
                    }""")
                    pg.evaluate("document.querySelector('#open-settings').click()"); pg.wait_for_timeout(80)
                    sh = pg.evaluate("""() => {
                      const d = document.querySelector('#settings'), sh = d.querySelector('.sheet'), r = e => e.getBoundingClientRect();
                      const text = sh.innerText.replace(/\\s+/g, ' ').trim();
                      const items = [...sh.querySelectorAll('.note, .row > span, .row > label, h3')].map(e => { const b = r(e); return {tag: e.tagName, cls: e.className, text: e.innerText.trim().slice(0, 80), sw: e.scrollWidth, cw: e.clientWidth, left: b.left, right: b.right, top: b.top, bottom: b.bottom, w: b.width, h: b.height}; });
                      const db = r(d), sb = r(sh);
                      return {open: d.open, text, items, dialog: [db.left, db.top, db.right, db.bottom], sheet: [sb.left, sb.top, sb.right, sb.bottom],
                        sheetScroll: [sh.scrollWidth, sh.clientWidth, sh.scrollHeight, sh.clientHeight], vw: innerWidth, vh: innerHeight,
                        dialogScroll: [d.scrollWidth, d.clientWidth, d.scrollHeight, d.clientHeight]};
                    }""")
                    pg.screenshot(path=str(ROOT / "reports" / f"pointer-color-sheet-{theme}-{vw}-{target}.png"))
                    pg.evaluate("document.querySelector('#back').click()"); pg.wait_for_timeout(50)
                    # screenshots for evidence at both sizes/themes for every selected character
                    pg.screenshot(path=str(ROOT / "reports" / f"pointer-color-settings-{theme}-{vw}-{target}.png"))
                    ui.append((target, r, sh))
                # checks
                want_fill = {"punch": "rgb(201, 90, 18)", "james": "rgb(234, 76, 134)", "spider": "rgb(201, 90, 18)"}
                set_ok = True; set_det = []
                for target, r, sh in ui:
                    good = (r["who"] == target and r["tipFill"] == want_fill[target] and r["iconFill"] == want_fill[target]
                            and r["tipVisible"] and "Red dot" in r["redLabel"])
                    if target != "punch" and "Punch" in r["mainText"]: good = False
                    if target == "punch": good = good and ("These change Punch." in r["mainText"] or "Punch" in r["mainText"])
                    if not good: set_ok = False; set_det.append(f"{target}: {r}")
                check(f"settings {theme} {vw}x{vh}: James pink and other looks orange (showcase dot + Red dot icon; label unchanged)", set_ok, "; ".join(set_det))
                text = ui[0][2]["text"]
                new_phrases = ["On: your character takes a break. Off: your character stays with you.",
                               "Show your character in screenshots and recordings",
                               "You can always use Pause in the menu.",
                               "Off: you still see them, but they are left out of the picture."]
                old_phrases = ["Punch takes a break", "Show Punch in screenshots", "in his menu", "Punch stays with you"]
                wording_ok = all(p in text for p in new_phrases) and all(p not in text for p in old_phrases) and "Punch" not in text
                check(f"settings {theme} {vw}x{vh}: generic Punch wording replaced with your character and kept Punch-specific text", wording_ok,
                      f"missing={[p for p in new_phrases if p not in text]} old={[p for p in old_phrases if p in text]}")
                fit_bad = []
                for target, r, sh in ui:
                    if r["mainScroll"][0] > r["mainScroll"][1] + 1: fit_bad.append(f"{target} main horizontal {r['mainScroll']}")
                    if sh["dialogScroll"][0] > sh["dialogScroll"][1] + 1 or sh["sheetScroll"][0] > sh["sheetScroll"][1] + 1:
                        fit_bad.append(f"{target} sheet horizontal {sh['dialogScroll']} {sh['sheetScroll']}")
                    if sh["dialog"][0] < -1 or sh["dialog"][2] > vw + 1: fit_bad.append(f"{target} dialog x {sh['dialog']}")
                    for it in sh["items"]:
                        if it["sw"] > it["cw"] + 1 or it["w"] <= 0 or it["h"] <= 0 or it["left"] < sh["dialog"][0] - 1 or it["right"] > sh["dialog"][2] + 1:
                            fit_bad.append(f"{target} item overflow {it}")
                check(f"settings {theme} {vw}x{vh}: no bad wrapping/clipping or horizontal overflow while scrolling", not fit_bad, "; ".join(fit_bad[:4]))
                check(f"settings {theme} {vw}x{vh}: no page errors", not perrs, str(perrs[:2]))
                pg.close()
        b.close()


def write_cfg(path, look, mode):
    lines = [f"character={look['character']}", f"pointer={'dot' if mode == 'dot' else 'normal'}"]
    if 'punchStyle' in look: lines.append(f"punch.style={look['punchStyle']}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def picker_boxes():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 960, "height": 640})
        pg.goto((SRC / "settings.html").as_uri()); pg.wait_for_timeout(300)
        def box(loc):
            r = loc.bounding_box(); return (r["x"], r["y"], r["width"], r["height"])
        out = {"prev": box(pg.locator("#prev")), "next": box(pg.locator("#next")),
               "dot": box(pg.locator(".point label", has=pg.locator("#ptr-dot"))),
               "normal": box(pg.locator(".point label", has=pg.locator("#ptr-normal"))), "style": {}}
        pg.locator(".tabs button", has_text="Style").click(); pg.wait_for_timeout(100)
        for name in ("Original", "New", "Paper"):
            out["style"][name] = box(pg.locator(".pics label").filter(has_text=name).first)
        b.close(); return out


def live_cursor_image():
    import ctypes
    from PIL import Image
    ci = dt.CURSORINFO(); ci.cbSize = ctypes.sizeof(ci)
    if not dt.user32.GetCursorInfo(ctypes.byref(ci)) or not (ci.flags & 1) or not ci.hCursor:
        return None, (0, 0)
    pos = (ci.ptScreenPos.x, ci.ptScreenPos.y)
    ii = dt.ICONINFO()
    if not dt.user32.GetIconInfo(ci.hCursor, ctypes.byref(ii)):
        return None, pos
    try:
        if not ii.hbmColor: return None, pos
        bm = dt.BITMAP(); dt.gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(dt.BITMAP), ctypes.byref(bm))
        w, h = bm.bmWidth, bm.bmHeight
        bi = dt.BMIH(); bi.biSize = ctypes.sizeof(dt.BMIH); bi.biWidth = w; bi.biHeight = -h; bi.biPlanes = 1; bi.biBitCount = 32
        buf = ctypes.create_string_buffer(max(1, w * 4 * h)); hdc = dt.user32.GetDC(0)
        dt.gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, buf, ctypes.byref(bi), 0); dt.user32.ReleaseDC(0, hdc)
        raw = buf.raw; data = []
        for y in range(h):
            for x in range(w):
                o = (y * w + x) * 4
                data.append((raw[o + 2], raw[o + 1], raw[o], raw[o + 3]))
        im = Image.new("RGBA", (w, h)); im.putdata(data)
        return im, pos
    finally:
        if ii.hbmMask: dt.gdi32.DeleteObject(ii.hbmMask)
        if ii.hbmColor: dt.gdi32.DeleteObject(ii.hbmColor)


def shot_with_cursor(px, py, path):
    left, top, w, h = max(0, px - 280), max(0, py - 240), 700, 620
    im = dt.FastScreen().shot(left, top, w, h).convert("RGB")
    cur, pos = live_cursor_image()
    if cur is not None:
        x, y = pos[0] - left - cur.width // 2, pos[1] - top - cur.height // 2
        im.paste(cur, (x, y), cur)
    im.save(path)


def overlay_dot_pixels(px, py):
    """Detect an overlay-drawn click dot (coloured centre + white ring) centred exactly at the pointer.
    Hardware/system pointer images are not in GDI captures; PNG burst rays start outside this radius."""
    dpr = dt.user32.GetDpiForSystem() / 96.0
    rad = max(8, int(round(6.0 * dpr)))
    im = dt.FastScreen().shot(px - rad, py - rad, rad * 2 + 1, rad * 2 + 1).convert("RGB")
    centre = ring = 0
    for y in range(im.height):
        for x in range(im.width):
            dx, dy = (x - rad) / dpr, (y - rad) / dpr
            d = (dx * dx + dy * dy) ** .5
            r, g, b = im.getpixel((x, y))
            if d <= 3.4 and ((r == 201 and g == 90 and b == 18) or (r == 234 and g == 76 and b == 134)): centre += 1
            if 3.6 <= d <= 5.4 and r >= 238 and g >= 238 and b >= 238: ring += 1
    dot = centre >= 8 and ring >= 8
    return {"dot": 1 if dot else 0, "centre": centre, "ring": ring}


def wait_cursor(expected, timeout=2.5):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        col = dt.cursor_dot_color()
        if expected == "normal":
            if col == "none" and dt.cursor_state() == "normal": return True
        elif col == expected and dt.cursor_state() == "replaced": return True
        time.sleep(.01)
    return False


def wait_file(path, key, value, timeout=6.0):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if st.read_settings(path).get(key) == value: return True
        time.sleep(.08)
    return False


def real():
    import ctypes, shutil, subprocess, tempfile, threading
    global dt, st
    import desktop_test as dt, settings_test as st, tray_test as tt
    log("== real Windows app: dot/burst matrix, pink James pointer, switches, rapid switching, restore timing, exact click, screenshots ==")
    # Safety: never close or run beside the owner's app.
    tl = subprocess.run(["tasklist", "/FI", "IMAGENAME eq monkey-cursor.exe", "/NH"], capture_output=True, text=True, creationflags=0x08000000).stdout
    tw = subprocess.run(["tasklist", "/FI", "IMAGENAME eq mc-watch.exe", "/NH"], capture_output=True, text=True, creationflags=0x08000000).stdout
    if "monkey-cursor.exe" in tl.lower() or "mc-watch.exe" in tw.lower():
        log("WAITING: owner's Monkey Cursor or watcher is running; not closing it or launching another instance")
        return False
    sec = ROOT / "reports" / "test-build-1.4.0-windows-2"
    if (sec / "monkey-cursor.exe").exists():
        dt.BIN = sec; dt.PUNCH = sec / "monkey-cursor.exe"
    log(f"test-build exe: {dt.PUNCH}")
    dt.restore_cursors(); dt.park()
    tmp = Path(tempfile.mkdtemp(prefix="mc-pointer-color-"))
    boxes = picker_boxes()

    def click_box(hwnd, box, hold=.08):
        cx, cy, w, h, scale = st.client_rect(hwnd)
        bx, by, bw, bh = box
        st.click_at((int(round(cx + (bx + bw / 2) * scale)), int(round(cy + (by + bh / 2) * scale))), hold=hold)

    order = ("james", "punch", "spider")
    def click_to_char(hwnd, cfg, target, wait=7.0):
        cur = st.read_settings(cfg).get("character") or "punch"
        if cur == target: return True
        ci, ti = order.index(cur), order.index(target)
        arrow = "prev" if (ci - 1) % 3 == ti else "next"
        click_box(hwnd, boxes[arrow])
        return wait_file(cfg, "character", target, wait)

    def launch(tag, look, mode):
        cfg = tmp / f"{tag}.txt"; write_cfg(cfg, look, mode)
        p = dt.Punch(tag, env={"MC_SETTINGS": str(cfg), "MC_THEME": "light"})
        if mode == "dot":
            if not dt.start_replace(p): return p, cfg, False
        else:
            p.wait_log("overlay shown", 8); time.sleep(.5)
        time.sleep(.45); st.wait_loading_done(p, 12.0)
        return p, cfg, True

    try:
        primary = next(m for m in dt.monitors() if m[1] == 0 and m[2] == 0)
        dt.make_targets([primary])
        _, l, t, r, b, _ = primary
        px, py = (l + r) // 2, t + int((b - t) * 0.42)
        dpr = dt.user32.GetDpiForSystem() / 96.0
        matrix_ok = True
        for li, (name, look, color, _) in enumerate(LOOKS):
            slug = name.lower().replace(" ", "-").replace("&", "and")
            for mode in ("dot", "normal"):
                tag = f"pc-m-{li}-{mode}"
                p, cfg, started = launch(tag, look, mode)
                try:
                    if not started:
                        check(f"pointer matrix {name} {mode}: launch", False, "startup failed"); matrix_ok = False; continue
                    # startup colour
                    start_ok = wait_cursor(color if mode == "dot" else "normal", 2.0)
                    check(f"pointer matrix {name} {mode}: startup pointer", start_ok,
                          f"color={dt.cursor_dot_color()} state={dt.cursor_state()}")
                    if not start_ok: matrix_ok = False
                    x0, y0 = px, py
                    state_ok = {}
                    # still
                    dt.set_cursor(x0, y0); time.sleep(.7)
                    c = dt.cursor_dot_color(); od = overlay_dot_pixels(x0, y0)
                    ok = c == (color if mode == "dot" else "none")
                    state_ok["still"] = (ok, f"cursor={c} capture_scan={od}")
                    if mode == "dot": shot_with_cursor(x0, y0, ROOT / "reports" / f"pointer-color-{slug}-real.png")
                    # moving
                    cols = set(); x = x0
                    for k in range(10):
                        x += 8; dt.set_cursor(x, y0); time.sleep(.025)
                        if k % 3 == 0: cols.add(dt.cursor_dot_color())
                    cols.add(dt.cursor_dot_color()); time.sleep(.25)
                    od = overlay_dot_pixels(x, y0)
                    exp = color if mode == "dot" else "none"
                    ok = cols == {exp}
                    state_ok["moving"] = (ok, f"observed={sorted(cols)} expected={exp} capture_scan={od}")
                    # clicking
                    dt.set_cursor(x0, y0); time.sleep(.25)
                    dt.events.clear(); tt.send_mouse(0x0002, 0x0004); time.sleep(.04)
                    if mode == "dot" and name == "Pan & James": shot_with_cursor(x0, y0, ROOT / "reports" / "pointer-color-james-click-real.png")
                    if mode == "dot" and name == "Punch Original": shot_with_cursor(x0, y0, ROOT / "reports" / "pointer-color-orange-click-real.png")
                    time.sleep(.12)
                    c = dt.cursor_dot_color(); od = overlay_dot_pixels(x0, y0)
                    ok = c == exp
                    state_ok["clicking"] = (ok, f"cursor={c} capture_scan={od}")
                    # asleep
                    wait_s = 14.5 if name == "Pan & James" else 8.0
                    time.sleep(wait_s)
                    c = dt.cursor_dot_color(); od = overlay_dot_pixels(x0, y0)
                    ok = c == exp
                    state_ok["asleep"] = (ok, f"cursor={c} capture_scan={od}")
                    if mode == "dot" and name == "Pan & James": shot_with_cursor(x0, y0, ROOT / "reports" / "pointer-color-james-asleep-real.png")
                    for stname in STATES:
                        good, det = state_ok[stname]
                        check(f"pointer matrix {name} {mode} [{stname}]", good, det)
                        if not good: matrix_ok = False
                finally:
                    try: p.close()
                    except Exception: pass
                    dt.restore_cursors()
        dt.close_targets(); dt.park()

        # Switches through the real picker and Pause/Resume
        p, cfg, started = launch("pc-switch", {"character": "punch", "punchStyle": "original"}, "dot")
        try:
            hwnd, _, _ = st.open_settings_from_tray(p)
            if hwnd: time.sleep(1.0)
            check("real picker: settings opened for colour switches", bool(hwnd) and started and wait_cursor("orange", 2.0), f"hwnd={bool(hwnd)} color={dt.cursor_dot_color()}")
            if started and hwnd:
                seq = [("james", "prev", "pink"), ("spider", "prev", "orange"), ("punch", "prev", "orange"), ("james", "prev", "pink"), ("punch", "next", "orange")]
                sw_ok = True; sw_det = []
                for want, arrow, color in seq:
                    if not wait_cursor(dt.cursor_dot_color(), .01): pass
                    click_box(hwnd, boxes[arrow])
                    got_file = wait_file(cfg, "character", want, 7.0)
                    got_col = wait_cursor(color, 4.0)
                    ok = got_file and got_col
                    if not ok: sw_ok = False
                    sw_det.append(f"{want}:{color}:file={got_file}:color={got_col}:now={dt.cursor_dot_color()}")
                    if got_file: time.sleep(1.2)  # let the picker transition settle before the next click
                check("real: pink James / orange Punch+Spider on every picker switch both ways", sw_ok, "; ".join(sw_det))
                # Punch New/Paper remain orange while dot active
                for style_name in ("New", "Paper"):
                    click_box(hwnd, boxes["style"][style_name]); time.sleep(.3)
                    got = wait_file(cfg, "character", "punch", 2.0)
                    col = wait_cursor("orange", 2.0)
                    check(f"real: Punch Style {style_name} keeps orange dot", got and col, f"color={dt.cursor_dot_color()}")
                # ensure James pink for pause/resume
                click_box(hwnd, boxes["prev"]); wait_file(cfg, "character", "james", 7.0); wait_cursor("pink", 4.0); time.sleep(1.6)
                tray = tt.find_tray_hwnd(p.pid)
                tt.choose(tray, "Pause"); paused = dt.wait_state("normal", 3.0) is not None and wait_cursor("normal", 2.0)
                check("real: James Pause restores normal pointer", paused, f"pause={paused} color={dt.cursor_dot_color()}")
                # change character while paused must not reactivate
                if paused:
                    file_sp = click_to_char(hwnd, cfg, "spider")
                    time.sleep(1.0)
                    still_normal = dt.cursor_state() == "normal" and dt.cursor_dot_color() == "none"
                    check("real: character change while paused does not reactivate dot", file_sp and still_normal, f"saved={st.read_settings(cfg).get('character')} cursor={dt.cursor_state()} color={dt.cursor_dot_color()}")
                    tt.choose(tray, "Resume"); resumed_sp = wait_cursor("orange", 4.5)
                    check("real: Resume after paused character change shows new orange Spider dot", resumed_sp, f"color={dt.cursor_dot_color()}")
                tt.choose(tray, "Pause"); paused2 = dt.wait_state("normal", 3.0) is not None and wait_cursor("normal", 2.0)
                tt.choose(tray, "Resume"); resumed2 = wait_cursor("orange", 4.5)
                check("real: Pause/Resume after paused character change restores orange dot", paused2 and resumed2, f"pause={paused2} resume={resumed2} color={dt.cursor_dot_color()}")
                # My normal pointer mode: changing character never shows a dot
                click_box(hwnd, boxes["normal"]); normal_saved = wait_file(cfg, "pointer", "normal", 3.0) and wait_cursor("normal", 3.0)
                if normal_saved:
                    spid = st.read_settings(cfg).get("character") or "spider"
                    target = "james" if spid != "james" else "punch"
                    got_target = click_to_char(hwnd, cfg, target)
                    time.sleep(1.0)
                    no_dot = dt.cursor_state() == "normal" and dt.cursor_dot_color() == "none"
                    click_box(hwnd, boxes["dot"]); red_back = wait_file(cfg, "pointer", "dot", 3.0) and wait_cursor("pink" if target == "james" else "orange", 4.5)
                    check("real: My normal pointer mode never shows a dot on character change; Red dot returns with new colour",
                          normal_saved and got_target and no_dot and red_back, f"normal={normal_saved} target={got_target} no_dot={no_dot} back={red_back} char={target} color={dt.cursor_dot_color()}")
                # rapid 20 character switches with continuous cursor sampling
                if click_to_char(hwnd, cfg, "punch"):
                    wait_cursor("orange", 4.5); time.sleep(1.2)
                else:
                    check("real: prepare rapid switches from orange Punch", False, str(st.read_settings(cfg).get("character")))
                samples = []; stop_ev = threading.Event()
                def poll_color():
                    while not stop_ev.is_set():
                        samples.append(dt.cursor_dot_color()); time.sleep(.004)
                th = threading.Thread(target=poll_color, daemon=True); th.start()
                rapid_ok = True; rapid_det = []
                target_now = "punch"
                for i in range(20):
                    want = "james" if target_now == "punch" else "punch"
                    color_want = "pink" if want == "james" else "orange"
                    got_file = click_to_char(hwnd, cfg, want, 8.0)
                    got_col = wait_cursor(color_want, 5.0)
                    time.sleep(1.15 if got_file else .0)
                    if not (got_file and got_col): rapid_ok = False; rapid_det.append(f"{i}:{want}:file={got_file}:col={got_col}")
                    target_now = want
                time.sleep(.2); stop_ev.set(); th.join(1.0)
                bad = sorted(set(x for x in samples if x not in ("pink", "orange")))
                counts = {k: samples.count(k) for k in ("pink", "orange", "none")}
                check("real: 20 rapid character switches keep exactly one dot with correct colour and no normal-pointer flash",
                      rapid_ok and not bad and counts["none"] == 0 and counts["pink"] > 0 and counts["orange"] > 0,
                      f"switches_ok={rapid_ok} samples={len(samples)} counts={counts} bad={bad[:5]} issues={rapid_det[:4]}")
        finally:
            try: p.close()
            except Exception: pass
            dt.restore_cursors(); dt.park()

        # Exact click remains 0px off with pink and orange
        dt.make_targets([primary])
        for look, name, color, mode in (({"character": "james"}, "pink James", "pink", "dot"), ({"character": "punch", "punchStyle": "original"}, "orange Punch", "orange", "dot"), ({"character": "james"}, "normal-pointer James", "normal", "normal")):
            p, cfg, started = launch("pc-click-" + name.replace(" ", "-"), look, mode)
            try:
                if not started:
                    check(f"exact click {name}", False, "start fail"); continue
                dt.set_cursor(px, py); time.sleep(.6)
                if not wait_cursor(color, 2.0): time.sleep(.4)
                ex, lat, got, want = tt.target_click((px, py))
                now = dt.cursor_dot_color()
                want_col = "none" if mode == "normal" else color
                good = ex and lat is not None and lat < 100 and got == want == (px, py) and now == want_col and dt.cursor_state() == ("normal" if mode == "normal" else "replaced")
                check(f"exact click through native pointer ({name}): 0px off", good, f"ex={ex} lat={lat} got={got} want={want} color={now} state={dt.cursor_state()}")
            finally:
                try: p.close()
                except Exception: pass
                dt.restore_cursors()
        dt.close_targets(); dt.park()

        # Restore timing pink vs orange: quit, hotkey, crash/forced close, freeze
        def restore_time(kind, look, color):
            p, cfg, started = launch(f"pc-{kind}-{color}", look, "dot")
            t0 = None; waited = None; extra = ""
            try:
                if not started: return None, "start failed"
                if not wait_cursor(color, 2.0): return None, f"start colour={dt.cursor_dot_color()}"
                time.sleep(.25)
                if kind == "quit":
                    h = dt.find_window("Monkey Cursor"); dt.user32.PostMessageW(h, 0x0010, 0, 0)
                    waited = dt.wait_state("normal", 3.0)
                elif kind == "hotkey":
                    for vk in (0xA2, 0xA4, 0xA0): dt.user32.keybd_event(vk, 0, 0, 0)
                    time.sleep(.04); dt.user32.keybd_event(0x4D, 0, 0, 0); time.sleep(.04); dt.user32.keybd_event(0x4D, 0, 2, 0)
                    for vk in (0xA0, 0xA4, 0xA2): dt.user32.keybd_event(vk, 0, 2, 0)
                    waited = dt.wait_state("normal", 3.0)
                elif kind == "crash":
                    dt.kill(p.pid); waited = dt.wait_state("normal", 4.0, step=.01)
                elif kind == "freeze":
                    h = dt.kernel32.OpenProcess(0x0800, False, p.pid)
                    dt.ntdll.NtSuspendProcess(h); waited = dt.wait_state("normal", 5.0, step=.02)
                    extra = f" alive={p.alive()}"; dt.ntdll.NtResumeProcess(h); dt.kernel32.CloseHandle(h)
                return (waited if waited is not None else None), extra
            finally:
                try: p.close()
                except Exception: pass
                dt.restore_cursors()

        pairs = {}
        for kind in ("quit", "hotkey", "crash", "freeze"):
            po, _ = restore_time(kind, {"character": "punch", "punchStyle": "original"}, "orange")
            pk, _ = restore_time(kind, {"character": "james"}, "pink")
            pairs[kind] = (po, pk)
            good = (po is not None and pk is not None and po <= (2.0 if kind != "freeze" else 5.0)
                    and pk <= (2.0 if kind != "freeze" else 5.0) and pk <= po + (.6 if kind == "freeze" else .35))
            check(f"real: pink restore timing ~= orange on {kind}", good,
                  f"orange={None if po is None else round(po * 1000)}ms pink={None if pk is None else round(pk * 1000)}ms")
    finally:
        try: dt.close_targets()
        except Exception: pass
        dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return True

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("headless", "all"): headless()
    if which in ("real", "all"): real()
    log(f"SUMMARY pass={PASS} fail={FAIL}")
    sys.exit(0 if FAIL == 0 else 1)
