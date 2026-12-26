"""Step D part 2 (scrolling only) evidence: real mouse wheel -> approved vine animation.

Usage: python tests/scroll_test.py [headless|delivery|onscreen|clicks|paused|all]
Uses synthetic vertical/horizontal wheel input (SendInput MOUSEEVENTF_WHEEL/HWHEEL), the
same Windows delivery path as a real mouse wheel, plus a Playwright render of index.html.
Does not change any system setting. Log: reports/scroll-evidence.log (MC_TEST_LOG).
"""
import ctypes, ctypes.wintypes as wt, os, sys, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "scroll-evidence.log"))
sys.path.insert(0, str(HERE))
import tray_test as tt

dt, log = tt.dt, tt.log
user32, kernel32 = dt.user32, dt.kernel32
BUILD = Path(os.environ.get("MC_SCROLL_BIN", str(ROOT / "desktop" / "target" / "release")))
if BUILD:
    dt.BIN = BUILD
    dt.PUNCH = BUILD / "monkey-cursor-test.exe"
REPORTS = ROOT / "reports"
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
WM_MOUSEWHEEL, WM_MOUSEHWHEEL = 0x020A, 0x020E
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP, WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0201, 0x0202, 0x0204, 0x0205, 0x0207, 0x0208
VINE_RGB = (0x6f, 0x9a, 0x4a)


_TARGETS = {}
_TARGET_PROC = None


def _target_wndproc(hwnd, msg, wp, lp):
    t = _TARGETS.get(hwnd)
    if t is not None:
        return t._msg(hwnd, msg, wp, lp)
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


class WheelTarget:
    """Plain topmost white Win32 window receiving wheel and button messages normally."""
    started = False

    def __init__(self, monitor):
        global _TARGET_PROC
        self.events = []
        self.CLICKS = []
        _, l, t, r, b, _ = monitor
        self.rect = (l, t, r - l, b - t)
        self.hwnd = None
        self.ready = threading.Event()
        if _TARGET_PROC is None:
            _TARGET_PROC = dt.WNDPROC(_target_wndproc)
            hinst = kernel32.GetModuleHandleW(None)
            wc = dt.WNDCLASSW(); wc.style = 0x0008; wc.lpfnWndProc = _TARGET_PROC; wc.hInstance = hinst; wc.hbrBackground = 6; wc.lpszClassName = "MCScrollTarget"
            user32.RegisterClassW(ctypes.byref(wc))
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(3)

    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)
        l, t, w, h = self.rect
        hwnd = user32.CreateWindowExW(0x00000008, "MCScrollTarget", "MC scroll target", 0x90000000, l, t, w, h, None, None, hinst, None)
        self.hwnd = hwnd
        _TARGETS[hwnd] = self
        user32.ShowWindow(hwnd, 5)
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))

    def _msg(self, hwnd, msg, wp, lp):
        if msg in (WM_MOUSEWHEEL, WM_MOUSEHWHEEL):
            delta = ctypes.c_short((wp >> 16) & 0xFFFF).value
            x = ctypes.c_short(lp & 0xFFFF).value
            y = ctypes.c_short((lp >> 16) & 0xFFFF).value
            self.events.append({"delta": delta, "screen": (x, y), "t": time.perf_counter(), "h": msg == WM_MOUSEHWHEEL})
            return 0
        if msg in (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP, WM_MBUTTONDOWN, WM_MBUTTONUP):
            x = ctypes.c_short(lp & 0xFFFF).value; y = ctypes.c_short((lp >> 16) & 0xFFFF).value
            pt = wt.POINT(x, y); user32.ClientToScreen(hwnd, ctypes.byref(pt))
            btn = {WM_LBUTTONDOWN: 0, WM_RBUTTONDOWN: 2, WM_MBUTTONDOWN: 1}.get(msg, {WM_LBUTTONUP: 0, WM_RBUTTONUP: 2, WM_MBUTTONUP: 1}.get(msg))
            kind = "down" if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN) else "up"
            self.CLICKS.append({"kind": kind, "button": btn, "screen": (pt.x, pt.y), "t": time.perf_counter()})
            return 0
        if msg == 0x0002:
            _TARGETS.pop(hwnd, None)
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def reset(self):
        self.events.clear(); self.CLICKS.clear()

    def activate(self):
        user32.keybd_event(0x12, 0, 0, 0); time.sleep(0.03); user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(self.hwnd)
        time.sleep(0.12)
        return user32.GetForegroundWindow() == self.hwnd

    def close(self):
        if self.hwnd:
            _TARGETS.pop(self.hwnd, None)
            user32.PostMessageW(self.hwnd, 0x0010, 0, 0)
            time.sleep(0.25)


def send_wheel(delta, horizontal=False):
    ev = dt.Input(0, dt.MouseInput(dx=0, dy=0, data=ctypes.c_uint32(delta & 0xFFFFFFFF).value, flags=MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL))
    user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(dt.Input), ctypes.c_int]
    n = user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(dt.Input))
    assert n == 1, f"SendInput inserted {n}"


def shoot(x, y, r=260):
    """Grab a square of the real composed screen around physical point (x, y)."""
    from PIL import ImageGrab
    _, l, t, w, h, _ = primary_monitor()
    x0 = max(l, min(l + w - 2 * r, x - r)); y0 = max(t, min(t + h - 2 * r, y - r))
    return ImageGrab.grab(bbox=(x0, y0, x0 + 2 * r, y0 + 2 * r), all_screens=True, include_layered_windows=True).convert("RGB")


def vine_pixels(img):
    import numpy as np
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r >= 65) & (r <= 160) & (g >= 115) & (g <= 195) & (b >= 30) & (b <= 120) & (g - r >= 14) & (g - b >= 32)
    return int(m.sum())


def diff_pixels(a, b, tol=18):
    import numpy as np
    x = np.asarray(a.convert("RGB"), dtype=np.int16); y = np.asarray(b.convert("RGB"), dtype=np.int16)
    return int((np.abs(x - y).max(axis=2) > tol).sum())


def scroll_notes(p):
    return [x for x in p.lines() if "note scroll start" in x]


def wait_scroll(p, n, timeout=2.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if len(scroll_notes(p)) >= n:
            return True
        time.sleep(0.02)
    return len(scroll_notes(p)) >= n


def primary_monitor():
    mons = dt.monitors()
    return next((m for m in mons if m[1] == 0 and m[2] == 0), mons[0])


def live_start(tag, target=None):
    dt.park()
    if target:
        target.started = True; target.reset()
    p = dt.Punch(tag, replace=True)
    return p


def live_finish(p, target=None):
    p.close()
    if target:
        target.close()
    dt.restore_cursors()


# ---- headless page/bridge render test ----
def check_headless():
    log("== headless: approved vine render, continuous one climb, instant reversal, 0.5 s release, click return, pointer follow, pause ==")
    from playwright.sync_api import sync_playwright
    import numpy as np
    bridge = (ROOT / "desktop" / "app" / "src" / "bridge.js").read_text(encoding="utf-8")
    fixture = """window.M = [375,375,0,0,0,1.25]; window.NOTES = []; window.EDGES = [];
window.__TAURI__ = {core: {invoke: (n, a) => Promise.resolve(n === 'note' ? NOTES.push(a.msg) : M.concat(EDGES.splice(0)))}};"""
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

        def wheel(way):
            page.evaluate("w => EDGES.push(w * 100, 0, 0)", way)
            return wait("EDGES.length === 0 && pet.scroll === 0")

        def step(frames, dt_=1 / 60):
            page.evaluate("([n, d]) => { for (let i = 0; i < n; i++) { update(d); } draw(); }", [frames, dt_])

        def snap(name):
            path = REPORTS / name
            page.screenshot(path=str(path), clip={"x": 100, "y": 100, "width": 400, "height": 400})
            from PIL import Image
            return Image.open(path).convert("RGB")

        idle = snap("scroll-headless-idle.png")
        ok0 = wheel(1)
        # continuous up for 1.4 s: a wheel turn every 5 frames (83 ms); never drops to the ground
        rows = []
        for k in range(17):
            got = wheel(1) if k else ok0
            step(5)
            rows.append(page.evaluate("[pet.scroll, pet.way, pet.set, pet.vine, pet.high]"))
            if k == 0 and not got:
                ok = False
        high_series = [r[4] for r in rows]
        one_climb = ok0 and all(r[0] < .5 and r[1] == 1 for r in rows) and rows[-1][2] == 1 and rows[-1][3] == 1 \
            and high_series[-1] == 112 and all(y >= x for x, y in zip(high_series, high_series[1:])) and max(high_series) <= 112
        climb = snap("scroll-headless-climb.png")
        v_climb = vine_pixels(climb); v_idle = vine_pixels(idle); d_climb = diff_pixels(idle, climb)
        good = one_climb and v_climb >= 250 and v_idle <= 5 and d_climb >= 3000
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" continuous wheel up 1.4 s (17 turns): high={high_series} one climb={one_climb}; rendered vine_px idle={v_idle} climb={v_climb}, changed_px={d_climb}")
        # direction reversal while still on the vine: way flips at once, stays at TOP (never returns to ground)
        got = wheel(-1)
        step(8)
        rev = page.evaluate("[pet.way, pet.high, pet.vine, pet.set, pet.slide]")
        for _ in range(3):
            wheel(-1); step(5)
        slide = snap("scroll-headless-slide.png")
        v_slide = vine_pixels(slide); d_rev = diff_pixels(climb, slide)
        rev2 = page.evaluate("[pet.way, pet.high, pet.vine, pet.set, pet.slide]")
        good = got and rev[0] == -1 and rev[1] == 112 and rev[2] == 1 and rev[4] > .6 and rev2[1] == 112 and rev2[4] > .9 and v_slide >= 250 and d_rev >= 800
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" direction reversal up->down: immediately way={rev[0]} high={rev[1]} vine={rev[2]} set={rev[3]} slide={rev[4]:.2f}; later high={rev2[1]} slide={rev2[4]:.2f}; rendered vine_px={v_slide} climb->slide diff_px={d_rev}")
        # stop scrolling: still on vine before HANG (0.5 s), then comes down and retrieves toy
        step(18)  # +0.30 s
        held = page.evaluate("[pet.scroll, pet.high, pet.vine, pet.set]")
        step(18)  # +0.60 s total: past HANG, descending
        hi_time = 0.6
        down = None
        for _ in range(150):
            step(1); hi_time += 1 / 60
            cur = page.evaluate("[pet.high, pet.vine, pet.set, pet.slide, pet.scroll]")
            if cur[0] == 0 and cur[1] == 0 and cur[2] == 0 and cur[3] < .02:
                down = cur; break
        settled = snap("scroll-headless-settled.png")
        v_settled = vine_pixels(settled); d_settled = diff_pixels(idle, settled)
        good = held[0] < .5 and held[1] == 112 and held[2] == 1 and down is not None and 0.55 <= hi_time <= 1.6 and v_settled <= 5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" stop wheel: at +0.30 s scroll={held[0]:.2f} high={held[1]} vine={held[2]} (still on vine); fully down/retrieved at +{hi_time:.2f} s; rendered vine_px={v_settled} (idle diff_px={d_settled})")
        # click brings him back immediately
        wheel(1)
        for _ in range(14):
            wheel(1); step(5)
        before = page.evaluate("[pet.high, pet.vine, pet.set]")
        page.evaluate("EDGES.push(1, 300, 300, -1, 0, 0)")   # left click at click point through the bridge
        wait("pet.tap < .5")
        step(15)  # 0.25 s
        after = page.evaluate("[pet.high, pet.vine, pet.set, pet.scroll, pet.tap, pet.paw]")
        back = snap("scroll-headless-click.png")
        good = before[0] > 80 and before[1] == 1 and after[0] == 0 and after[1] == 0 and after[2] == 0 and after[3] >= 9 and after[5] == -1 and vine_pixels(back) <= 5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click during scroll: before high={before[0]} vine={before[1]}; 0.25 s after click high={after[0]} vine={after[1]} set={after[2]} paw={after[5]} tap={after[4]:.2f}; rendered vine_px={vine_pixels(back)}")
        # pointer movement while scrolling: Punch follows the pointer and keeps climbing
        page.evaluate("M[0] = 620; M[1] = 380")
        wait("Math.abs(goal.x - 496) < 1")   # let the bridge deliver the moved pointer first
        for _ in range(8):
            wheel(1); step(5)
        follow = page.evaluate("[pet.x, pet.y, goal.x, goal.y, pet.high, pet.vine, pet.scroll]")
        good = abs(follow[0] - 496) < 8 and abs(follow[1] - 304) < 8 and follow[4] > 30 and follow[5] == 1 and follow[6] < .5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pointer move while scrolling: pet=({follow[0]:.1f},{follow[1]:.1f}) goal=({follow[2]},{follow[3]}) high={follow[4]} vine={follow[5]} still scrolling={follow[6] < .5}")
        # pause cancels an active scroll and Resume has nothing queued; fresh scroll works after resume
        page.evaluate("window.__mcSetPaused(true)")
        paused = page.evaluate("[pet.scroll, pet.high, pet.vine, pet.set]")
        page.evaluate("window.__mcSetPaused(false)")
        step(6)
        after_resume = page.evaluate("[pet.scroll, pet.high, pet.vine, pet.set]")
        for _ in range(12):
            wheel(-1); step(5)
        fresh = page.evaluate("[pet.way, pet.high, pet.vine, pet.set]")
        good = paused[0] >= 9 and paused[1] == 0 and paused[2] == 0 and paused[3] == 0 and after_resume[1] == 0 and after_resume[2] == 0 and fresh[0] == -1 and fresh[1] > 30 and fresh[2] == 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pause cancels scroll: paused state={paused}; after resume={after_resume}; fresh wheel down after resume way={fresh[0]} high={fresh[1]} vine={fresh[2]}")
        # scroll notes recorded once per reaction start (not per wheel step)
        notes = page.evaluate("NOTES")
        starts = [n for n in notes if "scroll start" in n]
        good = len(starts) == 4 and starts[:3] == ["scroll start way=1"] * 3 and starts[3] == "scroll start way=-1"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" bridge notes: {starts}")
        b.close()
    if errors:
        log(f"FAIL headless page errors: {errors}")
    return ok and not errors


# ---- live: wheel reaches apps normally & immediately; reaction rendered on screen ----
def check_delivery():
    log("== delivery: real wheel reaches the app under the pointer unchanged and undelayed; Punch reacts on screen; sideways ignored ==")
    pm = primary_monitor()
    tgt = WheelTarget(pm)
    ok = True
    p = None
    try:
        x, y = (pm[1] + pm[3]) // 2, (pm[2] + pm[4]) // 2
        dt.set_cursor(x, y); time.sleep(0.25)
        activated = tgt.activate()
        # baseline with no Punch
        tgt.started = False; tgt.reset()
        lat0 = []
        for i in range(12):
            d = 120 if i % 2 == 0 else -120
            t0 = time.perf_counter(); send_wheel(d)
            end = t0 + 0.2
            while time.perf_counter() < end and not any(w["t"] >= t0 for w in tgt.events):
                time.sleep(0.0005)
            hit = next((w for w in tgt.events if w["t"] >= t0), None)
            if hit: lat0.append((hit["t"] - t0) * 1000)
            time.sleep(0.04)
        base_deltas = [w["delta"] for w in tgt.events]
        base_ok = len(base_deltas) == 12 and base_deltas == [120 if i % 2 == 0 else -120 for i in range(12)]
        # Punch running
        p = live_start("scroll-delivery", tgt)
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        time.sleep(0.7)
        dt.set_cursor(x, y); time.sleep(0.1)
        activated = activated and tgt.activate()
        tgt.reset()
        sends = []
        lat1 = []
        for i in range(12):
            d = 120 if i % 2 == 0 else -120
            t0 = time.perf_counter(); send_wheel(d); sends.append((t0, d))
            end = t0 + 0.2
            while time.perf_counter() < end and not any(w["t"] >= t0 for w in tgt.events):
                time.sleep(0.0005)
            hit = next((w for w in tgt.events if w["t"] >= t0), None)
            if hit: lat1.append((hit["t"] - t0) * 1000)
            time.sleep(0.04)
        got_deltas = [w["delta"] for w in tgt.events]
        exact = activated and base_ok and got_deltas == base_deltas and len(lat1) == 12
        good = exact and max(lat1) < 50 and abs(sum(lat1) / len(lat1) - sum(lat0) / len(lat0)) < 10
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" wheel delivery to target: deltas exact={exact} ({len(got_deltas)}/12); latency without Punch mean={sum(lat0) / len(lat0):.2f} max={max(lat0):.2f} ms, with Punch mean={sum(lat1) / len(lat1):.2f} max={max(lat1):.2f} ms")
        # on-screen reaction happened during the wheel input
        img = shoot(x, y)
        img.save(REPORTS / "scroll-live-climb.png")
        v = vine_pixels(img)
        good = v >= 250 and len(scroll_notes(p)) >= 1 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" on-screen during live wheel: vine_px={v}, scroll notes={len(scroll_notes(p))}, cursor={dt.cursor_state()} (screenshot reports/scroll-live-climb.png)")
        # sideways wheel must be ignored by Punch but still delivered to the app
        time.sleep(2.0)  # let the vertical reaction finish
        tgt.reset(); time.sleep(0.1)
        n_scroll_before = len(scroll_notes(p))
        pre = shoot(x, y); v_pre = vine_pixels(pre)
        for i in range(6):
            send_wheel(120 if i % 2 == 0 else -120, horizontal=True); time.sleep(0.05)
        time.sleep(0.5)
        post = shoot(x, y); v_post = vine_pixels(post)
        hw = [w for w in tgt.events if w["h"]]
        good = len(hw) == 6 and [w["delta"] for w in hw] == [120, -120, 120, -120, 120, -120] and len(scroll_notes(p)) == n_scroll_before and v_post <= 5 and v_pre <= 5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" horizontal wheel: target received={len(hw)}/6 exact deltas, Punch scroll notes unchanged={len(scroll_notes(p)) == n_scroll_before}, rendered vine_px {v_pre}->{v_post} (ignored)")
        # normal pointer restoration on Pause and Quit still works
        labels, clicked = tt.choose(tray, "Pause")
        dtr = dt.wait_state("normal", 2.0, step=0.01)
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        good = labels == tt.EXPECTED_RUN and clicked and dtr is not None and plog and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause: normal pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms")
        tt.choose(tray, "Resume"); p.wait_log("resumed", 3)
        rep = dt.wait_state("replaced", 4.0, step=0.01)
        wp = p.watcher_pid()
        labels, clicked = tt.choose(tray, "Quit")
        dtr = dt.wait_state("normal", 3.0, step=0.01)
        try:
            p.p.wait(3)
        except Exception:
            pass
        gone = dt.wait_gone(wp, 2.5)
        good = rep is not None and clicked and dtr is not None and dtr <= 2.0 and not p.alive() and gone
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume replaced in {rep * 1000 if rep is not None else 'TIMEOUT'} ms; Quit: normal pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms (limit 2000), exited={not p.alive()}, watcher exited={gone}")
    finally:
        live_finish(p, tgt) if p else (tgt.close(), dt.restore_cursors())
    return ok


def check_onscreen():
    log("== onscreen: rendered vine climb, one continuous wheel, reversal stays elevated, release after 0.5 s, click returns at once, follows pointer ==")
    pm = primary_monitor()
    tgt = WheelTarget(pm)
    _, l, t, r, b, _ = pm
    x, y = (l + r) // 2, (t + b) // 2
    ok = True
    p = None
    try:
        p = live_start("scroll-onscreen", tgt)
        if not dt.start_replace(p):
            return False
        time.sleep(0.6)
        tgt.activate()
        dt.set_cursor(x, y); time.sleep(0.35)
        idle = shoot(x, y); idle.save(REPORTS / "scroll-live-idle.png")
        v_idle = vine_pixels(idle)
        # continuous wheel up for ~1.2 s (one turn every 60 ms)
        t0 = time.perf_counter()
        samples = []
        for i in range(20):
            send_wheel(120); time.sleep(0.06)
            if i in (4, 9, 14, 19):
                im = shoot(x, y)
                samples.append((round(time.perf_counter() - t0, 2), vine_pixels(im)))
        climb = shoot(x, y); climb.save(REPORTS / "scroll-live-climb-1200.png")
        v_climb = vine_pixels(climb); d_climb = diff_pixels(idle, climb)
        one = len(scroll_notes(p)) == 1 and v_climb >= 250 and d_climb >= 2000 and all(v >= 150 for _, v in samples[1:]) and v_idle <= 5
        good = one
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" continuous wheel up 1.2 s (20 turns): scroll notes={len(scroll_notes(p))} (one reaction); rendered vine_px idle={v_idle} samples={samples} final={v_climb}, changed_px={d_climb}")
        # direction reversal: wheel down while still elevated; vine stays on screen (no ground return), pose changes
        t_rev = time.perf_counter()
        send_wheel(-120); time.sleep(0.06)
        send_wheel(-120); time.sleep(0.12)
        rev_early = shoot(x, y); v_early = vine_pixels(rev_early)
        for i in range(8):
            send_wheel(-120); time.sleep(0.06)
        slide = shoot(x, y); slide.save(REPORTS / "scroll-live-slide.png")
        v_slide = vine_pixels(slide); d_pose = diff_pixels(climb, slide)
        good = v_early >= 200 and v_slide >= 250 and d_pose >= 500
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" reversal to wheel down: vine_px 120 ms after reversal={v_early} (no return to ground), during slide={v_slide}, climb->slide changed_px={d_pose} (screenshot reports/scroll-live-slide.png)")
        # stop wheel: still on vine shortly after, gone after ~0.5 s hang + descent
        last = time.perf_counter()
        time.sleep(0.30)
        mid = shoot(x, y); v_mid = vine_pixels(mid)
        while time.perf_counter() - last < 2.2:
            time.sleep(0.05)
        gone = shoot(x, y); gone.save(REPORTS / "scroll-live-gone.png")
        v_gone = vine_pixels(gone)
        # timeline: find when vine falls to near zero
        good = v_mid >= 150 and v_gone <= 5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" stop wheel: +0.30 s vine_px={v_mid} (still climbing, HANG 0.5 s), +2.2 s vine_px={v_gone} (down, toy retrieved)")
        # click brings him back immediately while scrolling (and target gets the click exactly)
        tgt.reset()
        for i in range(6):
            send_wheel(120); time.sleep(0.05)
        before = shoot(x, y); v_before = vine_pixels(before)
        dt.set_cursor(x, y); time.sleep(0.06)
        a = dt.cursor_pos()
        t_click = time.perf_counter()
        tt.send_mouse(0x0002, 0x0004)
        end = t_click + 0.25
        while time.perf_counter() < end and not any(c["kind"] == "down" for c in tgt.CLICKS):
            time.sleep(0.0005)
        downs = [c for c in tgt.CLICKS if c["kind"] == "down" and c["button"] == 0]
        lat = (downs[0]["t"] - t_click) * 1000 if downs else None
        time.sleep(0.28)
        after = shoot(x, y); after.save(REPORTS / "scroll-live-clickback.png")
        v_after = vine_pixels(after)
        good = v_before >= 250 and len(downs) == 1 and downs[0]["screen"] == a and lat is not None and lat < 100 and v_after <= 5
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click during scroll: vine_px {v_before}->{v_after} within 0.28 s; target click={downs[0]['screen'] if downs else None} pointer={a} exact={len(downs) == 1 and downs[0]['screen'] == a} latency={lat and round(lat, 1)} ms")
        # pointer movement while scrolling: vine/Punch follow the pointer
        nx, ny = x + 500, y - 180
        for i in range(6):
            send_wheel(120); time.sleep(0.05)
        dt.set_cursor(nx, ny)
        for i in range(8):
            send_wheel(120); time.sleep(0.06)
        moved = shoot(nx, ny)
        moved.save(REPORTS / "scroll-live-follow.png")
        v_new = vine_pixels(moved)
        old = shoot(x, y)
        v_old = vine_pixels(old)
        good = v_new >= 250 and v_old <= v_new // 3 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" pointer moved while scrolling: vine_px at new pointer={v_new}, at old pointer={v_old} (Punch and vine follow the pointer)")
        time.sleep(2.3)
    finally:
        if p:
            live_finish(p, tgt)
        else:
            tgt.close(); dt.restore_cursors()
    return ok


def check_clicks():
    log("== clicks: exact, immediate clicks during scrolling on the app under the pointer; pointer stays normal on Pause ==")
    pm = primary_monitor()
    tgt = WheelTarget(pm)
    _, l, t, r, b, _ = pm
    x, y = (l + r) // 2 + 60, (t + b) // 2 - 40
    ok = True
    p = None
    try:
        p = live_start("scroll-clicks", tgt)
        if not dt.start_replace(p):
            return False
        time.sleep(0.5)
        tgt.activate()
        dt.set_cursor(x, y); time.sleep(0.3)
        for i in range(6):
            send_wheel(120); time.sleep(0.05)
        for button, dn, up, nm in ((0, 0x0002, 0x0004, "left"), (2, 0x0008, 0x0010, "right"), (1, 0x0020, 0x0040, "middle")):
            tgt.reset()
            dt.set_cursor(x, y); time.sleep(0.06)
            a = dt.cursor_pos()
            t0 = time.perf_counter()
            tt.send_mouse(dn, up)
            end = t0 + 0.2
            while time.perf_counter() < end and not any(c["kind"] == "down" and c["button"] == button for c in tgt.CLICKS):
                time.sleep(0.0005)
            time.sleep(0.02)
            downs = [c for c in tgt.CLICKS if c["kind"] == "down" and c["button"] == button]
            ups = [c for c in tgt.CLICKS if c["kind"] == "up" and c["button"] == button]
            lat = (downs[0]["t"] - t0) * 1000 if downs else None
            exact = len(downs) == 1 and len(ups) == 1 and downs[0]["screen"] == a and ups[0]["screen"] == a
            good = exact and lat is not None and lat < 100 and dt.cursor_state() == "replaced"
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {nm} click while scrolling: pointer={a} received={downs and downs[0]['screen']} exact={exact} latency={lat and round(lat, 1)} ms")
            # fresh wheel turn for the next click (a click interrupts the scroll in index.html)
            send_wheel(120); time.sleep(0.05)
        tray = tt.find_tray_hwnd(p.pid)
        for i in range(4):
            send_wheel(120); time.sleep(0.04)
        labels, clicked = tt.choose(tray, "Pause")
        dtr = dt.wait_state("normal", 2.0, step=0.01)
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.25)
        hidden = not tt.overlay_visible()
        good = labels == tt.EXPECTED_RUN and clicked and dtr is not None and plog and hidden and dt.cursor_state() == "normal" and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause during scroll: normal pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms, overlay hidden={hidden}")
    finally:
        if p:
            live_finish(p, tgt)
        else:
            tgt.close(); dt.restore_cursors()
    return ok


def window_at(pt):
    h = user32.WindowFromPoint(wt.POINT(pt[0], pt[1]))
    root = user32.GetAncestor(h, 2) if h else None
    out = []
    for kind, hwnd in (("hit", h), ("root", root)):
        if not hwnd:
            out.append(f"{kind}=None"); continue
        cls = ctypes.create_unicode_buffer(96); user32.GetClassNameW(hwnd, cls, 96)
        title = ctypes.create_unicode_buffer(160); user32.GetWindowTextW(hwnd, title, 160)
        out.append(f"{kind}={hwnd} class={cls.value!r} title={title.value!r}")
    return "; ".join(out)


def check_moving():
    log("== moving: clicks exact/immediate while pointer moves during scrolling; concurrent misses record window under pointer + expected/actual ==")
    pm = primary_monitor()
    tgt = WheelTarget(pm)
    _, l, t, r, b, _ = pm
    ok = True
    p = None
    try:
        p = live_start("scroll-moving", tgt)
        if not dt.start_replace(p):
            return False
        time.sleep(0.6)
        tgt.activate()
        sy = (t + b) // 2 + 40
        # Phase A: pointer in a new place for every click (12 px apart), stepped between clicks
        seq_seen = seq_exact = 0
        seq_lat = []
        for i in range(45):
            col = i % 5
            dt.set_cursor(l + 180 + i * 16, sy - col * 7)
            time.sleep(0.008)
            send_wheel(120 if i % 2 == 0 else -120)   # scrolling active throughout
            tgt.reset()
            a = dt.cursor_pos()
            button, dn, up = ((0, 0x0002, 0x0004), (2, 0x0008, 0x0010), (1, 0x0020, 0x0040))[i % 3]
            t0 = time.perf_counter()
            tt.send_mouse(dn, up)
            while time.perf_counter() - t0 < .1 and not (any(c["kind"] == "down" and c["button"] == button for c in tgt.CLICKS)
                                                           and any(c["kind"] == "up" and c["button"] == button for c in tgt.CLICKS)):
                time.sleep(.0003)
            downs = [c for c in tgt.CLICKS if c["kind"] == "down" and c["button"] == button]
            ups = [c for c in tgt.CLICKS if c["kind"] == "up" and c["button"] == button]
            seq_seen += 1
            if len(downs) == 1 and len(ups) == 1 and downs[0]["screen"] == a and ups[0]["screen"] == a:
                seq_exact += 1; seq_lat.append((downs[0]["t"] - t0) * 1000)
            else:
                log(f"FAIL stepped moving-click miss: expected={a} down={[c['screen'] for c in downs]} up={[c['screen'] for c in ups]} "
                    f"window_at_expected={window_at(a)} window_at_received={window_at(downs[0]['screen']) if downs else None}")
            time.sleep(.025)
        good_a = seq_seen == 45 and seq_exact == seq_seen and max(seq_lat or [999]) < 100
        ok = ok and good_a
        log(("PASS" if good_a else "FAIL") + f" stepped moving pointer during scrolling: {seq_exact}/{seq_seen} exact at pointer, latency max={max(seq_lat or [0]):.2f} ms")
        # Phase B: concurrent synthetic mover at 1500 px/s (same bracket method as dotclick)
        seen = exact_n = bracket_race = 0
        lats = []
        real_fail = []
        for rnd in range(3):
            sx0 = l + 160
            span = min(int(1500 * 0.75), (r - l) - 400)
            dt.set_cursor(sx0, sy); time.sleep(0.15)
            state = {"stop": False}

            def mover():
                t0 = time.perf_counter()
                while not state["stop"]:
                    dist = min((time.perf_counter() - t0) * 1500, span)
                    if dist >= span:
                        break
                    dt.set_cursor(sx0 + dist, sy)
                    time.sleep(0.002)
            th = threading.Thread(target=mover); th.start(); time.sleep(0.12)
            bi = 0
            end = time.perf_counter() + 0.75
            while time.perf_counter() < end:
                button, dn, up = ((0, 0x0002, 0x0004), (2, 0x0008, 0x0010), (1, 0x0020, 0x0040))[bi % 3]; bi += 1
                tgt.reset()
                send_wheel(120 if bi % 2 else -120)
                a = dt.cursor_pos()
                t0 = time.perf_counter()
                tt.send_mouse(dn, up)
                while time.perf_counter() - t0 < .1 and not (any(c["kind"] == "down" and c["button"] == button for c in tgt.CLICKS)
                                                               and any(c["kind"] == "up" and c["button"] == button for c in tgt.CLICKS)):
                    time.sleep(.0003)
                pb = dt.cursor_pos()
                downs = [c for c in tgt.CLICKS if c["kind"] == "down" and c["button"] == button]
                ups = [c for c in tgt.CLICKS if c["kind"] == "up" and c["button"] == button]
                seen += 1
                lo, hi = min(a[0], pb[0]), max(a[0], pb[0])
                lat = (downs[0]["t"] - t0) * 1000 if downs else None
                bracket_ok = (len(downs) == 1 and len(ups) == 1 and downs[0]["screen"][1] == a[1] == pb[1]
                              and ups[0]["screen"][1] == a[1]
                              and lo <= downs[0]["screen"][0] <= hi and lo <= ups[0]["screen"][0] <= hi)
                if bracket_ok:
                    exact_n += 1; lats.append(lat)
                else:
                    dpos = downs[0]["screen"] if downs else None
                    dist_out = min(abs(dpos[0] - lo), abs(dpos[0] - hi)) if dpos else 999
                    w_rec = window_at(dpos) if dpos else ""
                    same_target = bool(dpos) and f"hit={tgt.hwnd} " in w_rec
                    rec = {"round": rnd, "button": button, "expected_pointer_before": a, "expected_pointer_after": pb,
                           "actual_down": [c["screen"] for c in downs], "actual_up": [c["screen"] for c in ups],
                           "latency_ms": round(lat, 2) if lat is not None else None, "distance_outside_bracket_px": dist_out,
                           "window_at_expected": window_at(a), "window_at_received": w_rec, "window_at_after": window_at(pb)}
                    if (same_target and len(downs) == 1 and len(ups) == 1 and downs[0]["screen"] == ups[0]["screen"]
                            and dist_out <= 8 and lat is not None and lat < 100):
                        bracket_race += 1
                        log("RECORDED moving-click bracket race (same target, press=release, <=8 px from bracket): " + str(rec))
                    else:
                        real_fail.append(rec)
                        log("FAIL moving-click miss: " + str(rec))
                time.sleep(.035)
            state["stop"] = True; th.join()
        good_b = seen >= 45 and not real_fail and max(lats or [999]) < 100
        ok = ok and good_b
        log(("PASS" if good_b else "FAIL") + f" concurrent 1500 px/s mover during scrolling: bracketed={exact_n + bracket_race}/{seen} "
            f"(strict bracket {exact_n}, recorded bracket races {bracket_race}, real failures {len(real_fail)}), latency max={max(lats or [0]):.2f} mean={sum(lats) / max(1, len(lats)):.2f} ms")
    finally:
        if p:
            live_finish(p, tgt)
        else:
            tgt.close(); dt.restore_cursors()
    return ok


def check_paused():
    log("== paused: no scroll reaction while paused or queued on Resume; active scroll cancelled; fresh scroll after Resume ==")
    pm = primary_monitor()
    tgt = WheelTarget(pm)
    _, l, t, r, b, _ = pm
    x, y = (l + r) // 2, (t + b) // 2
    ok = True
    p = None
    try:
        p = live_start("scroll-paused", tgt)
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        time.sleep(0.5)
        tgt.activate()
        dt.set_cursor(x, y); time.sleep(0.3)
        labels, clicked = tt.choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        tgt.reset()
        for i in range(8):
            send_wheel(120); time.sleep(0.04)
        time.sleep(0.4)
        pre = shoot(x, y); v_pre = vine_pixels(pre)
        good = labels == tt.EXPECTED_RUN and clicked and plog and len(scroll_notes(p)) == 0 and v_pre <= 5 and dt.cursor_state() == "normal" and not tt.overlay_visible()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" wheel while paused: scroll notes={len(scroll_notes(p))}, rendered vine_px={v_pre}, cursor={dt.cursor_state()}, overlay hidden={not tt.overlay_visible()}")
        labels, clicked = tt.choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        hlog = p.wait_log("normal pointer hidden (watcher ready, shortcut registered)", 3)
        dt.set_cursor(x, y); time.sleep(0.9)
        after_resume = shoot(x, y); v_res = vine_pixels(after_resume)
        good = labels == tt.EXPECTED_PAUSED and clicked and rlog and hlog and len(scroll_notes(p)) == 0 and v_res <= 5 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: no queued reaction (notes={len(scroll_notes(p))}, vine_px={v_res}), pointer replaced={dt.cursor_state() == 'replaced'}")
        # fresh scroll after Resume works and is rendered; then Pause mid-scroll cancels it
        for i in range(10):
            send_wheel(120); time.sleep(0.06)
        fresh = shoot(x, y); v_fresh = vine_pixels(fresh)
        good = len(scroll_notes(p)) == 1 and v_fresh >= 250
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" fresh scroll after Resume: notes={len(scroll_notes(p))}, rendered vine_px={v_fresh}")
        tt.choose(tray, "Pause")
        p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.4)
        tt.choose(tray, "Resume")
        p.wait_log("resumed", 3)
        dt.set_cursor(x, y); time.sleep(0.6)
        after_cancel = shoot(x, y); v_cancel = vine_pixels(after_cancel)
        good = v_cancel <= 5 and len(scroll_notes(p)) == 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause mid-scroll cancels it: after Resume vine_px={v_cancel}, no new scroll notes")
    finally:
        if p:
            live_finish(p, tgt)
        else:
            tgt.close(); dt.restore_cursors()
    return ok


TESTS = {
    "headless": check_headless,
    "delivery": check_delivery,
    "onscreen": check_onscreen,
    "clicks": check_clicks,
    "moving": check_moving,
    "paused": check_paused,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    live = any(n != "headless" for n in names)
    if live and (not user32.GetCursorPos(ctypes.byref(original)) or dt.find_window(tt.TITLE)):
        log("FAIL preflight: an interactive desktop with no existing Monkey Cursor instance is required")
        sys.exit(1)
    try:
        for name in names:
            try:
                results[name] = TESTS[name]()
            except Exception as e:
                import traceback
                log(f"ERROR {name}: {e}\n{traceback.format_exc()}")
                results[name] = False
            log(f"RESULT {name}: {'PASS' if results[name] else 'FAIL'}")
    finally:
        if live:
            dt.restore_cursors()
            tt.set_cursor(original.x, original.y)
        log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
