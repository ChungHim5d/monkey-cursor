"""Stage 2: New and Paper Punch inside the real overlay engine.

Usage: python tests/punch_styles_test.py [headless|real|all]
The headless checks drive index.html#film through every approved move for Original, New and
Paper. The real part drives the built Windows app with an isolated settings file and a plain
target window, then checks style saving, immediate overlay redraw, exact clicks, restart and
the picker state. Log: reports/punch-styles-evidence.log (override with MC_TEST_LOG).
"""
import base64, ctypes, io, json, os, shutil, sys, tempfile, time
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "punch-styles-evidence.log"))
sys.path.insert(0, str(HERE))
_LOG = Path(os.environ["MC_TEST_LOG"])
_LOG.parent.mkdir(parents=True, exist_ok=True)
_LOG.write_text("", encoding="utf-8")

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line, flush=True)
    with _LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

URL = (ROOT / "index.html").as_uri() + "#film"
VARIANT_JS = (ROOT / "desktop" / "app" / "src" / "punch_variants.js").read_text(encoding="utf-8")
PAN_JAMES_JS = (ROOT / "desktop" / "app" / "src" / "pan_james.js").read_text(encoding="utf-8")
SPIDER_JS = (ROOT / "desktop" / "app" / "src" / "spider_monkey.js").read_text(encoding="utf-8")
PASS = 0
FAIL = 0

def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + f" {name}" + (f": {detail}" if detail else ""))

def open_film(browser, style=None, errors=None):
    pg = browser.new_page(viewport={"width": 900, "height": 600})
    if errors is not None:
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    pg.add_init_script(VARIANT_JS)
    pg.add_init_script(PAN_JAMES_JS)
    pg.add_init_script(SPIDER_JS)
    pg.goto(URL)
    pg.wait_for_timeout(350)
    if style:
        pg.evaluate("st => __mcSettings({punchStyle: st, size: 'medium', walks: {drag: true, carry: true, hug: true}, volume: true})", style)
        pg.wait_for_timeout(700)
    return pg

PX = """() => { const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return n; }"""

def headless():
    log("== headless: geometry, click-point transforms, Paper readiness, walks, clicks, drag, scroll, volume, loading, sleep/wake, lean, run, dizzy ==")
    errors = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = open_film(b, errors=errors)
        geom = {"original": (640, 560, [310, 320], [-56, -94]), "new": (420, 360, [210, 215], [-53, -84]), "paper": (420, 360, [210, 215], [-53, -84])}
        ok = True; details = []
        for style in ("original", "new", "paper"):
            if style == "paper":
                pg.evaluate("__mcSettings({punchStyle: 'paper'})"); pg.wait_for_timeout(700)
            for size in ("small", "medium", "large"):
                ew, eh, eroot, espot = geom[style]
                if style != "original" and size == "large":
                    ew, eh, eroot, espot = 640, 560, [320, 315], [-53, -84]   # padded for 1.4x so nothing clips
                r = pg.evaluate("""([style, size, spot, root]) => {
                  __mcSettings({punchStyle: style, size});
                  pet.x = 400; pet.y = 300; goal.x = pet.x; goal.y = pet.y; pet.tap = 9; pet.yaw = -.2; pet.rest = 0; pet.down = 0;
                  pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; pet.load = 0; pet.drag = pet.carry = 0; pet.moving = false;
                  pet.lean = 0; pet.leaned = false; pet.prop = 9; idle = 0;
                  for (let i = 0; i < 3; i++) update(1 / 60); draw();
                  const t = g.getTransform(), m = new DOMMatrix(getComputedStyle(cv).transform), D = DPR;
                  const d = g.getImageData(Math.round((root[0] + spot[0]) * D), Math.round((root[1] + spot[1]) * D), 1, 1).data;
                  const img = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < img.length; i += 4) if (img[i] > 8) n++;
                  return {cw: cv.width, ch: cv.height, dpr: D, cssw: getComputedStyle(cv).width, cssh: getComputedStyle(cv).height,
                    x: m.e + (t.a * spot[0] + t.e) / D, y: m.f + (t.d * spot[1] + t.f) / D, petx: pet.x, pety: pet.y,
                    dot: [...d], nonblank: n};
                }""", [style, size, espot, eroot])
                good = (r["cw"] == ew * r["dpr"] and r["ch"] == eh * r["dpr"] and
                        r["cssw"] == f"{ew}px" and r["cssh"] == f"{eh}px" and
                        abs(r["x"] - r["petx"]) < 1e-3 and abs(r["y"] - r["pety"]) < 1e-3 and
                        r["dot"][3] > 200 and r["dot"][0] > 150 and r["dot"][1] < 150 and r["dot"][2] < 90 and
                        r["nonblank"] > 300)
                ok = ok and good
                if not good: details.append(f"{style}/{size}={r}")
        check("style geometry, size scaling and exact click-point transform (9 combinations)", ok, "; ".join(details[:3]))
        # Large size (1.4x) must not clip any approved move at the canvas edge
        clip_bad = []
        for style in ("new", "paper"):
            if style == "paper":
                pg.evaluate("__mcSettings({punchStyle: 'paper'})"); pg.wait_for_timeout(700)
            for name, setup, frames in [
                ("hug", "goal.x=pet.x;goal.y=pet.y;pet.mode='hug';pet.drag=pet.carry=0;pet.moving=false;pet.tap=9;pet.rest=0;pet.down=0;pet.lean=0;idle=0", 60),
                ("drag", "goal.x=pet.x+2000;goal.y=pet.y;pet.mode='hug';pet.moving=false;goal.slow=true", 70),
                ("carry", "goal.x=pet.x-2000;goal.y=pet.y;pet.mode='drag';pet.moving=false;goal.slow=true", 70),
                ("scroll", "goal.x=pet.x;goal.y=pet.y;pet.tap=9;pet.dizzy=9;pet.scroll=9;pet.high=0;pet.vine=0;pet.set=0;pet.rope=0;pet.slide=0;startScroll(1,-2)", 90),
                ("loading", "goal.x=pet.x;goal.y=pet.y;pet.tap=9;pet.load=9", 90),
                ("volume", "goal.x=pet.x;goal.y=pet.y;pet.tap=9;pet.voice=9;startVoice(1)", 90),
            ]:
                edge = pg.evaluate("""([style, setup, frames]) => { __mcSettings({punchStyle: style, size: 'large'});
                  pet.x = pet.y = 300; pet.yaw = -.2; pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; pet.rest = pet.down = pet.lean = pet.call = 0; pet.leaned = false; pet.prop = 9; pet.tap = 9; pet.drag = pet.carry = 0; pet.moving = false; pet.wheel = 0; pet.load = 0;
                  eval(setup); for (let i = 0; i < frames; i++) update(1 / 60); draw();
                  const d = g.getImageData(0, 0, cv.width, cv.height).data, w = cv.width, h = cv.height; let n = 0;
                  for (let x = 0; x < w; x++) { if (d[x*4+3] > 8) n++; if (d[((h-1)*w+x)*4+3] > 8) n++; }
                  for (let y = 0; y < h; y++) { if (d[y*w*4+3] > 8) n++; if (d[(y*w+w-1)*4+3] > 8) n++; }
                  return n; }""", [style, setup, frames])
                if edge: clip_bad.append((style, name, edge))
        check("Large size New/Paper: hugs, carries, drag, scroll, loading, volume stay inside the canvas", not clip_bad, str(clip_bad))
        # distinct approved looks
        shots = {}
        for style in ("original", "new", "paper"):
            pg.evaluate("st => { __mcSettings({punchStyle: st, size: 'medium'}); goal.x = pet.x; goal.y = pet.y; idle = 0; for (let i = 0; i < 60; i++) update(1 / 60); draw(); }", style)
            pg.wait_for_timeout(250)
            pg.evaluate("() => { for (let i = 0; i < 2; i++) update(1 / 60); draw(); }")
            shots[style] = pg.evaluate("cv.toDataURL()")
        check("three styles draw distinct approved pictures", len(set(shots.values())) == 3 and all(len(x) > 5000 for x in shots.values()))
        # Paper waits for its piece images before the first frame
        pp = b.new_page(viewport={"width": 900, "height": 600})
        pp.on("pageerror", lambda e: errors.append(str(e)))
        pp.add_init_script(VARIANT_JS)
        pp.add_init_script(PAN_JAMES_JS)
        pp.add_init_script(SPIDER_JS)
        pp.add_init_script("""(() => {
          window.__pendingImgs = []; window.__realImg = Image;
          window.Image = function() { const im = new window.__realImg(), d = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
            Object.defineProperty(im, "src", {configurable: true, get() { return ""; }, set(v) { window.__pendingImgs.push([im, v, d]); }}); return im; };
          window.__releaseImgs = () => { for (const [im, v, d] of window.__pendingImgs) { delete im.src; d.set.call(im, v); } };
        })()""")
        pp.goto(URL); pp.wait_for_timeout(100)
        r = pp.evaluate("""() => { __mcSettings({punchStyle: 'paper'}); goal.x = pet.x; goal.y = pet.y; update(1 / 60); draw();
          const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return [n, window.__pendingImgs.length]; }""")
        pp.wait_for_timeout(250)
        rmid = pp.evaluate("""() => { update(1 / 60); draw(); const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return n; }""")
        pp.evaluate("window.__releaseImgs()"); pp.wait_for_timeout(700)
        r2 = pp.evaluate("""() => { update(1 / 60); draw(); const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return n; }""")
        check("Paper first frame waits for CUT images, then renders", r[0] == 0 and rmid == 0 and r[1] > 0 and r2 > 3000, f"before={r} held={rmid} loaded={r2}")
        pp.close()
        # one fresh page per style for behaviour
        for style in ("original", "new", "paper"):
            pg = open_film(b, style=style, errors=errors)
            def ev(js, arg=None):
                return pg.evaluate(js, arg) if arg is not None else pg.evaluate(js)
            # enabled walks
            seen = ev("""() => {
              const out = {};
              const run = (settings) => { __mcSettings(settings); const seen = new Set(); pet.mode = 'hug'; pet.moving = false; pet.tap = 9; pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; pet.drag = pet.carry = 0;
                for (let w = 0; w < 10; w++) { pet.x = pet.y = 300; goal.x = 300 + (w % 2 ? 60 : -60); goal.y = 300; goal.slow = true;
                  for (let i = 0; i < 90; i++) update(1 / 60); }
                return seen; };
              // collect mode when moving while looping (rewritten full loop)
              const loop = (settings) => { __mcSettings(settings); const s = new Set(); pet.mode = 'hug'; pet.moving = false; pet.tap = 9; pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; pet.drag = pet.carry = 0;
                for (let w = 0; w < 14; w++) { pet.x = pet.y = 300; goal.x = 300 + (w % 2 ? 60 : -60); goal.y = 300; goal.slow = true;
                  for (let i = 0; i < 90; i++) { update(1 / 60); if (pet.moving && pet.walk > .25) s.add(pet.mode); } }
                return [...s].sort(); };
              out.all = loop({walks: {drag: true, carry: true, hug: true}});
              out.drag = loop({walks: {drag: true, carry: false, hug: false}});
              out.dc = loop({walks: {drag: true, carry: true, hug: false}});
              out.off = loop({walks: {drag: false, carry: false, hug: false}});
              __mcSettings({walks: {drag: true, carry: true, hug: true}});
              return out;
            }""")
            check(f"{style}: enabled walks respect Hug/Drag/Carry", seen == {"all": ["carry", "drag", "hug"], "drag": ["drag"], "dc": ["carry", "drag"], "off": ["hug"]}, str(seen))
            # reset baseline
            ev("() => { pet.x = pet.y = 300; goal.x = goal.y = 300; goal.slow = false; pet.mode = 'hug'; pet.moving = false; pet.tap = 9; pet.yaw = -.2; pet.drag = pet.carry = pet.rest = pet.down = pet.lean = pet.prop = 0; pet.leaned = false; pet.toy = pet.toyTo = -1; pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; for (let i = 0; i < 30; i++) update(1 / 60); draw(); }")
            # clicks
            tap_ok = True; tap_detail = []
            for paw in (-1, 0, 1):
                r = ev("""(paw) => { pet.tap = 9; pet.dizzy = 9; pet.wake = 9; pet.scroll = 9; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.moving = false; goal.x = pet.x; goal.y = pet.y; startTap(paw);
                  for (let i = 0; i < 14; i++) update(1 / 60); draw(); const d = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++;
                  return {paw: pet.paw, tap: pet.tap, n}; }""", paw)
                good = r["paw"] == paw and 0.1 < r["tap"] < 0.3 and r["n"] > 300
                tap_ok &= good
                if not good: tap_detail.append(str(r))
                ev("() => { while (pet.tap < 9) update(1 / 60); }")
            check(f"{style}: left, middle and right click poses draw", tap_ok, "; ".join(tap_detail))
            # drag (file drag pose)
            r = ev("""() => { grab = [38, 20]; got = true; pet.tap = 9; pet.mode = 'drag'; pet.drag = pet.carry = 0; goal.x = pet.x + 60; goal.slow = false;
              for (let i = 0; i < 30; i++) update(1 / 60); draw(); const hold = pet.hold;
              drop(); return {hold, grab: grab === null, got}; }""")
            check(f"{style}: file drag pose", r["hold"] > .8 and r["grab"] and not r["got"], str(r))
            # scroll up / down + toy return
            r = ev("""() => {
              const up = () => { goal.x = pet.x; goal.y = pet.y; pet.tap = 9; pet.dizzy = pet.wake = 9; pet.scroll = 9; pet.high = 0; pet.vine = 0; pet.set = 0; pet.rope = 0; pet.slide = 0;
                startScroll(1, -2); let top = false; for (let i = 0; i < 360; i++) { update(1 / 60); if (pet.high === TOP && pet.set === 1) { top = true; break; } } draw();
                pet.scroll = 9; for (let i = 0; i < 600 && (pet.set > 0 || pet.high > 0 || pet.vine > 0); i++) update(1 / 60); draw();
                return [top, pet.set, pet.high, pet.vine]; };
              const down = () => { pet.tap = 9; pet.scroll = 9; pet.high = 0; pet.vine = 0; pet.set = 0; pet.rope = 0; pet.slide = 0; startScroll(-1, -2);
                let top = false; for (let i = 0; i < 260; i++) { update(1 / 60); if (pet.high === TOP && pet.set === 1) { top = true; break; } } draw();
                pet.scroll = 9; for (let i = 0; i < 600 && (pet.set > 0 || pet.high > 0 || pet.vine > 0); i++) update(1 / 60); return [top, pet.set, pet.high, pet.vine]; };
              return {up: up(), down: down()}; }""")
            check(f"{style}: scroll up/down reaches the vine and takes the toy back", r["up"] == [True, 0, 0, 0] and r["down"][0] and r["down"][1:] == [0, 0, 0], str(r))
            # scroll in middle of lean
            if style != "original":
                r = ev("""() => { pet.tap = 9; pet.scroll = 9; pet.high = 0; pet.vine = 0; pet.set = 0; goal.x = pet.x; goal.y = pet.y; pet.rest = 0; pet.down = 0; idle = 2.7; pet.leaned = false; pet.prop = 9;
                  for (let i = 0; i < 60; i++) update(1 / 60); const before = pet.lean;
                  startScroll(1); for (let i = 0; i < 20; i++) update(1 / 60); draw(); const mid = {lean: pet.lean, prop: pet.prop};
                  pet.scroll = 9; for (let i = 0; i < 240; i++) update(1 / 60); draw(); return {before, mid, after: pet.lean}; }""")
                if style == "paper":
                    check("paper: scroll interrupts lean and ends it", r["before"] > .6 and abs(r["mid"]["prop"] - 3.2) < 1e-6 and r["after"] < .05, str(r))
                else:
                    check("new: scroll in the middle of a lean stays finite", r["before"] > .6 and all(x == x for x in (r["mid"]["lean"], r["after"])), str(r))
            # volume up/down/mute
            vok = True; vdet = []
            for say in (1, -1, 0):
                r = ev("""(say) => { goal.x = pet.x = 300; goal.y = pet.y = 300; pet.tap = 9; pet.dizzy = pet.wake = pet.scroll = 9; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.tap = 9; startVoice(say); idle = 0;
                  for (let i = 0; i < 90; i++) { update(1 / 60); } draw(); const d = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++;
                  const out = {call: pet.call, down: pet.down, rest: pet.rest, voice: pet.voice, n};
                  while (pet.voice < VOICE + .6) update(1 / 60); return {...out, afterDown: pet.down}; }""", say)
                good = r["call"] == 1 and r["down"] == 1 and r["rest"] > .4 and r["n"] > 300 and r["afterDown"] == 0
                vok &= good
                if not good: vdet.append(f"{say}:{r}")
            check(f"{style}: volume up/down/mute poses and return", vok, "; ".join(vdet))
            # loading
            r = ev("""() => { pet.load = 9; pet.tap = 9; goal.x = pet.x = 300; goal.y = pet.y = 300; pet.dizzy = pet.wake = pet.scroll = 9; pet.mode = 'hug'; pet.drag = pet.carry = 0;
              for (let i = 0; i < 90; i++) update(1 / 60); draw(); const d = g.getImageData(0, 0, cv.width, cv.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++;
              const out = {wheel: pet.wheel, walk: pet.walk, drag: pet.drag, carry: pet.carry, rest: pet.rest, n};
              pet.load = 0; for (let i = 0; i < 240; i++) update(1 / 60); return {...out, after: pet.wheel}; }""")
            check(f"{style}: loading jog ring and clear", r["wheel"] > .99 and r["walk"] > .9 and r["drag"] + r["carry"] + r["rest"] == 0 and r["n"] > 300 and r["after"] < .05, str(r))
            # sleep and wake
            r = ev("""() => { pet.tap = 9; pet.yaw = -.2; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.moving = false; goal.slow = false; goal.x = pet.x; goal.y = pet.y; pet.leaned = false; pet.lean = 0; pet.prop = 9; idle = 0;
              for (let i = 0; i < 700; i++) update(1 / 60); draw(); const slept = {rest: pet.rest, lean: pet.lean};
              goal.x = pet.x + 80; let woke = false; for (let i = 0; i < 120; i++) { update(1 / 60); if (pet.wake < WOKEN) { woke = true; break; } }
              for (let i = 0; i < 600 && pet.wake < WOKEN + .3; i++) { update(1 / 60); goal.x = pet.x + 80; } draw();
              return {slept, woke, rest: pet.rest, lay: pet.lay, wake: pet.wake}; }""")
            check(f"{style}: sleep then wake by moving", r["slept"]["rest"] > .99 and r["slept"]["lean"] < .05 and r["woke"] and r["rest"] == 0 and r["lay"] == 0, str(r))
            # lean (Original never leans; New/Paper lean then settle)
            r = ev("""() => { goal.x = pet.x; goal.y = pet.y; pet.rest = 0; pet.down = 0; pet.tap = 9; pet.load = 0; pet.voice = 9; pet.dizzy = pet.wake = pet.scroll = 9; pet.drag = pet.carry = pet.moving = 0; pet.mode = 'hug';
              for (let i = 0; i < 120; i++) update(1 / 60);   // let the previous wake velocity settle
              idle = 2.7; pet.leaned = false; pet.prop = 9; pet.lean = 0;
              let peak = 0; for (let i = 0; i < 60; i++) { update(1 / 60); peak = Math.max(peak, pet.lean); } draw();
              let settled = pet.lean; for (let i = 0; i < 380; i++) { update(1 / 60); } return {peak, settled, end: pet.lean, leaned: pet.leaned}; }""")
            if style == "original":
                check("original: idle never leans (1.3.0 behaviour kept)", r["peak"] == 0 and r["end"] == 0, str(r))
            else:
                check(f"{style}: idle leans on the toy then settles", r["peak"] > .8 and r["end"] < .08, str(r))
            # running
            r = ev("""() => { goal.x = pet.x = 100; goal.y = pet.y = 300; goal.slow = false; pet.tap = 9; pet.mode = 'hug'; pet.moving = false; pet.dizzy = pet.wake = pet.scroll = pet.voice = pet.load = 9; pet.drag = pet.carry = 0; pet.rest = 0; pet.down = 0; pet.lean = 0; pet.leaned = false; idle = 0; pet.vx = pet.vy = 0;
              let ran = false, tr = null; const x0 = pet.x;
              for (let i = 0; i < 80; i++) { goal.x = x0 + (i + 1) * 40; update(1 / 60);
                if (pet.running) { ran = true; if (!tr) tr = [...pet.trail]; } if (i % 5 === 0) draw(); }
              draw(); const rn = pet.run, mode = pet.mode; goal.x = pet.x; goal.y = pet.y; for (let i = 0; i < 180; i++) update(1 / 60); draw();
              return {ran, rn, mode, tr, stopped: pet.running, stopRun: pet.run}; }""")
            check(f"{style}: fast mouse runs low dragging the toy, then stops", r["ran"] and r["rn"] > .8 and r["mode"] == "drag" and not r["stopped"] and r["stopRun"] < .05, str(r))
            # dizzy quick
            r = ev("""() => { goal.x = pet.x; goal.y = pet.y; pet.tap = 9; pet.drag = pet.carry = 0; goal.slow = false; pet.dizzy = 9; startDizzy(); for (let i = 0; i < 120; i++) update(1 / 60); draw(); const mid = pet.dizzy; for (let i = 0; i < 600; i++) update(1 / 60); return {mid, after: pet.dizzy}; }""")
            check(f"{style}: dizzy move runs", 0 < r["mid"] < 2.4 and r["after"] >= 2.4, str(r))
            pg.close()
        for style in ("new", "paper"):
            sp = open_film(b, style=style, errors=errors)
            make_sheet(sp, style)
            sp.close()
        check("headless page errors", not errors, str(errors[:3]))
        b.close()
    return errors

def make_sheet(pg, style):
    log(f"-- pose sheet for {style} --")
    def ev(js, n=0):
        return pg.evaluate(f"() => {{ {js}; for (let i = 0; i < {n}; i++) update(1 / 60); draw(); return 1; }}")
    shots = []
    def keep(name):
        r = pg.evaluate("cv.toDataURL()"); im = Image.open(io.BytesIO(base64.b64decode(r.split(",", 1)[1]))).convert("RGBA")
        bg = Image.new("RGB", im.size, "#e8f3df"); bg.paste(im, mask=im)
        from PIL import ImageDraw
        ImageDraw.Draw(bg).text((8, 6), name, fill="#2f3b25"); shots.append(bg)
    ev("goal.x = pet.x = 210; goal.y = pet.y = 215; pet.tap = 9; pet.yaw = -.2; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.moving = false; pet.rest = 0; pet.down = 0; pet.lean = 0; pet.toy = pet.toyTo = -1; pet.dizzy = pet.wake = pet.scroll = pet.voice = 9; pet.leaned = false; pet.prop = 9; idle = 0", 40)
    keep("stand")
    for walk, before in [("drag", "hug"), ("carry", "drag"), ("hug", "carry")]:
        ev(f"pet.mode = '{before}'; pet.moving = false; goal.x = pet.x - 2000; goal.y = pet.y", 64); keep(walk + " left")
    for paw, label in [(-1, "tap left"), (1, "tap right"), (0, "tap middle")]:
        ev(f"goal.x = pet.x; goal.y = pet.y; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.moving = false; pet.tap = 9; startTap({paw})", 14); keep(label)
        ev("while (pet.tap < 9) update(1 / 60)", 0)
    ev("goal.x = pet.x; goal.y = pet.y; pet.tap = 9; pet.rest = 0; pet.down = 0; idle = 2.7; pet.leaned = false; pet.prop = 9; pet.lean = 0", 60); keep("lean")
    ev("pet.scroll = 9; pet.high = 0; pet.vine = 0; pet.set = 0; pet.rope = 0; pet.slide = 0; startScroll(1, -2)", 80); keep("scroll up")
    ev("pet.way = -1; pet.high = 112; pet.scroll = 3", 5); keep("slide down")
    ev("pet.scroll = 9; for (let i = 0; i < 600 && (pet.set > 0 || pet.high > 0 || pet.vine > 0); i++) update(1 / 60)", 0)
    for say, label in [(1, "volume up"), (-1, "volume down"), (0, "mute")]:
        ev(f"goal.x = pet.x; goal.y = pet.y; pet.tap = 9; pet.voice = 9; pet.say = 0; pet.call = 0; pet.down = 0; startVoice({say})", 90); keep(label)
        ev("while (pet.voice < VOICE + .6) update(1 / 60)", 0)
    ev("pet.load = 9; goal.x = pet.x; goal.y = pet.y; pet.tap = 9", 90); keep("loading")
    ev("pet.load = 0; for (let i = 0; i < 240; i++) update(1 / 60)", 0)
    ev("goal.x = pet.x = 100; goal.y = pet.y = 215; pet.tap = 9; pet.yaw = 0; pet.mode = 'hug'; pet.moving = false; pet.drag = pet.carry = 0; pet.rest = 0; pet.down = 0; pet.lean = 0; idle = 0; for (let i = 0; i < 80; i++) {{ goal.x = pet.x + 30; update(1 / 60); if (i === 20) {{ draw(); }} }}", 0); keep("run")
    ev("goal.x = pet.x = 210; goal.y = pet.y = 215; pet.tap = 9; pet.dizzy = 9; pet.yaw = -.2; pet.mode = 'hug'; pet.drag = pet.carry = 0; pet.rest = 0; pet.lean = 0; idle = 6; pet.leaned = false; for (let i = 0; i < 700; i++) update(1 / 60)", 0); keep("sleep")
    ev("goal.x = pet.x + 30; goal.y = pet.y; pet.rest = 1; for (let i = 0; i < 20; i++) update(1 / 60)", 0); keep("wake")
    for name, dx, dy in [("left", -1, 0), ("down-left", -1, 1), ("down", 0, 1), ("down-right", 1, 1), ("right", 1, 0), ("up-right", 1, -1), ("up", 0, -1), ("up-left", -1, -1)]:
        ev(f"goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}; pet.yaw = Math.atan2({dx}, {dy})", 20); keep("facing " + name)
    # 4 columns
    w, h = shots[0].size
    sheet = Image.new("RGB", (w * 4, h * ((len(shots) + 3) // 4)), "#e8f3df")
    for i, s in enumerate(shots):
        sheet.paste(s, (i % 4 * w, i // 4 * h))
    out = ROOT / "reports" / f"stage2-poses-{style}.png"
    sheet.save(out)
    log(f"pose sheet {out} ({len(shots)} panels)")

def classify(im):
    px = im.load()
    return {
        "origfur": sum(1 for y in range(im.height) for x in range(im.width) if max(abs(a - b) for a, b in zip(px[x, y], (131, 120, 108))) <= 2),
        "newfur": sum(1 for y in range(im.height) for x in range(im.width) if max(abs(a - b) for a, b in zip(px[x, y], (138, 122, 107))) <= 2),
        "ink": sum(1 for y in range(im.height) for x in range(im.width) if max(abs(a - b) for a, b in zip(px[x, y], (87, 63, 48))) <= 2),
    }

def real():
    log("== real Windows app: style selection, immediate overlay redraw (Light/Dark), exact clicks, persistence ==")
    import desktop_test as dt, tray_test as tt, settings_test as st
    dt.restore_cursors(); dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-style-")
    path = Path(tmp) / "settings.txt"
    over = []

    def classify_capture(tag, theme, hwnd=None):
        if hwnd is not None:
            cx, cy, w, h, dpr = st.client_rect(hwnd)
            spot = (int(cx + 760 * dpr), int(cy + 520 * dpr))   # sheet/page area clear of the preview character
            dt.set_cursor(*spot); time.sleep(1.0)
            st.wait_loading_done(p); time.sleep(0.4)
            dt.set_cursor(*spot); time.sleep(0.15)
            im = dt.grab_around(*spot, 200)
        else:
            spot = (px0, py0)
            dt.set_cursor(*spot); time.sleep(0.9)
            st.wait_loading_done(p); time.sleep(0.4)
            im = dt.grab_around(*spot, 200)
        out = ROOT / "reports" / f"stage2-real-{tag}-{theme}.png"
        im.save(out)
        c = classify(im)
        log(f" screenshot {out} counts={c}")
        return c, im

    def select_style(hwnd, key, expect):
        st.click_control(hwnd, key); time.sleep(0.6)
        st.close_sheet(hwnd)
        saved = st.read_settings(path).get("punch.style")
        check(f"real: click Style {key} saves punch.style={expect}", saved == expect, f"saved={saved}")
        return saved == expect

    p = dt.Punch("punch-style-real-light", env={"MC_SETTINGS": str(path), "MC_THEME": "light"})
    try:
        if not dt.start_replace(p): return False
        hwnd, labels, clicked = st.open_settings_from_tray(p)
        if not hwnd:
            log("FAIL no settings window"); return False
        time.sleep(0.5)
        c, _ = classify_capture("original", "light", hwnd)
        check("real light: overlay starts as Original Punch", c["origfur"] > 2000 and c["newfur"] < 60 and c["ink"] < 50, str(c))
        ok_new = select_style(hwnd, "style-new", "new")
        c, _ = classify_capture("new", "light", hwnd)
        check("real light: overlay redraws immediately as New", ok_new and c["newfur"] > 2000 and c["origfur"] < 60 and c["ink"] < 50, str(c))
        ok_paper = select_style(hwnd, "style-paper", "paper")
        c, _ = classify_capture("paper", "light", hwnd)
        check("real light: overlay redraws immediately as Paper", ok_paper and c["ink"] > 80 and c["origfur"] < 60 and c["newfur"] < 60, str(c))
        # exact clicks at the pointer point for Paper on a plain target
        st.click_control(hwnd, "close"); time.sleep(0.5)
        mons = dt.monitors(); _, l, t, r, b, _ = mons[0]
        px0, py0 = (l + r) // 2, (t + b) // 2
        dpr = dt.user32.GetDpiForSystem() / 96.0
        dt.make_targets([("style", px0 - 320, py0 - 320, px0 + 320, py0 + 320, dpr)])
        dt.set_cursor(px0, py0); time.sleep(0.8)
        dt.events.clear(); ex, lat, got, want = tt.target_click((px0, py0))
        check("real Paper: click point exact at the pointer", ex and lat is not None and lat < 100 and got == want == (px0, py0) and dt.cursor_state() == "replaced",
              f"ex={ex} lat={lat} got={got} want={want}")
        dt.close_targets()
    finally:
        try: p.close()
        except Exception: pass
        dt.restore_cursors()

    # restart in Dark: Paper persists; picker shows Paper; capture Paper and New dark; test New click exact
    p = dt.Punch("punch-style-real-dark", env={"MC_SETTINGS": str(path), "MC_THEME": "dark"})
    try:
        if not dt.start_replace(p): return False
        hwnd, labels, clicked = st.open_settings_from_tray(p)
        if not hwnd:
            log("FAIL no settings window after restart"); return False
        time.sleep(0.6)
        img = st.shot_window(hwnd)
        pp, pn = st.tile_picked(img, hwnd, "style-paper")[0], st.tile_picked(img, hwnd, "style-new")[0]
        check("real: picker opens with Paper selected after restart", pp and not pn, f"paper={pp} new={pn}")
        c, _ = classify_capture("paper", "dark", hwnd)
        check("real dark: Paper persists across restart and draws in overlay", c["ink"] > 80 and c["newfur"] < 60 and c["origfur"] < 2500, str(c))
        ok_new = select_style(hwnd, "style-new", "new")
        c, _ = classify_capture("new", "dark", hwnd)
        check("real dark: overlay redraws immediately as New", ok_new and c["newfur"] > 2000 and c["origfur"] < 60 and c["ink"] < 50, str(c))
        st.click_control(hwnd, "close"); time.sleep(0.5)
        mons = dt.monitors(); _, l, t, r, b, _ = mons[0]
        px0, py0 = (l + r) // 2, (t + b) // 2
        dpr = dt.user32.GetDpiForSystem() / 96.0
        dt.make_targets([("style", px0 - 320, py0 - 320, px0 + 320, py0 + 320, dpr)])
        dt.set_cursor(px0, py0); time.sleep(0.8)
        dt.events.clear(); ex, lat, got, want = tt.target_click((px0, py0))
        check("real New: click point exact at the pointer", ex and lat is not None and lat < 100 and got == want == (px0, py0) and dt.cursor_state() == "replaced",
              f"ex={ex} lat={lat} got={got} want={want}")
        dt.close_targets()
        dt.kill(p.pid); dt.wait_state("normal", 3.0); time.sleep(0.4)
        check("real: crash still restores normal pointer", dt.cursor_state() == "normal")
    finally:
        try: p.close()
        except Exception: pass
        dt.close_targets(); dt.restore_cursors()
    shutil.rmtree(tmp, ignore_errors=True)
    return True


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("headless", "all"): headless()
    if which in ("real", "all"): real()
    log(f"SUMMARY pass={PASS} fail={FAIL}")
    sys.exit(0 if FAIL == 0 else 1)
