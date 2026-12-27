"""Step D part 2 left-button drags (updated rule: any left-button drag) evidence.

Usage: python tests/drag_test.py [headless|pose|paused|operations|all]
Covers: >12 px held-left threshold, clicks/double-clicks never trigger the drag pose, approved
file-drag pose rendered on screen with no file drawn, release / missed-release, pause, and
real OLE file drag, OLE text drag, window move and slider still working normally.
Log: reports/drag-evidence.log (MC_TEST_LOG).
"""
import ctypes, ctypes.wintypes as wt, os, sys, subprocess, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "drag-evidence.log"))
sys.path.insert(0, str(HERE))
import tray_test as tt

dt, log = tt.dt, tt.log
user32, kernel32 = dt.user32, dt.kernel32
REPORTS = Path(os.environ["MC_TEST_LOG"]).resolve().parent


def primary_monitor():
    mons = dt.monitors()
    return next((m for m in mons if m[1] == 0 and m[2] == 0), mons[0])


def shoot(x, y, r=300):
    from PIL import ImageGrab
    _, l, t, w, h, _ = primary_monitor()
    x0 = max(l, min(l + w - 2 * r, x - r)); y0 = max(t, min(t + h - 2 * r, y - r))
    return ImageGrab.grab(bbox=(x0, y0, x0 + 2 * r, y0 + 2 * r), all_screens=True, include_layered_windows=True).convert("RGB")


def diff_pixels(a, b, tol=18):
    import numpy as np
    x = np.asarray(a, dtype=np.int16); y = np.asarray(b, dtype=np.int16)
    return int((np.abs(x - y).max(axis=2) > tol).sum())


def orange_centroid(img):
    """Centroid of toy orange pixels relative to image centre."""
    import numpy as np
    a = np.asarray(img, dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r > 200) & (g > 70) & (g < 150) & (b < 80)
    ys, xs = np.nonzero(m)
    if len(xs) < 50:
        return None
    return (float(xs.mean() - img.width / 2), float(ys.mean() - img.height / 2), int(len(xs)))


def drags(p):
    return [l for l in p.lines() if "note drag start" in l or "note drag end" in l]


def wait_drag(p, kind, n, timeout=3.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if sum(1 for l in drags(p) if f"drag {kind}" in l) >= n:
            return True
        time.sleep(0.02)
    return False


# ---- headless bridge/page pose test ----
def check_headless():
    log("== headless: >12px threshold, clicks/double-clicks never trigger, approved drag pose rendered without file, missed release, pause ==")
    from playwright.sync_api import sync_playwright
    bridge = (ROOT / "desktop" / "app" / "src" / "bridge.js").read_text(encoding="utf-8")
    fixture = """window.M = [375,375,0,0,0,1.25]; window.OS = 1; window.NOTES = []; window.EDGES = [];
window.__TAURI__ = {core: {invoke: (n, a) => { if (n === 'note') { NOTES.push(a.msg); return Promise.resolve(); }
  return Promise.resolve(M.concat(EDGES.splice(0), [99, OS, 0])); }}};"""
    ok = True
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page(viewport={"width": 900, "height": 600}, device_scale_factor=1.25)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(fixture + bridge)
        page.goto((ROOT / "index.html").as_uri() + "#film")
        page.wait_for_function("goal.x === 300 && goal.y === 300")
        page.evaluate("pet.x = goal.x; pet.y = goal.y; draw()")

        def wait(js, timeout=2.0):
            end = time.perf_counter() + timeout
            while time.perf_counter() < end:
                if page.evaluate(js):
                    return True
                time.sleep(0.015)
            return page.evaluate(js)

        def tick():
            # let the bridge loop consume queued edges and run one feed
            page.evaluate("window.__tickCount = (window.__tickCount || 0) + 1")
            page.evaluate("EDGES.length === -1")  # no-op eval yields
            time.sleep(0.05)

        def step(n=1):
            page.evaluate("n => { for (let i = 0; i < n; i++) update(1 / 60); draw(); }", n)

        def snap(name):
            path = REPORTS / name
            page.screenshot(path=str(path), clip={"x": 60, "y": 60, "width": 480, "height": 480})
            from PIL import Image
            return Image.open(path).convert("RGB")

        def notes():
            return page.evaluate("NOTES")
        idle = snap("drag-headless-idle.png")
        # --- plain click and double-click stay under the threshold: no drag pose
        page.evaluate("EDGES.push(1, 375, 375); M[0] = 377")   # press then 2 px jitter
        wait("EDGES.length === 0")
        step(2)
        page.evaluate("EDGES.push(-1, 0, 0); M[0] = 380")      # 5 px total from press, release
        wait("EDGES.length === 0")
        step(2)
        page.evaluate("EDGES.push(1, 380, 375); M[0] = 383; EDGES.push(-1, 0, 0)")  # second click, 3 px
        wait("EDGES.length === 0")
        step(2)
        # The first tick already sees a 12 px move from the recorded press.
        page.evaluate("M[0] = 395; EDGES.push(1, 383, 375)")
        wait("desktopButtons === 1 && Math.abs(goal.x - 316) < .1")
        step(2)
        st = page.evaluate("[got, grab, pet.tap, desktopButtons]")
        n_start = sum(1 for x in notes() if x.startswith("drag start"))
        good = n_start == 0 and st[0] is False and st[1] is None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" clicks/double-click and 12 px held: drag starts={n_start} got={st[0]} grab={st[1]}")
        # --- 13 px while held -> approved file-drag pose starts without any file drawn
        page.evaluate("M[0] = 396")                            # 13 px from press at 383
        wait("got === true")
        wait("Math.abs(goal.x - 316.8) < 2")
        step(40)
        pose = snap("drag-headless-pose.png")
        st = page.evaluate("[got, grab !== null, pet.tap, pet.drag, pet.hold, desktopButtons, getComputedStyle(fileEl).display]")
        d_pose = diff_pixels(idle, pose)
        # orange toy pixels present in pose; pose differs clearly from idle; file element hidden
        oc = orange_centroid(pose)
        good = st[0] is True and st[1] is True and st[2] > .6 and st[3] > .85 and st[4] > .85 and st[5] == 1 and st[6] == "none" and d_pose > 1500 and oc is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" 13 px held: got={st[0]} grab={st[1]} tap={st[2]:.2f} toy_drag={st[3]:.2f} hold={st[4]:.2f} buttons={st[5]} file_display={st[6]}; pose changed_px={d_pose} toy_orange={oc}")
        starts = [x for x in notes() if x == "drag start"]
        good = len(starts) == 1
        ok = ok and good
        for button in (3, 2):
            page.evaluate("b => EDGES.push(b, 396, 375, -b, 0, 0)", button)
            drained = wait("EDGES.length === 0")
            step(40)
            st = page.evaluate("[got, grab !== null, desktopButtons, pet.drag, pet.hold, pet.tap]")
            good = drained and st[:3] == [True, True, 1] and min(st[3:5]) > .85 and st[5] > .6   # no tap held over the drag pose
            ok = ok and good
            log(f"{'PASS' if good else 'FAIL'} held-left pose after button {button - 1} click: {st}")
        # --- pointer movement while held: Punch keeps following the dot (goal set)
        page.evaluate("M[0] = 540; M[1] = 420")
        wait("Math.abs(goal.x - 432) < 2")
        step(35)
        fol = page.evaluate("[pet.x, pet.y, goal.x, goal.y, got]")
        good = abs(fol[0] - fol[2]) < 6 and abs(fol[1] - fol[3]) < 6 and fol[4] is True
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pointer move while held: pet=({fol[0]:.1f},{fol[1]:.1f}) goal=({fol[2]:.1f},{fol[3]}) still got={fol[4]}")
        # --- release: toy picked up, pose ends
        page.evaluate("EDGES.push(-1, 0, 0); M[0] = 543")
        wait("got === false")
        step(45)
        after = snap("drag-headless-release.png")
        st = page.evaluate("[got, grab, pet.drag, pet.hold]")
        good = st[0] is False and st[1] is None and st[2] < .1 and st[3] < .1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" release: got={st[0]} grab={st[1]} toy_drag={st[2]:.2f} hold={st[3]:.2f} changed_from_pose_px={diff_pixels(pose, after)}")
        # --- missed release: OS says button up (sentinel 0) with no Raw Input up edge
        page.evaluate("M[0] = 550; M[1] = 400; OS = 1; EDGES.push(1, 400, 400)")
        started = wait("got === true && desktopButtons === 1")
        ok = ok and started
        log(f"{'PASS' if started else 'FAIL'} first tick already 150 px from press: drag started={started}")
        page.evaluate("OS = 0")   # no -1 edge; next tick carries sentinel (99,0,0)
        wait("got === false && desktopButtons === 0")
        st = page.evaluate("[got, grab, desktopButtons]")
        good = st[0] is False and st[1] is None and st[2] == 0
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" missed release (sentinel button up only): got={st[0]} grab={st[1]} buttons={st[2]} note={notes()[-1] if notes() else None}")
        # --- pause while dragging cancels pose and Resume starts fresh
        page.evaluate("OS = 1; M[0] = 430; EDGES.push(1, 430, 400)")
        wait("desktopButtons === 1")
        page.evaluate("M[0] = 460")
        wait("got === true")
        page.evaluate("window.__mcSetPaused(true)")
        st = page.evaluate("[got, grab]")
        page.evaluate("window.__mcSetPaused(false); OS = 1")
        step(5)
        st2 = page.evaluate("[got, grab]")
        good = st == [False, None] and st2 == [False, None]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pause during drag: paused state={st}; after resume={st2}")
        b.close()
    if errors:
        log(f"FAIL headless page errors: {errors}")
    return ok and not errors



def drag_start_count(p):
    return sum(1 for l in p.lines() if "note drag start" in l)


def drag_end_count(p):
    return sum(1 for l in p.lines() if "note drag end release" in l)


def nonwhite(img):
    import numpy as np
    a = np.asarray(img, dtype=np.int16)
    return int((np.abs(a - 255).max(axis=2) > 18).sum())


def check_pose():
    log("== pose (live, --replace): clicks/double-clicks never trigger; held left drag >12 px renders approved pose without file; follows pointer; release resumes; target receives real clicks/drags ==")
    import loading_test as lt
    dt.restore_cursors(); dt.park()
    pm = primary_monitor()
    win = lt.BusyWindow(pm)
    _, l, t, r, b, _ = pm
    x, y = (l + r) // 2, (t + b) // 2
    dt.set_cursor(x, y); win.set_mode("arrow", x, y)
    p = dt.Punch("drag-pose", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        win.set_mode("arrow", x, y)
        time.sleep(0.4)
        idle = lt.shoot(x, y, 260); idle.save(REPORTS / "drag-live-idle.png")
        oc0 = orange_centroid(idle)
        d0 = drag_start_count(p)
        # plain click
        win.reset(); tt.send_mouse(0x0002, 0x0004); time.sleep(0.16)
        tap_img = lt.shoot(x, y, 260); tap_img.save(REPORTS / "drag-live-click-tap.png")
        time.sleep(0.55)
        # double click
        tt.send_mouse(0x0002, 0x0004); time.sleep(0.03); tt.send_mouse(0x0002, 0x0004); time.sleep(0.5)
        # jitter click: press, 6 px move, release
        dt.set_cursor(x, y); time.sleep(0.08)
        tt.send_mouse(0x0002); time.sleep(0.06); dt.set_cursor(x + 6, y); time.sleep(0.08); tt.send_mouse(0x0004); time.sleep(0.55)
        cstate = dt.cursor_state()
        downs = [e for e in win.events if e["kind"] == "down"]
        ups = [e for e in win.events if e["kind"] == "up"]
        no_drag = drag_start_count(p) == d0
        diff_click_pose = diff_pixels(tap_img, idle)
        good = no_drag and len(downs) >= 3 and len(ups) >= 3 and all(e["screen"] == (x, y) for e in downs[:1]) and cstate == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click/double-click/6px jitter: drag starts stayed {d0}->{drag_start_count(p)}, target downs={len(downs)} ups={len(ups)}, tap screenshot diff vs idle={diff_click_pose} px, cursor={cstate}")
        # held drag > 12 px: approved file-drag pose, no file drawn
        dt.set_cursor(x, y); time.sleep(0.1)
        tt.send_mouse(0x0002); time.sleep(0.08)
        path = [x, y]
        for i in range(1, 9):
            path.append((x + i * 12, y + i * 3)); dt.set_cursor(*path[-1]); time.sleep(0.025)
        started = wait_drag(p, "start", d0 + 1, 1.5)
        time.sleep(0.85)
        pose = lt.shoot(x + 96, y + 24, 260); pose.save(REPORTS / "drag-live-pose.png")
        d_pose_idle = diff_pixels(idle, pose); oc1 = orange_centroid(pose)
        good = started and drag_start_count(p) == d0 + 1 and d_pose_idle > 1500 and oc1 is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" held left drag >12 px: drag start logged={started}; rendered changed_px={d_pose_idle}; toy orange idle={oc0} pose={oc1} (added=({round(oc1[0]-oc0[0],1)},{round(oc1[1]-oc0[1],1)})) screenshot reports/drag-live-pose.png")
        # move pointer while held: Punch stays near the dot
        nx, ny = x + 500, y - 150
        for i in range(1, 11):
            dt.set_cursor(x + 96 + (nx - x - 96) * i // 10, y + 24 + (ny - y - 24) * i // 10); time.sleep(0.025)
        time.sleep(0.55)
        moved = lt.shoot(nx, ny, 230); moved.save(REPORTS / "drag-live-follow.png")
        old = lt.shoot(x, y, 230)
        good = nonwhite(moved) > 2000 and nonwhite(old) < nonwhite(moved) // 3 and drag_start_count(p) == d0 + 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pointer moved while held (+500,-150): content px near new dot={nonwhite(moved)}, near old dot={nonwhite(old)}")
        # release: toy picked up and pose ends
        dt.set_cursor(nx, ny); time.sleep(0.05)
        e0 = drag_end_count(p)
        tt.send_mouse(0x0004)
        ended = wait_drag(p, "end", e0 + 1, 1.5)
        time.sleep(1.0)
        after = lt.shoot(nx, ny, 230); after.save(REPORTS / "drag-live-after-release.png")
        pose_after_diff = diff_pixels(moved, after)
        good = ended and pose_after_diff > 1000 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" release: drag end release logged={ended}; pose->after changed_px={pose_after_diff}; cursor={dt.cursor_state()}")
        # quick move-and-hold, then right and middle clicks while left stays held
        d1, e1 = drag_start_count(p), drag_end_count(p)
        dt.set_cursor(x, y); time.sleep(0.15)
        tt.send_mouse(0x0002); dt.set_cursor(x + 150, y)
        quick = wait_drag(p, "start", d1 + 1, 1.5)
        for down, up in ((0x0008, 0x0010), (0x0020, 0x0040)):
            tt.send_mouse(down); time.sleep(0.1); tt.send_mouse(up); time.sleep(0.4)
        kept = drag_end_count(p) == e1
        tt.send_mouse(0x0004)
        released = wait_drag(p, "end", e1 + 1, 1.5)
        good = quick and kept and released
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" quick move-and-hold started={quick}; right+middle click kept drag={kept}; release ended={released}")
        time.sleep(0.5)
        # target still gets a normal click exactly afterwards
        d2 = drag_start_count(p)
        win.reset(); dt.set_cursor(x, y); time.sleep(0.15)
        a = dt.cursor_pos(); t0 = time.perf_counter(); tt.send_mouse(0x0002, 0x0004)
        end = t0 + 0.2
        while time.perf_counter() < end and not any(e["kind"] == "down" for e in win.events):
            time.sleep(0.0005)
        downs = [e for e in win.events if e["kind"] == "down"]
        good = len(downs) == 1 and downs[0]["screen"] == a and (downs[0]["t"] - t0) * 1000 < 100 and drag_start_count(p) == d2
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click after release: pointer={a} received={downs[0]['screen'] if downs else None} latency={(downs[0]['t'] - t0) * 1000 if downs else None:.1f} ms drag starts={drag_start_count(p)}")
    finally:
        lt.finish(p, win)
    return ok


def check_paused():
    log("== paused (live, --replace): drag pose stops/hides on Pause, release while paused is not replayed, Resume fresh, pointer restored ==")
    import loading_test as lt
    dt.restore_cursors(); dt.park()
    pm = primary_monitor(); win = lt.BusyWindow(pm)
    _, l, t, r, b, _ = pm; x, y = (l + r) // 2, (t + b) // 2
    dt.set_cursor(x, y); win.set_mode("arrow", x, y)
    p = dt.Punch("drag-paused", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        win.set_mode("arrow", x, y); time.sleep(0.4)
        # start a drag
        dt.set_cursor(x, y); time.sleep(0.08); tt.send_mouse(0x0002); time.sleep(0.06)
        for i in range(1, 8):
            dt.set_cursor(x + i * 10, y); time.sleep(0.025)
        started = wait_drag(p, "start", 1, 1.5)
        time.sleep(0.35)
        tt.send_mouse(0x0004); time.sleep(0.4)   # release the held drag before using the tray menu
        n0 = drag_start_count(p)
        labels, clicked = tt.choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        normal = dt.cursor_state() == "normal" and not tt.overlay_visible()
        # while paused: press and move on the hidden target; Raw Input is stopped, nothing starts
        dt.set_cursor(x, y); time.sleep(0.05)
        tt.send_mouse(0x0002); time.sleep(0.05)
        for i in range(1, 8):
            dt.set_cursor(x + i * 12, y); time.sleep(0.03)
        tt.send_mouse(0x0004); time.sleep(0.4)
        n_paused = drag_start_count(p)
        labels2, clicked2 = tt.choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        dt.set_cursor(x, y); time.sleep(0.9)
        after = lt.shoot(x, y, 260)
        # no leftover drag pose: compare against idle-like after small settle; check no new notes
        new_notes = drag_start_count(p) - n0
        good = started and labels == tt.EXPECTED_RUN and clicked and plog and normal and labels2 == tt.EXPECTED_PAUSED and clicked2 and rlog
        good = good and n_paused == n0 and new_notes == 0 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" started={started}; Pause normal pointer={normal} overlay hidden; while paused drag starts={n_paused - n0}; Resume drag starts new={new_notes}; cursor={dt.cursor_state()} screenshot reports/drag-live-resumed.png")
        after.save(REPORTS / "drag-live-resumed.png")
        # fresh drag after Resume works
        dt.set_cursor(x, y); time.sleep(0.08); tt.send_mouse(0x0002); time.sleep(0.06)
        for i in range(1, 8):
            dt.set_cursor(x + i * 10, y); time.sleep(0.025)
        fresh = wait_drag(p, "start", n0 + 1, 1.5)
        tt.send_mouse(0x0004); time.sleep(0.5)
        good = fresh and drag_start_count(p) == n0 + 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" fresh drag after Resume: started={fresh} starts={drag_start_count(p)}")
    finally:
        lt.finish(p, win)
    return ok


def compile_helper(tmpdir):
    csc = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if not csc.exists():
        csc = Path(r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe")
    exe = Path(tmpdir) / "ole_drag_helper.exe"
    r = subprocess.run([str(csc), "-nologo", "-target:winexe", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
                        f"-out:{exe}", str(HERE / "ole_drag_helper.cs")], capture_output=True, text=True)
    if r.returncode != 0 or not exe.exists():
        raise RuntimeError("csc failed: " + (r.stdout + r.stderr)[:400])
    return exe


def parse_result(path):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1); out[k] = v
    return out


def run_helper(exe, mode, args, hold_ms):
    res = Path(exe).parent / f"result-{mode}.txt"
    if res.exists():
        res.unlink()
    proc = subprocess.Popen([str(exe), mode, *map(str, args), str(res), str(hold_ms)], cwd=str(Path(exe).parent))
    return proc, res


def check_operations():
    log("== operations (live, --replace): real OLE file drag, OLE text drag, window move and slider drag all work normally, land exactly, while Punch shows the drag pose ==")
    dt.restore_cursors(); dt.park()
    p = dt.Punch("drag-ops", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        time.sleep(0.5)
        with tempfile.TemporaryDirectory(dir=REPORTS, prefix="drag-test-") as tmp:
            exe = compile_helper(tmp)
            # --- real OLE file drag (temp copy only)
            src = Path(tmp) / "testcopy.txt"; src.write_text("test copy only\n", encoding="utf-8")
            dest = Path(tmp) / "landed"; dest.mkdir()
            n0 = drag_start_count(p)
            proc, res = run_helper(exe, "file", [src, dest], 1100)
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 4 and drag_start_count(p) == n0 and proc.poll() is None:
                time.sleep(0.03)
            pose_seen = drag_start_count(p) == n0 + 1
            time.sleep(0.35)
            cx, cy = dt.cursor_pos()
            img = shoot(cx, cy, 230)
            img.save(REPORTS / "drag-live-filedrag-pose.png")
            proc.wait(8)
            r = parse_result(res)
            landed = len(list(dest.iterdir()))
            good = (pose_seen and str(r.get("dropped", "")).lower() == "true" and "FileDrop" in r.get("drop_formats", "") and r.get("drop_effect") == "Copy"
                    and r.get("copied") == "1" and landed == 1 and r.get("drop_screen") == r.get("pointer_before_up")
                    and src.exists() and drag_end_count(p) >= n0 + 1 and nonwhite(img) > 2000)
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" real file drag: pose shown={pose_seen} screenshot content_px={nonwhite(img)}; target formats={r.get('drop_formats')} effect={r.get('drop_effect')} copied={r.get('copied')} landed={landed} drop_screen={r.get('drop_screen')} pointer_before_up={r.get('pointer_before_up')} source_kept={src.exists()} drag_end={drag_end_count(p)}")
            # --- real OLE text drag
            n0 = drag_start_count(p)
            proc, res = run_helper(exe, "text", [], 1000)
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 4 and drag_start_count(p) == n0 and proc.poll() is None:
                time.sleep(0.03)
            pose_seen = drag_start_count(p) == n0 + 1
            proc.wait(8)
            r = parse_result(res)
            good = (pose_seen and str(r.get("dropped", "")).lower() == "true" and "UnicodeText" in r.get("drop_formats", "") and int(r.get("text_len", "0")) > 0
                    and r.get("drop_screen") == r.get("pointer_before_up") and drag_end_count(p) >= n0 + 1)
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" real text drag: pose shown={pose_seen} formats={r.get('drop_formats')} text_len={r.get('text_len')} drop_screen={r.get('drop_screen')} pointer_before_up={r.get('pointer_before_up')} drag_end={drag_end_count(p)}")
            # --- window move by title bar
            n0 = drag_start_count(p)
            proc, res = run_helper(exe, "move", [], 800)
            proc.wait(8)
            r = parse_result(res)
            dx, dy = int(r.get("dx", 0)), int(r.get("dy", 0))
            good = abs(dx - 160) <= 20 and abs(dy - 90) <= 20 and drag_start_count(p) == n0 + 1 and drag_end_count(p) >= n0 + 1
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" window move: start={r.get('start')} end={r.get('end')} delta=({dx},{dy}) expected~(160,90); drag pose notes delta={drag_start_count(p) - n0}")
            # --- slider drag
            n0 = drag_start_count(p)
            proc, res = run_helper(exe, "slider", [], 800)
            proc.wait(8)
            r = parse_result(res)
            v0, v1 = int(r.get("value_start", 0)), int(r.get("value_end", 0))
            good = v1 > v0 + 20 and drag_start_count(p) == n0 + 1 and drag_end_count(p) >= n0 + 1
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" slider drag: value {v0}->{v1}; drag pose notes delta={drag_start_count(p) - n0}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


TESTS = {"headless": check_headless, "pose": check_pose, "paused": check_paused, "operations": check_operations}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    for name in names:
        try:
            results[name] = TESTS[name]()
        except Exception as e:
            import traceback
            log(f"ERROR {name}: {e}\n{traceback.format_exc()}")
            results[name] = False
        log(f"RESULT {name}: {'PASS' if results[name] else 'FAIL'}")
    log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
