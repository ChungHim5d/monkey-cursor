"""Step D part 2 (loading only) evidence: Windows busy pointer -> approved loading ring/jog.

Usage: python tests/loading_test.py [transient|short|sustained|clicks_scroll|paused|safe_mode|launch_feedback|recovery|all]
Uses a Win32 test window and Windows launch feedback to exercise the stock busy cursors.
Inspects composed screen pixels for the approved ring. Log: reports/loading-evidence.log
"""
import ctypes, ctypes.wintypes as wt, os, subprocess, sys, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "loading-evidence.log"))
sys.path.insert(0, str(HERE))
import tray_test as tt

dt, log = tt.dt, tt.log
user32, kernel32 = dt.user32, dt.kernel32
WM_SETCURSOR, WM_MOUSEWHEEL = 0x0020, 0x020A
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP, WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0201, 0x0202, 0x0204, 0x0205, 0x0207, 0x0208

user32.LoadCursorW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]; user32.LoadCursorW.restype = wt.HANDLE
user32.SetCursor.argtypes = [wt.HANDLE]; user32.SetCursor.restype = wt.HANDLE
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
CURSOR_HANDLES = {
    "arrow": user32.LoadCursorW(None, ctypes.cast(32512, wt.LPCWSTR)),
    "wait": user32.LoadCursorW(None, ctypes.cast(32514, wt.LPCWSTR)),
    "app": user32.LoadCursorW(None, ctypes.cast(32650, wt.LPCWSTR)),
}


def cursor_handle():
    ci = dt._ci()
    return ci.hCursor if user32.GetCursorInfo(ctypes.byref(ci)) and ci.flags & 1 else None


def primary_monitor():
    mons = dt.monitors()
    return next((m for m in mons if m[1] == 0 and m[2] == 0), mons[0])


_TARGETS = {}
_PROC = None


def _wndproc(hwnd, msg, wp, lp):
    t = _TARGETS.get(hwnd)
    if t is not None:
        return t._msg(hwnd, msg, wp, lp)
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


class BusyWindow:
    """Topmost white window whose cursor is chosen by mode (arrow / wait / app)."""
    def __init__(self, monitor):
        global _PROC
        self.events = []
        self.mode = "arrow"
        _, l, t, r, b, _ = monitor
        self.rect = (l, t, r - l, b - t)
        self.hwnd = None
        self.ready = threading.Event()
        if _PROC is None:
            _PROC = dt.WNDPROC(_wndproc)
            hinst = kernel32.GetModuleHandleW(None)
            wc = dt.WNDCLASSW(); wc.style = 0x0008; wc.lpfnWndProc = _PROC; wc.hInstance = hinst; wc.hbrBackground = 6; wc.lpszClassName = "MCLoadingWindow"
            user32.RegisterClassW(ctypes.byref(wc))
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(3)

    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)
        l, t, w, h = self.rect
        hwnd = user32.CreateWindowExW(0x00000008, "MCLoadingWindow", "MC loading window", 0x90000000, l, t, w, h, None, None, hinst, None)
        self.hwnd = hwnd
        _TARGETS[hwnd] = self
        user32.ShowWindow(hwnd, 5)
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))

    def _msg(self, hwnd, msg, wp, lp):
        if msg == WM_SETCURSOR:
            user32.SetCursor(CURSOR_HANDLES[self.mode])
            return 1
        if msg in (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP, WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MOUSEWHEEL):
            if msg == WM_MOUSEWHEEL:
                self.events.append({"kind": "wheel", "t": time.perf_counter()})
            else:
                x = ctypes.c_short(lp & 0xFFFF).value; y = ctypes.c_short((lp >> 16) & 0xFFFF).value
                pt = wt.POINT(x, y); user32.ClientToScreen(hwnd, ctypes.byref(pt))
                btn = {WM_LBUTTONDOWN: 0, WM_RBUTTONDOWN: 2, WM_MBUTTONDOWN: 1}.get(msg, {WM_LBUTTONUP: 0, WM_RBUTTONUP: 2, WM_MBUTTONUP: 1}.get(msg))
                kind = "down" if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN) else "up"
                self.events.append({"kind": kind, "button": btn, "screen": (pt.x, pt.y), "t": time.perf_counter()})
            return 0
        if msg == 0x0002:
            _TARGETS.pop(hwnd, None)
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def set_mode(self, mode, x, y):
        self.mode = mode
        dt.set_cursor(x, y); time.sleep(0.05)
        user32.SendMessageW(self.hwnd, WM_SETCURSOR, self.hwnd, 1)
        # a tiny real move makes Windows refresh the cursor under the pointer too
        ev = dt.Input(0, dt.MouseInput(dx=1, dy=0, flags=1))
        user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(dt.Input), ctypes.c_int]
        user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(dt.Input)); time.sleep(0.03)
        ev = dt.Input(0, dt.MouseInput(dx=-1, dy=0, flags=1))
        user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(dt.Input)); time.sleep(0.05)

    def reset(self):
        self.events.clear()

    def close(self):
        if self.hwnd:
            _TARGETS.pop(self.hwnd, None)
            user32.PostMessageW(self.hwnd, 0x0010, 0, 0)
            time.sleep(0.25)


def shoot(x, y, r=270):
    from PIL import ImageGrab
    _, l, t, w, h, _ = primary_monitor()
    x0 = max(l, min(l + w - 2 * r, x - r)); y0 = max(t, min(t + h - 2 * r, y - r))
    return ImageGrab.grab(bbox=(x0, y0, x0 + 2 * r, y0 + 2 * r), all_screens=True, include_layered_windows=True).convert("RGB")


def ring_pixels(img):
    """Approved loading ring colours: #c9d6bd grey-green (and #c95a12 orange arc)."""
    import numpy as np
    a = np.asarray(img, dtype=np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    greygreen = (abs(r - 201) <= 12) & (abs(g - 214) <= 12) & (abs(b - 189) <= 12) & ~((r > 240) & (g > 240) & (b > 240))
    orange = (abs(r - 201) <= 14) & (abs(g - 90) <= 14) & (abs(b - 18) <= 14)
    return int(greygreen.sum()), int(orange.sum())


def diff_pixels(a, b, tol=18):
    import numpy as np
    x = np.asarray(a, dtype=np.int16); y = np.asarray(b, dtype=np.int16)
    return int((np.abs(x - y).max(axis=2) > tol).sum())


def notes(p, what):
    return [x for x in p.lines()[p.loading_baseline:] if f"note loading {what}" in x]


def wait_notes(p, what, n, timeout=3.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if len(notes(p, what)) >= n:
            return True
        time.sleep(0.02)
    return len(notes(p, what)) >= n


def tick_of(line):
    import re
    m = re.search(r"\[punch (\d+)\]", line)
    return int(m.group(1)) if m else None


def setup(tag, replace=True):
    dt.park()
    win = BusyWindow(primary_monitor())
    _, l, t, r, b, _ = primary_monitor()
    x, y = (l + r) // 2, (t + b) // 2
    dt.set_cursor(x, y)
    win.set_mode("arrow", x, y)
    p = dt.Punch(tag, replace=replace)
    ok = p.wait_log("loading: watching Windows busy pointer", 8) is not None
    if replace and ok:
        ok = dt.start_replace(p)
    time.sleep(0.4)
    win.set_mode("arrow", x, y)
    # Windows shows its busy pointer for about 5.5 s after launching Punch; let that pass first.
    p.loading_baseline = 0
    end = time.perf_counter() + 12
    while time.perf_counter() < end:
        if cursor_handle() == CURSOR_HANDLES["arrow"] and len(notes(p, "start")) == len(notes(p, "end")):
            break
        time.sleep(.1)
    else:
        log(f"FAIL setup: stock arrow did not settle; cursor={cursor_handle()!r}")
        ok = False
    time.sleep(0.8)  # let that launch ring finish closing
    p.loading_baseline = len(p.lines())
    return win, p, ok, x, y


def finish(p, win):
    try:
        if p:
            p.close()
    finally:
        if win:
            win.close()
        dt.restore_cursors()


def send_wheel(delta):
    ev = dt.Input(0, dt.MouseInput(dx=0, dy=0, data=ctypes.c_uint32(delta & 0xFFFFFFFF).value, flags=0x0800))
    user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(dt.Input), ctypes.c_int]
    user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(dt.Input))


def check_transient():
    log("== transient: busy pointer shorter than ~0.3 s does not start loading (no flicker) ==")
    win, p, ok, x, y = setup("load-transient")
    try:
        idle = shoot(x, y)
        r0 = ring_pixels(idle)
        win.set_mode("wait", x, y); time.sleep(0.06); win.set_mode("arrow", x, y)
        time.sleep(0.45)
        win.set_mode("wait", x, y); time.sleep(0.05); win.set_mode("arrow", x, y)
        time.sleep(0.85)
        img = shoot(x, y)
        n_start, n_end = len(notes(p, "start")), len(notes(p, "end"))
        rp = ring_pixels(img)
        good = ok and n_start == 0 and n_end == 0 and rp[0] <= r0[0] + 20 and r0[0] <= 60
        log(("PASS" if good else "FAIL") + f" 180 ms + 140 ms busy pulses: loading starts={n_start}, ends={n_end}, ring greygreen/orange px idle={r0} now={rp}")
        return good
    finally:
        finish(p, win)


def check_short():
    log("== short: busy ~0.55 s -> starts after ~0.3 s, runs at least 1 s, ends shortly after, no restart ==")
    win, p, ok, x, y = setup("load-short")
    try:
        win.set_mode("wait", x, y)
        t_busy = time.perf_counter()
        started = wait_notes(p, "start", 1, 2.0)
        t_start = time.perf_counter()
        w = win
        threading.Timer(0.55, lambda: w.set_mode("arrow", x, y)).start()
        time.sleep(0.75)
        mid = shoot(x, y); r_mid = ring_pixels(mid)
        # still active past 0.75 s (min 1 s)
        active_early = len(notes(p, "start")) == 1 and len(notes(p, "end")) == 0 and r_mid[0] >= 80
        ended = wait_notes(p, "end", 1, 1.5)
        t_end = time.perf_counter()
        time.sleep(0.5)
        after = shoot(x, y); r_after = ring_pixels(after)
        st_tick, end_tick = tick_of(notes(p, "start")[0]) if notes(p, "start") else None, tick_of(notes(p, "end")[0]) if notes(p, "end") else None
        dur_ms = (end_tick - st_tick) if st_tick is not None and end_tick is not None else None
        good = ok and started and ended and active_early and dur_ms is not None and 950 <= dur_ms <= 1400 and len(notes(p, "start")) == 1 and len(notes(p, "end")) == 1 and r_after[0] <= 60
        log(("PASS" if good else "FAIL") + f" busy 0.55 s: start after {(t_start - t_busy) * 1000:.0f} ms; at +0.75 s ring px={r_mid} active={active_early}; end duration={dur_ms} ms; starts={len(notes(p, 'start'))} ends={len(notes(p, 'end'))}; after ring px={r_after}")
        return good
    finally:
        finish(p, win)


def check_sustained():
    log("== sustained: one continuous rendered jog > 8 s (no restart), ends after busy ends ==")
    win, p, ok, x, y = setup("load-sustained")
    try:
        win.set_mode("wait", x, y)
        started = wait_notes(p, "start", 1, 2.0)
        imgs = []
        blip = False
        t0 = time.perf_counter()
        for at in (0.6, 2.0, 2.4, 4.5, 8.4):
            while time.perf_counter() - t0 < at:
                time.sleep(0.05)
            im = shoot(x, y)
            imgs.append((round(time.perf_counter() - t0, 2), im, ring_pixels(im)))
            if at == 2.0:
                win.mode = "arrow"
                user32.SendMessageW(win.hwnd, WM_SETCURSOR, win.hwnd, 1)
                arrow = cursor_handle()
                time.sleep(.08)
                win.mode = "app"
                user32.SendMessageW(win.hwnd, WM_SETCURSOR, win.hwnd, 1)
                app = cursor_handle()
                blip = arrow == CURSOR_HANDLES["arrow"] and app == CURSOR_HANDLES["app"]
                log(f"80 ms arrow blip from WAIT to APPSTARTING: arrow={arrow!r} appstarting={app!r} verified={blip}")
        during_end = len(notes(p, "end"))
        diffs = [diff_pixels(imgs[i][1], imgs[i + 1][1]) for i in range(len(imgs) - 1)]
        continuous = (started and blip and len(notes(p, "start")) == 1 and during_end == 0
                      and all(r[0] >= 80 for _, _, r in imgs) and all(d >= 150 for d in diffs))
        win.set_mode("arrow", x, y)
        ended = wait_notes(p, "end", 1, 1.5)
        time.sleep(0.5)
        after = shoot(x, y)
        st_tick, end_tick = tick_of(notes(p, "start")[0]), tick_of(notes(p, "end")[0]) if notes(p, "end") else None
        good = ok and continuous and ended and len(notes(p, "start")) == 1 and len(notes(p, "end")) == 1 and ring_pixels(after)[0] <= 60
        log(("PASS" if good else "FAIL") + f" busy 8.4+ s: starts={len(notes(p, 'start'))} ends_during_busy={during_end}; ring px samples={[(t, r) for t, _, r in imgs]}; frame diffs={diffs}; end duration={end_tick - st_tick if st_tick is not None and end_tick is not None else None} ms; after ring px={ring_pixels(after)}")
        return good
    finally:
        finish(p, win)


def check_clicks_scroll():
    log("== clicks/scroll/pointer while loading: clicks exact/immediate, scroll works then returns to wheel, Punch follows pointer, no restart ==")
    win, p, ok, x, y = setup("load-clicks")
    try:
        win.set_mode("wait", x, y)
        started = wait_notes(p, "start", 1, 2.0)
        time.sleep(0.6)
        im = shoot(x, y)
        busy_ok = ring_pixels(im)[0] >= 80 and len(notes(p, "start")) == 1
        a = dt.cursor_pos()
        hit = user32.GetAncestor(user32.WindowFromPoint(wt.POINT(*a)), 2)
        assert hit == win.hwnd, f"wrong click target at {a}: HWND {hit}, expected {win.hwnd}"
        clicks = []
        for button, down, up in ((0, 2, 4), (1, 0x20, 0x40), (2, 8, 0x10)):
            win.reset()
            t0 = time.perf_counter()
            tt.send_mouse(down, up)
            while time.perf_counter() - t0 < .25 and len(win.events) < 2:
                time.sleep(.001)
            events = [(e["kind"], e["button"], e["screen"]) for e in win.events]
            latency = (win.events[0]["t"] - t0) * 1000 if win.events else None
            exact = events == [("down", button, a), ("up", button, a)] and latency is not None and 0 <= latency < 100
            clicks.append(exact)
            log(f"{'PASS' if exact else 'FAIL'} click button={button} pointer={a} events={events} latency_ms={latency}")
        # after tap (~0.7 s) ring returns while loading still active
        time.sleep(0.9)
        after_tap = shoot(x, y)
        ring_back = ring_pixels(after_tap)[0] >= 80 and len(notes(p, "start")) == 1
        # scrolling while busy: approved vine shows, ring goes away during scroll
        for _ in range(5):
            send_wheel(120); time.sleep(0.05)
        wheel_received = sum(e["kind"] == "wheel" for e in win.events)
        time.sleep(0.75)
        sc = shoot(x, y)
        # compute vine pixels directly with same colour rule as scroll_test
        import numpy as np
        arr = np.asarray(sc, dtype=np.int16)
        r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
        vine = int(((r >= 65) & (r <= 160) & (g >= 115) & (g <= 195) & (b >= 30) & (b <= 120) & (g - r >= 14) & (g - b >= 32)).sum())
        ring_during_scroll = ring_pixels(sc)[0]
        time.sleep(1.8)   # stop wheel: hang 0.5s + slide down + wheel returns
        back = shoot(x, y)
        ring_after_scroll = ring_pixels(back)[0]
        scroll_ok = wheel_received == 5 and vine >= 200 and ring_during_scroll < ring_after_scroll and ring_after_scroll >= 80 and len(notes(p, "start")) == 1
        # pointer movement while busy: ring/Punch follow new pointer, loading not restarted
        nx, ny = x + 420, y - 140
        win.set_mode("wait", nx, ny)
        time.sleep(0.95)
        moved = shoot(nx, ny)
        oldpx = shoot(x, y)
        follow_ok = ring_pixels(moved)[0] >= 80 and ring_pixels(oldpx)[0] < ring_pixels(moved)[0] // 3 and len(notes(p, "start")) == 1
        good = ok and started and busy_ok and all(clicks) and ring_back and scroll_ok and follow_ok
        log(("PASS" if good else "FAIL") + f" exact clicks={sum(clicks)}/3; ring returns after tap={ring_back} px={ring_pixels(after_tap)}; scroll: received={wheel_received}/5 vine px={vine}, ring px during={ring_during_scroll} after scroll={ring_after_scroll}; pointer moved +420,-140: ring px at new={ring_pixels(moved)} old={ring_pixels(oldpx)}; loading starts={len(notes(p, 'start'))} (never restarted)")
        return good
    finally:
        finish(p, win)


def check_paused():
    log("== paused: nothing while paused; active loading cancelled; Resume fresh after ~0.3 s if still busy; pointer restored ==")
    win, p, ok, x, y = setup("load-paused")
    try:
        tray = tt.find_tray_hwnd(p.pid)
        # busy while already paused: no reaction
        labels, clicked = tt.choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        dt.set_cursor(x, y); time.sleep(0.25)
        win.set_mode("wait", x, y)
        time.sleep(0.8)
        paused_img = shoot(x, y)
        good_paused = labels == tt.EXPECTED_RUN and clicked and plog and len(notes(p, "start")) == 0 and dt.cursor_state() == "normal" and not tt.overlay_visible()
        # Resume while still busy: fresh start after ~0.3 s, then ring rendered
        labels2, clicked2 = tt.choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        dt.set_cursor(x, y); time.sleep(0.15)
        win.set_mode("wait", x, y)
        fresh = wait_notes(p, "start", 1, 1.5)
        time.sleep(0.45)
        fresh_img = shoot(x, y)
        fresh_ok = labels2 == tt.EXPECTED_PAUSED and clicked2 and rlog and fresh and ring_pixels(fresh_img)[0] >= 80
        # Pause during active loading: cancelled, hidden; busy stays; Resume starts fresh again
        tt.choose(tray, "Pause")
        p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.6)
        cancelled = any("loading: cancelled by pause" in l for l in p.lines())
        mid = shoot(x, y)
        win.set_mode("wait", x, y); time.sleep(0.5)
        tt.choose(tray, "Resume")
        p.wait_log("resumed", 3)
        dt.set_cursor(x, y); time.sleep(0.12)
        win.set_mode("wait", x, y)
        fresh2 = wait_notes(p, "start", 2, 1.5)
        time.sleep(0.45)
        again = shoot(x, y)
        cancel_ok = cancelled and dt.cursor_state() == "replaced" and fresh2 and ring_pixels(again)[0] >= 80 and len(notes(p, "start")) == 2
        # finish: busy ends, loading ends, Quit restores pointer and closes
        win.set_mode("arrow", x, y)
        ended = wait_notes(p, "end", 1, 2.0)
        wp = p.watcher_pid()
        labels3, clicked3 = tt.choose(tray, "Quit")
        dtr = dt.wait_state("normal", 3.0, step=0.01)
        try:
            p.p.wait(3)
        except Exception:
            pass
        gone = dt.wait_gone(wp, 2.5)
        quit_ok = ended and clicked3 and dtr is not None and dtr <= 2.0 and not p.alive() and gone
        good = ok and good_paused and fresh_ok and cancel_ok and quit_ok
        log(("PASS" if good else "FAIL") + f" paused: starts={len(notes(p, 'start'))} cursor={dt.cursor_state()} overlay hidden; resume fresh start={fresh} ring px={ring_pixels(fresh_img)}; pause cancelled={cancelled}; second fresh start={fresh2}; Quit pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms watcher exited={gone}")
        return good
    finally:
        finish(p, win)


def check_safe_mode():
    log("== safe default mode: both stock busy pointers paint the ring, normal arrow does not ==")
    win, p, ok, x, y = setup("load-safewait", replace=False)
    try:
        time.sleep(0.45)
        no_false = len(notes(p, "start")) == 0 and ring_pixels(shoot(x, y))[0] <= 60
        ok = ok and no_false
        for i, mode in enumerate(("wait", "app"), start=1):
            win.set_mode(mode, x, y)
            seen = cursor_handle() == CURSOR_HANDLES[mode]
            started = wait_notes(p, "start", i, 2.0)
            time.sleep(.55)
            ring = ring_pixels(shoot(x, y))
            win.set_mode("arrow", x, y)
            ended = wait_notes(p, "end", i, 2.0)
            time.sleep(.45)
            after = ring_pixels(shoot(x, y))[0]
            good = seen and started and ended and ring[0] >= 80 and len(notes(p, "start")) == i and after <= 60
            ok = ok and good
            log(f"{'PASS' if good else 'FAIL'} safe {mode}: stock handle={seen} start={started} ring={ring} end={ended} after={after}")
        return ok
    finally:
        finish(p, win)


def check_launch_feedback():
    log("== real Windows process-launch feedback (STARTF_FORCEONFEEDBACK), both pointer modes ==")
    ok = True
    for replace in (False, True):
        win, p, ready, x, y = setup(f"load-launch-{int(replace)}", replace=replace)
        try:
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= 0x40  # STARTF_FORCEONFEEDBACK
            pythonw = Path(sys.base_prefix) / "pythonw.exe"
            with subprocess.Popen([str(pythonw), "-I", "-c", "import time; time.sleep(4)"], startupinfo=startup):
                t0 = time.perf_counter()
                i, handles, rings = 0, [], []
                while time.perf_counter() - t0 < 3.5:
                    i += 1
                    assert dt.set_cursor(x + i % 2, y)
                    time.sleep(.1)
                    handles.append(cursor_handle())
                    if i % 4 == 0:
                        rings.append(ring_pixels(shoot(x, y)))
            win.set_mode("arrow", x, y)
            ended = wait_notes(p, "end", 1, 2.0)
            time.sleep(.45)
            after = ring_pixels(shoot(x, y))[0]
            app_seen = handles.count(CURSOR_HANDLES["app"])
            starts = len(notes(p, "start"))
            good = ready and app_seen > 0 and starts == 1 and any(r[0] >= 80 and r[1] >= 80 for r in rings) and ended and after <= 60
            ok = ok and good
            log(f"{'PASS' if good else 'FAIL'} launch replace={replace}: APPSTARTING samples={app_seen}/{len(handles)} "
                f"starts={starts} ring_samples={rings} ended={ended} final_ring={after}")
        finally:
            finish(p, win)
    return ok


def check_recovery():
    log("== watcher restores normal pointer after termination while the loading ring is visible ==")
    win, p, ok, x, y = setup("load-recovery")
    try:
        win.set_mode("app", x, y)
        started = wait_notes(p, "start", 1, 2.0)
        time.sleep(.55)
        ring = ring_pixels(shoot(x, y))
        before = dt.cursor_state()
        watcher = p.watcher_pid()
        dt.kill(p.pid)
        elapsed = dt.wait_state("normal", 3.0, step=.01)
        p.p.wait(3)
        gone = dt.wait_gone(watcher, 2.0)
        restored = p.watcher_restored_after_exit()
        good = ok and started and ring[0] >= 80 and before == "replaced" and elapsed is not None and elapsed <= 2 and gone and restored
        log(f"{'PASS' if good else 'FAIL'} recovery: ring={ring} before={before} restored_ms={elapsed * 1000 if elapsed is not None else None} "
            f"restored_by_watcher={restored} watcher_exited={gone}")
        return good
    finally:
        finish(p, win)


TESTS = {
    "transient": check_transient,
    "short": check_short,
    "sustained": check_sustained,
    "clicks_scroll": check_clicks_scroll,
    "paused": check_paused,
    "safe_mode": check_safe_mode,
    "launch_feedback": check_launch_feedback,
    "recovery": check_recovery,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    if not user32.GetCursorPos(ctypes.byref(original)) or dt.find_window(tt.TITLE):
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
        dt.restore_cursors()
        tt.set_cursor(original.x, original.y)
        log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
