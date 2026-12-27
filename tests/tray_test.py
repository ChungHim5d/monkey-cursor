"""Step D part 1 evidence: Windows tray icon and menu (Pause/Resume, Settings…, Quit).

Usage: python tests/tray_test.py [icons|pause_resume|safe_mode|settings|revoke|quit|quit_paused|taskkill_paused|hotkey_paused|all]
Drives the real tray popup menu with synthetic mouse clicks (the tray window receives the
same mouse notification Explorer sends). Moves the real mouse briefly; restores the normal
cursors and stops the processes it started in finally. Log: reports/tray-evidence.log
(override with MC_TEST_LOG).
"""
import subprocess
import ctypes, ctypes.wintypes as wt, os, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "tray-evidence.log"))
sys.path.insert(0, str(HERE))
import desktop_test as dt

log = dt.log
set_cursor, cursor_pos, send_mouse = dt.set_cursor, dt.cursor_pos, dt.send_mouse
user32 = dt.user32

user32.FindWindowW.restype = wt.HWND
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.c_void_p]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetMenuStringW.argtypes = [wt.HMENU, wt.UINT, wt.LPWSTR, ctypes.c_int, wt.UINT]
user32.GetMenuItemCount.argtypes = [wt.HMENU]
user32.GetMenuItemID.argtypes = [wt.HMENU, ctypes.c_int]
user32.GetMenuItemRect.argtypes = [wt.HWND, wt.HMENU, wt.UINT, ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.EnumChildWindows.argtypes = [wt.HWND, ctypes.c_void_p, wt.LPARAM]
user32.GetForegroundWindow.restype = wt.HWND

WM_TRAYICON = 6002        # tray-icon 0.27 Windows callback message
WM_RBUTTONUP = 0x0205
MN_GETHMENU = 0x01E1
MF_BYPOSITION = 0x0400
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
IDOK = 1
TITLE = "Monkey Cursor"
EXPECTED_RUN = ["Pause", "Settings…", "", "Quit\tCtrl+Alt+Shift+M"]
EXPECTED_PAUSED = ["Resume", "Settings…", "", "Quit\tCtrl+Alt+Shift+M"]


def find_tray_hwnd(pid):
    res = []

    def cb(h, l):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, buf, 64)
        if buf.value == "tray_icon_app":
            p = wt.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid:
                res.append(h)
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(cb), 0)
    return res[0] if res else None


def popup_menu():
    h = user32.FindWindowW("#32768", None)
    return h if h and user32.IsWindowVisible(h) else None


def open_menu(tray, x=700, y=420, timeout=2.0):
    """The shell posts WM_TRAYICON with WM_RBUTTONUP to the tray window on a right click."""
    set_cursor(x, y)
    time.sleep(0.08)
    user32.PostMessageW(tray, WM_TRAYICON, 0, WM_RBUTTONUP)
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        m = popup_menu()
        if m:
            return m
        time.sleep(0.02)
    return None


def read_menu(menu):
    hm = user32.SendMessageW(menu, MN_GETHMENU, 0, 0)
    items = []
    for i in range(user32.GetMenuItemCount(hm)):
        buf = ctypes.create_unicode_buffer(160)
        user32.GetMenuStringW(hm, i, buf, 160, MF_BYPOSITION)
        items.append((buf.value, user32.GetMenuItemID(hm, i)))
    return hm, items


def click_item(menu, hm, index):
    r = wt.RECT()
    assert user32.GetMenuItemRect(menu, hm, index, ctypes.byref(r)), "no item rect"
    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    set_cursor(cx, cy)
    time.sleep(0.06)
    send_mouse(0x0002)
    time.sleep(0.05)
    send_mouse(0x0004)
    end = time.perf_counter() + 2.0
    while time.perf_counter() < end:
        if not popup_menu():
            return True
        time.sleep(0.02)
    return False


def choose(tray, label, x=700, y=420):
    """Open the tray menu with the real popup path, verify its labels, click the item whose
    text is label. Returns (labels, clicked_ok)."""
    menu = open_menu(tray, x, y)
    if not menu:
        return None, False
    hm, items = read_menu(menu)
    labels = [t for t, _ in items]
    pickup = [i for i, (t, _) in enumerate(items) if t.split("\t")[0] == label]
    if not pickup:
        user32.PostMessageW(menu, WM_CLOSE, 0, 0)
        return labels, False
    ok = click_item(menu, hm, pickup[0])
    return labels, ok


def overlay_visible():
    h = dt.find_window(TITLE)
    return bool(h and user32.IsWindowVisible(h))


def target_click(pt, tag="left"):
    """Send one left click with the pointer parked at pt; return (received downs, latency ms)."""
    dt.events.clear()
    assert set_cursor(*pt)
    time.sleep(0.12)
    a = cursor_pos()
    t0 = time.perf_counter()
    send_mouse(0x0002, 0x0004)
    end = t0 + 0.3
    while time.perf_counter() < end and not any(e["kind"] == "down" for e in dt.events):
        time.sleep(0.0005)
    time.sleep(0.03)
    downs = [e for e in dt.events if e["kind"] == "down" and e["button"] == 0]
    ups = [e for e in dt.events if e["kind"] == "up" and e["button"] == 0]
    lat = (downs[0]["t"] - t0) * 1000 if downs else None
    exact = len(downs) == 1 and len(ups) == 1 and downs[0]["screen"] == a and ups[0]["screen"] == a
    return exact, lat, (downs[0]["screen"] if downs else None), a


def child_texts(hwnd):
    out = []

    def cb(c, l):
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(c, buf, 512)
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(c, cls, 64)
        if buf.value:
            out.append((cls.value, buf.value))
        return True
    user32.EnumChildWindows(hwnd, ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(cb), 0)
    return out


# ---- tests ----
def check_icons():
    log("== icons: tray artwork is the approved docs/app-design.html #a-small / #a-paused ==")
    import make_tray_icons as mk
    from PIL import Image
    from playwright.sync_api import sync_playwright
    ok = True
    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 400, "height": 200})
        page.goto(mk.DESIGN.as_uri())
        for name, symbol in mk.STATES:
            page.evaluate(mk.SCRIPT, symbol)
            box = page.locator(".mc-tray-render svg").bounding_box()
            png = Path(tmp) / f"{name}.png"
            page.screenshot(path=str(png), omit_background=True, clip={"x": box["x"], "y": box["y"], "width": mk.SIZE, "height": mk.SIZE})
            fresh = Image.open(png).convert("RGBA")
            embedded = (mk.ICON_DIR / f"{name}.rgba").read_bytes()
            same = embedded == fresh.tobytes()
            px = [fresh.getpixel((x, y)) for y in range(mk.SIZE) for x in range(mk.SIZE)]
            opaque = [c for c in px if c[3] == 255]
            corners = [fresh.getpixel((0, 0))[3], fresh.getpixel((31, 0))[3], fresh.getpixel((0, 31))[3], fresh.getpixel((31, 31))[3]]
            if name == "tray-running":
                colour = sum(1 for r, g, b, a in opaque if max(r, g, b) - min(r, g, b) >= 30)
                style_ok = colour >= 150 and max(corners) == 0 and len(opaque) >= 400
                extra = f"coloured_px={colour}"
            elif name == "tray-paused":
                grey = sum(1 for r, g, b, a in opaque if max(r, g, b) - min(r, g, b) <= 2)
                style_ok = grey == len(opaque) and max(corners) == 0 and len(opaque) >= 400
                extra = f"grey_px={grey}/{len(opaque)}"
            else:
                style_ok, extra = False, ""
            good = same and style_ok and len(embedded) == mk.SIZE * mk.SIZE * 4
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {name} (#{symbol}): embedded 32x32 RGBA matches fresh approved render={same}; {extra}; transparent corners={corners}")
        b.close()
    log(("PASS" if ok else "FAIL") + f" icons: preview {ROOT / 'reports' / 'tray-icons-preview.png'}")
    return ok


def check_pause_resume():
    log("== pause_resume (--replace): tray menu, Pause restores pointer, Resume replaces after fresh gates, clicks stay exact ==")
    dt.park()
    mons = dt.monitors()
    dt.make_targets(mons)
    time.sleep(0.3)
    _, l, t, r, b, _ = mons[0]
    pt = ((l + r) // 2 + 80, (t + b) // 2)
    p = dt.Punch("tray-pause", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        tray = find_tray_hwnd(p.pid)
        good = tray is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" tray window for punch pid {p.pid}: {tray}")
        time.sleep(0.4)
        # click while replacing
        ex, lat, got, want = target_click(pt)
        good = ex and lat is not None and lat < 100 and dt.cursor_state() == "replaced" and dt.target_at(*pt) == mons[0][0]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click before pause: pointer={want} received={got} exact={ex} latency={lat and round(lat, 1)} ms cursor={dt.cursor_state()}")
        # put a real app window in the foreground so we can check Resume does not steal focus
        user32.keybd_event(0x12, 0, 0, 0); time.sleep(0.03); user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(dt.wnds[0])
        time.sleep(0.2)
        fg0 = user32.GetForegroundWindow()
        # pause via tray
        labels, clicked = choose(tray, "Pause")
        good = labels == EXPECTED_RUN and clicked
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" running menu labels={labels} clicked=Pause ok={clicked}")
        t0 = time.perf_counter()
        restored_dt = dt.wait_state("normal", 2.0, step=0.01)
        pause_log = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        tray_log = p.wait_log("tray: paused (eyes shut, grey) icon, menu Resume, Settings…, Quit", 3)
        time.sleep(0.15)
        hidden = not overlay_visible()
        good = restored_dt is not None and pause_log is not None and tray_log is not None and hidden and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause: normal pointer in {restored_dt * 1000 if restored_dt is not None else 'TIMEOUT'} ms, overlay hidden={hidden}, app alive={p.alive()}, tray icon/menu log={tray_log is not None}")
        # stay paused past the watcher stall limit: pointer must remain normal, watcher must not need to revoke
        time.sleep(2.0)
        stayed = dt.cursor_state()
        revoke = any("revoke" in x or "heartbeat stalled" in x or "restored at tick" in x for x in p.lines())
        still_hidden = not overlay_visible()
        good = stayed == "normal" and still_hidden and not revoke and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Paused 2 s (past {1500} ms stall limit): cursor={stayed} overlay_hidden={still_hidden} watcher_revoked={revoke}")
        # click while paused goes straight to the target at the normal pointer
        ex, lat, got, want = target_click(pt)
        good = ex and lat is not None and lat < 100 and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click while paused: pointer={want} received={got} exact={ex} latency={lat and round(lat, 1)} ms cursor={dt.cursor_state()}")
        # menu while paused
        menu = open_menu(tray)
        hm, items = read_menu(menu) if menu else (None, [])
        labels = [t for t, _ in items]
        good = menu is not None and labels == EXPECTED_PAUSED
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" paused menu labels={labels}")
        if menu and labels == EXPECTED_PAUSED:
            clicked = click_item(menu, hm, 0)
        else:
            clicked = False
        t0 = time.perf_counter()
        replaced_dt = dt.wait_state("replaced", 4.0, step=0.01)
        res_log = p.wait_log("resumed", 3)
        hide_log = p.wait_log("normal pointer hidden (watcher ready, shortcut registered)", 3)
        tray_log = p.wait_log("tray: running (full colour) icon, menu Pause, Settings…, Quit", 3)
        time.sleep(0.3)
        fg1 = user32.GetForegroundWindow()
        ov = dt.find_window(TITLE)
        good = clicked and replaced_dt is not None and res_log and hide_log and tray_log and overlay_visible() and fg1 != ov and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: clicked={clicked} pointer replaced again in {replaced_dt * 1000 if replaced_dt is not None else 'TIMEOUT'} ms, overlay visible={overlay_visible()}, foreground before menu was app={fg0 in dt.tags}, overlay took focus={fg1 == ov}, tray log={tray_log is not None}")
        # click after resume still exact
        ex, lat, got, want = target_click(pt)
        good = ex and lat is not None and lat < 100 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click after resume: pointer={want} received={got} exact={ex} latency={lat and round(lat, 1)} ms cursor={dt.cursor_state()}")
        seq = [x for x in p.lines() if any(k in x for k in ("paused: was_replacing", "resumed", "normal pointer hidden"))][-3:]
        good = len(seq) == 3 and "paused: was_replacing" in seq[0] and "resumed" in seq[1] and "normal pointer hidden" in seq[2]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" order pause -> resume -> hidden: {[s.split('] ')[-1] for s in seq]}")
    finally:
        p.close(); dt.close_targets(); dt.restore_cursors()
    return ok


def check_safe_mode():
    log("== safe_mode (--fallback): tray menu works, Pause hides Punch with normal pointer kept, Resume brings him back beside it ==")
    dt.park()
    p = dt.Punch("tray-safe", args=["--fallback"])
    ok = True
    try:
        tray = None
        end = time.perf_counter() + 6
        while time.perf_counter() < end and not tray:
            tray = find_tray_hwnd(p.pid)
            time.sleep(0.05)
        good = tray is not None and p.wait_log("tray icon added (running)", 5) is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" tray window={tray}; {p.wait_log('tray icon added (running)', 1)}")
        time.sleep(0.6)
        good = overlay_visible() and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" running: overlay visible={overlay_visible()} cursor={dt.cursor_state()}")
        labels, clicked = choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=false normal pointer restored=true", 3)
        time.sleep(0.25)
        good = labels == EXPECTED_RUN and clicked and plog is not None and not overlay_visible() and dt.cursor_state() == "normal" and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause: labels={labels} clicked={clicked} overlay hidden={not overlay_visible()} cursor={dt.cursor_state()} alive={p.alive()}")
        time.sleep(1.0)
        labels, clicked = choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        time.sleep(0.8)
        a = dt.last_align(p)
        shown = overlay_visible()
        cursor = dt.cursor_state()
        good = labels == EXPECTED_PAUSED and clicked and rlog is not None and shown and cursor == "normal" and a is not None and a["fallback"] and not a["replacing"]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: labels={labels} clicked={clicked} overlay visible={shown} cursor={cursor} align_fallback={a and a['fallback']} replacing={a and a['replacing']}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_settings():
    log("== settings: Settings… opens the real settings window (one window), closing it keeps Punch running ==")
    dt.park()
    p = dt.Punch("tray-settings", replace=True)
    ok = True
    settings_title = "Monkey Cursor settings"
    try:
        if not dt.start_replace(p):
            return False
        tray = find_tray_hwnd(p.pid)
        labels, clicked = choose(tray, "Settings…")
        good = labels == EXPECTED_RUN and clicked
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" running menu labels={labels} clicked=Settings… ok={clicked}")
        dlg = None
        end = time.perf_counter() + 4.0
        while time.perf_counter() < end:
            h = dt.find_window(settings_title)
            if h and user32.IsWindowVisible(h):
                dlg = h
                break
            time.sleep(0.05)
        time.sleep(0.4)
        real = dlg is not None and not user32.FindWindowW("#32770", "Monkey Cursor")
        undisturbed = dt.cursor_state() == "replaced" and overlay_visible() and p.alive() and any("settings: window opened" in x for x in p.lines())
        good = real and undisturbed
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" settings window={bool(dlg)} (real window, not placeholder={real}) pointer_still_replaced={dt.cursor_state() == 'replaced'} overlay_visible={overlay_visible()} alive={p.alive()}")
        # a second Settings… click focuses the same single window
        labels, clicked = choose(tray, "Settings…")
        time.sleep(0.4)
        found = []
        ENUM = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def cb(h, l):
            buf = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(h, buf, 128)
            if buf.value == settings_title and user32.IsWindowVisible(h):
                found.append(h)
            return True
        user32.EnumWindows(ENUM(cb), 0)
        good = labels == EXPECTED_RUN and clicked and len(found) == 1 and found[0] == dlg
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Settings again: windows={len(found)} same={found[:1] == [dlg]} clicked={clicked}")
        # close the settings window: Punch keeps running and the pointer stays replaced
        user32.PostMessageW(dlg, WM_CLOSE, 0, 0)
        end = time.perf_counter() + 3.0
        while time.perf_counter() < end and dt.find_window(settings_title):
            time.sleep(0.05)
        gone = dt.find_window(settings_title) is None
        time.sleep(0.3)
        good = gone and p.alive() and dt.cursor_state() == "replaced" and overlay_visible()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" settings closed={gone} app alive={p.alive()} cursor={dt.cursor_state()} overlay_visible={overlay_visible()}")
        # Quit still works afterwards
        labels, clicked = choose(tray, "Quit")
        dtr = dt.wait_state("normal", 2.0, step=0.01)
        try:
            p.p.wait(3)
        except Exception:
            pass
        exited = not p.alive()
        good = clicked and exited and dtr is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Quit after Settings: clicked={clicked} exited={exited} cursor in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_revoke():
    log("== revoke: after a freeze the watcher revokes replacement; Resume must not hide the pointer again ==")
    dt.park()
    p = dt.Punch("tray-revoke", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        tray = find_tray_hwnd(p.pid)
        h = dt.kernel32.OpenProcess(0x0800, False, p.pid)  # PROCESS_SUSPEND_RESUME
        log(f" suspending punch pid {p.pid}: {dt.ntdll.NtSuspendProcess(h)}")
        freeze_dt = dt.wait_state("normal", 5.0, step=0.02)
        time.sleep(0.4)
        log(f" resume process: {dt.ntdll.NtResumeProcess(h)}")
        dt.kernel32.CloseHandle(h)
        fb = p.wait_log("fallback: normal pointer visible beside Punch", 4)
        time.sleep(0.4)
        good = freeze_dt is not None and fb is not None and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" freeze restored in {freeze_dt * 1000 if freeze_dt is not None else 'TIMEOUT'} ms; after resume: cursor={dt.cursor_state()} fallback logged={fb is not None}")
        mark = len(p.lines())
        labels, clicked = choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=false normal pointer restored=true", 3)
        good = labels == EXPECTED_RUN and clicked and plog is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause after revoke: labels={labels} clicked={clicked}")
        labels, clicked = choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        time.sleep(2.5)
        after = p.lines()[mark:]
        hidden_again = any("normal pointer hidden" in x for x in after)
        revoked_fb = any("fallback: normal pointer stays visible (revoked)" in x for x in after)
        cursor = dt.cursor_state()
        good = labels == EXPECTED_PAUSED and clicked and rlog is not None and not hidden_again and revoked_fb and cursor == "normal" and overlay_visible()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume after revoke: labels={labels} clicked={clicked} cursor={cursor} hidden_again={hidden_again} revoked_fallback={revoked_fb} overlay_visible={overlay_visible()}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_quit():
    log("== quit: tray Quit restores the normal pointer, exits Punch and the watcher, removes the tray icon ==")
    dt.park()
    p = dt.Punch("tray-quit", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        wp = p.watcher_pid()
        tray = find_tray_hwnd(p.pid)
        time.sleep(0.3)
        labels, clicked = choose(tray, "Quit")
        t0 = time.perf_counter()
        dtr = dt.wait_state("normal", 3.0, step=0.01)
        try:
            p.p.wait(3)
        except Exception:
            pass
        exited = not p.alive()
        gone = dt.wait_gone(wp, 2.5)
        time.sleep(0.2)
        tray_gone = find_tray_hwnd(p.pid) is None
        qlog = next((x for x in p.lines() if "tray quit:" in x), None)
        good = labels == EXPECTED_RUN and clicked and dtr is not None and dtr <= 2.0 and exited and gone and tray_gone and qlog is not None and "restored=true" in qlog
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Quit: labels={labels} clicked={clicked} cursor normal in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms (limit 2000) exited={exited} exit_code={p.p.returncode} watcher_gone={gone} tray_gone={tray_gone} log={qlog}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_quit_paused():
    log("== quit_paused: Quit from the paused menu exits cleanly with the normal pointer already back ==")
    dt.park()
    p = dt.Punch("tray-quit-paused", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        wp = p.watcher_pid()
        tray = find_tray_hwnd(p.pid)
        labels, clicked = choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        hidden = not overlay_visible()
        labels2, clicked2 = choose(tray, "Quit")
        try:
            p.p.wait(3)
        except Exception:
            pass
        exited = not p.alive()
        gone = dt.wait_gone(wp, 2.5)
        tray_gone = find_tray_hwnd(p.pid) is None
        qlog = next((x for x in p.lines() if "tray quit:" in x), None)
        wlog = next((x for x in p.lines() if "exited; pointer was not hidden" in x), None)
        good = (labels == EXPECTED_RUN and clicked and plog and hidden and labels2 == EXPECTED_PAUSED and clicked2 and exited
                and gone and tray_gone and qlog and wlog is not None and dt.cursor_state() == "normal")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause: clicked={clicked} overlay hidden={hidden}; Quit: labels={labels2} clicked={clicked2} exited={exited} watcher_gone={gone} tray_gone={tray_gone} cursor={dt.cursor_state()} watcher={wlog}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_taskkill_paused():
    log("== taskkill_paused: a close request without force (as the installer sends) quits a paused Punch ==")
    dt.park()
    p = dt.Punch("tray-taskkill-paused", replace=True)
    try:
        if not dt.start_replace(p):
            return False
        wp = p.watcher_pid()
        choose(find_tray_hwnd(p.pid), "Pause")
        paused = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        subprocess.run(["taskkill", "/PID", str(p.pid)], capture_output=True)
        try:
            p.p.wait(5)
        except Exception:
            pass
        exited, gone = not p.alive(), dt.wait_gone(wp, 2.5)
        good = bool(paused) and exited and gone and dt.cursor_state() == "normal"
        log(("PASS" if good else "FAIL") + f" taskkill while paused: exited={exited} watcher_gone={gone} cursor={dt.cursor_state()}")
        return good
    finally:
        p.close(); dt.restore_cursors()


def check_hotkey_paused():
    log("== hotkey_paused: Ctrl+Alt+Shift+M still quits while paused ==")
    dt.park()
    p = dt.Punch("tray-hotkey-paused", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        wp = p.watcher_pid()
        tray = find_tray_hwnd(p.pid)
        labels, clicked = choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        hidden = not overlay_visible()
        for vk in (0xA2, 0xA4, 0xA0):
            user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(0x4D, 0, 0, 0); time.sleep(0.05); user32.keybd_event(0x4D, 0, 2, 0)
        for vk in (0xA0, 0xA4, 0xA2):
            user32.keybd_event(vk, 0, 2, 0)
        try:
            p.p.wait(3)
        except Exception:
            pass
        exited = not p.alive()
        gone = dt.wait_gone(wp, 2.5)
        time.sleep(0.2)
        tray_gone = find_tray_hwnd(p.pid) is None
        hlog = next((x for x in p.lines() if "hotkey pressed" in x), None)
        good = labels == EXPECTED_RUN and clicked and plog and hidden and exited and gone and tray_gone and hlog and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause: clicked={clicked} overlay hidden={hidden}; hotkey: exited={exited} exit_code={p.p.returncode} watcher_gone={gone} tray_gone={tray_gone} cursor={dt.cursor_state()} log={hlog}")
    finally:
        p.close(); dt.restore_cursors()
    return ok


def check_bridge_paused():
    log("== bridge_paused (headless): Pause freezes the page loop, stops ticks and drops held clicks; Resume starts fresh ==")
    from playwright.sync_api import sync_playwright
    bridge = (ROOT / "desktop" / "app" / "src" / "bridge.js").read_text(encoding="utf-8")
    fixture = """window.M = [375,375,0,0,0,1.25];
window.NOTES = []; window.PENDING = [];
window.__TAURI__ = {core: {invoke: (n, a) => {
  if (n === 'note') { NOTES.push(a.msg); return Promise.resolve(); }
  return new Promise(res => PENDING.push(res));
}}};"""
    ok = True
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 900, "height": 600}, device_scale_factor=1.25)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(fixture + bridge)
        page.goto((ROOT / "index.html").as_uri())
        page.evaluate("""() => { window.EV = []; for (const t of ['pointerdown','pointerup','pointermove'])
            addEventListener(t, e => EV.push([t, e.button, e.buttons])); }""")

        def wait_pending(timeout=2.0):
            end = time.perf_counter() + timeout
            while time.perf_counter() < end:
                if page.evaluate("PENDING.length") > 0:
                    return True
                time.sleep(0.01)
            return False

        def resolve(edges):
            page.evaluate("e => { const r = PENDING.shift(); r(M.concat(e)); }", edges)

        def pump(seconds, edges=None):
            edges = list(edges or [])
            n = 0
            end = time.perf_counter() + seconds
            while time.perf_counter() < end:
                while page.evaluate("PENDING.length") > 0:
                    resolve(edges.pop(0) if edges else [])
                    n += 1
                time.sleep(0.01)
            return n

        pump(0.5)
        c_running = page.evaluate("clock")
        pump(0.12, [[1, 375, 375]])   # hold left button at the pointer: desktopButtons=1, tap starts (no drag)
        held = page.evaluate("[desktopButtons, pet.tap < .5, NOTES.length, EV.filter(e => e[0] === 'pointerdown').length]")
        ev_before, notes_before = page.evaluate("[EV.length, NOTES.length]")
        # Pause arrives while a tick is in flight; its response still carries click edges
        ok_wait = wait_pending()
        page.evaluate("window.__mcSetPaused(true)")
        resolve([-1, 0, 0, 1, 700, 400])
        time.sleep(0.2)
        c_p0 = page.evaluate("clock")
        ev_p0 = page.evaluate("EV.length")
        notes_p0 = page.evaluate("NOTES.length")
        pending_p0 = page.evaluate("PENDING.length")
        held_after = page.evaluate("[desktopButtons, pet.tap]")
        time.sleep(0.55)
        c_p1 = page.evaluate("clock")
        ev_p1 = page.evaluate("EV.length")
        notes_p1 = page.evaluate("NOTES.length")
        pending_p1 = page.evaluate("PENDING.length")
        frozen = (ok_wait and held[:2] == [1, True] and held[3] == 1 and c_running > 0 and c_p0 == c_p1
                  and ev_p0 == ev_p1 == ev_before and notes_p0 == notes_p1 == notes_before and pending_p0 == pending_p1 == 0
                  and held_after[0] == 0 and held_after[1] > .5)
        ok = ok and frozen
        log(("PASS" if frozen else "FAIL") + f" while paused: clock frozen {c_p0:.3f}->{c_p1:.3f} (was {c_running:.3f}), page events {ev_p0}->{ev_p1}, notes {notes_p0}->{notes_p1}, tick requests pending {pending_p0}->{pending_p1}, held buttons={held[:2]} then {[held_after[0], round(held_after[1], 2)]}")
        # Resume: page loop restarts, bridge asks for ticks again, no replayed click or pointerup
        page.evaluate("window.__mcSetPaused(false)")
        ticks = 0
        end = time.perf_counter() + 0.45
        while time.perf_counter() < end:
            while page.evaluate("PENDING.length") > 0:
                resolve([])
                ticks += 1
            time.sleep(0.01)
        c_r = page.evaluate("clock")
        ev_r = page.evaluate("EV")
        notes_r = page.evaluate("NOTES")
        downs_r = [e for e in ev_r if e[0] == "pointerdown"]
        moves_r = [e for e in ev_r if e[0] == "pointermove"]
        fresh = (c_r > c_p1 and ticks >= 1 and notes_r == [notes_r[0]] and len(notes_r) == notes_before and len(downs_r) == 1
                 and len(moves_r) >= 1 and all(e[2] == 0 for e in moves_r[-2:]))
        ok = ok and fresh
        log(("PASS" if fresh else "FAIL") + f" resume fresh: clock {c_p1:.3f}->{c_r:.3f}, ticks={ticks}, replayed notes={len(notes_r)}, pointerdowns={len(downs_r)} (held one only), last move buttons={moves_r[-1][2] if moves_r else None}")
        # a real click after Resume works once and is the only new click
        wait_pending()
        resolve([1, 700, 400, -1, 0, 0])
        end = time.perf_counter() + 0.2
        while time.perf_counter() < end:
            while page.evaluate("PENDING.length") > 0:
                resolve([])
            time.sleep(0.01)
        notes_c = page.evaluate("NOTES")
        downs_c = [e for e in page.evaluate("EV") if e[0] == "pointerdown"]
        click_ok = (len(notes_c) == notes_before + 1 and notes_c[-1].startswith("click button=0 paw=") and "phys=(700,400)" in notes_c[-1]
                    and len(downs_c) == 2)
        ok = ok and click_ok
        log(("PASS" if click_ok else "FAIL") + f" new click after Resume: notes={notes_c} down_count={len(downs_c)}")
        b.close()
    if errors:
        log(f"FAIL bridge_paused page errors: {errors}")
    return ok and not errors


def align_count(p):
    return sum(1 for x in p.lines() if " align phys=" in x)


def note_lines(p):
    return [x for x in p.lines() if " note click " in x]


def check_pause_stops():
    log("== pause_stops (--replace): Pause stops animation loop and click handling; clicks while paused drop; Resume starts fresh; clicks exact ==")
    dt.park()
    mons = dt.monitors()
    dt.make_targets(mons)
    time.sleep(0.3)
    _, l, t, r, b, _ = mons[0]
    pt = ((l + r) // 2 + 60, (t + b) // 2)
    p = dt.Punch("tray-pause-stops", replace=True)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        tray = find_tray_hwnd(p.pid)
        time.sleep(1.2)
        ex, lat, got, want = target_click(pt)
        good = ex and lat is not None and lat < 100 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click while running: pointer={want} received={got} exact={ex} latency={lat and round(lat, 1)} ms")
        labels, clicked = choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        tlog = p.wait_log("tray: paused (eyes shut, grey) icon, menu Resume, Settings…, Quit", 3)
        time.sleep(0.6)  # let any in-flight frame/log settle
        a0, n0 = align_count(p), len(note_lines(p))
        # While paused: left/right/middle clicks and pointer motion must neither animate nor queue
        for dn, up in ((0x0002, 0x0004), (0x0008, 0x0010), (0x0020, 0x0040)):
            send_mouse(dn, up)
            time.sleep(0.12)
        for i in range(10):
            set_cursor(pt[0] + i * 12, pt[1] + i * 5)
            time.sleep(0.02)
        time.sleep(1.0)
        a1, n1 = align_count(p), len(note_lines(p))
        good = labels == EXPECTED_RUN and clicked and plog and tlog and a1 == a0 and n1 == n0 and dt.cursor_state() == "normal" and not overlay_visible()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" paused 1.9 s with 3 clicks + motion: align logs {a0}->{a1} (ticks stopped), click notes {n0}->{n1}, cursor={dt.cursor_state()}, overlay hidden={not overlay_visible()}")
        labels, clicked = choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        hlog = p.wait_log("normal pointer hidden (watcher ready, shortcut registered)", 3)
        time.sleep(1.2)
        a2, n2 = align_count(p), len(note_lines(p))
        good = labels == EXPECTED_PAUSED and clicked and rlog and hlog and a2 > a1 and n2 == n0 and dt.cursor_state() == "replaced" and overlay_visible()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: replaced={dt.cursor_state() == 'replaced'} overlay visible={overlay_visible()} align logs resumed {a1}->{a2}, click notes still {n2} (old clicks replayed={n2 != n0})")
        set_cursor(*pt)
        time.sleep(0.15)
        ex, lat, got, want = target_click(pt)
        n3 = len(note_lines(p))
        good = ex and lat is not None and lat < 100 and dt.cursor_state() == "replaced" and n3 == n2 + 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" fresh click after Resume: pointer={want} received={got} exact={ex} latency={lat and round(lat, 1)} ms notes {n2}->{n3}")
    finally:
        p.close(); dt.close_targets(); dt.restore_cursors()
    return ok


TESTS = {
    "icons": check_icons,
    "bridge_paused": check_bridge_paused,
    "pause_stops": check_pause_stops,
    "pause_resume": check_pause_resume,
    "safe_mode": check_safe_mode,
    "settings": check_settings,
    "revoke": check_revoke,
    "quit": check_quit,
    "quit_paused": check_quit_paused,
    "taskkill_paused": check_taskkill_paused,
    "hotkey_paused": check_hotkey_paused,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    live = any(n != "icons" for n in names)
    if live and (not user32.GetCursorPos(ctypes.byref(original)) or dt.find_window(TITLE)):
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
            set_cursor(original.x, original.y)
        log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
