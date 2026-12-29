"""Stage 4: Spider Monkey in the real Windows overlay.

Usage: python tests/spider_monkey_test.py [headless|real|all]
Headless drives index.html#film with the desktop engine scripts (punch_variants + pan_james + spider_monkey).
Real launches the built Windows app with an isolated settings file and clicks the real picker controls.
Log: reports/spider-monkey-evidence.log (override with MC_TEST_LOG).
"""
import base64, io, os, shutil, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "spider-monkey-evidence.log"))
sys.path.insert(0, str(HERE))
_LOG = Path(os.environ["MC_TEST_LOG"]); _LOG.parent.mkdir(parents=True, exist_ok=True); _LOG.write_text("", encoding="utf-8")

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg); print(line, flush=True)
    with _LOG.open("a", encoding="utf-8") as f: f.write(line + "\n")

URL = (ROOT / "index.html").as_uri() + "#film"
SCRIPTS = [(ROOT / "desktop" / "app" / "src" / n).read_text(encoding="utf-8") for n in ("punch_variants.js", "pan_james.js", "spider_monkey.js")]
PASS = 0; FAIL = 0

def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + f" {name}" + (f": {detail}" if detail else ""))

BASE = {"character": "spider", "spiderSize": "medium", "spiderLook": [0,0,0,0,0,0,0,0,0],
        "spiderWalks": {"walk": True, "upright": True, "swing": True}, "punchStyle": "original", "size": "medium",
        "walks": {"drag": True, "carry": True, "hug": True}, "volume": True, "theme": "light", "version": "1.4.0", "apps": []}

def open_film(browser, errors=None):
    pg = browser.new_page(viewport={"width": 900, "height": 600})
    if errors is not None:
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    for s in SCRIPTS: pg.add_init_script(s)
    pg.goto(URL); pg.wait_for_timeout(450)
    pg.evaluate("""base => { window.__base = base;
      window.__ev = (type, x, y, extra = {}) => document.body.dispatchEvent(new PointerEvent(type, {bubbles: true, pointerType: 'mouse', clientX: x, clientY: y, ...extra}));
      window.__set = extra => __mcSettings(Object.assign({}, window.__base, extra));
    }""", BASE)
    return pg

RESET = """([x, y, extra]) => {
  if (window.__mcLoading) window.__mcLoading(false);
  grab = null; got = false;
  window.__ev('pointermove', x, y, {buttons: 0});
  window.__set({character: 'punch'});
  window.__ev('pointermove', x, y, {buttons: 0});
  __mcSettings(Object.assign({}, window.__base, {character: 'spider'}, extra || {}));
  for (let i = 0; i < 80; i++) update(1 / 60);
  draw();
}"""

def reset(pg, x=450, y=300, extra=None):
    pg.evaluate(RESET, [x, y, extra or {}])

def bbox(pg):
    return pg.evaluate("""() => { const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height; let x0 = w, y0 = h, x1 = -1, y1 = -1, n = 0;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const a = d[(y * w + x) * 4 + 3]; if (a > 20) { n++; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
      return {x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1, n}; }""")

def crop_canvas(pg, name):
    d = pg.evaluate("cv.toDataURL('image/png')")
    im = Image.open(io.BytesIO(base64.b64decode(d.split(",", 1)[1]))).convert("RGBA")
    bg = Image.new("RGB", im.size, "#e8f3df"); bg.paste(im, mask=im)
    ImageDraw.Draw(bg).text((8, 6), name, fill="#2f2b25")
    return bg

KEYS = ["Type", "Face", "Face colour", "Mouth", "Ears", "Eyes", "Eye colour", "Hair", "Fur"]

def headless():
    log("== headless: Spider Monkey geometry/click point, look tabs + Type, size, walks, clicks, drag, scroll, volume, loading, sleep/wake, pause ==")
    errors = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = open_film(b, errors)
        # geometry / click point at all sizes
        ok = True; det = []; boxes = {}
        for size, want_sz in (("small", 0.91), ("medium", 1.3), ("large", 1.82)):
            reset(pg, 450, 300, {"spiderSize": size})
            r = pg.evaluate("""() => { const f = __mcSpider, t = g.getTransform(), m = new DOMMatrix(getComputedStyle(cv).transform), d = DPR;
              const lx = (t.a * f.SPOT[0] + t.e) / d, ly = (t.d * f.SPOT[1] + t.f) / d;
              const d0 = g.getImageData(Math.round(lx * d), Math.round(ly * d), 1, 1).data;
              const img = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < img.length; i += 4) if (img[i] > 8) n++;
              return {SZ: f.SZ, spot: f.SPOT, local: [lx, ly], screen: [m.e + lx, m.f + ly], dot: [...d0], cw: cv.width, ch: cv.height, dpr: d,
                cssw: getComputedStyle(cv).width, cssh: getComputedStyle(cv).height, matrix: [m.a, m.b, m.c, m.d], n, state: f.state};
            }""")
            bb = bbox(pg); boxes[size] = bb
            good = (abs(r["SZ"] - want_sz) < 1e-3 and r["spot"] == [-56, -94] and abs(r["local"][0] - 344) < .05 and abs(r["local"][1] - 326) < .05 and
                    abs(r["screen"][0] - 450) < .15 and abs(r["screen"][1] - 300) < .15 and
                    r["dot"][3] > 200 and r["dot"][0] > 160 and 40 < r["dot"][1] < 140 and r["dot"][2] < 80 and
                    r["cw"] == int(800 * r["dpr"]) and r["ch"] == int(720 * r["dpr"]) and r["cssw"] == "800px" and r["cssh"] == "720px" and
                    r["matrix"] == [1, 0, 0, 1] and r["n"] > 1000)
            ok = ok and good
            if not good: det.append(str(r))
        rsize = (boxes["small"]["h"], boxes["medium"]["h"], boxes["large"]["h"])
        scale_ok = boxes["small"]["h"] < boxes["medium"]["h"] < boxes["large"]["h"] and abs(rsize[0] / rsize[1] - .7) < .12 and abs(rsize[2] / rsize[1] - 1.4) < .12
        check("geometry/click point [-56,-94] at small/medium/large; 800x720 canvas; dot lands on pointer", ok and scale_ok, f"{det[:2]} bbox heights {rsize}")
        # all poses stay inside at every size
        clip_bad = []
        actions = [("sit",""),("walk","walk"),("upright","upright"),("swing","swing"),("run","run"),("tap","tap"),("middle","middle"),("right","right"),
                   ("drag","drag"),("scrollup","scrollup"),("scrolldown","scrolldown"),("up","up"),("down","down"),("mute","mute"),("load","load"),
                   ("sleep","sleep"),("wake","wake"),("dizzy","dizzy")]
        for size in ("small", "medium", "large"):
            for name, act in actions:
                reset(pg, 450, 300, {"spiderSize": size})
                edge = pg.evaluate("""act => {
                  const ev = window.__ev, f = __mcSpider;
                  if (['walk','upright','swing','run'].includes(act)) {
                    __set({spiderWalks: {walk: act === 'walk' || act === 'run', upright: act === 'upright', swing: act === 'swing'}});
                    let x = 450; for (let i = 1; i <= 130; i++) { x += 1.6; ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); }
                  } else if (act === 'tap' || act === 'middle' || act === 'right') {
                    const b = act === 'tap' ? 0 : act === 'middle' ? 1 : 2, bit = b === 0 ? 1 : b === 1 ? 4 : 2;
                    ev('pointerdown', 450, 300, {button: b, buttons: bit}); for (let i = 0; i < 10; i++) update(1 / 60);
                  } else if (act === 'drag') { grab = [38, 20]; got = true; for (let i = 0; i < 50; i++) update(1 / 60); }
                  else if (act === 'scrollup') { dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true})); for (let i = 0; i < 25; i++) update(1 / 60); }
                  else if (act === 'scrolldown') { dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true})); for (let i = 0; i < 25; i++) update(1 / 60); }
                  else if (act === 'up' || act === 'down' || act === 'mute') { window.__mcVolume(act === 'up' ? 1 : act === 'down' ? -1 : 0); for (let i = 0; i < 45; i++) update(1 / 60); }
                  else if (act === 'load') { window.__mcLoading(true); for (let i = 0; i < 80; i++) update(1 / 60); }
                  else if (act === 'sleep') { for (let i = 0; i < 500; i++) update(1 / 60); }
                  else if (act === 'wake') { for (let i = 0; i < 500; i++) update(1 / 60); ev('pointermove', 560, 300, {buttons: 0}); for (let i = 0; i < 20; i++) update(1 / 60); }
                  else if (act === 'dizzy') { window.__mcSpider.setWalkModes(['walk']); let p = 450; for (let k = 0; k < 4; k++) { for (let i = 0; i < 4; i++) { p = p === 450 ? 520 : 450; ev('pointermove', p, 300, {buttons: 0}); update(1 / 60); } } for (let i = 0; i < 30; i++) update(1 / 60); }
                  draw();
                  const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height; let e = 0;
                  for (let x = 0; x < w; x++) { if (d[x * 4 + 3] > 8) e++; if (d[((h - 1) * w + x) * 4 + 3] > 8) e++; }
                  for (let y = 0; y < h; y++) { if (d[(y * w) * 4 + 3] > 8) e++; if (d[(y * w + w - 1) * 4 + 3] > 8) e++; }
                  return e;
                }""", act)
                if edge: clip_bad.append((size, name, edge))
        check("Spider at small/medium/large: all poses stay inside the 800x720 canvas without cutoffs", not clip_bad, str(clip_bad[:8]))
        # heartbeat page clock
        reset(pg); t0 = pg.evaluate("clock"); pg.evaluate("() => { for (let i=0;i<12;i++) update(1/60); }"); t1 = pg.evaluate("clock")
        check("page clock advances while Spider updates (overlay heartbeat stays fresh)", t1 - t0 > .15, f"delta={t1 - t0:.3f}")
        # all 9 look tabs
        reset(pg); baseline = pg.evaluate("cv.toDataURL()"); imgs = []; picks = []
        pick_vals = [1, 1, 3, 1, 2, 1, 3, 2, 2]   # Face colour 3 Rose / Eye colour 3 Blue differ from Natural default; Small ears are invisible under Natural fur so use Big (2)
        for k in range(9):
            arr = [0] * 9; arr[k] = pick_vals[k]
            r = pg.evaluate("""arr => { __set({spiderLook: arr}); draw(); return {img: cv.toDataURL(), pick: Object.assign({}, __mcSpider.pick)}; }""", arr)
            imgs.append(r["img"]); picks.append(r["pick"])
        back = pg.evaluate("""() => { __set({spiderLook: [0,0,0,0,0,0,0,0,0]}); draw(); return cv.toDataURL(); }""")
        all_pick = all(picks[k][KEYS[k]] == pick_vals[k] for k in range(9))
        check("all 9 look tabs update Spider immediately and restore defaults", len(set(imgs + [baseline])) == 10 and all_pick and back == baseline, f"distinct={len(set(imgs + [baseline]))} picks={all_pick} restored={back == baseline}")
        # Type changes only Hair/Fur; Face and Eye colour stay (Peach skin + Dark eye colour)
        before = [0, 1, 1, 0, 0, 0, 1, 0, 0]   # Type 0, Face Heart, Face colour Peach, Eye colour Dark
        pg.evaluate("arr => { __set({spiderLook: arr}); draw(); }", before)
        c0 = pg.evaluate("Object.assign({}, __mcSpider.colors)")
        after = [2, 1, 1, 0, 0, 0, 1, 2, 5]     # Type Honey -> Hair Halo (2), Fur Honey (5)
        pg.evaluate("arr => { __set({spiderLook: arr}); draw(); }", after)
        c1 = pg.evaluate("Object.assign({}, __mcSpider.colors)")
        pk = pg.evaluate("Object.assign({}, __mcSpider.pick)")
        good = (c0["skin"] == "#f3c0a6" and c1["skin"] == "#f3c0a6" and c1["skin"] != "#7d726e" and
                c1["iris"] == 0 and c1["pupil"] == 0 and c1["hair"] == "halo" and c1["body"] == "#f0cd94" and
                pk["Face"] == 1 and pk["Face colour"] == 1 and pk["Eye colour"] == 1 and pk["Hair"] == 2 and pk["Fur"] == 5 and pk["Type"] == 2)
        check("Type changes only Hair/Fur; Face and Eye colour stay unchanged", good, f"skin={c0['skin']}->{c1['skin']} iris={c1['iris']}/{c1['pupil']} hair={c1['hair']} body={c1['body']} pick={pk}")
        # walk switches
        def move_test(extra, steps=150):
            reset(pg, 450, 300, extra)
            pg.evaluate("""steps => { let x = 450; for (let i = 1; i <= steps; i++) { x += 1.6; window.__ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); } draw(); }""", steps)
            return pg.evaluate("() => ({mode: __mcSpider.mode, state: __mcSpider.state, moving: __mcSpider.pet.moving, on: Object.assign({}, __mcSpider.onPose)})")
        rw = move_test({"spiderWalks": {"walk": True, "upright": False, "swing": False}})
        ru = move_test({"spiderWalks": {"walk": False, "upright": True, "swing": False}})
        rs = move_test({"spiderWalks": {"walk": False, "upright": False, "swing": True}})
        ro = move_test({"spiderWalks": {"walk": False, "upright": False, "swing": False}})
        good = (rw["mode"] == "walk" and rw["state"] == "walk" and rw["on"]["walk"] > .8 and
                ru["mode"] == "upright" and ru["state"] == "upright" and ru["on"]["upright"] > .8 and
                rs["mode"] == "swing" and rs["state"] == "swing" and rs["on"]["swing"] > .8 and
                ro["state"] == "sit" and not ro["moving"] and ro["on"]["walk"] < .1 and ro["on"]["upright"] < .1 and ro["on"]["swing"] < .1)
        check("walk switches: Walk/Upright/Swing each drive their move; all-off falls back to sitting", good, f"walk={rw} upright={ru} swing={rs} off={ro}")
        reset(pg, 450, 300); seq = []
        for burst in range(3):
            sx = 450 + burst * 64
            seq.append(pg.evaluate("""sx => { let x = sx; for (let i = 1; i <= 40; i++) { x += 1.6; __ev('pointermove', x, 300, {buttons: 0}); update(1 / 60); } const seen = __mcSpider.state; draw(); return seen; }""", sx))
            pg.evaluate("""() => { for (let i = 0; i < 40; i++) update(1 / 60); }""")
        check("enabled walk styles cycle (first three set-offs cover all three moves)", set(seq) == {"walk", "upright", "swing"}, str(seq))
        # clicks / double-click
        reset(pg); states = []
        for button, bit in ((0, 1), (1, 4), (2, 2)):
            pg.evaluate("""([button, bit]) => { __ev('pointerdown', 450, 300, {button, buttons: bit}); for (let i=0;i<8;i++) update(1/60); draw(); }""", [button, bit])
            states.append(pg.evaluate("() => ({paw: __mcSpider.pet.paw, tap: __mcSpider.pet.tap})"))
            pg.evaluate("() => { __ev('pointerup', 450, 300, {button: 0, buttons: 0}); for (let i = 0; i < 60; i++) update(1/60); }")
        pg.evaluate("""() => { __ev('pointerdown', 450, 300, {button: 0, buttons: 1}); update(1/60); __ev('pointerup', 450,300,{button:0,buttons:0}); for(let i=0;i<8;i++) update(1/60); __ev('pointerdown', 450, 300, {button: 0, buttons: 1}); update(1/60); }""")
        dbl = pg.evaluate("() => ({paw: __mcSpider.pet.paw, tap: __mcSpider.pet.tap})")
        pg.evaluate("() => { __ev('pointerup', 450, 300, {button: 0, buttons: 0}); for(let i=0;i<60;i++) update(1/60); draw(); }")
        good = (states[0]["paw"] == -1 and states[0]["tap"] < .5 and states[1]["paw"] == 0 and states[1]["tap"] < .5 and
                states[2]["paw"] == 1 and states[2]["tap"] < .5 and dbl["paw"] == -1 and dbl["tap"] < .05)
        check("left tap (hand), middle (both hands), right (tail), double-click repeats left tap", good, f"{states} dbl={dbl}")
        # drag uses approved file-drag pose via bridge grab state
        reset(pg)
        pg.evaluate("""() => { __ev('pointerdown', 400, 300, {button: 0, buttons: 1}); grab = [38, 20]; got = true; let x = 400; for (let i = 1; i <= 40; i++) { x += 2; __ev('pointermove', x, 300, {buttons: 1}); update(1 / 60); } draw(); }""")
        dr1 = pg.evaluate("() => ({grab: __mcSpider.grabOn, got: __mcSpider.gotFile, hold: __mcSpider.pet.hold})")
        pg.evaluate("""() => { grab = null; got = false; __ev('pointerup', 482, 300, {button: 0, buttons: 0}); for (let i = 0; i < 80; i++) update(1 / 60); draw(); }""")
        dr2 = pg.evaluate("() => ({grab: __mcSpider.grabOn, hold: __mcSpider.pet.hold})")
        check("left-button drag uses Spider's approved file-drag pose (hidden file) and releases", dr1["grab"] and dr1["got"] and dr1["hold"] > .7 and not dr2["grab"] and dr2["hold"] < .1, f"drag={dr1} release={dr2}")
        # scroll
        reset(pg)
        pg.evaluate("() => { dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true})); for (let i=0;i<20;i++) update(1/60); draw(); }")
        sc1 = pg.evaluate("() => ({state: __mcSpider.state, high: __mcSpider.pet.high})")
        pg.evaluate("() => { dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true})); for (let i=0;i<20;i++) update(1/60); draw(); }")
        sc2 = pg.evaluate("() => ({state: __mcSpider.state, high: __mcSpider.pet.high})")
        pg.evaluate("() => { for (let i=0;i<80;i++) update(1/60); draw(); }")
        sc3 = pg.evaluate("() => ({state: __mcSpider.state, high: __mcSpider.pet.high})")
        check("wheel up climbs the vine and wheel down hangs/slides; then returns", sc1["state"] == "climb" and sc1["high"] > 10 and sc2["state"] == "hang" and sc3["state"] == "sit" and sc3["high"] < sc1["high"], f"{sc1} {sc2} {sc3}")
        # volume
        reset(pg); vols = []
        for say in (1, -1, 0):
            pg.evaluate("say => { window.__mcVolume(say); for (let i=0;i<25;i++) update(1/60); draw(); }", say)
            vols.append(pg.evaluate("() => ({state: __mcSpider.state, say: __mcSpider.pet.say, voice: __mcSpider.pet.voice})"))
            pg.evaluate("() => { for (let i=0;i<160;i++) update(1/60); }")
        pg.evaluate("() => { __set({volume: false}); __mcVolume(1); for (let i=0;i<10;i++) update(1/60); }")
        voff = pg.evaluate("() => __mcSpider.state"); pg.evaluate("() => { __set({volume: true}); }")
        check("volume up/down/mute use Spider poses; volume off blocks", [v["state"] for v in vols] == ["loud", "soft", "mute"] and voff != "loud", f"{vols} off={voff}")
        # loading
        reset(pg)
        pg.evaluate("() => { window.__mcLoading(true); for (let i=0;i<100;i++) update(1/60); draw(); }")
        ld1 = pg.evaluate("() => ({state: __mcSpider.state, load: __mcSpider.onPose.load})")
        pg.evaluate("() => { window.__mcLoading(false); for (let i=0;i<100;i++) update(1/60); draw(); }")
        ld2 = pg.evaluate("() => ({state: __mcSpider.state, load: __mcSpider.onPose.load})")
        check("loading uses Spider's ring/swing pose and clears", ld1["state"] == "load" and ld1["load"] > .9 and ld2["state"] != "load" and ld2["load"] < .1, f"{ld1} {ld2}")
        # sleep / wake
        reset(pg); pg.evaluate("() => { for (let i=0;i<500;i++) update(1/60); draw(); }")
        sl = pg.evaluate("() => ({state: __mcSpider.state, sleep: __mcSpider.onPose.sleep, wake: __mcSpider.pet.wake})")
        pg.evaluate("() => { __ev('pointermove', 560, 300, {buttons: 0}); for (let i=0;i<10;i++) update(1/60); draw(); }")
        wk = pg.evaluate("() => ({state: __mcSpider.state, wake: __mcSpider.pet.wake})")
        pg.evaluate("() => { __ev('pointermove', 450, 300, {buttons: 0}); for (let i=0;i<140;i++) update(1/60); draw(); }")
        wk2 = pg.evaluate("() => __mcSpider.pet.wake")
        check("idle sleep and pointer-move wake/yawn work", sl["state"] == "sleep" and sl["sleep"] > .9 and wk["wake"] < 1.9 and wk2 > 1.9, f"sleep={sl} wake={wk} after={wk2}")
        # pause
        reset(pg); pg.evaluate("() => { __ev('pointerdown', 450, 300, {button: 2, buttons: 2}); update(1/60); window.__mcSetPaused(true); }")
        pr = pg.evaluate("() => ({tap: __mcSpider.pet.tap, load: __mcSpider.pet.load, grab: __mcSpider.grabOn, state: __mcSpider.state})")
        pg.evaluate("() => { window.__mcSetPaused(false); for(let i=0;i<20;i++) update(1/60); draw(); }")
        check("pause clears transient Spider pose; resume starts fresh", pr["tap"] == 9 and pr["load"] == 0 and not pr["grab"] and pr["state"] == "sit", str(pr))
        # pose sheet
        log("-- pose sheet for Spider Monkey --")
        shots = []
        def snap(name): shots.append(crop_canvas(pg, name))
        for size in ("small", "medium", "large"):
            reset(pg, 450, 300, {"spiderSize": size}); snap("size " + size)
        changed_vals = [2, 1, 3, 1, 2, 1, 3, 2, 2]
        for k, key in enumerate(KEYS):
            arr = [0] * 9; arr[k] = changed_vals[k]
            reset(pg, 450, 300, {"spiderLook": arr}); snap(key + " changed")
        for mode in ("walk", "upright", "swing"):
            reset(pg, 450, 300, {"spiderWalks": {"walk": mode == "walk", "upright": mode == "upright", "swing": mode == "swing"}})
            pg.evaluate("""() => { let x=450; for(let i=1;i<=110;i++){ x += 1.6; __ev('pointermove', x, 300, {buttons:0}); update(1/60); } draw(); }""")
            snap("walk " + mode)
        for button, label in ((0, "left tap"), (1, "middle click"), (2, "right tail")):
            reset(pg); pg.evaluate("""([b, bit]) => { __ev('pointerdown', 450, 300, {button: b, buttons: bit}); for (let i=0;i<12;i++) update(1/60); draw(); }""", [button, 1 if button == 0 else 4 if button == 1 else 2]); snap(label)
        reset(pg); pg.evaluate("""() => { __ev('pointerdown', 400, 300, {button: 0, buttons: 1}); grab=[38,20]; got=true; let x=400; for(let i=1;i<=30;i++){ x+=2; __ev('pointermove', x, 300, {buttons:1}); update(1/60); } draw(); }"""); snap("drag (hidden file)")
        reset(pg); pg.evaluate("() => { dispatchEvent(new WheelEvent('wheel', {deltaY:-100, bubbles:true})); for(let i=0;i<24;i++) update(1/60); draw(); }"); snap("scroll up")
        reset(pg); pg.evaluate("() => { dispatchEvent(new WheelEvent('wheel', {deltaY:100, bubbles:true})); for(let i=0;i<24;i++) update(1/60); draw(); }"); snap("scroll down")
        for say, label in ((1, "volume up"), (-1, "volume down"), (0, "mute")):
            reset(pg); pg.evaluate("say => { window.__mcVolume(say); for(let i=0;i<40;i++) update(1/60); draw(); }", say); snap(label)
        reset(pg); pg.evaluate("() => { window.__mcLoading(true); for(let i=0;i<80;i++) update(1/60); draw(); }"); snap("loading")
        reset(pg); pg.evaluate("() => { for(let i=0;i<500;i++) update(1/60); draw(); }"); snap("sleep")
        reset(pg); pg.evaluate("() => { for(let i=0;i<500;i++) update(1/60); __ev('pointermove', 560, 300, {buttons:0}); for(let i=0;i<20;i++) update(1/60); draw(); }"); snap("wake")
        w, h = shots[0].size
        sheet = Image.new("RGB", (w * 4, h * ((len(shots) + 3) // 4)), "#e8f3df")
        for i, s in enumerate(shots): sheet.paste(s, (i % 4 * w, i // 4 * h))
        out = ROOT / "reports" / "stage4-poses-spider.png"; sheet.save(out); log(f"pose sheet {out} ({len(shots)} panels)")
        check("headless page errors", not errors, str(errors[:3]))
        b.close()
    return errors

def spider_boxes():
    """CSS boxes (960x640 viewport) of the Spider Monkey picker controls."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 960, "height": 640})
        pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
        pg.wait_for_timeout(300)
        def box(loc):
            r = loc.bounding_box()
            if r is None: raise RuntimeError("missing picker box")
            return (r["x"], r["y"], r["width"], r["height"])
        out = {"prev": box(pg.locator("#prev")), "next": box(pg.locator("#next")), "tabs": {}, "options": {}}
        pg.locator("#next").click()
        pg.wait_for_function("document.querySelector('main').dataset.who === 'spider' && !document.querySelector('main').classList.contains('turning')", timeout=9000)
        pg.wait_for_timeout(200)
        tabs = pg.locator(".tabs button"); names = {}
        for i in range(tabs.count()):
            tb = tabs.nth(i); names[tb.inner_text().strip()] = tb
        for key in KEYS:
            if key not in names: raise RuntimeError("missing Spider tab " + key)
            out["tabs"][key] = box(names[key])
        for key in KEYS:
            names[key].click(); pg.wait_for_timeout(120)
            out["options"][key] = [box(c) for c in pg.locator(".pics label").all()]
        for key, sel in (("size-small", "#size-small"), ("size-medium", "#size-medium"), ("size-large", "#size-large")):
            out[key] = box(pg.locator(".size label", has=pg.locator(sel)))
        for key, sel in (("walk-walk", "walk"), ("walk-upright", "upright"), ("walk-swing", "swing")):
            out[key] = box(pg.locator(".walk label", has=pg.locator(f"input[value={sel}]")))
        b.close()
        return out

def classify_spider(im):
    cols = {"black_body": (117, 103, 91), "black_dark": (51, 43, 39), "black_belly": (211, 199, 182),
            "peach_skin": (243, 192, 166), "rose_skin": (238, 159, 147), "gray_skin": (125, 114, 110),
            "honey_body": (240, 205, 148), "honey_limb": (227, 184, 118), "honey_belly": (249, 235, 203),
            "honey_cap": (217, 127, 44), "silver_body": (165, 168, 173), "silver_limb": (107, 110, 117),
            "silver_head": (141, 144, 150), "blue_iris": (127, 176, 230),
            "punch_fur": (131, 120, 108), "punch_newfur": (138, 122, 107)}
    counts = im.getcolors(maxcolors=im.width * im.height) or []
    return {k: sum(n for n, c in counts if max(abs(a - b) for a, b in zip(c, rgb)) <= 2) for k, rgb in cols.items()}

def real():
    log("== real Windows app: Spider picker tabs/Type, size/walks, immediate overlay, Light/Dark screenshots, persistence, click, pause/resume, Punch return ==")
    import desktop_test as dt, tray_test as tt, settings_test as st
    sb = spider_boxes()
    dt.restore_cursors(); dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-spider-")
    path = Path(tmp) / "settings.txt"
    want_look = [2, 1, 1, 1, 2, 1, 1, 2, 5]
    want_str = ",".join(map(str, want_look))
    dpr = dt.user32.GetDpiForSystem() / 96.0
    spot = (280, 300)

    def click_box(hwnd, box, hold=.08):
        cx, cy, w, h, scale = st.client_rect(hwnd)
        bx, by, bw, bh = box
        st.click_at((int(round(cx + (bx + bw / 2) * scale)), int(round(cy + (by + bh / 2) * scale))), hold=hold)

    def wait_saved(fn, timeout=3.5):
        end = time.perf_counter() + timeout; got = None
        while time.perf_counter() < end:
            got = fn(st.read_settings(path))
            if got: return got
            time.sleep(0.1)
        return False

    def wait_look(arr, timeout=3.5):
        want = ",".join(map(str, arr))
        return wait_saved(lambda s: s.get("spider.look") == want and s, timeout)

    def grab(p, hwnd, theme, tag=None, wait=.7, save=False, css_spot=spot):
        cx, cy, w, h, scale = st.client_rect(hwnd)
        px, py = int(round(cx + css_spot[0] * scale)), int(round(cy + css_spot[1] * scale))
        dt.set_cursor(px, py); time.sleep(wait)
        if save:
            st.wait_loading_done(p); time.sleep(.25)
        sw, sh = dt.user32.GetSystemMetrics(0), dt.user32.GetSystemMetrics(1)
        rw, rh = min(int(680 * dpr), sw), min(int(720 * dpr), sh)
        left = max(0, min(int(px - 200 * dpr), sw - rw)); top = max(0, min(int(py - 320 * dpr), sh - rh))
        im = dt.FastScreen().shot(left, top, rw, rh)
        if tag:
            out = ROOT / "reports" / f"stage4-real-spider-{tag}-{theme}.png"; im.save(out)
            log(f" screenshot {out} counts={classify_spider(im)}")
        return classify_spider(im), im

    def overlay_feature(key, c, prev_c, im, prev_im):
        if key == "Face colour": return c["rose_skin"] > 20
        if key == "Eye colour": return c["blue_iris"] > 2
        if key == "Fur": return c["silver_body"] > 100 and c["silver_limb"] > 50
        if key == "Ears": return c["black_dark"] > prev_c["black_dark"]
        return im.tobytes() != prev_im.tobytes()

    try:
        p = dt.Punch("spider-real-light", env={"MC_SETTINGS": str(path), "MC_THEME": "light"})
        try:
            if not dt.start_replace(p): return False
            hwnd, _, _ = st.open_settings_from_tray(p)
            if not hwnd:
                log("FAIL no settings window"); return False
            time.sleep(.5)
            # picker: Punch -> next character (Spider Monkey)
            click_box(hwnd, sb["next"]); time.sleep(2.4)
            saved_char = st.read_settings(path).get("character")
            check("real: next arrow selects Spider Monkey and saves character=spider", saved_char == "spider", f"saved={saved_char}")
            st.close_sheet(hwnd); time.sleep(.2)
            c0, im0 = grab(p, hwnd, "light", "default", wait=.8, save=True)
            good0 = c0["black_body"] > 400 and c0["black_dark"] > 600 and c0["black_belly"] > 100 and c0["honey_body"] < 50
            check("real light: overlay shows default black Spider immediately over the picker", good0, str(c0))
            # every non-Type tab then Type, choosing visibly different options; check saved array and immediate overlay change
            look = [0] * 9; prev_c, prev_im = c0, im0; step_bad = []; step_log = []
            visible_steps = [("Face", 1), ("Face colour", 3), ("Mouth", 1), ("Ears", 2), ("Eyes", 1), ("Eye colour", 3), ("Hair", 3), ("Fur", 3)]
            for key, idx in visible_steps:
                click_box(hwnd, sb["tabs"][key]); time.sleep(.16)
                click_box(hwnd, sb["options"][key][idx]); time.sleep(.16)
                look[KEYS.index(key)] = idx
                saved_ok = wait_look(look)
                c, im = grab(p, hwnd, "light", "after-" + key.replace(" ", "-").lower(), wait=.45, save=True)
                feature = overlay_feature(key, c, prev_c, im, prev_im)
                step_log.append(f"{key}={idx} saved={bool(saved_ok)} feature={feature}")
                if not (saved_ok and feature): step_bad.append(f"{key}={idx} saved={bool(saved_ok)} feature={feature} counts={c}")
                prev_c, prev_im = c, im
            # Type Honey: changes only Hair (Halo=2) and Fur (Honey=5); keeps Rose face and Blue eye
            click_box(hwnd, sb["tabs"]["Type"]); time.sleep(.16)
            click_box(hwnd, sb["options"]["Type"][2]); time.sleep(.16)
            type_look = [2, 1, 3, 1, 2, 1, 3, 2, 5]
            saved_type = wait_look(type_look)
            ct, imt = grab(p, hwnd, "light", "type-honey", wait=.5, save=True)
            type_ok = bool(saved_type) and ct["honey_body"] > 300 and ct["honey_limb"] > 200 and ct["honey_cap"] > 50 and ct["rose_skin"] > 20 and ct["blue_iris"] > 2 and ct["gray_skin"] < 50
            step_log.append(f"Type=2 saved={bool(saved_type)} type_ok={type_ok}")
            if not type_ok: step_bad.append(f"Type=2 saved={bool(saved_type)} counts={ct}")
            check("real: all 9 picker tabs save and redraw the overlay immediately", not step_bad, "; ".join(step_log + step_bad))
            check("real: Type Honey changes only Hair/Fur and keeps Face colour Rose + Eye colour Blue", type_ok,
                  f"saved={saved_type} honey={ct['honey_body']}/{ct['honey_limb']}/{ct['honey_cap']} rose={ct['rose_skin']} blue={ct['blue_iris']} gray={ct['gray_skin']}")
            # exact final look: Peach face + Dark eye survive a Type change; Hair/Fur follow Type Honey
            click_box(hwnd, sb["tabs"]["Face colour"]); time.sleep(.16); click_box(hwnd, sb["options"]["Face colour"][1]); time.sleep(.16)
            look2 = [2, 1, 1, 1, 2, 1, 3, 2, 5]; ok_peach = wait_look(look2)
            click_box(hwnd, sb["tabs"]["Eye colour"]); time.sleep(.16); click_box(hwnd, sb["options"]["Eye colour"][1]); time.sleep(.16)
            ok_dark = wait_look(want_look)
            # clean sheet backdrop: no picker previews/thumbnails pollute the colour counts
            st.open_sheet(hwnd); time.sleep(.35)
            cd, imd = grab(p, hwnd, "light", "sheet-medium", wait=.8, save=True, css_spot=(300, 300))
            st.close_sheet(hwnd); time.sleep(.25)
            check("real: Peach face and Dark eye survive Type Honey and remain saved (Own grey skin and blue iris absent)",
                  bool(ok_peach) and bool(ok_dark) and cd["peach_skin"] > 100 and cd["rose_skin"] < 30 and cd["gray_skin"] < 30 and cd["blue_iris"] < 30 and cd["honey_body"] > 300,
                  f"peach_saved={bool(ok_peach)} dark_saved={bool(ok_dark)} skin={cd['peach_skin']} rose={cd['rose_skin']} gray={cd['gray_skin']} blue={cd['blue_iris']} honey={cd['honey_body']}")
            # size: own size.spider only; clean sheet captures show the overlay growing/shrinking
            click_box(hwnd, sb["size-large"]); time.sleep(.2)
            saved_l = wait_saved(lambda s: s.get("size.spider") == "large" and s.get("size") == "medium" and s, 2.0)
            st.open_sheet(hwnd); time.sleep(.35)
            cl, iml = grab(p, hwnd, "light", "sheet-large", wait=.8, save=True, css_spot=(300, 300))
            st.close_sheet(hwnd); time.sleep(.25)
            click_box(hwnd, sb["size-small"]); time.sleep(.2)
            saved_s = wait_saved(lambda s: s.get("size.spider") == "small" and s.get("size") == "medium" and s, 2.0)
            st.open_sheet(hwnd); time.sleep(.35)
            cs, ims = grab(p, hwnd, "light", "sheet-small", wait=.8, save=True, css_spot=(300, 300))
            st.close_sheet(hwnd); time.sleep(.25)
            click_box(hwnd, sb["size-large"]); time.sleep(.2)
            saved_back = wait_saved(lambda s: s.get("size.spider") == "large" and s.get("size") == "medium" and s, 2.0)
            _clm, _ = grab(p, hwnd, "light", "look-light", wait=.8, save=True)
            size_ok = (bool(saved_l) and bool(saved_s) and bool(saved_back) and cl["honey_body"] > cd["honey_body"] * 1.25 and
                       cs["honey_body"] < cd["honey_body"] * .8 and cl["peach_skin"] > cd["peach_skin"] * 1.25 and cs["peach_skin"] < cd["peach_skin"] * .8)
            check("real: Spider Size Large/Small redraws at once and saves size.spider without touching Punch size", size_ok,
                  f"honey medium={cd['honey_body']} large={cl['honey_body']} small={cs['honey_body']}; peach medium={cd['peach_skin']} large={cl['peach_skin']} small={cs['peach_skin']} saved={saved_l.get('size.spider') if saved_l else None}/{saved_s.get('size.spider') if saved_s else None}")
            # walks: all off saves 0/0/0, then Upright only; Punch/James walks untouched
            click_box(hwnd, sb["walk-walk"]); time.sleep(.2)
            click_box(hwnd, sb["walk-swing"]); time.sleep(.2)
            click_box(hwnd, sb["walk-upright"]); time.sleep(.2)
            saved_alloff = wait_saved(lambda s: s.get("walk.spider.walk") == "0" and s.get("walk.spider.upright") == "0" and s.get("walk.spider.swing") == "0" and s, 2.5)
            click_box(hwnd, sb["walk-upright"]); time.sleep(.25)
            saved_walks = wait_saved(lambda s: s.get("walk.spider.walk") == "0" and s.get("walk.spider.upright") == "1" and s.get("walk.spider.swing") == "0" and s, 2.5)
            walks_ok = bool(saved_alloff) and bool(saved_walks) and saved_walks.get("walk.drag") == "1" and saved_walks.get("walk.carry") == "1" and saved_walks.get("walk.hug") == "1"
            check("real: Walk/Upright/Swing switches save all-off then Upright-only without touching Punch walks", walks_ok,
                  f"alloff={saved_alloff.get('walk.spider.walk') if saved_alloff else None}/{saved_alloff.get('walk.spider.upright') if saved_alloff else None}/{saved_alloff.get('walk.spider.swing') if saved_alloff else None} final={saved_walks.get('walk.spider.walk') if saved_walks else None}/{saved_walks.get('walk.spider.upright') if saved_walks else None}/{saved_walks.get('walk.spider.swing') if saved_walks else None}")
            # screenshot over the Light settings sheet
            st.open_sheet(hwnd); time.sleep(.4)
            csheet, _ = grab(p, hwnd, "light", "sheet-light", wait=.8, save=True, css_spot=(300, 300))
            check("real light: Spider final look draws over the settings sheet", csheet["honey_body"] > 300 and csheet["peach_skin"] > 100 and csheet["honey_cap"] > 50, str(csheet))
            st.close_sheet(hwnd); time.sleep(.3)
            # exact click through the overlay while Spider is active
            st.click_control(hwnd, "close"); time.sleep(.5)
            mons = dt.monitors(); _, l, t, r, b, _ = mons[0]
            px0, py0 = (l + r) // 2, (t + b) // 2
            dt.make_targets([("spider", px0 - 320, py0 - 320, px0 + 320, py0 + 320, dpr)])
            dt.set_cursor(px0, py0); time.sleep(.8)
            dt.events.clear(); ex, lat, got, want = tt.target_click((px0, py0))
            check("real Spider: click point exact at the pointer", ex and lat is not None and lat < 100 and got == want == (px0, py0) and dt.cursor_state() == "replaced",
                  f"ex={ex} lat={lat} got={got} want={want}")
            dt.close_targets()
            # pause / resume via tray while Spider is active
            tray = tt.find_tray_hwnd(p.pid)
            labels, clicked = tt.choose(tray, "Pause") if tray else ([], False)
            paused = dt.wait_state("normal", 3.0) is not None
            labels2, clicked2 = tt.choose(tray, "Resume") if tray else ([], False)
            resumed = dt.wait_state("replaced", 4.0) is not None
            good = paused and resumed and p.alive() and dt.cursor_state() == "replaced"
            check("real Spider: Pause restores normal pointer and Resume restores the red dot", good, f"pause={paused} resume={resumed} alive={p.alive()} cursor={dt.cursor_state()}")
            dt.park()
        finally:
            try: p.close()
            except Exception: pass
            dt.close_targets(); dt.restore_cursors()

        # restart in Dark with same settings file: final look/size/walk switches persisted, overlay draws them
        p = dt.Punch("spider-real-dark", env={"MC_SETTINGS": str(path), "MC_THEME": "dark"})
        try:
            if not dt.start_replace(p): return False
            hwnd, _, _ = st.open_settings_from_tray(p)
            if not hwnd:
                log("FAIL no settings window after restart"); return False
            time.sleep(.6)
            saved = st.read_settings(path)
            good = (saved.get("character") == "spider" and saved.get("spider.look") == want_str and saved.get("size.spider") == "large" and
                    saved.get("walk.spider.walk") == "0" and saved.get("walk.spider.upright") == "1" and saved.get("walk.spider.swing") == "0" and
                    saved.get("size") == "medium" and saved.get("walk.drag") == "1")
            check("real: Spider look/size/walks survive restart on disk", good, str(saved))
            st.close_sheet(hwnd); time.sleep(.2)
            c_dark, _ = grab(p, hwnd, "dark", "look-dark", wait=.8, save=True)
            dark_ok = (c_dark["honey_body"] > 300 and c_dark["honey_limb"] > 200 and c_dark["peach_skin"] > 100 and
                       c_dark["honey_cap"] > 50 and c_dark["gray_skin"] < 50 and c_dark["blue_iris"] < 30)
            check("real dark: persisted Large Spider look draws with Peach skin, Dark eyes and no blue", dark_ok, str(c_dark))
            # switch back to Punch: previous arrow from Spider goes to Punch
            click_box(hwnd, sb["prev"]); time.sleep(2.4)
            saved = st.read_settings(path)
            check("real: previous arrow from Spider returns to Punch and saves character=punch", saved.get("character") == "punch", f"saved={saved.get('character')}")
            c_p, _ = grab(p, hwnd, "dark", "punch-back-dark", wait=.8, save=True)
            back_ok = c_p["punch_fur"] > 1200 and c_p["honey_body"] < max(60, c_dark["honey_body"] * .12) and c_p["black_body"] < max(60, c_dark["honey_body"] * .12)
            check("real dark: Punch Original draws again after Spider (no honey fur or Spider black body)", back_ok,
                  f"punch_fur={c_p['punch_fur']} honey={c_p['honey_body']} black={c_p['black_body']}")
            dt.kill(p.pid); dt.wait_state("normal", 3.0); time.sleep(.4)
            check("real: crash still restores the normal pointer with Spider engine loaded", dt.cursor_state() == "normal")
        finally:
            try: p.close()
            except Exception: pass
            dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    finally:
        dt.restore_cursors()
    return True

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("headless", "all"): headless()
    if which in ("real", "all"): real()
    log(f"SUMMARY pass={PASS} fail={FAIL}")
    sys.exit(0 if FAIL == 0 else 1)
