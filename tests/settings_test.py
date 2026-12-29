"""Step D part 3 part A: Windows settings window, pointer modes, size, walks, volume.

Usage: python tests/settings_test.py [window|short|cursors|blocked|pointer|size|walks|volume|persist|broken|single|clicks|hotkey|shots|picker|all]
Uses its own temporary settings files (never the owner's real saved settings), drives the
real settings window with real mouse clicks, checks what is on screen, and stops every
process it started. Log: reports/settings-evidence.log (override with MC_TEST_LOG).
"""
import ctypes, ctypes.wintypes as wt, json, os, re, shutil, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "settings-evidence.log"))
sys.path.insert(0, str(HERE))
import desktop_test as dt
import tray_test as tt

log = dt.log
user32 = dt.user32
set_cursor = dt.set_cursor
SETTINGS_TITLE = "Monkey Cursor settings"
SETTINGS_ZOOM = 0.9  # the settings window is 864x576 at 0.9 zoom: 960x640 CSS pixels

user32.GetClientRect.argtypes = [wt.HWND, ctypes.c_void_p]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.c_void_p]
user32.GetDpiForWindow.argtypes = [wt.HWND]
user32.GetDpiForWindow.restype = wt.UINT
user32.IsWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.argtypes = [wt.HWND]

_PLAY = None
_BOXES = None
_SHEET_OPEN = None
SHEET_KEYS = {"volume", "volume-sw", "autostart", "autostart-sw", "back"}
MAIN_KEYS = {"ptr-dot", "ptr-normal", "size-small", "size-medium", "size-large",
             "walk-hug", "walk-drag", "walk-carry", "close", "settings"}


def _boxes():
    """Client-CSS boxes of the real settings page (the file the app embeds).
    The main picker is measured first; then the gear's sheet is opened to measure the
    moved General switches (Volume reactions and Start with the computer)."""
    global _PLAY, _BOXES
    if _BOXES is not None:
        return _BOXES
    from playwright.sync_api import sync_playwright
    _PLAY = sync_playwright().start()
    b = _PLAY.chromium.launch()
    pg = b.new_page(viewport={"width": 960, "height": 640})
    pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
    pg.wait_for_timeout(250)
    out = {}

    def box(key, loc):
        r = loc.bounding_box()
        if r is None:
            raise RuntimeError(f"missing visible box for {key}")
        out[key] = (r["x"], r["y"], r["width"], r["height"])
    box("ptr-dot", pg.locator(".point label", has=pg.locator("#ptr-dot")))
    box("ptr-normal", pg.locator(".point label", has=pg.locator("#ptr-normal")))
    box("size-small", pg.locator(".size label", has=pg.locator("#size-small")))
    box("size-medium", pg.locator(".size label", has=pg.locator("#size-medium")))
    box("size-large", pg.locator(".size label", has=pg.locator("#size-large")))
    box("walk-hug", pg.locator(".walk label", has=pg.locator("#walk-hug")))
    box("walk-drag", pg.locator(".walk label", has=pg.locator("#walk-drag")))
    box("walk-carry", pg.locator(".walk label", has=pg.locator("#walk-carry")))
    box("walk-hug-sw", pg.locator("#walk-hug"))
    box("walk-drag-sw", pg.locator("#walk-drag"))
    box("walk-carry-sw", pg.locator("#walk-carry"))
    box("size-small-sw", pg.locator("#size-small"))
    box("size-medium-sw", pg.locator("#size-medium"))
    box("size-large-sw", pg.locator("#size-large"))
    box("ptr-dot-sw", pg.locator("#ptr-dot"))
    box("ptr-normal-sw", pg.locator("#ptr-normal"))
    box("close", pg.locator("#close"))
    box("settings", pg.locator("#open-settings"))
    box("next", pg.locator("#next"))
    for key, text in (("style-original", "Original"), ("style-new", "New"), ("style-paper", "Paper")):
        box(key, pg.locator(".pics label").filter(has_text=text).first)
    pg.locator("#open-settings").click()
    pg.wait_for_timeout(250)
    box("volume", pg.locator("label.row", has=pg.locator("#volume")))
    box("volume-sw", pg.locator("#volume"))
    box("autostart", pg.locator("label.row", has=pg.locator("#autostart")))
    box("autostart-sw", pg.locator("#autostart"))
    box("back", pg.locator("#back"))
    _BOXES = out
    b.close()
    return out


def stop_playwright():
    global _PLAY, _BOXES
    if _PLAY is not None:
        _PLAY.stop()
        _PLAY = None
        _BOXES = None


def settings_files(tmp):
    return {"MC_SETTINGS": str(Path(tmp) / "settings.txt")}


def read_settings(path):
    out = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return out


def write_settings(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")


def find_settings_window(timeout=6.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        h = dt.find_window(SETTINGS_TITLE)
        if h and user32.IsWindowVisible(h):
            return h
        time.sleep(0.05)
    return None


def client_rect(hwnd):
    rc = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    # CSS pixels to screen pixels: Windows DPI scale times the page zoom (0.9)
    scale = user32.GetDpiForWindow(hwnd) / 96.0 * SETTINGS_ZOOM
    return pt.x, pt.y, rc.right, rc.bottom, scale


def control_point(hwnd, key, dx=0, dy=0):
    x, y, w, h, dpr = client_rect(hwnd)
    bx, by, bw, bh = _boxes()[key]
    return int(round(x + (bx + bw / 2 + dx) * dpr)), int(round(y + (by + bh / 2 + dy) * dpr))


def click_at(pt, hold=0.08):
    assert dt.set_cursor(*pt)
    time.sleep(0.12)
    dt.send_mouse(0x0002)
    time.sleep(hold)
    dt.send_mouse(0x0004)
    time.sleep(0.15)


def _sheet_is_open(hwnd):
    return _SHEET_OPEN == hwnd and bool(user32.IsWindow(hwnd))


def open_sheet(hwnd):
    global _SHEET_OPEN
    if not _sheet_is_open(hwnd):
        click_at(control_point(hwnd, "settings"))
        time.sleep(0.35)
        _SHEET_OPEN = hwnd
        time.sleep(0.2)


def close_sheet(hwnd):
    global _SHEET_OPEN
    if _sheet_is_open(hwnd):
        click_at(control_point(hwnd, "back"))
        time.sleep(0.35)
        _SHEET_OPEN = None
    else:
        _SHEET_OPEN = None


def click_control(hwnd, key, dx=0, dy=0):
    global _SHEET_OPEN
    if key == "back":
        close_sheet(hwnd)
        return
    if key in SHEET_KEYS:
        open_sheet(hwnd)
        click_at(control_point(hwnd, key, dx, dy))
    else:
        close_sheet(hwnd)
        click_at(control_point(hwnd, key, dx, dy))
        if key == "settings":
            _SHEET_OPEN = hwnd
            time.sleep(0.2)


def sheet_shot(hwnd):
    """Screenshot with the settings sheet open (Volume / Start with computer live there)."""
    open_sheet(hwnd)
    return shot_window(hwnd)


def shot_window(hwnd):
    """Screenshot of the settings window with Punch parked outside it (so he does not cover controls)."""
    x, y, w, h, _ = client_rect(hwnd)
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    for pt in ((50, 50), (sw - 80, sh - 140), (sw - 80, 50), (50, sh - 140)):
        if not (x - 120 < pt[0] < x + w + 120 and y - 120 < pt[1] < y + h + 120):
            dt.set_cursor(*pt)
            break
    time.sleep(0.8)
    return dt.FastScreen().shot(x, y, w, h)


def color_near(img, css_x, css_y, dpr, r=2):
    """Colour at a CSS point of the settings page; r=0 reads one pixel, else the most orange-
    or most neutral pixel in the small square (avoids averaging across a border edge)."""
    cx, cy = int(css_x * dpr), int(css_y * dpr)
    if r == 0:
        return img.getpixel((max(0, min(img.width - 1, cx)), max(0, min(img.height - 1, cy))))
    rr = max(1, int(r * dpr))
    px = [img.getpixel((x, y)) for y in range(max(0, cy - rr), min(img.height, cy + rr + 1))
          for x in range(max(0, cx - rr), min(img.width, cx + rr + 1))]
    return max(px, key=lambda c: c[0] - c[2])


def is_orange(rgb, dark=False):
    # checked tile border / pick colour: light #bd5210 (189,82,16), dark #f29a45 (242,154,69)
    return (abs(rgb[0] - 189) < 30 and abs(rgb[1] - 82) < 30 and abs(rgb[2] - 16) < 30) or \
           (abs(rgb[0] - 242) < 30 and abs(rgb[1] - 154) < 30 and abs(rgb[2] - 69) < 30)


def open_settings_from_tray(p, timeout=6.0):
    tray = tt.find_tray_hwnd(p.pid)
    if not tray:
        return None, [], False
    labels, clicked = tt.choose(tray, "Settings…")
    hwnd = find_settings_window(timeout)
    return hwnd, labels, clicked


def orange_bbox(img, tol=18):
    """Bounding box of Punch's/toy's orange pixels around the pointer (image centre)."""
    px = img.load()
    xs, ys = [], []
    for y in range(img.height):
        for x in range(img.width):
            r, g, b = px[x, y]
            if abs(r - 232) <= tol and abs(g - 112) <= tol and abs(b - 31) <= tol:
                xs.append(x + .5 - img.width / 2)
                ys.append(y + .5 - img.height / 2)
    if len(xs) < 20:
        return None
    return min(xs), max(xs), min(ys), max(ys), len(xs)


# ---- tests ----
def check_window():
    log("== window: tray Settings opens the approved window, light screenshot, close does not quit Punch ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    env = settings_files(tmp)
    p = dt.Punch("set-window", env=env)
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        hwnd, labels, clicked = open_settings_from_tray(p)
        good = hwnd is not None and clicked and any(l.startswith("Settings…") for l in labels)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" tray Settings opened window={bool(hwnd)} labels={labels}")
        time.sleep(0.4)
        img = shot_window(hwnd)
        from PIL import Image
        path = ROOT / "reports" / "settings-app-light.png"
        img.save(path)
        # On screen: white card, orange "My pointer" heading, picked Red dot tile, Medium picked, all walks ticked
        x, y, w, h, dpr = client_rect(hwnd)
        px = img.load()
        white = sum(1 for j in range(0, img.height, 8) for i in range(0, img.width, 8) if min(px[i, j]) > 245)
        log(f" screenshot {path} ({img.width}x{img.height} physical, dpr {dpr}); white card samples={white}")
        # tile border pixel of picked Red dot (left-middle of tile) orange, normal-pointer tile grey
        boxes = _boxes()
        def border_color(key):
            bx, by, bw, bh = boxes[key]
            # walk just inside the top border and take the strongest pick-coloured pixel there
            return max((color_near(img, bx + bw / 2, by + 1 + k, dpr, 0) for k in (0, .5, 1, 1.5)), key=lambda c: c[0] - c[2])
        red_c, own_c = border_color("ptr-dot"), border_color("ptr-normal")
        med_c, small_c = border_color("size-medium"), border_color("size-small")
        good = white > 200 and is_orange(red_c) and not is_orange(own_c) and is_orange(med_c) and not is_orange(small_c)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" on screen: card white={white > 200}, Red dot picked={is_orange(red_c)} {red_c}, My normal pointer picked={is_orange(own_c)} {own_c}, Medium picked={is_orange(med_c)} {med_c}, Small picked={is_orange(small_c)} {small_c}")
        # close with its X: window closes, Punch keeps running and replacing pointer
        click_control(hwnd, "close")
        end = time.perf_counter() + 2
        while time.perf_counter() < end and dt.find_window(SETTINGS_TITLE):
            time.sleep(0.05)
        closed = dt.find_window(SETTINGS_TITLE) is None
        good = closed and p.alive() and dt.cursor_state() == "replaced" and p.wait_log("settings: closed;", 2) is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" close X: window gone={closed} Punch alive={p.alive()} pointer replaced={dt.cursor_state() == 'replaced'}")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_short():
    log("== small screen (MC_MAX_HEIGHT=400): 3:2 kept, main and sheet scroll instead of clipping, Volume reachable in Settings, X stays put ==")
    from playwright.sync_api import sync_playwright
    stop_playwright()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 667, "height": 444})
        pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
        pg.wait_for_timeout(250)
        scrolls = pg.evaluate("(() => { const m = document.querySelector('main'); return m.scrollHeight > m.clientHeight; })()")
        x_btn = pg.locator("#close").bounding_box()
        gear = pg.locator("#open-settings").bounding_box()
        pg.locator("#open-settings").click(); pg.wait_for_timeout(250)
        sheet_open = pg.evaluate("document.querySelector('#settings').open")
        sheet_scrolls = pg.evaluate("(() => { const m = document.querySelector('#settings .sheet'); const can = m.scrollHeight > m.clientHeight; m.scrollTop = 1; const moved = m.scrollTop > 0; m.scrollTop = 0; return can && moved; })()")
        vol = pg.locator("#volume").bounding_box()
        back = pg.locator("#back").bounding_box()
        pg.locator("#back").click(); pg.wait_for_timeout(150)
        x_after = pg.locator("#close").bounding_box()
        b.close()
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    env = settings_files(tmp)
    p = dt.Punch("set-short", env={**env, "MC_MAX_HEIGHT": "400"})
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        hwnd, _, _ = open_settings_from_tray(p)
        time.sleep(0.8)
        x, y, w, h, dpr = client_rect(hwnd)
        os_dpr = user32.GetDpiForWindow(hwnd) / 96.0
        lw, lh = w / os_dpr, h / os_dpr
        good = (abs(lh - 400) <= 1.5 and abs(lw - 600) <= 2 and scrolls and sheet_open and sheet_scrolls
                and vol is not None and 0 <= vol["y"] and vol["y"] + vol["height"] <= 444
                and x_btn == x_after and gear is not None and back is not None and 0 <= back["y"] and back["y"] + back["height"] <= 444)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" window client={w}x{h} physical at dpr {dpr} -> {lw:.0f}x{lh:.0f} logical (3:2 kept); main scrolls={scrolls}; sheet scrolls={sheet_scrolls}; scrolled Volume in view={vol and round(vol['y'])}..{vol and round(vol['y'] + vol['height'])}; back/header X stay in view={x_after == x_btn and back is not None}")
        shot_window(hwnd).save(ROOT / "reports" / "settings-short-top.png")
        # the gear opens the sheet; the sheet scrolls to General (Volume / Start with the computer)
        click_at((int(x + (gear["x"] + gear["width"] / 2) * dpr), int(y + (gear["y"] + gear["height"] / 2) * dpr)))
        time.sleep(0.5)
        _SHEET_OPEN = hwnd
        shot_window(hwnd).save(ROOT / "reports" / "settings-short-sheet.png")
        click_at((int(x + (vol["x"] + vol["width"] / 2) * dpr), int(y + (vol["y"] + vol["height"] / 2) * dpr)))
        time.sleep(0.4)
        good = read_settings(env["MC_SETTINGS"]).get("volume") == "0"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" real click on the Volume switch in the sheet saved volume={read_settings(env['MC_SETTINGS']).get('volume')}")
        dt.set_cursor(x + w // 2, y + h // 2)
        time.sleep(0.3)
        for _ in range(12):
            ev = (dt.Input * 1)(dt.Input(0, dt.MouseInput(data=(-120) & 0xFFFFFFFF, flags=0x0800)))
            user32.SendInput(1, ev, ctypes.sizeof(dt.Input))
            time.sleep(0.08)
        time.sleep(0.5)
        shot_window(hwnd).save(ROOT / "reports" / "settings-short-scrolled.png")
        click_at((int(x + (back["x"] + back["width"] / 2) * dpr), int(y + (back["y"] + back["height"] / 2) * dpr)))
        time.sleep(0.5)
        still_open = dt.find_window(SETTINGS_TITLE) is not None
        click_at((int(x + (x_btn["x"] + x_btn["width"] / 2) * dpr), int(y + (x_btn["y"] + x_btn["height"] / 2) * dpr)))
        time.sleep(0.6)
        good = still_open and dt.find_window(SETTINGS_TITLE) is None and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Back closes only the sheet (window still open={still_open}); X then closes the window={dt.find_window(SETTINGS_TITLE) is None}")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


CURSOR_IDS = {"arrow": 32512, "text": 32513, "wait": 32514, "cross": 32515, "up": 32516, "size-nwse": 32642, "size-nesw": 32643,
              "size-we": 32644, "size-ns": 32645, "move": 32646, "no": 32648, "hand": 32649, "busy-arrow": 32650, "help": 32651}
DOT_IDS = {"arrow", "wait", "busy-arrow"}


def load_cursor(ident):
    user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.LoadCursorW.restype = ctypes.c_void_p
    return user32.LoadCursorW(None, ident)


def cursor_pictures():
    """What each system cursor looks like right now, drawn on white and on black."""
    from PIL import Image
    gdi = ctypes.windll.gdi32
    for f, res, args in ((user32.GetDC, ctypes.c_void_p, [ctypes.c_void_p]), (user32.ReleaseDC, ctypes.c_int, [ctypes.c_void_p] * 2),
                         (gdi.CreateCompatibleDC, ctypes.c_void_p, [ctypes.c_void_p]), (gdi.CreateCompatibleBitmap, ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]),
                         (gdi.SelectObject, ctypes.c_void_p, [ctypes.c_void_p] * 2), (gdi.DeleteObject, wt.BOOL, [ctypes.c_void_p]), (gdi.DeleteDC, wt.BOOL, [ctypes.c_void_p]),
                         (gdi.PatBlt, wt.BOOL, [ctypes.c_void_p] + [ctypes.c_int] * 4 + [wt.DWORD]),
                         (gdi.GetPixel, wt.DWORD, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]),
                         (user32.DrawIconEx, wt.BOOL, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wt.UINT, ctypes.c_void_p, wt.UINT])):
        f.restype, f.argtypes = res, args
    screen = user32.GetDC(None)
    dc = gdi.CreateCompatibleDC(screen)
    bmp = gdi.CreateCompatibleBitmap(screen, 64, 64)
    old = gdi.SelectObject(dc, bmp)
    out = {}
    for name, ident in CURSOR_IDS.items():
        pics = []
        for rop in (0x00FF0062, 0x00000042):   # WHITENESS, BLACKNESS
            gdi.PatBlt(dc, 0, 0, 64, 64, rop)
            user32.DrawIconEx(dc, 0, 0, load_cursor(ident), 0, 0, 0, None, 3)
            pics.append(tuple(gdi.GetPixel(dc, x, y) for y in range(64) for x in range(64)))
        out[name] = tuple(pics)
    gdi.SelectObject(dc, old); gdi.DeleteObject(bmp); gdi.DeleteDC(dc); user32.ReleaseDC(None, screen)
    return out


def changed_cursors(base):
    now = cursor_pictures()
    return {n for n in CURSOR_IDS if now[n] != base[n]}


def check_cursors():
    log("== cursors: Red dot replaces only arrow, wait and busy-arrow; text/link/resize/move/cross/no stay Windows'; loading still detected; quit, crash, freeze restore all ==")
    import loading_test as lt
    ok = True
    dt.restore_cursors(); dt.park(); time.sleep(0.5)
    base = cursor_pictures()
    pm = next((m for m in dt.monitors() if m[1] == 0 and m[2] == 0), dt.monitors()[0])
    x, y = (pm[1] + pm[3]) // 2, (pm[2] + pm[4]) // 2
    for how in ("quit", "crash", "freeze"):
        tmp = tempfile.mkdtemp(prefix="mc-set-")
        p = dt.Punch(f"set-cur-{how}", env=settings_files(tmp))
        win = None
        try:
            if not dt.start_replace(p):
                return False
            changed = changed_cursors(base)
            good = changed == DOT_IDS
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" [{how}] while replaced, changed cursors={sorted(changed)} (the other {len(CURSOR_IDS) - len(changed)} are Windows' own)")
            if how == "quit":
                # a real text box: Windows' I-beam is what is on screen there
                win = lt.BusyWindow(pm)
                user32.CreateWindowExW.restype = wt.HWND
                edit = user32.CreateWindowExW(0x08000088, "EDIT", "type here", 0x90800000, x - 200, y - 40, 400, 80, None, None, None, None)
                msg = wt.MSG()
                dt.set_cursor(x - 2, y); time.sleep(0.1); dt.set_cursor(x, y)
                end = time.perf_counter() + 1.0
                while time.perf_counter() < end:
                    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                        user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))
                    time.sleep(0.02)
                ci = dt.CURSORINFO(); ci.cbSize = ctypes.sizeof(ci); user32.GetCursorInfo(ctypes.byref(ci))
                ibeam, unchanged = ci.hCursor == load_cursor(32513), "text" not in changed_cursors(base)
                good = ibeam and unchanged
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" over a text box the screen pointer is the Windows I-beam: {ibeam}, looking as it did before Punch: {unchanged}")
                user32.DestroyWindow(edit)
                win.set_mode("arrow", x, y); time.sleep(0.5)
                arrow = dt.cursor_state()
                end = time.perf_counter() + 8
                while time.perf_counter() < end and sum("loading: start" in l for l in p.lines()) > sum("loading: end" in l for l in p.lines()):
                    time.sleep(0.1)   # Windows' launch feedback may have started a ring already
                n = sum("loading: start" in l for l in p.lines())
                win.set_mode("wait", x, y)
                started = wait_log_count(p, "loading: start", n + 1)
                busy = dt.cursor_state()
                win.set_mode("arrow", x, y)
                good = arrow == "replaced" and busy == "replaced" and started
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" dot over arrow={arrow} and busy={busy}; loading detected on busy pointer={started}")
                p.close()
            elif how == "crash":
                dt.kill(p.pid)
            else:
                h = dt.kernel32.OpenProcess(0x0800, False, p.pid)
                dt.ntdll.NtSuspendProcess(h)
            dt.wait_state("normal", 5.0)
            time.sleep(0.5)
            left = changed_cursors(base)
            good = not left
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" after {how}: cursors still changed={sorted(left)}")
            if how == "freeze":
                dt.ntdll.NtResumeProcess(h); dt.kernel32.CloseHandle(h)
                time.sleep(1.0)
        finally:
            if win:
                win.close()
            p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def wait_log_count(p, needle, n, timeout=4.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if sum(needle in l for l in p.lines()) >= n:
            return True
        time.sleep(0.05)
    return False


NOTE = "Restart Monkey Cursor to use the red dot again."
OLD_NOTE = "Switch any time. It changes straight away, with no restart."


def check_blocked():
    log("== blocked: after a freeze Settings says to restart; before it, it does not ==")
    from playwright.sync_api import sync_playwright
    stop_playwright()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        seen = {}
        for blocked in (False, True):
            pg = b.new_page(viewport={"width": 960, "height": 640})
            pg.add_init_script("window.__TAURI__ = {core: {invoke: () => Promise.resolve(JSON.stringify({pointer: 'dot', size: 'medium', "
                               "walks: {drag: true, carry: true, hug: true}, volume: true, blocked: %s}))}};" % str(blocked).lower())
            pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
            pg.wait_for_timeout(300)
            seen[blocked] = (pg.locator("#mine-note").inner_text(), pg.locator("#mine-note").bounding_box())
        b.close()
    ok = seen[False][0] == OLD_NOTE and seen[True][0] == NOTE
    log(("PASS" if ok else "FAIL") + f" page text: normal={seen[False][0]!r} blocked={seen[True][0]!r}")
    note = seen[True][1]
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    p = dt.Punch("set-blocked", env=settings_files(tmp))
    try:
        if not dt.start_replace(p):
            return False
        hwnd, _, _ = open_settings_from_tray(p)
        time.sleep(1.5)

        def note_shot(name):
            img = shot_window(hwnd)
            img.save(ROOT / "reports" / name)
            dpr = client_rect(hwnd)[4]
            return img.crop((int(note["x"] * dpr), int(note["y"] * dpr), int((note["x"] + 500) * dpr), int((note["y"] + note["height"]) * dpr)))

        before = note_shot("settings-before-freeze.png")
        h = dt.kernel32.OpenProcess(0x0800, False, p.pid)
        dt.ntdll.NtSuspendProcess(h)
        restored = dt.wait_state("normal", 5.0) is not None
        dt.ntdll.NtResumeProcess(h); dt.kernel32.CloseHandle(h)
        time.sleep(2.5)
        after = note_shot("settings-after-freeze.png")
        good = restored and before.tobytes() != after.tobytes() and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" open window updates after a real freeze: restored={restored}, note on screen changed={before.tobytes() != after.tobytes()} (reports/settings-after-freeze.png)")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_single():
    log("== single: Settings twice keeps one window; closing and reopening works; Punch still runs ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    p = dt.Punch("set-single", env=settings_files(tmp))
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        h1 = None
        for _ in range(2):
            labels, clicked = tt.choose(tray, "Settings…")
            hwnd = find_settings_window()
            if hwnd and h1 is None:
                h1 = hwnd
            time.sleep(0.5)
        count = sum(1 for x in [dt.find_window(SETTINGS_TITLE)] if x)
        # enumerate all top-level windows with the settings title
        found = []
        from ctypes import WINFUNCTYPE, c_void_p
        def cb(h, l):
            buf = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(h, buf, 128)
            if buf.value == SETTINGS_TITLE and user32.IsWindowVisible(h):
                found.append(h)
            return True
        user32.EnumWindows(WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(cb), 0)
        good = len(found) == 1 and found[0] == h1 and p.alive() and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" two Settings clicks: windows={len(found)} same={found[:1] == [h1]} alive={p.alive()} pointer={dt.cursor_state()}")
        click_control(h1, "close")
        time.sleep(0.6)
        gone = dt.find_window(SETTINGS_TITLE) is None
        good = gone and p.alive() and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" after close: window gone={gone} Punch alive={p.alive()} pointer={dt.cursor_state()}")
        h2, labels, clicked = open_settings_from_tray(p)
        good = h2 is not None and p.alive() and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" reopened after close: window={bool(h2)} clicked={clicked} alive={p.alive()}")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_shots():
    log("== shots: main window and settings sheet in light and dark; Option 1 layout and moved General switches ==")
    stop_playwright()
    dt.park()
    ok = True
    for theme in ("light", "dark"):
        tmp = tempfile.mkdtemp(prefix="mc-set-")
        p = dt.Punch("set-shot-" + theme, env={**settings_files(tmp), "MC_THEME": theme})
        try:
            if not dt.start_replace(p):
                ok = False; continue
            hwnd, labels, clicked = open_settings_from_tray(p)
            if not hwnd:
                log(f"FAIL {theme}: settings window did not open"); ok = False; continue
            time.sleep(0.5)
            img = shot_window(hwnd)
            path = ROOT / "reports" / f"settings-app-{theme}.png"
            img.save(path)
            x, y, w, h, dpr = client_rect(hwnd)
            px = img.load()
            bg = px[int(img.width * .04), int(img.height * .3)]   # plain page background, clear of Punch
            want_dark = theme == "dark"
            is_dark = max(bg) < 90
            # orange heading letters ("Pointer", "Size", ...) present in pick colour
            pick = (242, 154, 69) if want_dark else (189, 82, 16)
            n_pick = sum(1 for j in range(0, img.height, 2) for i in range(0, img.width, 2)
                         if max(abs(a - b) for a, b in zip(px[i, j], pick)) <= 20)
            good = (is_dark == want_dark) and n_pick > 300
            # the gear opens the settings sheet over the main screen
            click_control(hwnd, "settings")
            time.sleep(0.6)
            img2 = shot_window(hwnd)
            img2.save(ROOT / "reports" / f"settings-sheet-{theme}.png")
            px2 = img2.load()
            sheet_bg = px2[int(img2.width * .5), int(img2.height * .5)]
            good = good and (max(sheet_bg) < 90) == want_dark and img2.tobytes() != img.tobytes()
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {theme}: saved {path} and settings-sheet-{theme}.png ({img.width}x{img.height}) card_bg={bg} dark={is_dark} pick-coloured samples={n_pick} sheet_bg={sheet_bg}")
        finally:
            p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    # Option 1 picker invariants: 3 equal bottom groups, taller Walk cards with name above switch,
    # moved General switches, sheet fits at 960x640 in Light and Dark, default Punch Original
    stop_playwright()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        kept = ["Pointer", "Red dot", "My normal pointer", "Size", "Small", "Medium", "Large", "Walks", "Hug", "Drag", "Carry",
                "Pick any", "Volume reactions", "Start with the computer", "Use my normal pointer when", "Presenting",
                "Using apps I choose", "On battery saver", "Typing", "Theme", "Light", "Dark", "Screenshots",
                "Show your character in screenshots and recordings", "Updates", "Check for updates",
                "Check for updates when Monkey Cursor starts"]
        for theme in ("light", "dark"):
            pg = b.new_page(viewport={"width": 960, "height": 640}, color_scheme=theme)
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            stub = {"pointer": "dot", "size": "medium", "walks": {"drag": True, "carry": True, "hug": True}, "volume": True,
                    "autostart": False, "blocked": False, "when.battery": True, "when.present": True, "captures": True,
                    "captures.note": "", "when.typing": False, "update.auto": True, "theme": theme, "version": "1.4.0", "apps": []}
            pg.add_init_script("window.__TAURI__ = {core: {invoke: () => Promise.resolve(%s)}};" % json.dumps(json.dumps(stub)))
            pg.goto((ROOT / "desktop" / "app" / "src" / "settings.html").as_uri())
            pg.wait_for_timeout(300)
            main = pg.evaluate("""() => {
              const r = e => { const b = e.getBoundingClientRect(); return {x: b.x, y: b.y, w: b.width, h: b.height, bottom: b.bottom, right: b.right}; };
              const m = document.querySelector('main');
              const groups = [...document.querySelectorAll('.panel .group')];
              const walks = [...document.querySelectorAll('.walk .opts label')];
              const sizes = [...document.querySelectorAll('.size .opts label')];
              return {
                layout: m.dataset.layout, who: m.dataset.who, style: m.dataset.punchStyle,
                count: document.querySelector('#count').textContent,
                mainScroll: [m.scrollWidth, m.clientWidth, m.scrollHeight, m.clientHeight],
                groups: groups.map(g => ({box: r(g), legend: (g.querySelector('legend span') || g.querySelector('legend')).textContent.trim()})),
                walks: walks.map(l => { const n = l.querySelector('span'), sw = l.querySelector('input');
                  const rg = document.createRange(); rg.selectNodeContents(n.firstChild); const nb = rg.getBoundingClientRect();
                  return {name: n.innerText.trim(), dir: getComputedStyle(n).flexDirection,
                    nameBox: {x: nb.x, y: nb.y, w: nb.width, h: nb.height, bottom: nb.bottom, right: nb.right},
                    swBox: r(sw), card: r(l)}; }),
                sizes: sizes.map(l => ({box: r(l), text: l.innerText.trim()})),
                mainHasGeneral: !!document.querySelector('main #volume') || !!document.querySelector('main #autostart'),
                theme: document.documentElement.dataset.theme,
                themePick: document.querySelector('[name=theme]:checked')?.value,
                mainText: m.innerText,
              };
            }""")
            pg.locator("#open-settings").click(); pg.wait_for_timeout(250)
            sheet = pg.evaluate("""() => {
              const r = e => { const b = e.getBoundingClientRect(); return {x: b.x, y: b.y, w: b.width, h: b.height, bottom: b.bottom, right: b.right}; };
              const d = document.querySelector('#settings'), sh = d.querySelector('.sheet');
              const vol = document.querySelector('#volume'), auto = document.querySelector('#autostart');
              return {open: d.open, dialog: r(d), sheet: r(sh),
                sheetScroll: [sh.scrollWidth, sh.clientWidth, sh.scrollHeight, sh.clientHeight],
                volVisible: !!(vol.offsetWidth || vol.offsetHeight), autoVisible: !!(auto.offsetWidth || auto.offsetHeight),
                volY: r(vol).y, autoY: r(auto).y, generalText: d.querySelector('[aria-labelledby=h-general]').innerText,
                sheetText: sh.innerText, dlgStyle: getComputedStyle(d).display};
            }""")
            text = main["mainText"] + " " + sheet["sheetText"]
            missing = [x for x in kept if x not in text]
            left_out = [x for x in ("Customise", "Auto-pause", "See it in light or dark") if x in text]
            g = main["groups"]
            equal_groups = (len(g) == 3 and max(x["box"]["w"] for x in g) - min(x["box"]["w"] for x in g) < 1.5
                            and max(x["box"]["y"] for x in g) - min(x["box"]["y"] for x in g) < 1.5
                            and max(x["box"]["h"] for x in g) - min(x["box"]["h"] for x in g) < 1.5
                            and all(0 <= x["box"]["x"] and x["box"]["right"] <= 960.5 and x["box"]["bottom"] <= 640.5 for x in g))
            legends = [x["legend"] for x in g]
            walks_ok = (len(main["walks"]) == 3 and all(w["dir"] == "column" and w["swBox"]["y"] >= w["nameBox"]["bottom"] - 1.5
                                                         and w["card"]["h"] >= 145 for w in main["walks"]))
            size_ok = len(main["sizes"]) == 3 and all(s["box"]["h"] >= 145 for s in main["sizes"])
            main_ok = (main["layout"] == "1" and main["who"] == "punch" and main["style"] == "original" and "2 of 3" in main["count"]
                       and main["mainScroll"][0] <= main["mainScroll"][1] and main["mainScroll"][2] <= main["mainScroll"][3]
                       and not main["mainHasGeneral"] and main["theme"] == theme and main["themePick"] == theme)
            sheet_ok = (sheet["open"] and sheet["volVisible"] and sheet["autoVisible"] and sheet["autoY"] > sheet["volY"]
                        and "Volume reactions" in sheet["generalText"] and "Start with the computer" in sheet["generalText"]
                        and sheet["sheetScroll"][2] <= sheet["sheetScroll"][3] + 1
                        and sheet["dialog"]["x"] >= 0 and sheet["dialog"]["right"] <= 960.5
                        and sheet["dialog"]["y"] >= 0 and sheet["dialog"]["bottom"] <= 640.5)
            good = equal_groups and legends == ["Pointer", "Size", "Walks"] and walks_ok and size_ok and main_ok and sheet_ok and not missing and not left_out and not errs
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" picker layout {theme}: layout={main['layout']} who={main['who']}/{main['style']} groups={len(g)} equal={equal_groups} legends={legends} walks={walks_ok} sizes={size_ok} mainFits={main_ok} sheetFits={sheet_ok} missing={missing} left-out={left_out} errors={errs}")
            if not good:
                log(f"   groups={[x['box'] for x in g]} walks={main['walks']} sizes={main['sizes']} sheet={sheet}")
            pg.close()
        b.close()
    return ok


def tile_picked(img, hwnd, key):
    """Read the picked (pick-coloured) border of a tile on the settings window screenshot."""
    dpr = client_rect(hwnd)[4]
    bx, by, bw, bh = _boxes()[key]
    # the tile's own 3px top border (the tile above it, in the stacked Pointer choices, must not be read)
    c = max((color_near(img, bx + bw / 2, by + dy, dpr, 0) for dy in (0.5, 1, 1.5, 2, 2.5)), key=lambda c: c[0] - c[2])
    return is_orange(c), c


def switch_on(img, hwnd, key):
    """Green when ON, grey when OFF, read from the switch background pixels on screen."""
    dpr = client_rect(hwnd)[4]
    bx, by, bw, bh = _boxes()[key]
    greens = []
    for fy in (.2, .35, .5, .65, .8):
        for fx in (.1, .2, .3, .4, .5, .6, .7, .8, .9):
            r, g, b = color_near(img, bx + bw * fx, by + bh * fy, dpr, 0)
            greens.append(g - b)
    mid = sorted(greens)[len(greens) // 2]  # the knob and its green leaf cover less than half
    return mid > 25, mid


def wait_log(p, needle, timeout=4.0):
    return p.wait_log(needle, timeout) is not None


def check_pointer():
    log("== pointer: normal double-click starts Red dot with watcher; settings switch changes pointer at once and saves ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    p = dt.Punch("set-ptr", env={"MC_SETTINGS": str(path)})
    ok = True
    try:
        if not dt.start_replace(p):
            return False
        good = p.watcher_pid() is not None and read_settings(path) == {}
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" no-flag launch: Red dot default (pointer replaced), watcher pid={p.watcher_pid()}, settings file not needed={not path.exists()}")
        hwnd, labels, clicked = open_settings_from_tray(p)
        if not hwnd:
            log("FAIL pointer: settings window did not open"); return False
        time.sleep(0.3)
        good, c = tile_picked(shot_window(hwnd), hwnd, "ptr-dot")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" window shows Red dot picked on screen: {good} {c}")
        click_control(hwnd, "ptr-normal")
        restored = dt.wait_state("normal", 2.0, step=0.02)
        logged = wait_log(p, "settings: pointer My normal pointer")
        time.sleep(0.5)
        img = shot_window(hwnd)
        own, oc = tile_picked(img, hwnd, "ptr-normal")
        dot, dc = tile_picked(img, hwnd, "ptr-dot")
        saved = read_settings(path).get("pointer")
        # Punch is drawn beside the normal pointer on screen (fallback offset 36,10 CSS).
        # Pick a spot with room for the 200 px capture and the beside-pointer sprite, clear of the settings window.
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        wx, wy, ww, wh, _ = client_rect(hwnd)
        pad = 220
        def safe_spot(pt):
            x, y = pt
            return (pad <= x <= sw - pad and pad <= y <= sh - pad
                    and not (wx - 60 <= x <= wx + ww + 60 and wy - 60 <= y <= wy + wh + 60))
        cands = []
        if pad <= wy - 60:
            ty = (pad + wy - 60) // 2
            cands += [(sw // 2, ty), (min(sw - pad, max(pad, wx - 140)), ty)]
        if wy + wh + 60 <= sh - pad:
            by = (wy + wh + 60 + sh - pad) // 2
            cands += [(sw // 2, by), (min(sw - pad, max(pad, wx - 140)), by)]
        cands += [(min(sw - pad, max(pad, wx - 140)), (pad + sh - pad) // 2),
                  (min(sw - pad, max(pad, wx + ww + 140)), (pad + sh - pad) // 2), (sw // 2, sh // 2)]
        spot = next((pt for pt in cands if safe_spot(pt)),
                    (min(sw - pad, max(pad, sw // 2)), min(sh - pad, max(pad, wy - 140))))
        set_cursor(*spot)
        # Wait for the pointer to settle beside the fallback overlay and for any busy-pointer loading reaction to end.
        end = time.perf_counter() + 8.0
        quiet_since = None
        while time.perf_counter() < end:
            ls = p.lines()
            starts = [i for i, x in enumerate(ls) if "loading: start" in x]
            ends = [i for i, x in enumerate(ls) if "loading: end" in x]
            loading = bool(starts) and (not ends or ends[-1] < starts[-1])
            a = dt.last_align(p, spot)
            settled = not loading and a is not None and a["fallback"] and not a["replacing"] and a["moving"] == 0
            if settled:
                if quiet_since is None: quiet_since = time.perf_counter()
                if time.perf_counter() - quiet_since >= .6: break
            else:
                quiet_since = None
            time.sleep(.05)
        img2 = dt.grab_around(*spot, 200)
        fur = sum(1 for y in range(img2.height) for x in range(img2.width)
                  if max(abs(a - b) for a, b in zip(img2.getpixel((x, y)), (131, 120, 108))) <= 10)
        align = dt.last_align(p, spot)
        good = (restored is not None and restored <= 1.0 and logged and own and not dot and saved == "normal"
                and tt.overlay_visible() and fur > 200 and align and align["fallback"] and not align["replacing"])
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" switch My normal pointer: cursor normal in {restored and round(restored * 1000)} ms, tile picked={own}{oc} red-dot picked={dot}{dc}, saved={saved}, overlay visible={tt.overlay_visible()}, spot={spot}, Punch beside pointer fur_px={fur}, align fallback={align and align['fallback']}")
        click_control(hwnd, "ptr-dot")
        replaced = dt.wait_state("replaced", 4.0, step=0.02)
        logged = wait_log(p, "settings: pointer Red dot") and wait_log(p, "normal pointer hidden (watcher ready, shortcut registered)")
        time.sleep(0.3)
        img = shot_window(hwnd)
        dot, dc = tile_picked(img, hwnd, "ptr-dot")
        own, oc = tile_picked(img, hwnd, "ptr-normal")
        good = replaced is not None and logged and dot and not own and read_settings(path).get("pointer") == "dot" and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" switch Red dot: pointer replaced in {replaced and round(replaced * 1000)} ms, tile picked={dot}{dc} normal picked={own}{oc}, saved={read_settings(path).get('pointer')}, cursor={dt.cursor_state()}")
    finally:
        p.close(); dt.restore_cursors()
    # kill (crash) in default Red dot mode: watcher restores the normal pointer
    p2 = dt.Punch("set-ptr-kill", env={"MC_SETTINGS": str(path)})
    try:
        if not dt.start_replace(p2):
            ok = False
        else:
            wp = p2.watcher_pid()
            t0 = time.perf_counter()
            dt.kill(p2.pid)
            dtr = dt.wait_state("normal", 3.0, step=0.01)
            try: p2.p.wait(3)
            except Exception: pass
            gone = dt.wait_gone(wp, 3.0) if wp else False
            good = dtr is not None and dtr <= 2.0 and gone and dt.cursor_state() == "normal"
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" default-mode kill: watcher {wp} restored normal pointer in {dtr and round(dtr * 1000)} ms (limit 2000), watcher gone={gone}")
    finally:
        p2.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_broken():
    log("== broken: missing and damaged settings files fall back to defaults; a clean file is written on change ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    ok = True
    try:
        # damaged file
        path = Path(tmp) / "damaged.txt"
        write_settings(path, "??? not a settings file ???\npointer=banana\nsize=giant\nwalk.hug=maybe\nwalk.drag=99\n====\n\x00\x01")
        p = dt.Punch("set-damaged", env={"MC_SETTINGS": str(path)})
        try:
            started = dt.start_replace(p)
            hwnd, labels, clicked = open_settings_from_tray(p) if started else (None, [], False)
            good = started and hwnd is not None and p.alive()
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" damaged file: app started Red dot default={started}, no crash alive={p.alive()}, window={bool(hwnd)}")
            if hwnd:
                time.sleep(0.8)
                img = shot_window(hwnd)
                checks = {k: tile_picked(img, hwnd, k)[0] for k in ("ptr-dot", "ptr-normal", "size-small", "size-medium", "size-large", "walk-hug", "walk-drag", "walk-carry")}
                simg = sheet_shot(hwnd)
                vol, vb = switch_on(simg, hwnd, "volume-sw")
                good = (checks["ptr-dot"] and not checks["ptr-normal"] and checks["size-medium"] and not checks["size-small"] and not checks["size-large"]
                        and checks["walk-hug"] and checks["walk-drag"] and checks["walk-carry"] and vol)
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" damaged file shows defaults on screen: {checks} volume_on={vol} ({vb})")
                click_control(hwnd, "size-small")
                time.sleep(0.3)
                after = read_settings(path)
                clean = after.get("size") == "small" and after.get("pointer") == "dot" and after.get("walk.hug") == "1" and after.get("volume") == "1"
                good = clean and p.alive() and dt.cursor_state() == "replaced"
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" change after damage saves a clean file: {after}")
        finally:
            p.close(); dt.restore_cursors()
        # partial / mixed file: valid keys kept, damaged keys default
        path2 = Path(tmp) / "partial.txt"
        write_settings(path2, "pointer=normal\nsize=explode\nvolume=0\njunk-without-equals\nwalk.hug=false\n")
        p = dt.Punch("set-partial", env={"MC_SETTINGS": str(path2)})
        try:
            time.sleep(2.5)
            stayed = dt.cursor_state()
            alive = p.alive()
            hwnd, labels, clicked = open_settings_from_tray(p)
            good = alive and stayed == "normal" and hwnd is not None
            ok = ok and good
            if hwnd:
                time.sleep(0.3)
                img = shot_window(hwnd)
                own = tile_picked(img, hwnd, "ptr-normal")[0]
                med = tile_picked(img, hwnd, "size-medium")[0]
                hug_on = switch_on(img, hwnd, "walk-hug-sw")[0]
                drag_on = switch_on(img, hwnd, "walk-drag-sw")[0]
                simg = sheet_shot(hwnd)
                vol_on = switch_on(simg, hwnd, "volume-sw")[0]
                good = alive and stayed == "normal" and own and med and not hug_on and drag_on and not vol_on
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" partial file: cursor={stayed} alive={alive} window My normal pointer picked={own}, Medium picked={med}, hug_on={hug_on} (want False), drag_on={drag_on}, volume_on={vol_on} (want False)")
        finally:
            p.close(); dt.restore_cursors()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_size():
    log("== size: small 70% / medium / large 140% apply at once, render scaled on screen, clicks stay exact ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    p = dt.Punch("set-size", env={"MC_SETTINGS": str(path)})
    ok = True
    mons = dt.monitors()
    _, l, t, r, b, _ = mons[0]
    px0, py0 = (l + r) // 2, (t + b) // 2
    dpr = user32.GetDpiForSystem() / 96.0
    measures = {}
    try:
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        for size, key in (("medium", "size-medium"), ("small", "size-small"), ("large", "size-large")):
            labels, clicked = tt.choose(tray, "Settings…")
            hwnd = find_settings_window()
            if not hwnd:
                log(f"FAIL size: window did not open for {size}"); ok = False; break
            time.sleep(0.3)
            click_control(hwnd, key)
            time.sleep(0.3)
            img = shot_window(hwnd)
            picked = {k: tile_picked(img, hwnd, k)[0] for k in ("size-small", "size-medium", "size-large")}
            click_control(hwnd, "close")
            end = time.perf_counter() + 2
            while time.perf_counter() < end and dt.find_window(SETTINGS_TITLE):
                time.sleep(0.05)
            saved = read_settings(path).get("size", "medium" if size == "medium" and not path.exists() else None)
            good = saved == size and picked[key] and sum(picked.values()) == 1
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {size}: saved={saved} on screen picked={picked}")
            # render and click at a known desktop spot
            dt.make_targets([("sz", px0 - 280, py0 - 280, px0 + 280, py0 + 280, dpr)])
            time.sleep(0.25)
            dt.set_cursor(px0, py0)
            time.sleep(1.1)
            shot = dt.FastScreen().shot(px0 - 260, py0 - 260, 520, 520)
            bb = orange_bbox(shot)
            ex, lat, got, want = tt.target_click((px0, py0))
            good = ex and lat is not None and lat < 100 and got == want == (px0, py0) and dt.cursor_state() == "replaced"
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {size} click exact: received {got} want {want} exact={ex} latency={lat and round(lat, 1)} ms cursor={dt.cursor_state()}")
            # hand at click contact lands on the click point on screen
            dt.events.clear()
            dt.set_cursor(px0, py0); time.sleep(0.15)
            dt.send_mouse(0x0002); time.sleep(0.28)
            himg = dt.grab_around(px0, py0, 60)
            dt.send_mouse(0x0004); time.sleep(0.2)
            scale = 0.7 if size == "small" else 1.4 if size == "large" else 1.0
            hoff = dt.skin_hand_offset(himg, dpr * scale)
            tol = dt.HAND_TOL_CSS * dpr * scale
            good = hoff is not None and max(map(abs, hoff)) <= tol
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {size} contact hand on screen: offset={hoff and tuple(round(v, 1) for v in hoff)} px tol={tol:.1f} (click point stays exact)")
            if bb:
                measures[size] = {"w": bb[1] - bb[0], "h": bb[3] - bb[2], "n": bb[4], "cx": (bb[0] + bb[1]) / 2, "cy": (bb[2] + bb[3]) / 2}
                log(f" {size} Punch on screen: orange bbox w={bb[1]-bb[0]:.1f} h={bb[3]-bb[2]:.1f} px={bb[4]} centre=({(bb[0]+bb[1])/2:.1f},{(bb[2]+bb[3])/2:.1f}) rel pointer")
            else:
                ok = False; log(f" FAIL {size}: no orange Punch pixels found on screen")
            dt.close_targets()
        if len(measures) == 3:
            m = measures["medium"]
            ratios = {s: (measures[s]["w"] / m["w"], measures[s]["h"] / m["h"], measures[s]["n"] / m["n"]) for s in ("small", "large")}
            want = {"small": (0.7, 0.49), "large": (1.4, 1.96)}
            good = all(abs(ratios[s][0] - want[s][0]) < 0.1 and abs(ratios[s][1] - want[s][0]) < 0.1 and abs(ratios[s][2] - want[s][1]) < 0.12 * (1 + want[s][1]) for s in ("small", "large"))
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" on-screen size ratios vs medium: " + " ".join(f"{s}: w={ratios[s][0]:.2f} h={ratios[s][1]:.2f} area={ratios[s][2]:.2f} (want {want[s][0]}/{want[s][1]})" for s in ("small", "large")))
    finally:
        p.close(); dt.close_targets(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_clicks():
    log("== clicks: real clicks over the settings window reach its controls; Punch follows and taps over it ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    p = dt.Punch("set-clicks", env={"MC_SETTINGS": str(path)})
    ok = True
    mons = dt.monitors()
    _, l, t, r, b, _ = mons[0]
    px0, py0 = (l + r) // 2 + 150, (t + b) // 2 + 150
    try:
        if not dt.start_replace(p):
            return False
        hwnd, labels, clicked = open_settings_from_tray(p)
        if not hwnd:
            log("FAIL clicks: settings window did not open"); return False
        time.sleep(0.4)
        before = shot_window(hwnd)
        med0 = tile_picked(before, hwnd, "size-medium")[0]
        large0 = tile_picked(before, hwnd, "size-large")[0]
        vol0 = switch_on(sheet_shot(hwnd), hwnd, "volume-sw")[0]
        # real click on Large: passes through the overlay and lands on the settings control
        click_control(hwnd, "size-large")
        time.sleep(0.4)
        after = shot_window(hwnd)
        med1 = tile_picked(after, hwnd, "size-medium")[0]
        large1 = tile_picked(after, hwnd, "size-large")[0]
        good = med0 and not large0 and large1 and not med1 and read_settings(path).get("size") == "large" and p.alive() and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click Large over settings: before med={med0} large={large0}, after med={med1} large={large1}, saved={read_settings(path).get('size')}, pointer={dt.cursor_state()}")
        # real click on Volume reactions switch
        click_control(hwnd, "volume")
        time.sleep(0.4)
        after2 = shot_window(hwnd)
        vol1 = switch_on(after2, hwnd, "volume-sw")[0]
        good = vol0 and not vol1 and read_settings(path).get("volume") == "0"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" click Volume reactions over settings: on {vol0} -> on {vol1}, saved={read_settings(path).get('volume')}")
        # Punch is drawn on screen over the settings window and follows the pointer there
        cx, cy, cw, ch, dpr = client_rect(hwnd)
        spot = (int(cx + 840 * dpr), int(cy + 240 * dpr))   # empty right-hand side of the stage
        dt.set_cursor(*spot)
        bb, fur, img = None, 0, None
        end = time.perf_counter() + 4.0
        while time.perf_counter() < end:
            time.sleep(0.35)
            img = dt.grab_around(*spot, 140)
            bb = orange_bbox(img)
            fur = sum(1 for y in range(img.height) for x in range(img.width)
                      if max(abs(a - q) for a, q in zip(img.getpixel((x, y)), (131, 120, 108))) <= 10)
            if bb is not None and fur > 200:
                break
        good = bb is not None and fur > 200 and p.alive() and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Punch over settings window at {spot}: orange bbox={bb is not None} fur_px={fur} alive={p.alive()} pointer={dt.cursor_state()}")
        # a click at the empty settings area still shows the tap hand at the click point and does not close it
        dt.send_mouse(0x0002); time.sleep(0.28)
        himg = dt.grab_around(*spot, 60)
        dt.send_mouse(0x0004); time.sleep(0.2)
        hoff = dt.skin_hand_offset(himg, dpr * 1.4)
        good = hoff is not None and max(map(abs, hoff)) <= dt.HAND_TOL_CSS * dpr * 1.4 and dt.find_window(SETTINGS_TITLE) is not None and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" tap over settings: hand offset={hoff and tuple(round(v, 1) for v in hoff)} px, window still open={dt.find_window(SETTINGS_TITLE) is not None}, alive={p.alive()}")
        click_control(hwnd, "close")
        time.sleep(0.4)
        # and clicks over the desktop still land exactly after the settings window is closed
        dt.make_targets([("ck", px0 - 200, py0 - 200, px0 + 200, py0 + 200, dpr)])
        time.sleep(0.3)
        ex, lat, got, want = tt.target_click((px0, py0))
        good = ex and lat is not None and lat < 100 and got == want
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" desktop click after settings: received {got} want {want} exact={ex}")
    finally:
        p.close(); dt.close_targets(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_persist():
    log("== persist: every setting saves at once and survives a restart, shown on screen ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    env = {"MC_SETTINGS": str(path)}
    ok = True
    p = dt.Punch("set-persist-1", env=env)
    try:
        if not dt.start_replace(p):
            return False
        hwnd, labels, clicked = open_settings_from_tray(p)
        if not hwnd:
            log("FAIL persist: no window"); return False
        time.sleep(0.4)
        click_control(hwnd, "ptr-normal"); time.sleep(0.5)
        click_control(hwnd, "size-large"); time.sleep(0.2)
        click_control(hwnd, "walk-drag"); time.sleep(0.2)
        click_control(hwnd, "walk-carry"); time.sleep(0.2)
        click_control(hwnd, "volume"); time.sleep(0.5)
        saved = read_settings(path)
        want = {"pointer": "normal", "size": "large", "walk.hug": "1", "walk.drag": "0", "walk.carry": "0", "volume": "0"}
        good = all(saved.get(k) == v for k, v in want.items()) and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" first run saved={saved} cursor={dt.cursor_state()}")
    finally:
        p.close(); dt.restore_cursors()
    # restart with the same file: nothing passed on the command line
    p = dt.Punch("set-persist-2", env=env)
    try:
        time.sleep(3.0)
        stayed = dt.cursor_state()
        alive = p.alive()
        hwnd, labels, clicked = open_settings_from_tray(p)
        good = alive and stayed == "normal" and hwnd is not None
        ok = ok and good
        if hwnd:
            time.sleep(0.4)
            img = shot_window(hwnd)
            picks = {
                "ptr-normal": tile_picked(img, hwnd, "ptr-normal")[0],
                "ptr-dot": tile_picked(img, hwnd, "ptr-dot")[0],
                "large": tile_picked(img, hwnd, "size-large")[0],
                "medium": tile_picked(img, hwnd, "size-medium")[0],
                "small": tile_picked(img, hwnd, "size-small")[0],
                "hug": switch_on(img, hwnd, "walk-hug-sw")[0],
                "drag": switch_on(img, hwnd, "walk-drag-sw")[0],
                "carry": switch_on(img, hwnd, "walk-carry-sw")[0],
                "volume": switch_on(sheet_shot(hwnd), hwnd, "volume-sw")[0],
            }
            good = (stayed == "normal" and picks == {"ptr-normal": True, "ptr-dot": False, "large": True, "medium": False, "small": False,
                                                     "hug": True, "drag": False, "carry": False, "volume": False})
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" after restart: cursor={stayed} window selections on screen={picks}")
            # restart again with Red dot + Medium + all walks + volume on saved, verifying quick switching persistence
            click_control(hwnd, "ptr-dot"); time.sleep(0.6)
            click_control(hwnd, "size-medium"); time.sleep(0.2)
            click_control(hwnd, "walk-drag"); time.sleep(0.2)
            click_control(hwnd, "walk-carry"); time.sleep(0.2)
            click_control(hwnd, "volume"); time.sleep(0.4)
            saved = read_settings(path)
            want_saved = {"pointer": "dot", "size": "medium", "walk.drag": "1", "walk.carry": "1", "walk.hug": "1", "volume": "1",
                          "when.battery": "1", "when.video": "1", "when.present": "1", "show.captures": "1", "when.typing": "0",
                          "update.auto": "1", "character": "punch", "punch.style": "original", "size.james": "medium",
                          "size.spider": "medium", "james.look": "0,0,0,0,0,0,0", "spider.look": "0,0,0,0,0,0,0,0,0",
                          "walk.james.lazy": "1", "walk.james.ride": "1", "walk.james.gallop": "1",
                          "walk.spider.walk": "1", "walk.spider.upright": "1", "walk.spider.swing": "1"}
            good = saved == want_saved and dt.cursor_state() == "replaced"
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" switched back and saved={saved} cursor={dt.cursor_state()}")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def ord_pixels(shot):
    """ORD-coloured pixels in the capture around the pointer. Punch's toy hair marks contribute a
    stable ~130 px on the plain desktop; the call-out words add several hundred more."""
    px = shot.load()
    return sum(1 for y in range(shot.height) for x in range(shot.width)
               if max(abs(a - q) for a, q in zip(px[x, y], (201, 90, 18))) <= 14)


def wait_loading_done(p, timeout=16.0):
    """Wait until any startup loading ring has finished (its orange arc would look like word pixels)."""
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        ls = p.lines()
        starts = [i for i, x in enumerate(ls) if "loading: start" in x]
        ends = [i for i, x in enumerate(ls) if "loading: end" in x]
        if not starts or (ends and ends[-1] > starts[-1]):
            time.sleep(0.25)
            return True
        time.sleep(0.1)
    return False


def check_volume():
    log("== volume: reactions on by default and off from settings at once (real system volume change, screen check) ==")
    import volume_test as vt
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    ep = vt.Endpoint()
    old_level, old_mute = ep.level(), ep.mute()
    ep.set_mute(False); ep.set_level(0.30); time.sleep(0.3)
    x0, y0 = 1000, 700   # plain desktop, normal arrow (no busy cursor, no text subpixel fringes)
    p = dt.Punch("set-volume", env={"MC_SETTINGS": str(path)})
    ok = True
    try:
        if not dt.start_replace(p) or not wait_log(p, "volume: watching system volume", 8):
            return False
        dt.set_cursor(x0, y0); time.sleep(2.0)
        wait_loading_done(p)
        time.sleep(0.3)
        bshot = dt.FastScreen().shot(x0 - 230, y0 - 230, 480, 340)
        if os.environ.get("MC_DEBUG_SHOTS"): bshot.save(ROOT / "reports" / "_vol_base.png")
        base = ord_pixels(bshot)
        n0 = len([l for l in p.lines() if "note volume start" in l])
        ep.set_level(0.45)
        time.sleep(0.65)
        oshot = dt.FastScreen().shot(x0 - 230, y0 - 230, 480, 340)
        if os.environ.get("MC_DEBUG_SHOTS"): oshot.save(ROOT / "reports" / "_vol_on.png")
        words_on = ord_pixels(oshot)
        n1 = len([l for l in p.lines() if "note volume start" in l])
        good = n1 == n0 + 1 and words_on > base + 250 and words_on > 350
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" volume on (default): words on screen orange px base={base} during={words_on}, reaction starts {n0}->{n1}")
        time.sleep(2.4)
        hwnd, labels, clicked = open_settings_from_tray(p)
        if not hwnd:
            log("FAIL volume: no settings window"); return False
        time.sleep(0.3)
        click_control(hwnd, "volume"); time.sleep(0.5)
        click_control(hwnd, "close"); time.sleep(0.4)
        saved = read_settings(path).get("volume")
        dt.set_cursor(x0, y0); time.sleep(2.0)
        wait_loading_done(p)
        time.sleep(0.3)
        base2 = ord_pixels(dt.FastScreen().shot(x0 - 230, y0 - 230, 480, 340))
        n2 = len([l for l in p.lines() if "note volume start" in l])
        ep.set_level(0.30)
        time.sleep(0.65)
        offline = dt.FastScreen().shot(x0 - 230, y0 - 230, 480, 340)
        if os.environ.get("MC_DEBUG_SHOTS"):
            offline.save(ROOT / "reports" / "_vol_off.png")
        words_off = ord_pixels(offline)
        n3 = len([l for l in p.lines() if "note volume start" in l])
        good = saved == "0" and n3 == n2 and words_off <= base2 + 60
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" volume off: saved={saved}, starts {n2}->{n3} (want same), words orange px base={base2} during={words_off} (want no words)")
        # back on works again
        hwnd, labels, clicked = open_settings_from_tray(p)
        if hwnd:
            time.sleep(0.3)
            click_control(hwnd, "volume"); time.sleep(0.5)
            click_control(hwnd, "close"); time.sleep(0.4)
            dt.set_cursor(x0, y0); time.sleep(0.8)
            wait_loading_done(p)
            n4 = len([l for l in p.lines() if "note volume start" in l])
            ep.set_level(0.42)
            time.sleep(0.65)
            words_on2 = ord_pixels(dt.FastScreen().shot(x0 - 230, y0 - 230, 480, 340))
            n5 = len([l for l in p.lines() if "note volume start" in l])
            good = read_settings(path).get("volume") == "1" and n5 == n4 + 1 and words_on2 > 250
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" volume on again: saved={read_settings(path).get('volume')}, starts {n4}->{n5}, words orange px={words_on2}")
    finally:
        try:
            ep.set_mute(old_mute); ep.set_level(old_level)
        except Exception:
            pass
        p.close(); dt.close_targets(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


def check_hotkey():
    log("== hotkey taken: tray menu hides the Quit shortcut hint; Punch keeps the normal pointer and still works ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    ok = True
    got = user32.RegisterHotKey(None, 9, 0x4007, 0x4D)
    p = None
    try:
        p = dt.Punch("set-hotkey", env=settings_files(tmp))
        tray = None
        end = time.perf_counter() + 8
        while time.perf_counter() < end and not tray:
            tray = tt.find_tray_hwnd(p.pid); time.sleep(0.05)
        good = bool(got) and tray is not None
        ok = ok and good
        menu = tt.open_menu(tray) if tray else None
        hm, items = tt.read_menu(menu) if menu else (None, [])
        labels = [t for t, _ in items]
        if menu:
            user32.PostMessageW(menu, 0x0010, 0, 0)
        time.sleep(0.5)
        # hint hidden, no replacement possible (hotkey gate), watcher still alive
        good = got and labels == ["Pause", "Settings…", "", "Quit"] and dt.cursor_state() == "normal" and p.alive() and wait_log(p, "fallback: normal pointer stays visible (shortcut not registered)")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" hotkey registered by test={bool(got)} menu labels={labels} (hint hidden), cursor={dt.cursor_state()}, fallback logged")
        # Settings still opens and shows the window
        hwnd, labels2, clicked = open_settings_from_tray(p)
        good = hwnd is not None and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Settings still opens with hotkey taken: window={bool(hwnd)} alive={p.alive()}")
    finally:
        if p: p.close()
        user32.UnregisterHotKey(None, 9)
        dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    # after the test releases the key, the hint is back (verified in window test EXPECTED labels)
    return ok


def check_walks():
    log("== walks: Hug / Drag / Carry apply at once on screen; all off hugs; every walk choice is honoured ==")
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    p = dt.Punch("set-walks", env={"MC_SETTINGS": str(path)})
    ok = True
    dpr = user32.GetDpiForSystem() / 96.0
    cur = {"hug": True, "drag": True, "carry": True}
    metrics = {}
    try:
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        configs = [("hug only", {"hug": True, "drag": False, "carry": False}),
                   ("drag only", {"hug": False, "drag": True, "carry": False}),
                   ("carry only", {"hug": False, "drag": False, "carry": True}),
                   ("all off", {"hug": False, "drag": False, "carry": False})]
        for name, want in configs:
            labels, clicked = tt.choose(tray, "Settings…")
            hwnd = find_settings_window()
            if not hwnd:
                log(f"FAIL walks: no window for {name}"); ok = False; break
            time.sleep(0.3)
            for w in ("hug", "drag", "carry"):
                if cur[w] != want[w]:
                    click_control(hwnd, f"walk-{w}")
                    time.sleep(0.2)
                    cur[w] = want[w]
            time.sleep(0.2)
            img = shot_window(hwnd)
            sw = {w: switch_on(img, hwnd, f"walk-{w}-sw")[0] for w in ("hug", "drag", "carry")}
            saved = {w: read_settings(path).get(f"walk.{w}", "1" if w == "hug" and "walk.hug" not in read_settings(path) else None) for w in ("hug", "drag", "carry")}
            good = all(sw[w] == want[w] for w in ("hug", "drag", "carry"))
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {name}: screen switches={sw} file={ {k: read_settings(path).get('walk.' + k) for k in ('hug', 'drag', 'carry')} }")
            click_control(hwnd, "close")
            end = time.perf_counter() + 2
            while time.perf_counter() < end and dt.find_window(SETTINGS_TITLE):
                time.sleep(0.05)
            # walk slowly to the right on a clean white target and sample the pose on screen
            dt.make_targets([("walk", 480, 430, 1660, 980, dpr)])
            time.sleep(0.25)
            samples = []
            dt.set_cursor(620, 720)
            time.sleep(0.9)
            t0 = time.perf_counter()
            x = 620.0
            last_shot = 0
            while time.perf_counter() - t0 < 2.4:
                el = time.perf_counter() - t0
                x = 620 + 140 * el       # 140 px/s: slow walk, well below running
                dt.set_cursor(x, 720)
                if el - last_shot > 0.14 and el > 0.8:
                    last_shot = el
                    cx = int(round(x))
                    shot = dt.FastScreen().shot(cx - 220, 500, 440, 360)
                    bb = orange_bbox(shot, tol=10)
                    if bb:
                        # toy orange centroid and extents relative to the pointer, in CSS px (y down)
                        pixels_x, pixels_y = [], []
                        px = shot.load()
                        for yy in range(shot.height):
                            for xx in range(shot.width):
                                r, g, b = px[xx, yy]
                                if abs(r - 232) <= 10 and abs(g - 112) <= 10 and abs(b - 31) <= 10:
                                    pixels_x.append(xx + .5)
                                    pixels_y.append(yy + .5)
                        if len(pixels_x) > 80:
                            samples.append([(sum(pixels_x) / len(pixels_x) - 220) / dpr,
                                            (sum(pixels_y) / len(pixels_y) - 220) / dpr,
                                            (max(pixels_x) - min(pixels_x)) / dpr,
                                            (max(pixels_y) - min(pixels_y)) / dpr])
                time.sleep(0.012)
            dt.close_targets()
            if samples:
                avg = [sum(s[i] for s in samples) / len(samples) for i in range(4)]
                metrics[name] = tuple(avg)
                log(f" {name}: {len(samples)} screen samples, toy orange centroid=({avg[0]:.1f},{avg[1]:.1f}) w={avg[2]:.1f} h={avg[3]:.1f} CSS px rel pointer")
            else:
                log(f" FAIL {name}: no toy pixels seen on screen")
                ok = False
        if len(metrics) == 4:
            def dist(a, b):
                return ((metrics[a][0] - metrics[b][0]) ** 2 + (metrics[a][1] - metrics[b][1]) ** 2) ** .5
            d_hug = dist("hug only", "drag only")
            d_hcarry = dist("hug only", "carry only")
            d_dcarry = dist("drag only", "carry only")
            d_hug_off = dist("hug only", "all off")
            # carry holds the toy level across his body: its orange extent is wider and flatter than a hug
            wr_h = metrics["hug only"][2] / metrics["hug only"][3]
            wr_c = metrics["carry only"][2] / metrics["carry only"][3]
            wr_off = metrics["all off"][2] / metrics["all off"][3]
            good = d_hug > 25 and d_dcarry > 25 and abs(wr_c - wr_h) > 0.2 and abs(wr_off - wr_h) < 0.12 and d_hug_off < 12
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" on-screen poses: hug~all-off={d_hug_off:.1f} px (<12) ratio {wr_off:.2f}~{wr_h:.2f} (<.12), hug vs drag={d_hug:.1f} px (>25), drag vs carry={d_dcarry:.1f} px (>25), hug vs carry width/height {wr_h:.2f} vs {wr_c:.2f} (>0.2 apart), hug vs carry centroid={d_hcarry:.1f}")
    finally:
        p.close(); dt.close_targets(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    # headless: the page itself cycles only enabled walks; all off hugs; volume off blocks the call
    stop_playwright()
    from playwright.sync_api import sync_playwright
    bridge = (ROOT / "desktop" / "app" / "src" / "bridge.js").read_text(encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 900, "height": 600})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto((ROOT / "index.html").as_uri() + "#film")
        js = """s => {
          __mcSettings(s);
          const seen = new Set();
          pet.mode = 'hug'; pet.moving = false; goal.slow = true; pet.dizzy = 9; pet.wake = 9; pet.scroll = 9;
          for (let w = 0; w < 14; w++) {
            pet.x = 300; pet.y = 300; goal.x = 300 + 60 * (w % 2 ? 1 : -1); goal.y = 300;
            for (let i = 0; i < 90; i++) { update(1 / 60); if (pet.moving && pet.walk > .25) seen.add(pet.mode); if (pet.tap < .5) pet.tap = 9; }
            pet.moving = false; pet.walk = 0; pet.vx = pet.vy = 0;
          }
          return [...seen].sort();
        }"""
        all_on = pg.evaluate(js, {"walks": {"drag": True, "carry": True, "hug": True}})
        only_drag = pg.evaluate(js, {"walks": {"drag": True, "carry": False, "hug": False}})
        drag_carry = pg.evaluate(js, {"walks": {"drag": True, "carry": True, "hug": False}})
        all_off = pg.evaluate(js, {"walks": {"drag": False, "carry": False, "hug": False}})
        vol_off = pg.evaluate("""() => { __mcSettings({volume: false}); pet.voice = 9; const r = startSystemVoice(1); return [r, pet.voice < VOICE]; }""")
        vol_on = pg.evaluate("""() => { __mcSettings({volume: true}); pet.voice = 9; pet.dizzy = 9; grab = null; const r = startSystemVoice(1); return [r, pet.voice < VOICE]; }""")
        # click point transform stays exact at every size
        size_ok = []
        for label in ("small", "medium", "large"):
            pg.evaluate("s => { __mcSettings({size: s}); pet.tap = 9; draw(); }", label)
            r = pg.evaluate("""() => { const t = g.getTransform(); const x = t.a * SPOT[0] + t.e, y = t.d * SPOT[1] + t.f;
                return [x, y, (ROOT[0] + SPOT[0]) * DPR, (ROOT[1] + SPOT[1]) * DPR]; }""")
            size_ok.append((label, abs(r[0] - r[2]) < 1e-3 and abs(r[1] - r[3]) < 1e-3))
        b.close()
    good = (all_on == ["carry", "drag", "hug"] and only_drag == ["drag"] and drag_carry == ["carry", "drag"]
            and all_off == ["hug"] and vol_off == [False, False] and vol_on == [True, True]
            and all(v for _, v in size_ok) and not errs)
    ok = ok and good
    log(("PASS" if good else "FAIL") + f" page logic: walks all_on={all_on} drag_only={only_drag} drag+carry={drag_carry} all_off={all_off}; volume off={vol_off} on={vol_on}; click point exact transforms={size_ok}; errors={errs}")
    return ok

PICKER_STUB = r"""
window.__calls = [];
window.__settings = {pointer:'dot', size:'medium', walks:{drag:true,carry:true,hug:true}, volume:true, autostart:false,
  blocked:false, 'when.battery':true, 'when.video':true, 'when.present':true, captures:true, 'captures.note':'',
  'when.typing':false, 'update.auto':true, theme:'light', version:'1.4.0', apps:[],
  character:'punch', punchStyle:'original', jamesLook:[0,0,0,0,0,0,0], spiderLook:[0,0,0,0,0,0,0,0,0],
  jamesSize:'medium', spiderSize:'medium', jamesWalks:{lazy:true,ride:true,gallop:true},
  spiderWalks:{walk:true,upright:true,swing:true}};
window.__TAURI__ = {core:{invoke:(name,args) => {
  window.__calls.push([name, args || null]);
  if (name === 'get_settings') return Promise.resolve(JSON.stringify(window.__settings));
  if (name === 'set_setting') {
    const {key, value} = args, s = window.__settings;
    if (key === 'character') s.character = value;
    else if (key === 'punch.style') s.punchStyle = value;
    else if (key === 'size') s.size = value;
    else if (key === 'size.james') s.jamesSize = value;
    else if (key === 'size.spider') s.spiderSize = value;
    else if (key === 'james.look') s.jamesLook = value.split(',').map(Number);
    else if (key === 'spider.look') s.spiderLook = value.split(',').map(Number);
    else if (key.startsWith('walk.james.')) s.jamesWalks[key.slice(11)] = value === 'true';
    else if (key.startsWith('walk.spider.')) s.spiderWalks[key.slice(12)] = value === 'true';
    else if (key.startsWith('walk.')) s.walks[key.slice(5)] = value === 'true';
    else if (['volume','autostart','captures','update.auto'].includes(key)) s[key] = value === 'true';
    else if (key.startsWith('when.')) s[key] = value === 'true';
    else s[key] = value;
    return Promise.resolve(JSON.stringify(s));
  }
  return Promise.resolve('');
}}};
"""


def check_picker():
    log("== picker: Option 1 layout, per-character size/walks/looks/style save and restore, server updates apply, 1.3.0 migration ==")
    stop_playwright()
    from playwright.sync_api import sync_playwright
    ok = True
    url = (ROOT / "desktop" / "app" / "src" / "settings.html").as_uri()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errs = []

        def page(saved=None):
            pg = b.new_page(viewport={"width": 960, "height": 640})
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script(PICKER_STUB)
            if saved is not None:
                pg.add_init_script("Object.assign(window.__settings, %s);" % json.dumps(saved))
            pg.goto(url); pg.wait_for_timeout(600)
            return pg

        def wait_who(pg, who):
            pg.wait_for_function("who => document.querySelector('main').dataset.who === who && !document.querySelector('main').classList.contains('turning')", arg=who, timeout=9000)
            pg.wait_for_timeout(150)

        def click_walk(pg, value):
            pg.locator('.walk .opts label').filter(has=pg.locator(f'input[value="{value}"]')).click()
            pg.wait_for_timeout(120)

        pg = page()
        base = pg.evaluate("() => ({who:document.querySelector('main').dataset.who, style:document.querySelector('main').dataset.punchStyle, count:document.querySelector('#count').textContent, sizes:[mock.cast.punch.size,mock.cast.james.size,mock.cast.spider.size], giantGeneral:!!document.querySelector('main #volume') || !!document.querySelector('main #autostart')})")
        good = base["who"] == "punch" and base["style"] == "original" and base["count"] == "2 of 3" and base["sizes"] == ["medium", "medium", "medium"] and not base["giantGeneral"]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" initial default: {base}")
        # Punch style: Original -> New (saves punch.style)
        pg.locator('.pics label').filter(has_text="New").click()
        pg.wait_for_function("window.__settings.punchStyle === 'new'")
        good = pg.get_attribute("main", "data-punch-style") == "new" and pg.evaluate("mock.cast.punch.style") == 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Punch New style selected and saved: {pg.evaluate('window.__settings.punchStyle')}")
        # Next stop: Spider Monkey (saves character)
        pg.locator('#next').click(); wait_who(pg, "spider")
        good = pg.evaluate("window.__settings.character") == "spider" and pg.locator("#count").inner_text() == "3 of 3"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Spider Monkey selected: character={pg.evaluate('window.__settings.character')} count={pg.locator('#count').inner_text()}")
        # Spider size is its own: size.spider saves, Punch's size stays medium
        pg.locator('.size .opts label').filter(has=pg.locator("#size-large")).click()
        pg.wait_for_function("window.__settings.spiderSize === 'large'")
        good = pg.evaluate("window.__settings.size === 'medium' && window.__settings.spiderSize === 'large' && mock.cast.spider.size === 'large'")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Spider Large saved to size.spider, Punch size untouched: size={pg.evaluate('window.__settings.size')} spiderSize={pg.evaluate('window.__settings.spiderSize')}")
        # Spider's first walk (value walk) switches off in walk.spider.walk
        click_walk(pg, "walk")
        pg.wait_for_function("window.__settings.spiderWalks.walk === false")
        good = pg.evaluate("window.__settings.spiderWalks.walk === false && window.__settings.walk === undefined")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Spider walk switch saved to walk.spider.walk: {pg.evaluate('window.__settings.spiderWalks')}")
        # Spider Hair choice saves the nine-part array (Hair is part index 7)
        pg.locator('.tabs button', has_text="Hair").click(); pg.wait_for_timeout(150)
        pg.locator('.pics label').nth(2).click()
        pg.wait_for_function("window.__settings.spiderLook[7] === 2")
        good = pg.evaluate("window.__settings.spiderLook.join(',')") == "0,0,0,0,0,0,0,2,0"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Spider Hair pick saved in spider.look: {pg.evaluate('window.__settings.spiderLook')}")
        # Next stop: Pan & James (saves character); James size and walks are separate
        pg.locator('#next').click(); wait_who(pg, "james")
        good = pg.evaluate("window.__settings.character") == "james"
        pg.locator('.size .opts label').filter(has=pg.locator("#size-small")).click()
        pg.wait_for_function("window.__settings.jamesSize === 'small'")
        click_walk(pg, "lazy")
        pg.wait_for_function("window.__settings.jamesWalks.lazy === false")
        good = good and pg.evaluate("window.__settings.size === 'medium' && window.__settings.jamesSize === 'small' && window.__settings.spiderSize === 'large' && window.__settings.jamesWalks.lazy === false")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pan & James selected; own Small and lazy OFF saved: jamesSize={pg.evaluate('window.__settings.jamesSize')} spiderSize={pg.evaluate('window.__settings.spiderSize')} size={pg.evaluate('window.__settings.size')} jamesWalks={pg.evaluate('window.__settings.jamesWalks')}")
        pg.locator('.tabs button', has_text="Hair").click(); pg.wait_for_timeout(150)
        pg.locator('.pics label').nth(2).click()
        pg.wait_for_function("window.__settings.jamesLook[4] === 2")
        good = pg.evaluate("window.__settings.jamesLook.join(',')") == "0,0,0,0,2,0,0"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pan Hair pick saved in james.look: {pg.evaluate('window.__settings.jamesLook')}")
        # Next stop: Punch again, change style to Paper
        pg.locator('#next').click(); wait_who(pg, "punch")
        pg.locator('.pics label').filter(has_text="Paper").click()
        pg.wait_for_function("window.__settings.punchStyle === 'paper'")
        good = pg.evaluate("mock.cast.punch.style") == 2
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Punch Paper style selected: {pg.evaluate('window.__settings.punchStyle')}")
        saved = pg.evaluate("window.__settings")
        calls = pg.evaluate("window.__calls.filter(c => c[0] === 'set_setting').map(c => c[1])")
        keys = [c["key"] for c in calls]
        expected_keys = {"character", "punch.style", "size.spider", "size.james", "walk.spider.walk", "walk.james.lazy", "spider.look", "james.look"}
        good = (saved["character"] == "punch" and saved["punchStyle"] == "paper" and saved["jamesSize"] == "small" and saved["spiderSize"] == "large"
                and saved["size"] == "medium" and saved["jamesLook"][4] == 2 and saved["spiderLook"][7] == 2
                and saved["jamesWalks"] == {"lazy": False, "ride": True, "gallop": True}
                and saved["spiderWalks"] == {"walk": False, "upright": True, "swing": True}
                and "size" not in keys and expected_keys <= set(keys) and all(k.startswith(("character", "punch.", "size.", "walk.", "james.", "spider.")) for k in keys))
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" saved state and calls: keys={sorted(set(keys))} saved={saved}")
        errs_before = len(errs)
        pg.close()
        # Reload with the saved state: active character, style, own sizes, looks and all walk switches restore
        pg = page(saved); pg.wait_for_timeout(400)
        r = pg.evaluate("""() => ({who:document.querySelector('main').dataset.who, style:document.querySelector('main').dataset.punchStyle,
          sizes:[mock.cast.punch.size,mock.cast.james.size,mock.cast.spider.size],
          jHair:james.pick.Hair, sHair:spider.pick.Hair,
          punchWalks:[...document.querySelectorAll('.walk .opts input')].map(b=>b.checked),
          radio:document.querySelector('[name=size]:checked').value, localSize:settings.size,
          calls:window.__calls.filter(c => c[0] === 'set_setting').length})""")
        good = (r["who"] == "punch" and r["style"] == "paper" and r["sizes"] == ["medium", "small", "large"]
                and r["jHair"] == 2 and r["sHair"] == 2 and r["punchWalks"] == [True] * 3
                and r["radio"] == "medium" and r["localSize"] == "medium" and r["calls"] == 0)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" after reload saved choices restore: {r}")
        # A server-side change (another settings window / restart) is applied by the refresh, with no save feedback
        before = r["calls"]
        pg.evaluate("window.__settings.character = 'spider'; window.__settings.spiderSize = 'medium'; window.__settings.spiderWalks.walk = true")
        wait_who(pg, "spider"); pg.wait_for_timeout(1300)
        r2 = pg.evaluate("""() => ({who:document.querySelector('main').dataset.who, sizes:[mock.cast.punch.size,mock.cast.james.size,mock.cast.spider.size],
          sWalk:document.querySelector('.walk .opts input[value=walk]').checked, radio:document.querySelector('[name=size]:checked').value,
          calls:window.__calls.filter(c => c[0] === 'set_setting').length})""")
        good = r2["who"] == "spider" and r2["sizes"] == ["medium", "small", "medium"] and r2["sWalk"] is True and r2["radio"] == "medium" and r2["calls"] == before
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" server change applies and does not save back: {r2}")
        pg.close()
        # Bad/out-of-range saved picker values are clamped/ignored to safe defaults
        bad = dict(saved); bad.update({"character": "bogus", "punchStyle": "bogus", "jamesSize": "huge", "spiderSize": None,
                                       "jamesLook": [99, -1, 0, 0, 0, 0, 0], "spiderLook": [-1, 0],
                                       "jamesWalks": {"lazy": "no"}, "spiderWalks": {}})
        pg = page(bad); pg.wait_for_timeout(300)
        r3 = pg.evaluate("""() => ({who:document.querySelector('main').dataset.who, style:document.querySelector('main').dataset.punchStyle, sizes:[mock.cast.james.size,mock.cast.spider.size,mock.cast.punch.size],
          jPicks:Object.values(james.pick), sPicks:Object.values(spider.pick),
          punchWalks:[...document.querySelectorAll('.walk .opts input')].map(b=>b.checked)})""")
        good = (r3["who"] == "punch" and r3["style"] == "original" and r3["sizes"] == ["medium", "medium", "medium"]
                and r3["jPicks"] == [0] * 7 and r3["sPicks"] == [0] * 9 and r3["punchWalks"] == [True] * 3)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" bad saved picker values fall back safely: {r3}")
        pg.close()
        good = not errs[errs_before:]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" no page errors: {errs}")
        b.close()
    stop_playwright()

    # Real app: 1.3.0 file migrates to Original Punch while keeping every old setting; picker changes persist across restart
    dt.park()
    tmp = tempfile.mkdtemp(prefix="mc-set-")
    path = Path(tmp) / "settings.txt"
    write_settings(path, "pointer=normal\nsize=large\nwalk.drag=1\nwalk.carry=0\nwalk.hug=0\nvolume=0\n"
                          "when.battery=0\nwhen.video=1\nwhen.present=1\nshow.captures=1\nwhen.typing=1\n"
                          "update.auto=0\ntheme=dark\nwelcomed=1\n")
    p = dt.Punch("set-picker-1", env={"MC_SETTINGS": str(path)})
    try:
        time.sleep(3.0)
        stayed, alive = dt.cursor_state(), p.alive()
        hwnd, labels, clicked = open_settings_from_tray(p)
        if not hwnd:
            log("FAIL picker: settings window did not open"); return False
        time.sleep(0.6)
        img = shot_window(hwnd)
        picks = {k: tile_picked(img, hwnd, k)[0] for k in ("ptr-dot", "ptr-normal", "size-small", "size-medium", "size-large", "walk-hug", "walk-drag", "walk-carry")}
        vol_on = switch_on(sheet_shot(hwnd), hwnd, "volume-sw")[0]
        good = (alive and stayed == "normal" and picks == {"ptr-dot": False, "ptr-normal": True, "size-small": False, "size-medium": False,
                "size-large": True, "walk-hug": False, "walk-drag": True, "walk-carry": False} and not vol_on)
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" 1.3.0 file starts as Original Punch with old choices kept: cursor={stayed} picks={picks} volume_on={vol_on}")
        # First save from the picker writes the migrated file (old keys preserved, new defaults for James/Spider)
        click_control(hwnd, "size-small"); time.sleep(0.5)
        after = read_settings(path)
        keep = {"pointer": "normal", "size": "small", "walk.drag": "1", "walk.carry": "0", "walk.hug": "0", "volume": "0",
                "when.battery": "0", "when.video": "1", "when.present": "1", "show.captures": "1", "when.typing": "1",
                "update.auto": "0", "theme": "dark", "welcomed": "1"}
        new_defaults = {"character": "punch", "punch.style": "original", "size.james": "medium", "size.spider": "medium",
                        "james.look": "0,0,0,0,0,0,0", "spider.look": "0,0,0,0,0,0,0,0,0",
                        "walk.james.lazy": "1", "walk.james.ride": "1", "walk.james.gallop": "1",
                        "walk.spider.walk": "1", "walk.spider.upright": "1", "walk.spider.swing": "1"}
        good = all(after.get(k) == v for k, v in {**keep, **new_defaults}.items())
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" migrated file after Picker save: old kept and new defaults written={good} file={after}")
        # Pick Spider and its own Large size and first walk OFF; Punch's old size stays small
        click_control(hwnd, "next"); time.sleep(2.2)
        click_control(hwnd, "size-large"); time.sleep(0.6)
        click_control(hwnd, "walk-hug"); time.sleep(0.6)
        saved = read_settings(path)
        good = (saved.get("character") == "spider" and saved.get("size.spider") == "large" and saved.get("size") == "small"
                and saved.get("walk.spider.walk") == "0" and saved.get("walk.spider.upright") == "1" and saved.get("walk.spider.swing") == "1")
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Spider chosen, own Large and walk OFF saved without touching Punch: character={saved.get('character')} size.spider={saved.get('size.spider')} size={saved.get('size')} walk.spider.walk={saved.get('walk.spider.walk')}")
    finally:
        p.close(); dt.restore_cursors()
    # Restart: still normal pointer, picker opens on Spider with Large selected and its first walk off
    p = dt.Punch("set-picker-2", env={"MC_SETTINGS": str(path)})
    try:
        time.sleep(3.0)
        stayed, alive = dt.cursor_state(), p.alive()
        hwnd, labels, clicked = open_settings_from_tray(p)
        if hwnd:
            time.sleep(0.6)
            img = shot_window(hwnd)
            picks = {k: tile_picked(img, hwnd, k)[0] for k in ("size-small", "size-medium", "size-large")}
            walk_off = not switch_on(img, hwnd, "walk-hug-sw")[0]
            good = alive and stayed == "normal" and picks == {"size-small": False, "size-medium": False, "size-large": True} and walk_off
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" after restart picker restores Spider Large with its first walk off, pointer stays normal: {picks} first_walk_off={walk_off} cursor={stayed}")
        else:
            ok = False; log("FAIL picker: settings window did not open after restart")
    finally:
        p.close(); dt.restore_cursors(); shutil.rmtree(tmp, ignore_errors=True)
    return ok


TESTS = {
    "window": check_window,
    "short": check_short,
    "cursors": check_cursors,
    "blocked": check_blocked,
    "single": check_single,
    "shots": check_shots,
    "pointer": check_pointer,
    "broken": check_broken,
    "size": check_size,
    "clicks": check_clicks,
    "persist": check_persist,
    "volume": check_volume,
    "hotkey": check_hotkey,
    "walks": check_walks,
    "picker": check_picker,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    live = not user32.GetCursorPos(ctypes.byref(original)) or dt.find_window("Monkey Cursor")
    if live:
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
        stop_playwright()
        dt.restore_cursors()
        dt.set_cursor(original.x, original.y)
        log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
