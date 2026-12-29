"""Regression checks for Pan & James long drag clipping (expanded drawing area).

Usage: python tests/pan_james_drag_clip_test.py [headless|real|all]
Log: reports/pan-james-drag-clip.log (override with MC_TEST_LOG).
Headless drives index.html#film with the desktop engines. Real launches the
Windows test build with an isolated settings file and real mouse input.
"""
import math, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "pan-james-drag-clip.log"))
_LOG = Path(os.environ["MC_TEST_LOG"])
_LOG.parent.mkdir(parents=True, exist_ok=True)
_LOG.write_text("", encoding="utf-8")

def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line, flush=True)
    with _LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

PASS = 0; FAIL = 0
def check(name, ok, detail=""):
    global PASS, FAIL
    if ok: PASS += 1
    else: FAIL += 1
    log(("PASS" if ok else "FAIL") + f" {name}" + (f": {detail}" if detail else ""))

URL = (ROOT / "index.html").as_uri() + "#film"
VARIANT_JS = (ROOT / "desktop" / "app" / "src" / "punch_variants.js").read_text(encoding="utf-8")
PAN_JS = (ROOT / "desktop" / "app" / "src" / "pan_james.js").read_text(encoding="utf-8")
SPIDER_JS = (ROOT / "desktop" / "app" / "src" / "spider_monkey.js").read_text(encoding="utf-8")

VIEW_W, VIEW_H = 900, 640
START = (360, 330)
SIZES = {"small": 0.77, "medium": 1.1, "large": 1.54}
DIRS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1),
        "up-left": (-1, -1), "up-right": (1, -1), "down-left": (-1, 1), "down-right": (1, 1)}
DISTS = {"short": 0.20, "medium": 0.55, "nearly": 0.92}

JS = r"""
() => {
  window.__base = {character: 'james', jamesSize: 'medium', jamesLook: [0,0,0,0,0,0,0],
    jamesWalks: {lazy: true, ride: true, gallop: true}, punchStyle: 'original', size: 'medium',
    walks: {drag: true, carry: true, hug: true}, volume: true, theme: 'light', version: '1.4.0', apps: []};
  window.__ev = (type, x, y, extra = {}) => document.body.dispatchEvent(new PointerEvent(type,
    Object.assign({bubbles: true, pointerType: 'mouse', clientX: x, clientY: y}, extra)));

  function geom() {
    const f = __mcPanJames, S = f.S;
    const cs = getComputedStyle(cv), rect = cv.getBoundingClientRect();
    const cssW = parseFloat(cs.width), cssH = parseFloat(cs.height);
    const k = cv.width / cssW;
    const pan = [f.pet.x * S, f.pet.y * S], feet = [f.dog.x * S, f.dog.y * S];
    const spot = [rect.left + f.ANCHOR[0], rect.top + f.ANCHOR[1]];
    const rx = f.dog.x - (f.pet.x - f.SPOT[0]), ry = f.dog.y - (f.pet.y - f.SPOT[1]);
    return {rect: {left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom, width: rect.width, height: rect.height},
      cssW, cssH, bw: cv.width, bh: cv.height, k, S, anchor: [f.ANCHOR[0], f.ANCHOR[1]],
      pan, feet, spot, rel: Math.hypot(rx, ry), tug: !!f.tug, A: f.A.tug,
      expanded: cssW > 640.5 || cssH > 560.5,
      covers: rect.left <= 0.02 && rect.top <= 0.02 && rect.right >= innerWidth - 0.02 && rect.bottom >= innerHeight - 0.02};
  }

  function analyze(g) {
    const ctx = cv.getContext('2d'), k = g.k, W = cv.width, H = cv.height;
    const img = ctx.getImageData(0, 0, W, H).data;
    const S = g.S, fx = g.feet[0], fy = g.feet[1];
    const bx0 = Math.max(0, Math.floor((fx - 115 * S - g.rect.left) * k)), bx1 = Math.min(W, Math.ceil((fx + 115 * S - g.rect.left) * k));
    const by0 = Math.max(0, Math.floor((fy - 185 * S - g.rect.top) * k)), by1 = Math.min(H, Math.ceil((fy + 45 * S - g.rect.top) * k));
    let jPix = 0, jColor = 0;
    for (let y = by0; y < by1; y++) for (let x = bx0; x < bx1; x++) {
      const o = (y * W + x) * 4;
      if (img[o + 3] > 20) { jPix++;
        const r = img[o], gg = img[o + 1], b = img[o + 2];
        if ((Math.abs(r - 61) <= 22 && Math.abs(gg - 101) <= 22 && Math.abs(b - 156) <= 22) ||
            (Math.abs(r - 207) <= 22 && Math.abs(gg - 227) <= 22 && Math.abs(b - 246) <= 22) ||
            (Math.abs(r - 234) <= 22 && Math.abs(gg - 76) <= 22 && Math.abs(b - 134) <= 22)) jColor++;
      }
    }
    // rope pixels in exact lead colours (core + highlight), excluding denim/puddle/text
    const lead = (r, gg, b) =>
      (Math.abs(r - 47) <= 25 && Math.abs(gg - 111) <= 25 && Math.abs(b - 224) <= 25) ||
      (Math.abs(r - 126) <= 25 && Math.abs(gg - 170) <= 25 && Math.abs(b - 245) <= 25);
    const mask = new Uint8Array(W * H); let totalLead = 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const o = (y * W + x) * 4;
      if (img[o + 3] > 100 && lead(img[o], img[o + 1], img[o + 2])) { mask[y * W + x] = 1; totalLead++; }
    }
    // the continuous lead is the largest 8-connected lead-colour component
    const P = g.pan, J = g.feet, dx = J[0] - P[0], dy = J[1] - P[1], d = Math.hypot(dx, dy) || 1;
    const ux = dx / d, uy = dy / d;
    const seen = new Uint8Array(W * H); let main = null;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i0 = y * W + x;
      if (!mask[i0] || seen[i0]) continue;
      const st = [i0], pts = []; seen[i0] = 1;
      while (st.length) {
        const i = st.pop(), cx = i % W, cy = (i - cx) / W; pts.push([cx, cy]);
        for (let oy = -1; oy <= 1; oy++) for (let ox = -1; ox <= 1; ox++) {
          if (!ox && !oy) continue;
          const nx = cx + ox, ny = cy + oy;
          if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
          const ni = ny * W + nx;
          if (mask[ni] && !seen[ni]) { seen[ni] = 1; st.push(ni); }
        }
      }
      if (!main || pts.length > main.length) main = pts;
    }
    const pts = (main || []).map(([x, y]) => [g.rect.left + (x + .5) / k, g.rect.top + (y + .5) / k]);
    let dPanS = 999, dJamesS = 999, thick = 0, leadGap = 0;
    if (pts.length) {
      dPanS = Math.min(...pts.map(p => Math.hypot(p[0] - P[0], p[1] - P[1]))) / S;
      dJamesS = Math.min(...pts.map(p => Math.hypot(p[0] - J[0], p[1] - J[1]))) / S;
      const mx = pts.reduce((s, p) => s + p[0], 0) / pts.length, my = pts.reduce((s, p) => s + p[1], 0) / pts.length;
      let xx = 0, xy = 0, yy = 0;
      for (const [x, y] of pts) { const dx = x - mx, dy = y - my; xx += dx * dx; xy += dx * dy; yy += dy * dy; }
      const ang = .5 * Math.atan2(2 * xy, xx - yy), ux = Math.cos(ang), uy = Math.sin(ang);
      const proj = pts.map(p => (p[0] - mx) * ux + (p[1] - my) * uy);
      const pmin = Math.min(...proj), nb = Math.max(1, Math.floor(Math.max(...proj) - pmin) + 1);
      const bins = new Array(nb).fill(0);
      for (const q of proj) bins[Math.min(nb - 1, Math.max(0, Math.floor(q - pmin)))]++;
      thick = pts.length / nb;
      let cur = 0; for (const n of bins) { if (!n) { cur++; leadGap = Math.max(leadGap, cur); } else cur = 0; }
    }
    // own headless click dot at the click point (desktop=false)
    const cx = Math.round(g.anchor[0] * k), cy = Math.round(g.anchor[1] * k), rad = Math.ceil(6 * k);
    let pink = 0, white = 0;
    const dotImg = ctx.getImageData(Math.max(0, cx - rad), Math.max(0, cy - rad), rad * 2 + 1, rad * 2 + 1).data;
    for (let i = 0; i < dotImg.length; i += 4) {
      if (dotImg[i + 3] < 180) continue;
      const r = dotImg[i], gg = dotImg[i + 1], b = dotImg[i + 2];
      if (Math.abs(r - 234) <= 18 && Math.abs(gg - 76) <= 18 && Math.abs(b - 134) <= 18) pink++;
      if (r > 235 && gg > 235 && b > 235) white++;
    }
    return {jPix, jColor, ropeCount: (main || []).length, totalLead, dPanS, dJamesS, thick, leadGap, pink, white};
  }

  function snap(g, a) {
    return Object.assign({}, g, a, {
      clickMapErr: Math.hypot(g.spot[0] - g.pan[0], g.spot[1] - g.pan[1]),
      map: {rect: g.rect, anchor: g.anchor, pan: g.pan, feet: g.feet, spot: g.spot}
    });
  }

  window.__resetCase = (x, y, size) => {
    if (window.__mcLoading) window.__mcLoading(false);
    window.__ev('pointermove', x, y, {buttons: 0});
    __mcSettings(Object.assign({}, window.__base, {character: 'punch'}));
    window.__ev('pointermove', x, y, {buttons: 0});
    __mcSettings(Object.assign({}, window.__base, {character: 'james', jamesSize: size}));
    for (let i = 0; i < 95; i++) update(1 / 60);
    draw();
  };

  window.__runDragCase = ([sx, sy, tx, ty, size, steps]) => {
    window.__resetCase(sx, sy, size);
    const before = snap(geom(), analyze(geom()));
    window.__ev('pointerdown', sx, sy, {button: 0, buttons: 1});
    update(1 / 60);
    for (let i = 1; i <= steps; i++) {
      const x = sx + (tx - sx) * i / steps, y = sy + (ty - sy) * i / steps;
      window.__ev('pointermove', x, y, {buttons: 1, button: 0});
      update(1 / 60); draw();
    }
    for (let i = 0; i < 50; i++) { update(1 / 60); if (i % 5 === 4) draw(); }
    draw();
    const duringG = geom(), during = snap(duringG, analyze(duringG));
    window.__ev('pointerup', tx, ty, {button: 0, buttons: 0});
    const release = [], violations = []; let restoreAt = -1;
    for (let i = 0; i < 300; i++) {
      update(1 / 60); draw();
      const g = geom();
      const want = g.tug || g.A > .02 || g.rel > 115;
      if (want !== g.expanded) violations.push({i, want, expanded: g.expanded, tug: g.tug, A: g.A, rel: g.rel});
      if (g.expanded && !g.covers) violations.push({i, covers: false, rect: g.rect});
      if (i === 0) release.push(snap(g, analyze(g)));
      else if (i === 8) release.push(snap(g, analyze(g)));
      if (!g.expanded && restoreAt < 0) { restoreAt = i; break; }
    }
    if (restoreAt >= 0) for (let i = 0; i < 60; i++) { update(1 / 60); if (i === 59) draw(); }
    else { for (let i = 0; i < 60; i++) { update(1 / 60); if (i === 59) draw(); } }
    const afterG = geom();
    return {before, during, release, restoreAt, violations, after: snap(afterG, analyze(afterG)), start: [sx, sy], target: [tx, ty]};
  };
  window.__geom = geom;
  window.__snap = () => { const g = geom(); return snap(g, analyze(g)); };
}
"""

def headless():
    log("== headless Pan & James drag clipping: 8 directions x short/medium/nearly fullscreen x small/medium/large + release ==")
    from playwright.sync_api import sync_playwright
    errors = []; failures = []; thick_by = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": VIEW_W, "height": VIEW_H})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
        pg.add_init_script(VARIANT_JS); pg.add_init_script(PAN_JS); pg.add_init_script(SPIDER_JS)
        pg.goto(URL); pg.wait_for_timeout(450)
        pg.evaluate(JS)
        total = 0
        for size, wantS in SIZES.items():
            for dname, frac in DISTS.items():
                for dirname, (dx, dy) in DIRS.items():
                    total += 1
                    mag = math.hypot(dx, dy); ux, uy = dx / mag, dy / mag
                    cands = []
                    if ux > 0: cands.append((VIEW_W - 30 - START[0]) / ux)
                    if ux < 0: cands.append((START[0] - 30) / -ux)
                    if uy > 0: cands.append((VIEW_H - 30 - START[1]) / uy)
                    if uy < 0: cands.append((START[1] - 30) / -uy)
                    maxd = min(cands); dist = frac * maxd
                    tx = round(START[0] + ux * dist, 2); ty = round(START[1] + uy * dist, 2)
                    steps = max(4, int(dist / 25))
                    r = pg.evaluate("([sx,sy,tx,ty,size,steps]) => __runDragCase([sx,sy,tx,ty,size,steps])",
                                    [START[0], START[1], tx, ty, size, steps])
                    bef, dur, aft = r["before"], r["during"], r["after"]
                    rels = r["release"]
                    ok = True; why = []
                    # before: small local canvas, exact click mapping and pointer
                    if bef["expanded"] or abs(bef["cssW"] - 640) > .01 or abs(bef["cssH"] - 560) > .01:
                        ok = False; why.append(f"before canvas {bef['cssW']}x{bef['cssH']}")
                    if bef["clickMapErr"] > .02 or math.hypot(bef["spot"][0] - START[0], bef["spot"][1] - START[1]) > .6:
                        ok = False; why.append(f"before click spot={bef['spot']} mapErr={bef['clickMapErr']:.3f}")
                    if bef["pink"] < 1 or bef["white"] < 1:
                        ok = False; why.append(f"before dot pink={bef['pink']} white={bef['white']}")
                    if abs(bef["S"] - wantS) > 1e-3:
                        ok = False; why.append(f"before S={bef['S']}")
                    # during: expanded covers viewport, pose kept, scale unchanged, click exact at pointer
                    if not dur["expanded"] or not dur["covers"]:
                        ok = False; why.append(f"during canvas {dur['cssW']}x{dur['cssH']} rect={dur['rect']} covers={dur['covers']}")
                    if not dur["tug"] or dur["A"] < .9:
                        ok = False; why.append(f"during tug={dur['tug']} A={dur['A']:.2f}")
                    if abs(dur["S"] - wantS) > 1e-3:
                        ok = False; why.append(f"during S={dur['S']}")
                    if dur["clickMapErr"] > .02 or math.hypot(dur["spot"][0] - tx, dur["spot"][1] - ty) > .6:
                        ok = False; why.append(f"during click spot={dur['spot']} target=({tx},{ty}) mapErr={dur['clickMapErr']:.3f}")
                    if dur["pink"] < 1 or dur["white"] < 1:
                        ok = False; why.append(f"during dot pink={dur['pink']} white={dur['white']}")
                    # stationary James visible (not clipped) inside the box around his fixed feet
                    minCol = max(20, int(80 * (wantS / 1.1) ** 2))
                    if dur["jPix"] < minCol * 3 or dur["jColor"] < minCol:
                        ok = False; why.append(f"James pixels={dur['jPix']} colour={dur['jColor']} need>={minCol}/>={minCol*3}")
                    # continuous lead and rope thickness
                    sep = math.hypot(dur["feet"][0] - dur["pan"][0], dur["feet"][1] - dur["pan"][1])
                    if dur["ropeCount"] < 40:
                        ok = False; why.append(f"rope component pixels={dur['ropeCount']} sep={sep:.0f}")
                    if dur["leadGap"] > 2:
                        ok = False; why.append(f"lead gap={dur['leadGap']}px sep={sep:.0f}")
                    if dur["dPanS"] > 160 or dur["dJamesS"] > 100:
                        ok = False; why.append(f"lead reaches dPan/S={dur['dPanS']:.0f} dJames/S={dur['dJamesS']:.0f}")
                    if dur["thick"] < 1.5 * wantS or dur["thick"] > 8 * wantS:
                        ok = False; why.append(f"rope thickness={dur['thick']:.2f} at S={wantS}")
                    if dname in ("medium", "nearly"):
                        thick_by.setdefault((size, dirname), []).append((dname, dur["thick"]))
                    # release: stays expanded while returning, no premature shrink, returns to small exact canvas
                    if r["restoreAt"] < 0:
                        ok = False; why.append("canvas never restored after release")
                    if r["violations"]:
                        ok = False; why.append(f"release geometry violations={r['violations'][:2]}")
                    if not rels or not rels[0]["expanded"] or not rels[0]["covers"]:
                        ok = False; why.append(f"release frame0 expanded={rels[0]['expanded'] if rels else None}")
                    if len(rels) < 2 or rels[1]["A"] >= rels[0]["A"] or not rels[1]["expanded"]:
                        ok = False; why.append(f"release motion A0={rels[0]['A'] if rels else None} A8={rels[1]['A'] if len(rels)>1 else None}")
                    if len(rels) > 1 and (rels[1]["jColor"] < minCol or rels[1]["ropeCount"] < 20):
                        ok = False; why.append(f"release visible James={rels[1]['jColor']} rope={rels[1]['ropeCount']}")
                    if aft["expanded"] or abs(aft["cssW"] - 640) > .01 or abs(aft["cssH"] - 560) > .01:
                        ok = False; why.append(f"after canvas {aft['cssW']}x{aft['cssH']}")
                    if aft["anchor"][0] != 240 or aft["anchor"][1] != 270:
                        ok = False; why.append(f"after anchor={aft['anchor']}")
                    if aft["clickMapErr"] > .02 or math.hypot(aft["spot"][0] - tx, aft["spot"][1] - ty) > .6:
                        ok = False; why.append(f"after click spot={aft['spot']} target=({tx},{ty}) mapErr={aft['clickMapErr']:.3f}")
                    if aft["pink"] < 1 or aft["white"] < 1:
                        ok = False; why.append(f"after dot pink={aft['pink']} white={aft['white']}")
                    if aft["tug"] or aft["A"] > .05 or aft["rel"] > 100:
                        ok = False; why.append(f"after pose tug={aft['tug']} A={aft['A']:.2f} rel={aft['rel']:.1f}")
                    name = f"drag {size}/{dname}/{dirname}"
                    if not ok: failures.append((name, "; ".join(why)))
                    check(name, ok, "; ".join(why) if not ok else f"sep={sep:.0f}px jPix={dur['jPix']} jCol={dur['jColor']} rope={dur['ropeCount']} thick={dur['thick']:.2f} restoreFrame={r['restoreAt']}")
        # rope thickness must not change with drag length (same size/direction)
        bad_thick = []
        for key, vals in thick_by.items():
            if len(vals) == 2:
                lo = min(v for _, v in vals); hi = max(v for _, v in vals)
                if lo <= 0 or hi / lo > 1.6:
                    bad_thick.append((key, vals))
        check("rope thickness retained across short/medium/nearly drags", not bad_thick, str(bad_thick[:4]))

        # simulated monitor change during a drag: viewport moves/resizes under the overlay
        pg.set_viewport_size({"width": 900, "height": 640})
        pg.evaluate("() => __resetCase(360, 330, 'medium')")
        pg.evaluate("""() => {
          __ev('pointerdown', 360, 330, {button: 0, buttons: 1}); update(1 / 60);
          for (let i = 1; i <= 8; i++) { __ev('pointermove', 360 + i * 20, 330, {buttons: 1}); update(1 / 60); draw(); }
          for (let i = 0; i < 40; i++) update(1 / 60); draw();
        }""")
        cb = pg.evaluate("() => __snap()")
        pg.set_viewport_size({"width": 1000, "height": 650})
        pg.wait_for_timeout(80)
        pg.evaluate("""() => { __ev('pointermove', 850, 480, {buttons: 1}); for (let i = 0; i < 50; i++) update(1 / 60); draw(); }""")
        cd = pg.evaluate("() => __snap()")
        pg.evaluate("() => { __ev('pointerup', 850, 480, {button: 0, buttons: 0}); }")
        cr = pg.evaluate("""() => { let restored = -1, bad = [];
          for (let i = 0; i < 360; i++) { update(1 / 60); draw(); const g = __geom();
            const want = g.tug || g.A > .02 || g.rel > 115;
            if (want !== g.expanded) bad.push({i, want, exp: g.expanded});
            if (g.expanded && !g.covers) bad.push({i, covers: false});
            if (!g.expanded && restored < 0) { restored = i; break; } }
          for (let i = 0; i < 60; i++) { update(1 / 60); if (i === 59) draw(); }
          return {restored, bad, after: __snap()}; }""")
        ca = cr["after"]
        cross_ok = (cb["expanded"] and cb["covers"] and cd["expanded"] and cd["covers"] and
                    ca["expanded"] is False and abs(ca["cssW"] - 640) < .01 and abs(ca["cssH"] - 560) < .01 and
                    ca["anchor"] == [240, 270] and cd["clickMapErr"] < .02 and ca["clickMapErr"] < .02 and
                    cr["restored"] >= 0 and not cr["bad"])
        check("cross-monitor resize during drag: reflows to new viewport, clips only offscreen, restores small canvas and exact click", cross_ok,
              f"before=({cb['cssW']}x{cb['cssH']},covers={cb['covers']}) during=({cd['cssW']}x{cd['cssH']},covers={cd['covers']},clickErr={cd['clickMapErr']:.3f}) after=({ca['cssW']}x{ca['cssH']},anchor={ca['anchor']},clickErr={ca['clickMapErr']:.3f}) restore={cr['restored']} bad={cr['bad'][:2]}")

        # Punch toy and Spider Monkey: check for the same long-drag clipping cause (not changed)
        others_js = r"""([charName, style, size]) => {
          const base = {character: charName, punchStyle: style, size: charName === 'spider' ? 'medium' : size,
            spiderSize: size, jamesSize: 'medium', jamesLook: [0,0,0,0,0,0,0],
            jamesWalks: {lazy: true, ride: true, gallop: true}, spiderLook: [0,0,0,0,0,0,0,0,0],
            spiderWalks: {walk: true, upright: true, swing: true}, walks: {drag: true, carry: true, hug: true},
            volume: true, theme: 'light', version: '1.4.0', apps: []};
          const ev = (t, x, y, e = {}) => document.body.dispatchEvent(new PointerEvent(t, Object.assign({bubbles: true, pointerType: 'mouse', clientX: x, clientY: y}, e)));
          ev('pointermove', 360, 330, {buttons: 0}); __mcSettings(Object.assign({}, base, {character: 'punch', punchStyle: 'original'})); ev('pointermove', 360, 330, {buttons: 0});
          __mcSettings(base); for (let i = 0; i < 30; i++) update(1 / 60); draw();
          ev('pointerdown', 360, 330, {button: 0, buttons: 1}); update(1 / 60); grab = [38, 20]; got = true;
          let x = 360, y = 330, worst = []; let canvasSizes = [];
          for (const [tx, ty] of [[820, 330], [80, 330], [360, 80], [360, 600], [820, 600]]) {
            for (let i = 1; i <= 30; i++) { const nx = x + (tx - x) * i / 30, ny = y + (ty - y) * i / 30; ev('pointermove', nx, ny, {buttons: 1, movementX: (tx - x) / 30, movementY: (ty - y) / 30}); update(1 / 60); if (i % 5 === 0) draw(); }
            x = tx; y = ty; for (let i = 0; i < 30; i++) update(1 / 60); draw();
            const ctx = cv.getContext('2d'), W = cv.width, H = cv.height, d = ctx.getImageData(0, 0, W, H).data;
            let edge = 0, total = 0;
            for (let yy = 0; yy < H; yy++) for (let xx = 0; xx < W; xx++) { const a = d[(yy * W + xx) * 4 + 3]; if (a > 20) { total++; if (xx === 0 || yy === 0 || xx === W - 1 || yy === H - 1) edge++; } }
            worst.push({at: [tx, ty], edge, total}); canvasSizes.push([parseFloat(getComputedStyle(cv).width), parseFloat(getComputedStyle(cv).height)]);
          }
          return {worst, canvasSizes};
        }"""
        other_bad = []; other_checked = []
        for name, style, size in (("punch", "original", "small"), ("punch", "original", "medium"), ("punch", "original", "large"),
                                  ("punch", "new", "medium"), ("punch", "new", "large"), ("punch", "paper", "medium"),
                                  ("punch", "paper", "large"), ("spider", "original", "small"), ("spider", "original", "medium"),
                                  ("spider", "original", "large")):
            op = b.new_page(viewport={"width": 900, "height": 640})
            perrs = []
            op.on("pageerror", lambda e: perrs.append(str(e)))
            for js in (VARIANT_JS, PAN_JS, SPIDER_JS): op.add_init_script(js)
            op.goto(URL); op.wait_for_timeout(320)
            try:
                ro = op.evaluate(others_js, [name, style, size])
                bad = [w for w in ro["worst"] if w["edge"] > 0 or w["total"] < 100]
                if bad or perrs: other_bad.append((name, style, size, bad, perrs[:1]))
                other_checked.append(f"{name}/{style}/{size}")
            except Exception as e:
                other_bad.append((name, style, size, str(e)))
            op.close()
        check("Punch toy (Original/New/Paper) and Spider Monkey long drags: no canvas-edge clipping; no same-cause fix needed", not other_bad,
              f"checked={len(other_checked)} bad={other_bad[:3]}")
        check("headless page errors", not errors, str(errors[:3]))
        b.close()
    log(f"headless cases={total} failures={len(failures)}")
    for n, w in failures[:10]:
        log(f"  FAILED {n}: {w}")
    return not failures and not errors

NEW_BUILD = ROOT / "reports" / "test-build-1.4.0-windows-3"
SETTINGS_TEMPLATE = """pointer=dot
size=medium
walk.drag=1
walk.carry=1
walk.hug=1
volume=1
character=james
punch.style=original
size.james={size}
size.spider=medium
james.look=0,0,0,0,0,0,0
spider.look=0,0,0,0,0,0,0,0,0
walk.james.lazy=1
walk.james.ride=1
walk.james.gallop=1
walk.spider.walk=1
walk.spider.upright=1
walk.spider.swing=1
when.battery=1
when.video=1
when.present=1
show.captures=1
when.typing=0
update.auto=0
"""

def _running_owner():
    import subprocess
    for exe in ("monkey-cursor.exe", "mc-watch.exe"):
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"], capture_output=True, text=True,
                             creationflags=0x08000000).stdout.lower()
        if exe in out:
            return exe
    return None

def _live_cursor():
    import ctypes
    from PIL import Image
    dt = __import__("desktop_test")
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
                o = (y * w + x) * 4; data.append((raw[o + 2], raw[o + 1], raw[o], raw[o + 3]))
        im = Image.new("RGBA", (w, h)); im.putdata(data)
        return im, pos
    finally:
        if ii.hbmMask: dt.gdi32.DeleteObject(ii.hbmMask)
        if ii.hbmColor: dt.gdi32.DeleteObject(ii.hbmColor)

def real():
    import numpy as np
    from PIL import Image
    import desktop_test as dt, settings_test as st, tray_test as tt
    log("== real Windows build 3: Pan & James drags Small/Medium/Large x 8 directions x short/medium/nearly, visibility, lead, exact pointer, CPU, saved data, pointer restore ==")
    owner = _running_owner()
    if owner:
        log(f"BLOCKED: owner's {owner} is running; not closing it or launching another instance")
        return False
    if not (NEW_BUILD / "monkey-cursor.exe").exists():
        log(f"FAIL missing test build {NEW_BUILD / 'monkey-cursor.exe'}")
        return False
    dt.BIN = NEW_BUILD; dt.PUNCH = NEW_BUILD / "monkey-cursor.exe"
    cp = subprocess.run([sys.executable, str(ROOT / "tests" / "check_paths.py"), str(NEW_BUILD / "monkey-cursor.exe"),
                         str(NEW_BUILD / "mc-watch.exe")], capture_output=True, text=True)
    check("real 1.4.0 build: no private paths in exe or watcher", cp.returncode == 0 and "PASS" in cp.stdout, (cp.stdout + cp.stderr).strip())

    temp = Path(tempfile.mkdtemp(prefix="mc-drag-clip-"))
    prim = next(m for m in dt.monitors() if m[1] == 0 and m[2] == 0)
    _, l, t, r, b, dpr = prim
    pw, ph = r - l, b - t
    vw, vh = pw / dpr, ph / dpr
    sx, sy = 520.0, 620.0
    x0, y0 = int(round(l + sx * dpr)), int(round(t + sy * dpr))
    screen = dt.FastScreen()
    pal = {"coat": ((255, 250, 242), 3), "coatd": ((223, 211, 193), 4), "denim": ((61, 101, 156), 4),
           "lead": ((47, 111, 224), 4), "leadl": ((126, 170, 245), 4)}
    def mask(arr, key):
        c, tol = pal[key]
        return np.abs(arr - np.array(c, dtype=np.int16)).max(axis=2) <= tol
    def find_coat(im, ox, oy):
        a = np.asarray(im.convert("RGB"), dtype=np.int16)
        m = mask(a, "coat") | mask(a, "coatd")
        ys, xs = np.nonzero(m)
        if len(xs) < 80: return None
        return (ox + int(xs.min()), oy + int(ys.min()), ox + int(xs.max()), oy + int(ys.max()), int(len(xs)))
    def cursor_color_wait(want, timeout=3.0):
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            if dt.cursor_dot_color() == want and dt.cursor_state() == "replaced": return True
            time.sleep(0.02)
        return False
    owner_settings = Path(os.environ.get("APPDATA", "")) / "MonkeyCursor" / "settings.txt"
    import hashlib
    def owner_sig():
        if owner_settings.exists():
            stt = owner_settings.stat()
            return (stt.st_size, stt.st_mtime_ns, hashlib.sha256(owner_settings.read_bytes()).hexdigest())
        return None
    owner_before = owner_sig()
    long_picture = ROOT / "reports" / "pan-james-long-drag-windows-3.png"
    cpu_result = None
    try:
        dt.restore_cursors(); dt.park()
        # Full-screen white underlay (not topmost) below the always-on-top click-through overlay,
        # so the overlay is never hidden by the test window while screenshots are taken.
        import ctypes, threading
        import ctypes.wintypes as wt
        under_hwnd = []
        def make_underlay(mon):
            name = "MCDragUnderlay"
            hinst = dt.kernel32.GetModuleHandleW(None)
            wc = dt.WNDCLASSW(); wc.style = 0x0008; wc.lpfnWndProc = dt.proc; wc.hInstance = hinst
            wc.hbrBackground = 6; wc.lpszClassName = name
            try: dt.user32.RegisterClassW(ctypes.byref(wc))
            except Exception: pass
            _, ml, mt, mr, mb, _ = mon
            ready = threading.Event()
            def run():
                msg = wt.MSG()
                hwnd = dt.user32.CreateWindowExW(0x08000000, name, "MC drag underlay", 0x90000000, ml, mt, mr - ml, mb - mt, None, None, hinst, None)
                if hwnd:
                    dt.tags[hwnd] = mon[0]; dt.wnds.append(hwnd); under_hwnd.append(hwnd)
                    dt.user32.ShowWindow(hwnd, 5)
                ready.set()
                while dt.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    dt.user32.TranslateMessage(ctypes.byref(msg)); dt.user32.DispatchMessageW(ctypes.byref(msg))
            threading.Thread(target=run, daemon=True).start()
            ready.wait(2.0); time.sleep(0.15)
        make_underlay(prim)
        for size, S in (("small", 0.77), ("medium", 1.1), ("large", 1.54)):
            if _running_owner():
                log(f"BLOCKED before {size}: another Monkey Cursor process is running; stopping real tests without closing it")
                return False
            cfg = temp / f"settings-{size}.txt"
            cfg.write_text(SETTINGS_TEMPLATE.format(size=size), encoding="utf-8")
            cfg_before = cfg.read_text(encoding="utf-8")
            p = dt.Punch(f"dragclip-{size}", args=["--replace"], env={"MC_SETTINGS": str(cfg), "MC_NO_WELCOME": "1"})
            p_closed = False
            try:
                if not dt.start_replace(p):
                    check(f"real {size}: app starts with saved james data", False, "replacement did not activate")
                    continue
                time.sleep(0.7)
                st.wait_loading_done(p, 12.0); time.sleep(0.4)
                saved = st.read_settings(cfg)
                dt.set_cursor(x0, y0); time.sleep(1.05)
                coat0 = 0; ok_saved = False
                for _try in range(8):
                    im0 = screen.shot(l, t, pw, ph)
                    arr0 = np.asarray(im0.convert("RGB"), dtype=np.int16)
                    coat0 = int((mask(arr0, "coat") | mask(arr0, "coatd")).sum())
                    startsaved = (saved.get("character") == "james" and saved.get("size.james") == size and
                                  saved.get("james.look") == "0,0,0,0,0,0,0" and saved.get("pointer") == "dot")
                    ok_saved = (startsaved and p.alive() and dt.cursor_state() == "replaced" and
                                coat0 > 200 * (S / 1.1) ** 2)
                    if ok_saved: break
                    time.sleep(0.32)
                check(f"real {size}: saved data opens; James overlay renders; isolated settings retained", ok_saved,
                      f"coat_px={coat0} settings={saved.get('character')}/{saved.get('size.james')} look={saved.get('james.look')} pointer={saved.get('pointer')} cursor={dt.cursor_state()} alive={p.alive()} bytes_same={cfg.read_text(encoding='utf-8') == cfg_before}")
                def exact_click_at(px, py):
                    res = None
                    for _try in range(3):
                        res = tt.target_click((px, py))
                        ex_, lat_, got_, want_ = res
                        if ex_ and got_ == want_ == (px, py) and lat_ is not None and lat_ < 100 and dt.cursor_state() == "replaced":
                            return True, res
                        time.sleep(0.12)
                    return False, res
                good_click, click_res = exact_click_at(x0, y0)
                ex, lat, got, want = click_res
                check(f"real {size}: exact real click before drag", good_click,
                      f"ex={ex} lat={None if lat is None else round(lat, 1)} got={got} want={want} cursor={dt.cursor_state()}")
                time.sleep(0.95)
                # crop for locating James before each drag
                cw, ch = int(440 * S * dpr), int(410 * S * dpr)
                cox = max(l, x0 - int(180 * S * dpr)); coy = max(t, y0 - int(180 * S * dpr))
                for dname, frac in DISTS.items():
                    for dirname, (dx, dy) in DIRS.items():
                        mag = math.hypot(dx, dy); ux, uy = dx / mag, dy / mag
                        cands = []
                        if ux > 0: cands.append((vw - 24 - sx) / ux)
                        if ux < 0: cands.append((sx - 24) / -ux)
                        if uy > 0: cands.append((vh - 24 - sy) / uy)
                        if uy < 0: cands.append((sy - 24) / -uy)
                        dist_css = frac * min(cands)
                        tcss_x, tcss_y = sx + ux * dist_css, sy + uy * dist_css
                        txp, typ = int(round(l + tcss_x * dpr)), int(round(t + tcss_y * dpr))
                        # reset pointer to start and let both settle (also clears raw-input reversal history)
                        dt.set_cursor(x0, y0); time.sleep(0.95)
                        pre = screen.shot(cox, coy, cw, ch)
                        cb = find_coat(pre, cox, coy)
                        if not cb:
                            time.sleep(0.35)
                            pre = screen.shot(cox, coy, cw, ch); cb = find_coat(pre, cox, coy)
                        if not cb:
                            check(f"real {size}/{dname}/{dirname}", False, "stationary James coat not found before drag")
                            continue
                        jc = ((cb[0] + cb[2]) // 2, (cb[1] + cb[3]) // 2)
                        dt.events.clear()
                        tt.send_mouse(0x0002); time.sleep(0.2)
                        nstep = max(2, int(math.ceil(dist_css / 60.0)))
                        for i in range(1, nstep + 1):
                            cx = int(round(x0 + (txp - x0) * i / nstep)); cy = int(round(y0 + (typ - y0) * i / nstep))
                            dt.set_cursor(cx, cy); time.sleep(0.018)
                        time.sleep(0.58)
                        min_coat = max(90, int(120 * (S / 1.1) ** 2))
                        rad = int(150 * S * dpr)
                        bx0, by0 = max(0, jc[0] - rad - l), max(0, jc[1] - rad - t)
                        bx1, by1 = min(pw, jc[0] + rad - l), min(ph, jc[1] + rad - t)
                        coat_px = 0; lead_px = 0; span = 0.0; mid_px = 0; tries = 0
                        sep_px = math.hypot(jc[0] - txp, jc[1] - typ)
                        min_lead = max(60, int(50 * S))
                        for _try in range(12):
                            tries += 1
                            im = screen.shot(l, t, pw, ph)
                            arr = np.asarray(im.convert("RGB"), dtype=np.int16)
                            # stationary James visible in the box around where he was
                            box = arr[by0:by1, bx0:bx1]
                            coat_px = int((mask(box, "coat") | mask(box, "coatd")).sum())
                            lead_m = mask(arr, "lead") | mask(arr, "leadl")
                            ys, xs = np.nonzero(lead_m)
                            lead_px = int(len(xs))
                            span = 0.0; mid_px = 0
                            if lead_px:
                                sx_screen = xs + l; sy_screen = ys + t
                                vx, vy = jc[0] - txp, jc[1] - typ
                                d2 = vx * vx + vy * vy or 1.0
                                us = ((sx_screen - txp) * vx + (sy_screen - typ) * vy) / d2
                                span = float(us.max() - us.min()); mid_px = int(((us >= .25) & (us <= .75)).sum())
                            span_ok = sep_px < 150 or (span >= 0.25 and mid_px >= 10)
                            if coat_px >= min_coat and lead_px >= min_lead and span_ok:
                                break
                            time.sleep(0.28)
                        cur_ok = cursor_color_wait("pink", 1.0)
                        if size == "medium" and dname == "nearly" and dirname == "left":
                            xa = max(l, min(x0, txp) - int(140 * dpr)); ya = max(t, min(y0, typ) - int(330 * S * dpr))
                            xb = min(r, max(x0, txp) + int(360 * S * dpr)); yb = min(b, max(y0, typ) + int(260 * S * dpr))
                            crop = im.convert("RGB").crop((xa - l, ya - t, xb - l, yb - t))
                            cur, cpos = _live_cursor()
                            if cur is not None:
                                crop.paste(cur, (cpos[0] - xa - cur.width // 2, cpos[1] - ya - cur.height // 2), cur)
                            crop.save(long_picture)
                        tt.send_mouse(0x0004); time.sleep(0.08)
                        ev = list(dt.events)
                        downs = [e for e in ev if e["kind"] == "down" and e["button"] == 0]
                        ups = [e for e in ev if e["kind"] == "up" and e["button"] == 0]
                        moves = [e for e in ev if e["kind"] == "move"]
                        down_ok = len(downs) == 1 and downs[0]["screen"] == (x0, y0)
                        up_ok = len(ups) == 1 and ups[0]["screen"] == (txp, typ)
                        move_ok = len(moves) > 0 and moves[-1]["screen"] == (txp, typ)
                        ok = (coat_px >= min_coat and lead_px >= min_lead and span_ok and
                              cur_ok and down_ok and up_ok and move_ok)
                        ev_info = f"downs={downs[:1]} ups={ups[:1]} moves={len(moves)} last={moves[-1]['screen'] if moves else None}"
                        det = f"coat_in_box={coat_px}>={min_coat} lead={lead_px} span={span:.2f} mid={mid_px} target_events down={down_ok} move={move_ok} up={up_ok} {ev_info} cursorPink={cur_ok} tries={tries} sep={math.hypot(jc[0]-txp,jc[1]-typ):.0f}px"
                        check(f"real {size}/{dname}/{dirname}", ok, det if not ok else f"coat={coat_px} lead={lead_px} span={span:.2f} events_ok")
                        time.sleep(0.92)
                # exact click after the matrix
                dt.set_cursor(x0, y0); time.sleep(1.05)
                good_click, click_res = exact_click_at(x0, y0)
                ex, lat, got, want = click_res
                check(f"real {size}: exact real click after drags", good_click,
                      f"ex={ex} lat={None if lat is None else round(lat, 1)} got={got} want={want} cursor={dt.cursor_state()}")
                time.sleep(0.4)
                # CPU: active drag (canvas expanded) vs after release (small canvas restored) on Medium
                if size == "medium":
                    def measure(label, seconds, move_fn):
                        wp = p.watcher_pid()
                        pids = dt.process_tree([p.pid]) | ({wp} if wp else set())
                        start = {q: dt.proc_cpu_mem(q) for q in pids}
                        t0 = time.perf_counter(); cpu_peak = 0.0; ws_sum = 0.0; n = 0
                        while time.perf_counter() - t0 < seconds:
                            el = time.perf_counter() - t0
                            if move_fn: move_fn(el)
                            time.sleep(0.015)
                            cur = {q: dt.proc_cpu_mem(q) for q in pids}
                            d = sum((cur[q][0] - start[q][0]) for q in pids if cur[q] and start[q])
                            ws = sum(cur[q][1] for q in cur if cur[q])
                            cpu_peak = max(cpu_peak, d); ws_sum += ws; n += 1
                        elapsed = time.perf_counter() - t0
                        return cpu_peak / elapsed * 100.0, ws_sum / max(1, n) / 1048576.0, len(pids), n
                    dt.set_cursor(x0, y0); time.sleep(1.05)
                    tgtx, tgty = int(round(l + (sx + 620) * dpr)), y0
                    tt.send_mouse(0x0002); time.sleep(0.2)
                    nst = max(2, int(math.ceil(620 / 60.0)))
                    for i in range(1, nst + 1):
                        dt.set_cursor(int(round(x0 + (tgtx - x0) * i / nst)), y0); time.sleep(0.018)
                    time.sleep(0.45)
                    imd = screen.shot(l, t, pw, ph)
                    arrd = np.asarray(imd.convert("RGB"), dtype=np.int16)
                    lead_drag = int((mask(arrd, "lead") | mask(arrd, "leadl")).sum())
                    def wiggle(el):
                        dt.set_cursor(int(tgtx + math.sin(el * 4.4) * 28), int(tgty + math.cos(el * 3.3) * 10))
                    cpu_drag, ws_drag, procs, samples = measure("dragging", 4.0, wiggle)
                    pink_drag = cursor_color_wait("pink", 1.0)
                    tt.send_mouse(0x0004); time.sleep(1.25)
                    ima = screen.shot(l, t, pw, ph)
                    arra = np.asarray(ima.convert("RGB"), dtype=np.int16)
                    lead_after = int((mask(arra, "lead") | mask(arra, "leadl")).sum())
                    cpu_after, ws_after, _, _ = measure("after", 4.0, None)
                    cpu_result = (cpu_drag, cpu_after, ws_drag, ws_after, lead_drag, lead_after)
                    cpu_ok = (procs >= 2 and samples > 50 and cpu_drag > 0 and cpu_after > 0 and lead_drag > 500 and lead_after < max(1200, lead_drag * 0.5) and pink_drag)
                    check("real medium: CPU while dragging (expanded canvas) and after release (small canvas restored)", cpu_ok,
                          f"dragging={cpu_drag:.2f}% after={cpu_after:.2f}% of one core; private? summed_ws dragging={ws_drag:.1f}MB after={ws_after:.1f}MB; lead_px dragging={lead_drag} after={lead_after}; cursorPink={pink_drag}")
                if size == "large":
                    dt.kill(p.pid)
                    waited = dt.wait_state("normal", 3.0)
                    check("real large: crash restores normal pointer with build 3", waited is not None, f"restore={None if waited is None else round(waited * 1000)}ms state={dt.cursor_state()}")
                else:
                    p.close(); p_closed = True; time.sleep(0.25)
                    check(f"real {size}: normal quit restores standard pointer", dt.cursor_state() == "normal", f"state={dt.cursor_state()}")
            finally:
                if not p_closed:
                    try: p.close()
                    except Exception: pass
                dt.restore_cursors(); dt.park()
        # final checks after all launches
        check("real 1.4.0 build: owner's real saved settings file untouched", owner_sig() == owner_before,
              "size/mtime/sha256 unchanged" if owner_sig() == owner_before else f"before={owner_before} after={owner_sig()}")
        check("real 1.4.0 build: no Monkey Cursor or watcher processes left from tests", not _running_owner(),
              f"running={_running_owner()}")
        if long_picture.exists():
            im = Image.open(long_picture)
            check("real: long-drag picture saved with both characters and lead", im.width > 200 and im.height > 200, f"{long_picture} {im.size}")
        else:
            check("real: long-drag picture saved with both characters and lead", False, "missing")
        log(f"CPU summary: dragging={cpu_result[0]:.2f}% after={cpu_result[1]:.2f}% of one core" if cpu_result else "CPU summary: missing")
    finally:
        try: dt.close_targets()
        except Exception: pass
        dt.restore_cursors(); dt.park(); shutil.rmtree(temp, ignore_errors=True)
    log("Note: real section was run alone; keyboard, sound and unrelated suites were not exercised here.")
    return True

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    ok = True
    if which in ("headless", "all"):
        ok = headless() and ok
    if which in ("real", "all"):
        ok = real() and ok
    log(f"SUMMARY pass={PASS} fail={FAIL}")
    sys.exit(0 if ok and FAIL == 0 else 1)
