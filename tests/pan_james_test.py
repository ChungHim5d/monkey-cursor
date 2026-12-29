"""Stage 3: Pan & James in the real Windows overlay.

Usage: python tests/pan_james_test.py [headless|real|all]
Headless drives index.html#film with the desktop engine scripts (punch_variants.js + pan_james.js).
Real launches the built Windows app with an isolated settings file and clicks the real picker controls.
Log: reports/pan-james-evidence.log (override with MC_TEST_LOG).
"""
import base64, io, os, shutil, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "pan-james-evidence.log"))
sys.path.insert(0, str(HERE))
_LOG = Path(os.environ["MC_TEST_LOG"]); _LOG.parent.mkdir(parents=True, exist_ok=True)
_LOG.write_text("", encoding="utf-8")

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line, flush=True)
    with _LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

URL = (ROOT / "index.html").as_uri() + "#film"
VARIANT_JS = (ROOT / "desktop" / "app" / "src" / "punch_variants.js").read_text(encoding="utf-8")
PAN_JS = (ROOT / "desktop" / "app" / "src" / "pan_james.js").read_text(encoding="utf-8")
SPIDER_JS = (ROOT / "desktop" / "app" / "src" / "spider_monkey.js").read_text(encoding="utf-8")
PASS = 0; FAIL = 0

def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + f" {name}" + (f": {detail}" if detail else ""))

def open_film(browser, errors=None):
    pg = browser.new_page(viewport={"width": 900, "height": 600})
    if errors is not None:
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    pg.add_init_script(VARIANT_JS)
    pg.add_init_script(PAN_JS)
    pg.add_init_script(SPIDER_JS)
    pg.goto(URL); pg.wait_for_timeout(450)
    pg.evaluate("""() => {
      window.__ev = (type, x, y, extra = {}) => document.body.dispatchEvent(new PointerEvent(type, {bubbles: true, pointerType: 'mouse', clientX: x, clientY: y, ...extra}));
      window.__base = {character: 'james', jamesSize: 'medium', jamesLook: [0,0,0,0,0,0,0], jamesWalks: {lazy: true, ride: true, gallop: true},
        punchStyle: 'original', size: 'medium', walks: {drag: true, carry: true, hug: true}, volume: true, theme: 'light', version: '1.4.0', apps: []};
      window.__set = extra => __mcSettings(Object.assign({}, window.__base, extra));
    }""")
    return pg

RESET = """([x, y, extra]) => {
  if (window.__mcLoading) window.__mcLoading(false);
  window.__ev('pointermove', x, y, {buttons: 0});
  window.__set({character: 'punch'});
  window.__ev('pointermove', x, y, {buttons: 0});
  const s = Object.assign({character: 'james'}, extra || {});
  __mcSettings(Object.assign({}, window.__base, s));
  for (let i = 0; i < 90; i++) update(1 / 60);
  draw();
}"""

def reset(pg, x=450, y=300, extra=None):
    pg.evaluate(RESET, [x, y, extra or {}])

PX = "() => { const d = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return n; }"

def bbox(pg):
    return pg.evaluate("""() => { const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height; let x0 = w, y0 = h, x1 = -1, y1 = -1, n = 0;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const a = d[(y * w + x) * 4 + 3]; if (a > 20) { n++; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
      return {x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1, n}; }""")

def crop_canvas(pg, name, cx=None, cy=None, r=210):
    d = pg.evaluate("cv.toDataURL('image/png')")
    im = Image.open(io.BytesIO(base64.b64decode(d.split(",", 1)[1]))).convert("RGBA")
    if cx is None: cx, cy = im.width // 2, im.height // 2
    box = (30, 10, min(im.width, 620), min(im.height, 555))
    c = im.crop(box); bg = Image.new("RGB", c.size, "#e8f3df"); bg.paste(c, mask=c)
    ImageDraw.Draw(bg).text((8, 6), name, fill="#2f2b25")
    return bg

def headless():
    log("== headless: Pan & James geometry, click point, look tabs, size, walks, clicks, double-click, drag, scroll, volume, loading, sleep/wake, pause ==")
    errors = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = open_film(b, errors)
        # geometry / exact click point at all sizes (local 640x560 canvas moved around the pointer)
        ok = True; det = []; boxes = {}
        for size, want_s in (("small", 0.77), ("medium", 1.1), ("large", 1.54)):
            reset(pg, 450, 300, {"jamesSize": size})
            r = pg.evaluate("""() => { const f = __mcPanJames, t = g.getTransform(), d = DPR;
              const m = new DOMMatrix(getComputedStyle(cv).transform);
              const px = t.a * f.SPOT[0] + t.e, py = t.d * f.SPOT[1] + t.f;
              const dot = g.getImageData(Math.round(px), Math.round(py), 1, 1).data;
              const img = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < img.length; i += 4) if (img[i] > 8) n++;
              return {S: f.S, spot: f.SPOT, anchor: f.ANCHOR, dpr: d, local: [px / d, py / d], screen: [m.e + px / d, m.f + py / d], dot: [...dot],
                cw: cv.width, ch: cv.height, cssw: getComputedStyle(cv).width, cssh: getComputedStyle(cv).height,
                matrix: [m.a, m.b, m.c, m.d], pet: [f.pet.x, f.pet.y], n};
            }""")
            bb = bbox(pg); boxes[size] = bb
            good = (abs(r["S"] - want_s) < 1e-3 and r["spot"] == [-52, -96] and r["anchor"] == [240, 270] and
                    abs(r["local"][0] - r["anchor"][0]) < .01 and abs(r["local"][1] - r["anchor"][1]) < .01 and
                    abs(r["screen"][0] - 450) < .15 and abs(r["screen"][1] - 300) < .15 and
                    r["dot"][3] > 200 and r["dot"][0] > 160 and r["dot"][1] < 150 and r["dot"][2] > 70 and
                    r["cw"] == int(640 * r["dpr"]) and r["ch"] == int(560 * r["dpr"]) and
                    r["cssw"] == "640px" and r["cssh"] == "560px" and r["matrix"] == [1, 0, 0, 1] and r["n"] > 1000)
            ok = ok and good
            if not good: det.append(str(r))
        rsize = (boxes["small"]["h"], boxes["medium"]["h"], boxes["large"]["h"])
        scale_ok = boxes["small"]["h"] < boxes["medium"]["h"] < boxes["large"]["h"] and abs(rsize[0] / rsize[1] - .7) < .12 and abs(rsize[2] / rsize[1] - 1.4) < .12
        check("geometry/click point [-52,-96] at small/medium/large; local canvas; dot lands on pointer", ok and scale_ok, f"{det[:2]} bbox heights {rsize}")
        # local canvas must never cut off any approved pose at any size
        clip_bad = []
        actions = [("hug", ""), ("lazy", "move_lazy"), ("ride", "move_ride"), ("gallop", "move_gallop"),
                   ("scrollup", "scrollup"), ("scrolldown", "scrolldown"), ("tap", "tap"), ("clap", "clap"), ("paw", "paw"),
                   ("tug", "tug"), ("up", "volup"), ("down", "voldown"), ("mute", "mute"), ("load", "load"), ("sleep", "sleep"), ("wake", "wake"), ("dizzy", "dizzy")]
        for size in ("small", "medium", "large"):
            for name, act in actions:
                reset(pg, 450, 300, {"jamesSize": size})
                edge = pg.evaluate("""([act, size]) => {
                  const f = __mcPanJames, ev = window.__ev;
                  if (act.startsWith('move_')) { __mcSettings(Object.assign({}, window.__base, {character: 'james', jamesSize: size, jamesWalks: {lazy: act === 'move_lazy', ride: act === 'move_ride', gallop: act === 'move_gallop'}})); let x = 450; for (let i = 1; i <= 140; i++) { x += 1.5; ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); } }
                  else if (act === 'scrollup') { dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true})); for (let i = 0; i < 30; i++) update(1 / 60); }
                  else if (act === 'scrolldown') { dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true})); for (let i = 0; i < 30; i++) update(1 / 60); }
                  else if (act === 'tap') { ev('pointerdown', 450, 300, {button: 0, buttons: 1}); for (let i = 0; i < 8; i++) update(1 / 60); }
                  else if (act === 'clap') { ev('pointerdown', 450, 300, {button: 1, buttons: 4}); for (let i = 0; i < 25; i++) update(1 / 60); }
                  else if (act === 'paw') { ev('pointerdown', 450, 300, {button: 2, buttons: 2}); for (let i = 0; i < 25; i++) update(1 / 60); }
                  else if (act === 'tug') { ev('pointerdown', 400, 300, {button: 0, buttons: 1}); for (let i = 1; i <= 30; i++) { ev('pointermove', 400 + i * 3, 300, {buttons: 1}); update(1 / 60); } }
                  else if (act === 'volup') { window.__mcVolume(1); for (let i = 0; i < 45; i++) update(1 / 60); }
                  else if (act === 'voldown') { window.__mcVolume(-1); for (let i = 0; i < 45; i++) update(1 / 60); }
                  else if (act === 'mute') { window.__mcVolume(0); for (let i = 0; i < 45; i++) update(1 / 60); }
                  else if (act === 'load') { window.__mcLoading(true); for (let i = 0; i < 90; i++) update(1 / 60); }
                  else if (act === 'sleep') { for (let i = 0; i < 900; i++) update(1 / 60); }
                  else if (act === 'wake') { for (let i = 0; i < 900; i++) update(1 / 60); ev('pointermove', 550, 300, {buttons: 0}); for (let i = 0; i < 25; i++) update(1 / 60); }
                  else if (act === 'dizzy') { f.start('dizzy'); for (let i = 0; i < 30; i++) update(1 / 60); }
                  draw();
                  const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height; let e = 0;
                  for (let x = 0; x < w; x++) { if (d[x * 4 + 3] > 8) e++; if (d[((h - 1) * w + x) * 4 + 3] > 8) e++; }
                  for (let y = 0; y < h; y++) { if (d[(y * w) * 4 + 3] > 8) e++; if (d[(y * w + w - 1) * 4 + 3] > 8) e++; }
                  return e;
                }""", [act, size])
                if edge: clip_bad.append((size, name, edge))
        check("Pan & James at small/medium/large: all poses stay inside the local canvas without cutoffs", not clip_bad, str(clip_bad[:8]))
        # the bridge heartbeat reads the page clock; it must keep advancing while James is drawn
        reset(pg)
        t0 = pg.evaluate("clock")
        pg.evaluate("() => { for (let i = 0; i < 12; i++) update(1 / 60); }")
        t1 = pg.evaluate("clock")
        check("page clock advances while James updates (overlay heartbeat stays fresh)", t1 - t0 > .15, f"delta={t1 - t0:.3f}")
        # all seven look tabs
        reset(pg)
        baseline = pg.evaluate("cv.toDataURL()"); looks = []; picks = []
        for k in range(7):
            arr = [0] * 7; arr[k] = 1
            r = pg.evaluate("""arr => { __mcSettings(Object.assign({}, window.__base, {character: 'james', jamesLook: arr})); draw(); return {img: cv.toDataURL(), pick: Object.assign({}, __mcPanJames.pick)}; }""", arr)
            looks.append(r["img"]); picks.append(r["pick"])
        keys = ["Face", "Mouth", "Ears", "Eyes", "Hair", "Skin", "Fur"]
        all_pick = all(picks[k][keys[k]] == 1 for k in range(7))
        back = pg.evaluate("""() => { __mcSettings(Object.assign({}, window.__base, {character: 'james', jamesLook: [0,0,0,0,0,0,0]})); draw(); return cv.toDataURL(); }""")
        check("all 7 look tabs update Pan immediately and restore defaults", len(set(looks + [baseline])) == 8 and all_pick and back == baseline,
              f"distinct={len(set(looks + [baseline]))} picks={all_pick} restored={back == baseline}")
        # walks: each enabled switch alone and all-off fallback; default cycles all three
        def move_test(extra, steps=140):
            reset(pg, 450, 300, extra)
            pg.evaluate("""(steps) => { let x = 450; for (let i = 1; i <= steps; i++) { x += 1.5; window.__ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); } draw(); }""", steps)
            return pg.evaluate("() => ({modes: __mcPanJames.walkModes, style: __mcPanJames.style, mode: __mcPanJames.mode, run: __mcPanJames.pet.run, ride: __mcPanJames.A.ride, lazy: __mcPanJames.A.lazy, moving: __mcPanJames.moving})")
        rl = move_test({"jamesWalks": {"lazy": True, "ride": False, "gallop": False}})
        rr = move_test({"jamesWalks": {"lazy": False, "ride": True, "gallop": False}})
        rg = move_test({"jamesWalks": {"lazy": False, "ride": False, "gallop": True}})
        ro = move_test({"jamesWalks": {"lazy": False, "ride": False, "gallop": False}})
        good = (rl["modes"] == ["lazy"] and rl["style"] == "lazy" and rl["lazy"] > .8 and rl["run"] < .1 and
                rr["modes"] == ["ride"] and rr["style"] == "ride" and rr["ride"] > .8 and rr["run"] < .1 and rr["lazy"] < .1 and
                rg["modes"] == ["gallop"] and rg["style"] == "ride" and rg["ride"] > .8 and rg["run"] > .8 and
                ro["modes"] == ["lazy"] and ro["lazy"] > .8 and ro["run"] < .1)
        check("walk switches: Lazy/Ride/Gallop each drive their own move; all-off falls back to Won't walk", good, f"lazy={rl} ride={rr} gallop={rg} off={ro}")
        # default cycle: three bursts of movement select the three enabled modes
        reset(pg, 450, 300)
        seen_modes = []
        for burst in range(3):
            pg.evaluate("""() => { let x = 450; for (let i = 1; i <= 110; i++) { x += 1.5; window.__ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); } seenMode = __mcPanJames.mode; draw(); }""")
            seen_modes.append(pg.evaluate("seenMode"))
            pg.evaluate("""() => { __ev('pointermove', 450, 300, {buttons: 0}); for (let i = 0; i < 160; i++) update(1 / 60); }""")
        check("default enabled James walks cycle Lazy -> Ride -> Gallop across walks", seen_modes == ["lazy", "ride", "gallop"], str(seen_modes))
        # clicks and double-click
        reset(pg)
        states = []
        for button, bit in ((0, 1), (1, 4), (2, 2)):
            pg.evaluate("""([button, bit]) => { __ev('pointerdown', 450, 300, {button, buttons: bit}); update(1 / 60); draw(); }""", [button, bit])
            states.append(pg.evaluate("() => ({act: __mcPanJames.act, tap: __mcPanJames.pet.tap})"))
            pg.evaluate("""([button, bit]) => { __ev('pointerup', 450, 300, {button, buttons: 0}); for (let i = 0; i < 80; i++) update(1 / 60); draw(); }""", [button, bit])
        pg.evaluate("""() => { __ev('pointerdown', 450, 300, {button: 0, buttons: 1}); update(1/60); __ev('pointerup', 450,300,{button:0,buttons:0}); for (let i=0;i<8;i++) update(1/60); __ev('pointerdown', 450, 300, {button: 0, buttons: 1}); update(1/60); }""")
        dbl = pg.evaluate("() => ({tap: __mcPanJames.pet.tap, act: __mcPanJames.act})")
        pg.evaluate("() => { __ev('pointerup', 450, 300, {button: 0, buttons: 0}); for (let i=0;i<80;i++) update(1/60); draw(); }")
        good = (states[0]["act"] == "" and states[0]["tap"] < .5 and states[1]["act"] == "clap" and states[2]["act"] == "paw" and dbl["tap"] < .05)
        check("left tap, middle clap, right paw; double-click repeats left tap", good, f"{states} dbl={dbl}")
        # drag = approved tug move
        reset(pg)
        pg.evaluate("""() => { __ev('pointerdown', 400, 300, {button: 0, buttons: 1}); for (let i = 1; i <= 10; i++) { __ev('pointermove', 400 + i * 5, 300, {buttons: 1}); update(1 / 60); } draw(); }""")
        drag1 = pg.evaluate("() => ({tug: !!__mcPanJames.tug, A: __mcPanJames.A.tug})")
        pg.evaluate("""() => { __ev('pointerup', 450, 300, {button: 0, buttons: 0}); for (let i = 0; i < 80; i++) update(1 / 60); draw(); }""")
        drag2 = pg.evaluate("() => ({tug: !!__mcPanJames.tug, A: __mcPanJames.A.tug})")
        check("left-button drag uses approved tug pose and releases", drag1["tug"] and drag1["A"] > .2 and not drag2["tug"] and drag2["A"] < .05, f"drag={drag1} release={drag2}")
        # scroll up/down
        reset(pg)
        pg.evaluate("() => { window.dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true})); update(1 / 60); draw(); }")
        sc1 = pg.evaluate("() => ({act: __mcPanJames.act, way: __mcPanJames.log.way})")
        pg.evaluate("() => { for (let i = 0; i < 20; i++) update(1 / 60); window.dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true})); update(1 / 60); draw(); }")
        sc2 = pg.evaluate("() => ({act: __mcPanJames.act, way: __mcPanJames.log.way})")
        pg.evaluate("() => { for (let i = 0; i < 80; i++) update(1 / 60); draw(); }")
        sc3 = pg.evaluate("() => __mcPanJames.act")
        check("wheel scroll up/down rolls the log and ends", sc1 == {"act": "log", "way": 1} and sc2 == {"act": "log", "way": -1} and sc3 == "", f"{sc1} {sc2} {sc3}")
        # volume up/down/mute and volume-off guard
        reset(pg)
        vols = []
        for say in (1, -1, 0):
            pg.evaluate("say => { window.__mcVolume(say); update(1 / 60); draw(); }", say)
            vols.append(pg.evaluate("() => ({act: __mcPanJames.act, A: __mcPanJames.A[__mcPanJames.act] || 0})"))
            pg.evaluate("() => { for (let i = 0; i < 300; i++) update(1 / 60); }")
        pg.evaluate("() => { __mcSettings(Object.assign({}, window.__base, {character: 'james', volume: false})); __mcVolume(1); update(1 / 60); }")
        voloff = pg.evaluate("() => __mcPanJames.act")
        pg.evaluate("() => { __mcSettings(Object.assign({}, window.__base, {character: 'james', volume: true})); }")
        check("volume up/down/mute use approved poses; volume off blocks", [v["act"] for v in vols] == ["up", "down", "mute"] and all(v["A"] >= 0 for v in vols) and voloff == "", f"{vols} off={voloff}")
        # loading
        reset(pg)
        pg.evaluate("() => { window.__mcLoading(true); for (let i = 0; i < 100; i++) update(1 / 60); draw(); }")
        ld1 = pg.evaluate("() => ({act: __mcPanJames.act, A: __mcPanJames.A.load, busy: __mcPanJames.busy})")
        pg.evaluate("() => { window.__mcLoading(false); for (let i = 0; i < 120; i++) update(1 / 60); draw(); }")
        ld2 = pg.evaluate("() => ({act: __mcPanJames.act, A: __mcPanJames.A.load})")
        check("loading uses James's paw-print ring and clears", ld1["act"] == "load" and ld1["A"] > .9 and ld1["busy"] > 0 and ld2["act"] == "" and ld2["A"] < .05, f"{ld1} {ld2}")
        # sleep / wake
        reset(pg)
        pg.evaluate("() => { for (let i = 0; i < 900; i++) update(1 / 60); draw(); }")
        sl = pg.evaluate("() => ({rest: __mcPanJames.pet.rest, dogLie: __mcPanJames.dog.lie})")
        pg.evaluate("() => { __ev('pointermove', 560, 300, {buttons: 0}); for (let i = 0; i < 10; i++) update(1 / 60); draw(); }")
        wk = pg.evaluate("() => ({act: __mcPanJames.act, rest: __mcPanJames.pet.rest})")
        pg.evaluate("() => { for (let i = 0; i < 120; i++) update(1 / 60); draw(); }")
        wk2 = pg.evaluate("() => __mcPanJames.act")
        check("idle sleep and pointer-move wake work", sl["rest"] > .9 and sl["dogLie"] > .9 and wk["act"] == "wake" and wk2 == "", f"sleep={sl} wake={wk} after={wk2}")
        # pause/reset behaviour
        reset(pg)
        pg.evaluate("() => { __ev('pointerdown', 450, 300, {button: 2, buttons: 2}); update(1/60); window.__mcSetPaused(true); }")
        pr = pg.evaluate("() => ({act: __mcPanJames.act, tap: __mcPanJames.pet.tap, tug: __mcPanJames.tug})")
        pg.evaluate("() => { window.__mcSetPaused(false); for (let i=0;i<30;i++) update(1/60); draw(); }")
        pr2 = pg.evaluate("() => __mcPanJames.act")
        check("pause clears transient James pose; resume starts fresh", pr["act"] == "" and pr["tap"] == 9 and pr["tug"] is None and pr2 == "", f"{pr} {pr2}")
        # visual sheet
        log("-- pose sheet for Pan & James --")
        shots = []
        def snap(name, x=450, y=300):
            shots.append(crop_canvas(pg, name, x, y))
        reset(pg, 450, 300); snap("stand")
        reset(pg, 450, 300, {"jamesSize": "large"}); snap("large", 460, 290)
        for size in ("small", "medium", "large"):
            reset(pg, 450, 300, {"jamesSize": size}); snap("size " + size)
        for k, key in enumerate(keys):
            arr = [0] * 7; arr[k] = 1 if key != "Fur" else 2
            reset(pg, 450, 300, {"jamesLook": arr}); snap(key + " changed")
        for mode, extra in [("lazy", {"lazy": True, "ride": False, "gallop": False}), ("ride", {"lazy": False, "ride": True, "gallop": False}), ("gallop", {"lazy": False, "ride": False, "gallop": True})]:
            reset(pg, 450, 300, {"jamesWalks": extra})
            pg.evaluate("() => { let x = 450; for (let i=1;i<=100;i++){ x += 1.5; __ev('pointermove', x, 300, {buttons:0}); update(1/60); } draw(); }")
            snap("walk " + mode, 520, 300)
        for button, label in ((0, "left tap"), (1, "middle clap"), (2, "right paw")):
            reset(pg); pg.evaluate("([b,bit]) => { __ev('pointerdown',450,300,{button:b,buttons:bit}); for(let i=0;i<10;i++) update(1/60); draw(); }", [button, 1 if button == 0 else 4 if button == 1 else 2]); snap(label)
        reset(pg); pg.evaluate("""() => { __ev('pointerdown',400,300,{button:0,buttons:1}); for(let i=1;i<=20;i++){ __ev('pointermove',400+i*4,300,{buttons:1}); update(1/60); } draw(); }"""); snap("drag tug", 450, 300)
        reset(pg); pg.evaluate("() => { window.dispatchEvent(new WheelEvent('wheel',{deltaY:-100,bubbles:true})); for(let i=0;i<25;i++) update(1/60); draw(); }"); snap("scroll up")
        reset(pg); pg.evaluate("() => { window.dispatchEvent(new WheelEvent('wheel',{deltaY:100,bubbles:true})); for(let i=0;i<25;i++) update(1/60); draw(); }"); snap("scroll down")
        for say, label in ((1, "volume up"), (-1, "volume down"), (0, "mute")):
            reset(pg); pg.evaluate("say => { window.__mcVolume(say); for(let i=0;i<80;i++) update(1/60); draw(); }", say); snap(label)
        reset(pg); pg.evaluate("() => { window.__mcLoading(true); for(let i=0;i<90;i++) update(1/60); draw(); }"); snap("loading")
        reset(pg); pg.evaluate("() => { for(let i=0;i<900;i++) update(1/60); draw(); }"); snap("sleep")
        reset(pg); pg.evaluate("() => { for(let i=0;i<900;i++) update(1/60); __ev('pointermove',560,300,{buttons:0}); for(let i=0;i<20;i++) update(1/60); draw(); }"); snap("wake")
        w, h = shots[0].size
        sheet = Image.new("RGB", (w * 4, h * ((len(shots) + 3) // 4)), "#e8f3df")
        for i, s in enumerate(shots): sheet.paste(s, (i % 4 * w, i // 4 * h))
        out = ROOT / "reports" / "stage3-poses-james.png"; sheet.save(out)
        log(f"pose sheet {out} ({len(shots)} panels)")
        check("headless page errors", not errors, str(errors[:3]))
        b.close()
    return errors

def james_boxes():
    """CSS boxes (960x640 viewport) of Pan & James picker controls."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 960, "height": 640})
        pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
        pg.wait_for_timeout(300)
        pg.locator("#prev").click()
        pg.wait_for_function("document.querySelector('main').dataset.who === 'james' && !document.querySelector('main').classList.contains('turning')", timeout=9000)
        pg.wait_for_timeout(200)

        def box(loc):
            r = loc.bounding_box()
            return (r["x"], r["y"], r["width"], r["height"])
        out = {"prev": box(pg.locator("#prev")), "next": box(pg.locator("#next")), "tabs": {}, "options": {}}
        tabs = pg.locator(".tabs button")
        for i in range(tabs.count()):
            b0 = tabs.nth(i); name = b0.inner_text().strip()
            b0.click(); pg.wait_for_timeout(100)
            out["tabs"][name] = box(pg.locator(".tabs button").nth(i))
            out["options"][name] = [box(c) for c in pg.locator(".pics label").all()]
        for key, sel in (("size-small", "#size-small"), ("size-medium", "#size-medium"), ("size-large", "#size-large"),
                         ("walk-lazy", "input[value=lazy]"), ("walk-ride", "input[value=ride]"), ("walk-gallop", "input[value=gallop]")):
            loc = pg.locator(".size label", has=pg.locator(sel)) if key.startswith("size-") else pg.locator(".walk label", has=pg.locator(sel))
            out[key] = box(loc)
        b.close()
        return out

def classify_james(im):
    px = im.load()
    cols = {"denim": (61, 101, 156), "shirt": (207, 227, 246), "pink": (234, 76, 134),
            "brown": (87, 58, 41), "deep": (201, 138, 98), "hair": (42, 32, 28),
            "origfur": (131, 120, 108), "newfur": (138, 122, 107), "ink": (87, 63, 48)}
    return {k: sum(1 for y in range(im.height) for x in range(im.width)
                   if max(abs(a - b) for a, b in zip(px[x, y], c)) <= 2) for k, c in cols.items()}

def real():
    log("== real Windows app: Pan & James picker tabs/size/walks, immediate overlay, Light/Dark screenshots, persistence, click, pause/resume ==")
    import desktop_test as dt, tray_test as tt, settings_test as st
    jb = james_boxes()
    dt.restore_cursors(); dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-james-")
    path = Path(tmp) / "settings.txt"
    want_look = [3, 2, 1, 2, 1, 2, 2]   # Face Round, Mouth Big, Ears Small, Eyes Big, Hair Tuft, Skin Deep, Fur Brown
    keys = ["Face", "Mouth", "Ears", "Eyes", "Hair", "Skin", "Fur"]

    def click_box(hwnd, box, hold=.08):
        cx, cy, w, h, dpr = st.client_rect(hwnd)
        bx, by, bw, bh = box
        st.click_at((int(cx + (bx + bw / 2) * dpr), int(cy + (by + bh / 2) * dpr)), hold=hold)

    def capture(p, hwnd, tag, theme, css_spot=(250, 360)):
        if not st._sheet_is_open(hwnd): st.open_sheet(hwnd)
        cx, cy, w, h, dpr = st.client_rect(hwnd)
        px, py = int(cx + css_spot[0] * dpr), int(cy + css_spot[1] * dpr)
        dt.set_cursor(px, py); time.sleep(0.9); st.wait_loading_done(p); time.sleep(0.35)
        im = dt.FastScreen().shot(px - 110, py - 130, 480, 400)
        out = ROOT / "reports" / f"stage3-real-james-{tag}-{theme}.png"; im.save(out)
        c = classify_james(im); log(f" screenshot {out} counts={c}")
        return c, im

    p = dt.Punch("pan-james-real-light", env={"MC_SETTINGS": str(path), "MC_THEME": "light"})
    try:
        if not dt.start_replace(p): return False
        hwnd, _, _ = st.open_settings_from_tray(p)
        if not hwnd:
            log("FAIL no settings window"); return False
        time.sleep(0.5)
        # picker: Punch -> previous character (Pan & James)
        click_box(hwnd, jb["prev"]); time.sleep(2.0)
        saved_char = st.read_settings(path).get("character")
        check("real: previous arrow selects Pan & James and saves character=james", saved_char == "james", f"saved={saved_char}")
        c0, _ = capture(p, hwnd, "default", "light")
        check("real light: overlay shows Pan & James immediately", c0["denim"] > 1500 and c0["shirt"] > 500 and c0["pink"] > 200 and c0["origfur"] < 80 and c0["ink"] < 80, str(c0))
        st.close_sheet(hwnd); time.sleep(0.3)
        # every look tab through the real picker; verify saved array after each choice
        look = [0] * 7; look_ok = True; look_det = []
        for i, key in enumerate(keys):
            click_box(hwnd, jb["tabs"][key]); time.sleep(0.25)
            click_box(hwnd, jb["options"][key][want_look[i]]); time.sleep(0.3)
            look[i] = want_look[i]
            want = ",".join(map(str, look)); got = None
            end = time.perf_counter() + 3
            while time.perf_counter() < end:
                got = st.read_settings(path).get("james.look")
                if got == want: break
                time.sleep(0.12)
            if got != want:
                look_ok = False; look_det.append(f"{key}: got {got} want {want}")
        check("real: all 7 Pan look tabs save the chosen james.look", look_ok, "; ".join(look_det))
        # size Large for James (Punch size must stay Medium)
        click_box(hwnd, jb["size-large"]); time.sleep(0.6)
        saved = st.read_settings(path)
        check("real: Pan & James Size Large saves size.james without touching Punch size", saved.get("size.james") == "large" and saved.get("size") == "medium",
              f"james={saved.get('size.james')} punch={saved.get('size')}")
        # walks: turn Lazy off and Gallop off, keep Ride on
        click_box(hwnd, jb["walk-lazy"]); time.sleep(0.4)
        click_box(hwnd, jb["walk-gallop"]); time.sleep(0.5)
        saved = st.read_settings(path)
        good = saved.get("walk.james.lazy") == "0" and saved.get("walk.james.ride") == "1" and saved.get("walk.james.gallop") == "0"
        check("real: Lazy/Ride/Gallop switches save immediately", good,
              f"lazy={saved.get('walk.james.lazy')} ride={saved.get('walk.james.ride')} gallop={saved.get('walk.james.gallop')}")
        # updated look + Large over the Light settings sheet
        c1, _ = capture(p, hwnd, "look-light", "light")
        check("real light: chosen look/size redraws James overlay immediately (Brown fur, Large)", c1["brown"] > 120 and c1["deep"] > 120 and c1["denim"] > c0["denim"] * 1.25,
              f"before={c0['denim']} after={c1['denim']} brown={c1['brown']} deep={c1['deep']}")
        # exact click through the overlay while James is active
        st.close_sheet(hwnd); st.click_control(hwnd, "close"); time.sleep(0.5)
        mons = dt.monitors(); _, l, t, r, b, _ = mons[0]
        px0, py0 = (l + r) // 2, (t + b) // 2; dpr = dt.user32.GetDpiForSystem() / 96.0
        dt.make_targets([("james", px0 - 320, py0 - 320, px0 + 320, py0 + 320, dpr)])
        dt.set_cursor(px0, py0); time.sleep(0.8)
        dt.events.clear(); ex, lat, got, want = tt.target_click((px0, py0))
        check("real James: click point exact at the pointer", ex and lat is not None and lat < 100 and got == want == (px0, py0) and dt.cursor_state() == "replaced",
              f"ex={ex} lat={lat} got={got} want={want}")
        dt.close_targets()
        # pause / resume via tray while James is active
        tray = tt.find_tray_hwnd(p.pid)
        labels, clicked = tt.choose(tray, "Pause") if tray else ([], False)
        paused = dt.wait_state("normal", 3.0) is not None
        labels2, clicked2 = tt.choose(tray, "Resume") if tray else ([], False)
        resumed = dt.wait_state("replaced", 4.0) is not None
        good = paused and resumed and p.alive() and dt.cursor_state() == "replaced"
        check("real James: Pause restores normal pointer and Resume restores red dot", good, f"pause={paused} resume={resumed} alive={p.alive()} cursor={dt.cursor_state()}")
        dt.park()
    finally:
        try: p.close()
        except Exception: pass
        dt.close_targets(); dt.restore_cursors()

    # restart in Dark with same settings: all choices persist and still render
    p = dt.Punch("pan-james-real-dark", env={"MC_SETTINGS": str(path), "MC_THEME": "dark"})
    try:
        if not dt.start_replace(p): return False
        hwnd, _, _ = st.open_settings_from_tray(p)
        if not hwnd:
            log("FAIL no settings window after restart"); return False
        time.sleep(0.6)
        saved = st.read_settings(path)
        good = (saved.get("character") == "james" and saved.get("james.look") == ",".join(map(str, want_look)) and
                saved.get("size.james") == "large" and
                saved.get("walk.james.lazy") == "0" and saved.get("walk.james.ride") == "1" and saved.get("walk.james.gallop") == "0")
        check("real: look/size/walks survive restart on disk", good, str(saved))
        c2, _ = capture(p, hwnd, "dark", "dark")
        check("real dark: persisted James look/size draws in overlay", c2["denim"] > 1500 and c2["brown"] > 120 and c2["deep"] > 120 and c2["origfur"] < 2000, str(c2))
        # switch back to Punch (next arrow) and confirm Punch overlay returns
        st.close_sheet(hwnd); time.sleep(0.3)
        click_box(hwnd, jb["next"]); time.sleep(2.0)
        check("real: next arrow from James returns to Punch and saves character=punch", st.read_settings(path).get("character") == "punch", str(st.read_settings(path).get("character")))
        c3, _ = capture(p, hwnd, "punch-back", "dark")
        check("real dark: Punch Original draws again after James (no blue denim character)", c3["origfur"] > 1500 and c3["denim"] < c2["denim"] * 0.35, str(c3))
        dt.kill(p.pid); dt.wait_state("normal", 3.0); time.sleep(0.4)
        check("real: crash still restores the normal pointer with James engine loaded", dt.cursor_state() == "normal")
    finally:
        try: p.close()
        except Exception: pass
        dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return True

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("headless", "all"): headless()
    if which in ("real", "all"): real()
    log(f"SUMMARY pass={PASS} fail={FAIL}")
    sys.exit(0 if FAIL == 0 else 1)
