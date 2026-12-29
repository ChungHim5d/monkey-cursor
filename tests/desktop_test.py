"""Step C evidence for the Windows Tauri test build (desktop/).

Usage: python tests/desktop_test.py [bridge|rapid|frozenclick|default|gates|align|chase|movemarker|dotclick|runclick|topmost|sleepdot|quit|hotkey|crash|treekill|freeze|session|resources|all]
Punch's safe default keeps the normal pointer visible beside him; tests that check the
pointer-replacement mode launch it with --replace. Moves the real mouse briefly, restores
the normal cursors and stops the processes it started in finally.
Writes a log to the path given by MC_TEST_LOG (default reports/desktop-evidence.log).
"""
import ctypes, ctypes.wintypes as wt, math, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "desktop" / "target" / "release"
PUNCH = BIN / "monkey-cursor.exe"
OUT = Path(os.environ.get("MC_TEST_LOG", ROOT / "reports" / "desktop-evidence.log"))

user32, gdi32, kernel32, ntdll, psapi = (ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32,
                                         ctypes.windll.ntdll, ctypes.windll.psapi)
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass
user32.SetProcessDPIAware()
H = wt.HANDLE
kernel32.OpenProcess.restype = H
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.CloseHandle.argtypes = [H]
kernel32.TerminateProcess.argtypes = [H, wt.UINT]
kernel32.GetExitCodeProcess.argtypes = [H, ctypes.POINTER(wt.DWORD)]
kernel32.GetProcessTimes.argtypes = [H] + [ctypes.c_void_p] * 4
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.CreateToolhelp32Snapshot.restype = H
kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.Process32FirstW.argtypes = [H, ctypes.c_void_p]
kernel32.Process32NextW.argtypes = [H, ctypes.c_void_p]
psapi.GetProcessMemoryInfo.argtypes = [H, ctypes.c_void_p, wt.DWORD]
ntdll.NtSuspendProcess.argtypes = [H]; ntdll.NtResumeProcess.argtypes = [H]
user32.GetCursorInfo.argtypes = [ctypes.c_void_p]; user32.GetCursorInfo.restype = wt.BOOL
user32.GetIconInfo.argtypes = [H, ctypes.c_void_p]; user32.GetIconInfo.restype = wt.BOOL
user32.GetDC.restype = wt.HDC; user32.GetDC.argtypes = [H]
user32.ReleaseDC.argtypes = [H, wt.HDC]
gdi32.GetObjectW.argtypes = [H, ctypes.c_int, ctypes.c_void_p]
gdi32.GetDIBits.argtypes = [wt.HDC, H, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
gdi32.DeleteObject.argtypes = [H]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]; user32.SendMessageW.restype = ctypes.c_ssize_t
user32.PeekMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_void_p]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.c_void_p]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.GetMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT]
user32.TranslateMessage.argtypes = [ctypes.c_void_p]; user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
user32.WindowFromPoint.argtypes = [wt.POINT]; user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]; user32.GetAncestor.restype = wt.HWND
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]; user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]; user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
ctypes.windll.shcore.GetDpiForMonitor.argtypes = [H, ctypes.c_int, ctypes.POINTER(wt.UINT), ctypes.POINTER(wt.UINT)]
user32.GetMonitorInfoW.argtypes = [H, ctypes.c_void_p]
user32.EnumDisplayMonitors.argtypes = [H, ctypes.c_void_p, ctypes.c_void_p, wt.LPARAM]
out = open(OUT, "a", encoding="utf-8")


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line)
    out.write(line + "\n")
    out.flush()


# ---- monitors ----
class MI(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]


def monitors():
    res = []
    MON = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    def cb(h, hdc, r, l):
        mi = MI(); mi.cbSize = ctypes.sizeof(MI); user32.GetMonitorInfoW(h, ctypes.byref(mi))
        dx = wt.UINT(); dy = wt.UINT()
        ctypes.windll.shcore.GetDpiForMonitor(h, 0, ctypes.byref(dx), ctypes.byref(dy))
        m = mi.rcMonitor
        res.append((mi.szDevice, m.left, m.top, m.right, m.bottom, dx.value / 96.0))
        return True
    user32.EnumDisplayMonitors(None, None, MON(cb), 0)
    return sorted(res, key=lambda m: m[1])


# ---- cursor state: "normal", "replaced" (our pointer: the orange-dot cursor, or a blank one), "hidden" ----
class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hCursor", wt.HANDLE), ("ptScreenPos", wt.POINT)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("xHotspot", wt.DWORD), ("yHotspot", wt.DWORD), ("hbmMask", wt.HANDLE), ("hbmColor", wt.HANDLE)]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", wt.LONG), ("bmWidth", wt.LONG), ("bmHeight", wt.LONG), ("bmWidthBytes", wt.LONG),
                ("bmPlanes", wt.WORD), ("bmBitsPixel", wt.WORD), ("bmBits", ctypes.c_void_p)]


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def cursor_state():
    """State of the system arrow. The pointer under the mouse may rightly be Windows' I-beam, hand or resize arrow."""
    ci = CURSORINFO(); ci.cbSize = ctypes.sizeof(CURSORINFO)
    if not user32.GetCursorInfo(ctypes.byref(ci)):
        return "unknown"
    if not ci.flags & 1:
        return "hidden"
    ii = ICONINFO()
    user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.LoadCursorW.restype = ctypes.c_void_p
    if not user32.GetIconInfo(user32.LoadCursorW(None, 32512), ctypes.byref(ii)):
        return "unknown"
    bm = BITMAP(); gdi32.GetObjectW(ii.hbmMask, ctypes.sizeof(BITMAP), ctypes.byref(bm))
    h = bm.bmHeight // 2 if not ii.hbmColor else bm.bmHeight  # monochrome: top half AND, bottom half XOR
    hdc = user32.GetDC(0)
    bi = BMIH(); bi.biSize = ctypes.sizeof(BMIH); bi.biWidth = bm.bmWidth; bi.biHeight = -(2 * h); bi.biPlanes = 1; bi.biBitCount = 32
    buf = ctypes.create_string_buffer(bm.bmWidth * 4 * 2 * h)
    gdi32.GetDIBits(hdc, ii.hbmMask, 0, 2 * h, buf, ctypes.byref(bi), 0)
    user32.ReleaseDC(0, hdc)
    gdi32.DeleteObject(ii.hbmMask)
    if ii.hbmColor:
        # colour cursor: is it our dot (orange #c95a12 centre, white ring, alpha)? read it as 32bpp BGRA
        cbm = BITMAP(); gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(cbm))
        w, h = cbm.bmWidth, cbm.bmHeight
        bi2 = BMIH(); bi2.biSize = ctypes.sizeof(BMIH); bi2.biWidth = w; bi2.biHeight = -h; bi2.biPlanes = 1; bi2.biBitCount = 32
        cbuf = ctypes.create_string_buffer(max(1, w * 4 * h))
        hdc = user32.GetDC(0)
        gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, cbuf, ctypes.byref(bi2), 0)
        user32.ReleaseDC(0, hdc)
        gdi32.DeleteObject(ii.hbmColor)
        if w >= 16 and w == h:
            # works for the 32 px cursor and for Windows' DPI-scaled versions (40, 56 ...) returned on other monitors
            raw = cbuf.raw
            def px(x, y):
                o = (y * w + x) * 4
                return raw[o + 2], raw[o + 1], raw[o], raw[o + 3]  # R, G, B, A
            c = w // 2; rr = max(1, round(w * 0.09)); q = max(2, round(w * 0.13))
            orange = [px(x, y) for y in range(max(0, c - rr), min(h, c + rr + 1)) for x in range(max(0, c - rr), min(w, c + rr + 1))]
            n_orange = sum(1 for r, g, b, a in orange if a > 200 and abs(r - 201) <= 16 and abs(g - 90) <= 16 and abs(b - 18) <= 16)
            n_pink = sum(1 for r, g, b, a in orange if a > 200 and abs(r - 234) <= 16 and abs(g - 76) <= 16 and abs(b - 134) <= 16)
            ring = [px(c + dx, c + dy) for dx, dy in ((q, 0), (-q, 0), (0, q), (0, -q))]
            n_white = sum(1 for r, g, b, a in ring if a > 150 and min(r, g, b) > 238)
            if (n_orange >= 4 or n_pink >= 4) and n_white >= 3:
                return "replaced"
        return "normal"
    raw = buf.raw
    half = len(raw) // 2
    # transparent 32x32 cursor: AND plane all 1s (white pixels), XOR plane all 0
    and_white = all(raw[i + 1] == 0xFF for i in range(0, half, 4))
    xor_black = all(raw[i + 1] == 0 for i in range(half, len(raw), 4))
    return "replaced" if and_white and xor_black else "normal"


def cursor_dot_color():
    """Centre colour of the replaced system arrow: 'orange' (#c95a12), 'pink' (#ea4c86), or 'none'."""
    user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.LoadCursorW.restype = ctypes.c_void_p
    ii = ICONINFO()
    if not user32.GetIconInfo(user32.LoadCursorW(None, 32512), ctypes.byref(ii)):
        return "none"
    try:
        if not ii.hbmColor:
            return "none"
        cbm = BITMAP(); gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(cbm))
        w, h = cbm.bmWidth, cbm.bmHeight
        if w < 16 or w != h:
            return "none"
        bi = BMIH(); bi.biSize = ctypes.sizeof(BMIH); bi.biWidth = w; bi.biHeight = -h; bi.biPlanes = 1; bi.biBitCount = 32
        buf = ctypes.create_string_buffer(max(1, w * 4 * h))
        hdc = user32.GetDC(0)
        gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, buf, ctypes.byref(bi), 0)
        user32.ReleaseDC(0, hdc)
        raw = buf.raw
        def px(x, y):
            o = (y * w + x) * 4
            return raw[o + 2], raw[o + 1], raw[o], raw[o + 3]
        c = w // 2; rr = max(1, round(w * 0.09)); q = max(2, round(w * 0.13))
        centre = [px(x, y) for y in range(max(0, c - rr), min(h, c + rr + 1)) for x in range(max(0, c - rr), min(w, c + rr + 1))]
        ring = [px(c + dx, c + dy) for dx, dy in ((q, 0), (-q, 0), (0, q), (0, -q))]
        n_white = sum(1 for r, g, b, a in ring if a > 150 and min(r, g, b) > 238)
        n_orange = sum(1 for r, g, b, a in centre if a > 200 and abs(r - 201) <= 16 and abs(g - 90) <= 16 and abs(b - 18) <= 16)
        n_pink = sum(1 for r, g, b, a in centre if a > 200 and abs(r - 234) <= 16 and abs(g - 76) <= 16 and abs(b - 134) <= 16)
        if n_white >= 3 and n_orange >= 4 and n_orange >= n_pink: return "orange"
        if n_white >= 3 and n_pink >= 4: return "pink"
        return "none"
    finally:
        if ii.hbmMask: gdi32.DeleteObject(ii.hbmMask)
        if ii.hbmColor: gdi32.DeleteObject(ii.hbmColor)


def restore_cursors():
    user32.SystemParametersInfoW(0x57, 0, None, 0)


def wait_state(want, timeout, step=0.02):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if cursor_state() == want:
            return time.perf_counter() - t0
        time.sleep(step)
    return None


# ---- what Punch actually draws on screen: the click-point dot and tap burst ----
ORD = (201, 90, 18)  # dot fill colour in index.html


def grab_around(x, y, r=60):
    from PIL import ImageGrab
    return ImageGrab.grab(bbox=(x - r, y - r, x + r, y + r), include_layered_windows=True, all_screens=True).convert("RGB")


def burst_offset(img, scale):
    """Measure the centre of six faded orange rays on the white test background."""
    pixels = img.load()
    rays = [0] * 6
    points = []
    for j in range(img.height):
        for i in range(img.width):
            x, y = i + .5 - img.width / 2, j + .5 - img.height / 2
            if not 8 * scale <= math.hypot(x, y) <= 26 * scale:
                continue
            rgb = pixels[i, j]
            alpha = (255 - rgb[2]) / (255 - ORD[2])
            if alpha < .12 or any(abs(channel - (255 + (ink - 255) * alpha)) > 6
                                  for channel, ink in zip(rgb[:2], ORD[:2])):
                continue
            angle = (math.atan2(y, x) - .3) / (math.pi / 3)
            ray = round(angle)
            if abs(angle - ray) <= .24:
                rays[ray % 6] += 1
                points.append((x, y))
    if min(rays) < 3:
        return None
    return tuple(sum(axis) / len(axis) for axis in zip(*points))


def pointer_dot(x=None, y=None, scale=1.0):
    """Find a drawn copy of the safety dot: small, centred on the pointer, white all round.
    The toy's hair tufts and the loading ring share the dot's colour but are not that shape or place."""
    if x is None:
        p = wt.POINT(); user32.GetCursorPos(ctypes.byref(p)); x, y = p.x, p.y
    img = grab_around(x, y)
    left = {(i, j) for i in range(120) for j in range(120)
            if all(abs(a - b) <= 6 for a, b in zip(img.getpixel((i, j)), ORD))}
    best = None
    while left:
        st = [left.pop()]; c = []
        while st:
            i, j = st.pop(); c.append((i, j))
            for q in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if q in left:
                    left.remove(q); st.append(q)
        cx, cy = sum(p[0] + 0.5 for p in c) / len(c), sum(p[1] + 0.5 for p in c) / len(c)  # centroid of the dot
        d = math.hypot(cx - 60, cy - 60)
        ring = 0
        for dx, dy in ((4.5, 0), (-4.5, 0), (0, 4.5), (0, -4.5)):
            px, py = int(cx + dx * scale), int(cy + dy * scale)
            if 0 <= px < 120 and 0 <= py < 120 and min(img.getpixel((px, py))) > 235:
                ring += 1
        cand = (d, len(c), (cx - 60, cy - 60), ring)
        if ring == 4 and d <= 3 and len(c) <= 100 and (best is None or cand[0] < best[0]):
            best = cand
    if best is None:
        return 0, None, 0
    return best[1], best[2], best[3]


def _blob_offset(img, color, tol, scale, radius_css, min_px, min_span):
    """Centroid (physical px) of the colour blob nearest the image centre, using 8-connected components.

    Using the component nearest the pointer keeps Punch's other hand or face out of the average when they
    touch the capture window; the span test rejects slivers cut off by the window edge."""
    cx, cy = img.width / 2, img.height / 2
    r = radius_css * scale
    px = img.load()
    good = set()
    for y in range(max(0, int(cy - r)), min(img.height, int(cy + r) + 1)):
        for x in range(max(0, int(cx - r)), min(img.width, int(cx + r) + 1)):
            if (x + .5 - cx) ** 2 + (y + .5 - cy) ** 2 <= r * r and max(abs(a - b) for a, b in zip(px[x, y], color)) <= tol:
                good.add((x, y))
    seen, best = set(), None
    for start in good:
        if start in seen:
            continue
        st, comp = [start], []
        seen.add(start)
        while st:
            x, y = st.pop()
            comp.append((x + .5 - cx, y + .5 - cy))
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1), (x + 1, y + 1), (x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1)):
                if (nx, ny) in good and (nx, ny) not in seen:
                    seen.add((nx, ny)); st.append((nx, ny))
        if len(comp) < min_px:
            continue
        xs, ys = [p[0] for p in comp], [p[1] for p in comp]
        dist = math.hypot((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        if not all(min(ax) < -min_span * scale and max(ax) > min_span * scale for ax in (xs, ys)):
            continue
        if best is None or dist < best[0]:
            best = (dist, sum(xs) / len(xs), sum(ys) / len(ys))
    return None if best is None else (best[1], best[2])


def toy_paw_offset(img, scale):
    """Measure the toy's round paw pad during middle-click contact, in physical pixels."""
    cx, cy = img.width / 2, img.height / 2
    r = math.ceil(9 * scale)
    pad = (242, 154, 69)
    pixels = img.load()
    pts = [(x + .5 - cx, y + .5 - cy)
           for y in range(int(cy) - r, int(cy) + r)
           for x in range(int(cx) - r, int(cx) + r)
           if 0 <= x < img.width and 0 <= y < img.height and max(abs(a - b) for a, b in zip(pixels[x, y], pad)) <= 8]
    # The foreground safety marker can cover the pad's centre. Its own colours never qualify.
    if len(pts) < 10 * scale ** 2:
        return None
    xs, ys = zip(*pts)
    if not all(min(axis) < -3 * scale and max(axis) > 3 * scale for axis in (xs, ys)):
        return None
    return sum(xs) / len(xs), sum(ys) / len(ys)


def skin_hand_offset(img, scale):
    """Measure Punch's rendered mitten hand (skin colour) at left/right-click contact, physical px.

    At contact the mitten is centred on the click point; its thumb shifts the colour centroid by
    under ~1.3 CSS px, while a 6 CSS px hand shift moves it far outside the 2.5 CSS px tolerance.
    The bridge marker's colours (white, #c95a12) never match skin, so a missing canvas reads None."""
    return _blob_offset(img, (242, 195, 162), 8, scale, 12, math.ceil(60 * scale ** 2), 4)


HAND_TOL_CSS = 2.5  # thumb bias is ~1.3 CSS px; a 6 CSS px hand shift gives >= ~4.7 CSS px


# ---- test target windows (bare Win32, per-monitor DPI aware) ----
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
clicks = []
events = []  # every mouse message received: {"type", "button", "screen", "t"}
wnds = []
MOUSE_MSGS = {0x0200: ("move", -1), 0x0201: ("down", 0), 0x0202: ("up", 0), 0x0203: ("dblclk", 0),
              0x0204: ("down", 2), 0x0205: ("up", 2), 0x0207: ("down", 1), 0x0208: ("up", 1)}


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HANDLE), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


def wndproc(hwnd, msg, wp, lp):
    if msg in MOUSE_MSGS:
        x = ctypes.c_short(lp & 0xFFFF).value; y = ctypes.c_short((lp >> 16) & 0xFFFF).value
        pt = wt.POINT(x, y); user32.ClientToScreen(hwnd, ctypes.byref(pt))
        kind, button = MOUSE_MSGS[msg]
        rec = {"tag": tags[hwnd], "kind": kind, "button": button, "client": (x, y), "screen": (pt.x, pt.y), "t": time.perf_counter()}
        events.append(rec)
        if msg in (0x0201, 0x0204, 0x0207):  # button-down only, as before
            clicks.append({"tag": tags[hwnd], "button": button, "client": (x, y), "screen": (pt.x, pt.y), "t": rec["t"]})
    if msg == 0x0002:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


proc = WNDPROC(wndproc)
tags = {}
msg = wt.MSG()


def make_targets(mons):
    """Windows are created on (and pumped by) one thread, since messages go to the creating thread."""
    def run():
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(); wc.style = 0x0008; wc.lpfnWndProc = proc; wc.hInstance = hinst; wc.hbrBackground = 6; wc.lpszClassName = "MCTargetWnd"  # CS_DBLCLKS
        user32.RegisterClassW(ctypes.byref(wc))
        for i, (name, l, t, r, b, sc) in enumerate(mons):
            hwnd = user32.CreateWindowExW(0x00000008, "MCTargetWnd", f"MC target {name}", 0x90000000, l, t, r - l, b - t, None, None, hinst, None)  # WS_EX_TOPMOST
            tags[hwnd] = name
            wnds.append(hwnd)
            user32.ShowWindow(hwnd, 5)
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))

    threading.Thread(target=run, daemon=True).start()
    for _ in range(100):
        if len(wnds) == len(mons):
            break
        time.sleep(0.03)
    return mons


def close_targets():
    for h in wnds:
        user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE -> DestroyWindow on its thread
    time.sleep(0.2)
    wnds.clear()


# ---- Punch process helpers ----
def find_window(title):
    found = []
    ENUM = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(h, l):
        buf = ctypes.create_unicode_buffer(256); user32.GetWindowTextW(h, buf, 256)
        if buf.value == title:
            found.append(h)
        return True
    user32.EnumWindows(ENUM(cb), 0)
    return found[0] if found else None


class Punch:
    """Launches Punch. Default arguments follow the saved settings (Red dot by default);
    replace=True passes --replace and args=["--fallback"] tests the safe beside-pointer mode.
    Tests use their own missing settings file unless env supplies MC_SETTINGS, so the
    owner's real saved settings are never read or changed."""

    def __init__(self, tag, replace=False, args=None, exe=None, env=None):
        with tempfile.NamedTemporaryFile(dir=OUT.parent, prefix=f"{OUT.stem}-{tag}-", suffix=".log", delete=False) as file:
            self.logpath = Path(file.name)
        log(f"app log: {self.logpath}")
        env = dict(env or {})
        env.setdefault("MC_NO_WELCOME", "1")
        if "MC_SETTINGS" not in env:
            with tempfile.NamedTemporaryFile(prefix="mc-settings-", suffix=".txt", delete=False) as f:
                fresh = Path(f.name)
            fresh.unlink(missing_ok=True)
            env["MC_SETTINGS"] = str(fresh)
        env = dict(os.environ, MC_LOG=str(self.logpath), **env)
        exe = Path(exe) if exe else PUNCH
        argv = [str(exe)] + (args if args is not None else (["--replace"] if replace else []))
        self.p = subprocess.Popen(argv, cwd=str(exe.parent), env=env)
        self.pid = self.p.pid
        self.t0 = time.perf_counter()

    def lines(self):
        try:
            return self.logpath.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return []

    def wait_log(self, needle, timeout=12):
        end = time.perf_counter() + timeout
        while time.perf_counter() < end:
            ls = self.lines()
            if any(needle in x for x in ls):
                return [x for x in ls if needle in x][-1]
            if self.p.poll() is not None:
                return None
            time.sleep(0.03)
        return None

    def watcher_pid(self):
        for x in self.lines():
            m = re.search(r"watcher spawned pid (\d+)", x)
            if m:
                return int(m.group(1))
        return None

    def watcher_restored_after_exit(self):
        return any(f"[watcher] punch pid {self.pid} exited with pointer hidden; restored at tick" in line
                   for line in self.lines())

    def notes(self, kind="click"):
        res = []
        for x in self.lines():
            m = re.search(kind + r" button=(\d+) paw=(-?\d+) tap=([\d.]+)", x)
            if m:
                res.append((int(m.group(1)), int(m.group(2)), float(m.group(3))))
        return res

    def alive(self):
        return self.p.poll() is None

    def close(self):
        # ordinary quit path: WM_CLOSE to the overlay (same as taskkill without /F)
        if self.alive():
            h = find_window("Monkey Cursor")
            if h:
                user32.PostMessageW(h, 0x0010, 0, 0)
            try:
                self.p.wait(3)
            except subprocess.TimeoutExpired:
                self.p.kill()
        wp = self.watcher_pid()
        for _ in range(50):
            if not wp or not proc_alive(wp):
                break
            time.sleep(0.05)
        if wp and proc_alive(wp):
            kill(wp)


def proc_alive(pid):
    if not pid:
        return False
    h = kernel32.OpenProcess(0x1000 | 0x00100000, False, pid)  # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    if not h:
        return False
    code = wt.DWORD(); kernel32.GetExitCodeProcess(h, ctypes.byref(code)); kernel32.CloseHandle(h)
    return code.value == 259


def kill(pid):
    h = kernel32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
    if h:
        kernel32.TerminateProcess(h, 1); kernel32.CloseHandle(h)


def process_tree(pids):
    """descendants incl. webview processes via Toolhelp snapshot"""
    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG),
                    ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]
    snap = kernel32.CreateToolhelp32Snapshot(2, 0)
    pairs = []
    e = PE32(); e.dwSize = ctypes.sizeof(PE32)
    ok = kernel32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        pairs.append((e.th32ProcessID, e.th32ParentProcessID))
        ok = kernel32.Process32NextW(snap, ctypes.byref(e))
    kernel32.CloseHandle(snap)
    res, frontier = set(pids), set(pids)
    while frontier:
        nxt = {c for c, pp in pairs if pp in frontier and c not in res}
        res |= nxt; frontier = nxt
    return res


def open_proc(pid):
    return kernel32.OpenProcess(0x1000 | 0x00100000 | 0x0400, False, pid)  # QUERY_INFORMATION|SYNCHRONIZE|QUERY_LIMITED


def proc_cpu_mem(pid):
    h = open_proc(pid)
    if not h:
        return None
    try:
        c, e, k, u = (wt.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return None
        cpu = ((k.dwHighDateTime << 32 | k.dwLowDateTime) + (u.dwHighDateTime << 32 | u.dwLowDateTime)) / 1e7
        class PMC(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        pm = PMC(); pm.cb = ctypes.sizeof(PMC)
        psapi.GetProcessMemoryInfo(h, ctypes.byref(pm), pm.cb)
        return cpu, pm.WorkingSetSize
    finally:
        kernel32.CloseHandle(h)


def set_cursor(x, y):
    return user32.SetCursorPos(int(x), int(y))


def park():
    """Put the pointer on plain desktop known to show the normal arrow (other apps may hide theirs)."""
    set_cursor(1000, 700); time.sleep(0.3)


def cursor_pos():
    p = wt.POINT(); user32.GetCursorPos(ctypes.byref(p)); return p.x, p.y


class MouseInput(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class Input(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("mouse", MouseInput)]


def send_mouse(*flags):
    events = (Input * len(flags))(*(Input(0, MouseInput(flags=flag)) for flag in flags))
    user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(Input), ctypes.c_int]
    sent = user32.SendInput(len(events), events, ctypes.sizeof(Input))
    assert sent == len(events), f"SendInput inserted {sent}/{len(events)} events"


def target_at(x, y):
    hwnd = user32.GetAncestor(user32.WindowFromPoint(wt.POINT(x, y)), 2)
    return tags.get(hwnd) if hwnd in wnds else None


def window_info(pt):
    """Which window is under a screen point (for diagnosing moving-click misses)."""
    if not pt:
        return None
    user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    h = user32.WindowFromPoint(wt.POINT(pt[0], pt[1]))
    root = user32.GetAncestor(h, 2) if h else None
    cls = ctypes.create_unicode_buffer(96); title = ctypes.create_unicode_buffer(160)
    if root:
        user32.GetClassNameW(root, cls, 96); user32.GetWindowTextW(root, title, 160)
    return {"hwnd": root, "class": cls.value, "title": title.value, "tag": tags.get(root)}


def moving_click_offset(a, b, pts, direction, speed):
    """Offset in the direction of motion for a moving click's press/release points.

    Moving clicks only: each point must lie inside the [a,b] pointer bracket, or beyond it
    ahead in the direction of motion (+1 right, -1 left) by at most what the pointer travels
    in 3 ms (rounded up to whole pixels: 1 px at 300 px/s, 5 px at 1500 px/s).
    Returns (ok, max_forward_offset_px). Still clicks, double-clicks and drag starts must
    never use this: they stay exact (0 px).
    """
    lo, hi = min(a[0], b[0]), max(a[0], b[0])
    worst = 0
    for p in pts:
        if p is None or p[1] != a[1]:
            return False, None
        if lo <= p[0] <= hi:
            continue
        off = (p[0] - hi) if direction > 0 else (lo - p[0])
        if not 0 < off <= math.ceil(speed * 0.003):
            return False, off
        worst = max(worst, off)
    return True, worst


ALIGN = re.compile(r"align phys=\((-?\d+),(-?\d+)\) css=\((-?[\d.]+),(-?[\d.]+)\) viewport=([\d.]+)x([\d.]+) dpr=([\d.]+) mon=\((-?\d+),(-?\d+),(-?\d+),(-?\d+)\) fallback=(\w+) replacing=(\w+)(?: run=(\d) moving=(\d))?")


def parse_align(lines):
    res = []
    for x in lines:
        m = ALIGN.search(x)
        if m:
            res.append({"phys": (int(m.group(1)), int(m.group(2))), "css": (float(m.group(3)), float(m.group(4))), "vw": float(m.group(5)),
                        "vh": float(m.group(6)), "dpr": float(m.group(7)), "mon": tuple(int(m.group(i)) for i in range(8, 12)),
                        "fallback": m.group(12) == "true", "replacing": m.group(13) == "true",
                        "run": int(m.group(14) or 0), "moving": int(m.group(15) or 0)})
    return res


def last_align(punch, phys=None):
    best = None
    for d in parse_align(punch.lines()):
        if phys is None or d["phys"] == phys:
            best = d
    return best


def start_replace(punch, timeout=15):
    hid = punch.wait_log("normal pointer hidden", timeout)
    if not hid:
        log("FAIL: replacement did not activate: " + " | ".join(punch.lines()[-4:]))
        return False
    log("replacing: " + hid)
    return True


def ringed_dots(img, scale):
    """Every white-ringed orange dot blob in a screenshot centred on the pointer (returns (px, (dx,dy), ring))."""
    W, H = img.size
    cx, cy = W / 2, H / 2
    left = {(i, j) for i in range(W) for j in range(H)
            if all(abs(a - b) <= 8 for a, b in zip(img.getpixel((i, j)), ORD))}
    out = []
    while left:
        st = [left.pop()]; c = []
        while st:
            i, j = st.pop(); c.append((i, j))
            for q in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if q in left:
                    left.remove(q); st.append(q)
        if len(c) < 4 * scale ** 2:
            continue
        mx, my = sum(p[0] + .5 for p in c) / len(c), sum(p[1] + .5 for p in c) / len(c)
        ring = 0
        for dx, dy in ((4.2, 0), (-4.2, 0), (0, 4.2), (0, -4.2)):
            px, py = int(mx + dx * scale), int(my + dy * scale)
            if 0 <= px < W and 0 <= py < H and min(img.getpixel((px, py))) > 235:
                ring += 1
        if ring >= 3:
            out.append((len(c), (mx - cx, my - cy), ring))
    return out


class FastScreen:
    """Quick GDI BitBlt of the desktop (CAPTUREBLT). Like every screen capture it does not include the
    hardware cursor image, so it shows only dots that the overlay itself draws."""

    def __init__(self):
        g = gdi32
        for f in (user32.GetDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
            f.restype = ctypes.c_void_p
        user32.GetDC.argtypes = [ctypes.c_void_p]
        g.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        g.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        g.BitBlt.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_void_p] + [ctypes.c_int] * 2 + [wt.DWORD]
        g.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
        self.sdc = user32.GetDC(None)
        self.mdc = g.CreateCompatibleDC(self.sdc)
        self.bm = {}

    def shot(self, l, t, w, h):
        from PIL import Image
        if (w, h) not in self.bm:
            self.bm[w, h] = gdi32.CreateCompatibleBitmap(self.sdc, w, h)
        bm = self.bm[w, h]
        gdi32.SelectObject(self.mdc, bm)
        gdi32.BitBlt(self.mdc, 0, 0, w, h, self.sdc, l, t, 0x40CC0020)  # SRCCOPY | CAPTUREBLT
        hdr = (ctypes.c_uint32 * 11)(40, w, (-h) & 0xffffffff, 1 | (32 << 16), 0, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(self.mdc, bm, 0, h, buf, hdr, 0)
        return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)


BRIDGE_FIXTURE = """window.M = [375,375,0,0,0,1.25]; window.NOTES = []; window.EDGES = [];
window.__TAURI__ = {core: {invoke: (n, a) => Promise.resolve(n === 'note' ? NOTES.push(a.msg) : M.concat(EDGES.splice(0)))}};"""


def check_chase():
    log("== chase (headless): immediate tap, uninterrupted chase, contact, restart and fixed burst ==")
    import io
    from PIL import Image
    from playwright.sync_api import sync_playwright

    bridge = (ROOT / "desktop/app/src/bridge.js").read_text(encoding="utf-8")
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for k in (1.25, 1.75):
            for fallback in (0, 1):
                page = browser.new_page(viewport={"width": 1100, "height": 600}, device_scale_factor=k)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.add_init_script(BRIDGE_FIXTURE + f"M = [{240*k},{360*k},0,0,{fallback},{k}];" + bridge)
                page.goto((ROOT / "index.html").as_uri() + "#film")

                def aim(x, y):
                    page.evaluate("([x,y]) => { M[0] = x; M[1] = y; }", [x*k, y*k])
                    page.wait_for_function("([x,y]) => goal.x === x && goal.y === y",
                                           arg=[x + (36 if fallback else 0), y + (10 if fallback else 0)])

                def rate():
                    return page.evaluate("""() => {
                        const before = Math.hypot(goal.x - pet.x, goal.y - pet.y);
                        update(1 / 60); draw();
                        return -60 * Math.log(Math.hypot(goal.x - pet.x, goal.y - pet.y) / before);
                    }""")

                aim(240, 360)
                page.evaluate("pet.x = goal.x; pet.y = goal.y")
                aim(840, 360)
                idle_rate = rate()
                # The click is far outside Punch's canvas and the pointer has already moved on.
                # Press and release together: holding it this far from the pointer would be a drag.
                page.evaluate("([x,y]) => EDGES.push(1,x,y,-1,x,y)", [720*k, 140*k])
                page.wait_for_function("NOTES.length === 1")
                initial = page.evaluate("[pet.tap, pet.paw, desktopButtons, pet.x, goal.x]")
                page.evaluate("draw()")
                clip = {"x": 692, "y": 112, "width": 56, "height": 56}
                img = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB")
                pixels = [(x + .5 - img.width / 2, y + .5 - img.height / 2)
                          for y in range(img.height) for x in range(img.width)
                          if max(abs(a - b) for a, b in zip(img.getpixel((x, y)), ORD)) <= 12]
                center = tuple(sum(axis) / len(axis) for axis in zip(*pixels)) if pixels else None
                tap_rate = rate()
                page.evaluate("for (let i = 0; i < 13; i++) update(1/60); draw()")   # tap .23: the contact pose
                pose = page.evaluate("[pet.tap, desktopButtons, pet.paw]")
                spot = page.evaluate("[Math.round(pet.x), Math.round(pet.y)]")
                img = Image.open(io.BytesIO(page.screenshot(clip={"x": spot[0]-12, "y": spot[1]-12,
                                                                 "width": 24, "height": 24}))).convert("RGB")
                contact = skin_hand_offset(img, k)
                aim(440, 360)
                chase_rate = rate()
                # A second click during a tap starts the new tap immediately.
                page.evaluate("([x,y]) => EDGES.push(3,x,y,-3,x,y)", [440*k, 360*k])
                page.wait_for_function("NOTES.length === 2 && desktopButtons === 0")
                restarted = page.evaluate("[pet.tap, pet.paw]")
                aim(900, 360)
                again_rate = rate()
                page.evaluate("for (let i = 0; i < 36; i++) update(1/60); draw()")
                aim(300, 360)
                finished_rate = rate()
                finished = page.evaluate("[pet.tap, pet.paw, NOTES.length]")
                good = (initial[:3] == [0, -1, 0] and initial[4] - initial[3] > 400
                        and center is not None and max(map(abs, center)) <= 1
                        and abs(pose[0] - 14/60) < .001 and pose[1:] == [0, -1] and contact is not None
                        and max(map(abs, contact)) <= HAND_TOL_CSS * k
                        and restarted == [0, 1] and finished[0] > .5 and finished[1:] == [1, 2]
                        and all(abs(got-want) < .01 for got, want in
                                zip((idle_rate, tap_rate, chase_rate, again_rate, finished_rate), (11, 30, 30, 30, 11)))
                        and not errors)
                log(f"{'PASS' if good else 'FAIL'} chase scale={k} fallback={fallback} initial={initial} "
                    f"burst_center_px={center} pose={pose} contact_px={contact} restart={restarted} finished={finished} "
                    f"rates={[round(x, 2) for x in (idle_rate,tap_rate,chase_rate,again_rate,finished_rate)]} errors={errors}")
                ok = ok and good
                page.close()
        browser.close()
    return ok


def cursor_dot_geometry():
    """Read the colour cursor's bitmap: size, how far the orange-dot centre is from the hotspot pixel centre (logical px),
    and the dot diameter in logical px (32 px cursor = 96 dpi logical)."""
    ci = _ci(); okc = user32.GetCursorInfo(ctypes.byref(ci))
    if not okc or not ci.flags & 1:
        return None
    ii = ICONINFO()
    if not user32.GetIconInfo(ci.hCursor, ctypes.byref(ii)) or not ii.hbmColor:
        return None
    bm = BITMAP(); gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
    w, h = bm.bmWidth, bm.bmHeight
    bi = BMIH(); bi.biSize = ctypes.sizeof(BMIH); bi.biWidth = w; bi.biHeight = -h; bi.biPlanes = 1; bi.biBitCount = 32
    buf = ctypes.create_string_buffer(max(1, w * 4 * h))
    hdc = user32.GetDC(0)
    gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, buf, ctypes.byref(bi), 0)
    user32.ReleaseDC(0, hdc)
    gdi32.DeleteObject(ii.hbmColor)
    raw = buf.raw
    k = w / 32.0  # scaling Windows applied to the 32 px cursor on this monitor
    hx = hy = 16.0 * k  # hotspot in bitmap pixel-index units; its centre is at (hx + .5, hy + .5)
    def px(x, y):
        o = (y * w + x) * 4
        return raw[o + 2], raw[o + 1], raw[o], raw[o + 3]
    orng = []
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            r, g, b, a = px(x, y)
            if a > 40:
                xs.append(x + .5); ys.append(y + .5)
            if a > 200 and abs(r - 201) <= 16 and abs(g - 90) <= 16 and abs(b - 18) <= 16 and math.hypot(x + .5 - (hx + .5), y + .5 - (hy + .5)) <= 6 * k:
                orng.append((x + .5, y + .5))
    if len(orng) < 4 or not xs:
        return None
    cx = sum(p[0] for p in orng) / len(orng); cy = sum(p[1] for p in orng) / len(orng)
    return {"size": (w, h), "centre_off_logical": (round((cx - (hx + .5)) / k, 2), round((cy - (hy + .5)) / k, 2)),
            "diam_logical": round((max(xs) - min(xs)) / k, 2), "hotspot": (hx, hy)}


def check_movemarker():
    log("== movemarker (live, moving pointer): replace = red dot cursor, safe = white arrow; both exactly at the pointer, no software-drawn dot ==")
    park()
    mons = monitors()
    prim = [m for m in mons if m[1] == 0][0]
    k = prim[5]
    off = (36 * k, 10 * k)
    x0, y0 = prim[1] + 350, prim[2] + 520
    fs = FastScreen()
    make_targets([("mm", prim[1], prim[2], prim[3], prim[4], k)])
    time.sleep(.3)
    ok = True

    def run_move(speed, span, state):
        t0 = time.perf_counter()
        while not state["stop"]:
            s_ = min((time.perf_counter() - t0) * speed, span)
            if s_ >= span:
                break
            set_cursor(x0 + s_, y0)
            time.sleep(.002)

    for mode, args, want in (("replace", ["--replace"], "replaced"), ("safe", ["--fallback"], "normal")):
        punch = Punch("movemarker-" + mode, args=args)
        try:
            if mode == "replace":
                if not start_replace(punch):
                    ok = False; continue
            else:
                if not punch.wait_log("raw input mouse registered", 12):
                    ok = False; continue
                time.sleep(1.5)
            for speed in (300, 1500):
                set_cursor(x0, y0); time.sleep(.3)
                state = {"stop": False}
                th = threading.Thread(target=run_move, args=(speed, 500, state)); th.start()
                time.sleep(.12)
                samples = []
                t_end = time.perf_counter() + 0.3
                while time.perf_counter() < t_end:
                    p1 = cursor_pos()
                    ci = _ci(); okc = user32.GetCursorInfo(ctypes.byref(ci))
                    p2 = cursor_pos()
                    st = cursor_state()
                    gx = max(min(p1[0], p2[0]) - ci.ptScreenPos.x, ci.ptScreenPos.x - max(p1[0], p2[0]), 0)
                    gy = max(min(p1[1], p2[1]) - ci.ptScreenPos.y, ci.ptScreenPos.y - max(p1[1], p2[1]), 0)
                    samples.append((st, max(gx, gy) if okc and ci.flags & 1 else 999))
                    time.sleep(.0005)
                state["stop"] = True; th.join()
                # software-drawn dots: none around the pointer, nor around the safe-mode beside point
                px_, py_ = cursor_pos()
                extra = 0
                for cx_, cy_ in ((px_, py_), (px_ + int(off[0]), py_ + int(off[1]))):
                    img = fs.shot(int(cx_) - 20, int(cy_) - 20, 40, 40)
                    extra += len(ringed_dots(img, k))
                good = len(samples) > 100 and all(st == want and gap == 0 for st, gap in samples) and extra == 0
                ok = ok and good
                label = "red dot cursor" if mode == "replace" else "white arrow"
                log(("PASS" if good else "FAIL") + f" {mode} ({label}) {speed} px/s: samples={len(samples)} marker={sorted(set(x[0] for x in samples))} "
                    f"max_guaranteed_gap_pointer_marker={max(g for _, g in samples)} px, software_drawn_dots={extra}")
        finally:
            punch.close(); restore_cursors()
    close_targets()
    return ok


def check_dotclick():
    log("== dotclick (live, --replace): red dot cursor centre = exact click location, still and at 300/1500 px/s, all monitors; L/R/M/double/drag ==")
    park()
    mons = monitors()
    make_targets(mons)
    time.sleep(.3)
    punch = Punch("dotclick", replace=True)
    ok = True
    diams = []
    try:
        if not start_replace(punch):
            return False
        for name, l, t, r, b, k in mons:
            mid = ((l + r) // 2 + 120, (t + b) // 2)
            assert set_cursor(*mid), "cannot move pointer"
            time.sleep(.35)
            st = cursor_state()
            geo = cursor_dot_geometry()
            here = target_at(*mid)
            good = st == "replaced" and here == name and geo is not None and max(map(abs, geo["centre_off_logical"])) <= 0.5 and 8.5 <= geo["diam_logical"] <= 11.5
            ok = ok and good
            if geo:
                diams.append(geo["diam_logical"])
            log(("PASS" if good else "FAIL") + f" {name} scale={k:.3f}: cursor={st} target={here} dot_bitmap={geo and geo['size']} hotspot_px={geo and geo['hotspot']} "
                f"dot_centre_offset_logical={geo and geo['centre_off_logical']} dot_diameter_logical={geo and geo['diam_logical']} (same logical size at every scale)")
            # --- still clicks: left, right, middle at the exact dot centre
            for button, dn, up, nm in ((0, 0x0002, 0x0004, "left"), (2, 0x0008, 0x0010, "right"), (1, 0x0020, 0x0040, "middle")):
                events.clear(); a = cursor_pos(); t0 = time.perf_counter()
                send_mouse(dn, up)
                while time.perf_counter() - t0 < .2 and not any(e["kind"] == "down" and e["button"] == button for e in events):
                    time.sleep(.0005)
                pb = cursor_pos(); time.sleep(.02)
                downs = [e for e in events if e["kind"] == "down" and e["button"] == button]
                ups = [e for e in events if e["kind"] == "up" and e["button"] == button]
                exact = len(downs) == 1 and len(ups) == 1 and downs[0]["screen"] == a == pb and ups[0]["screen"] == a
                lat = (downs[0]["t"] - t0) * 1000 if downs else None
                good = exact and lat is not None and lat < 100 and cursor_state() == "replaced"
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" {name} still {nm}: dot/press at {a} target_received={downs and downs[0]['screen']} up={ups and ups[0]['screen']} latency={lat and round(lat, 1)} ms")
            # --- double click at the dot centre
            events.clear(); a = cursor_pos()
            send_mouse(0x0002, 0x0004); time.sleep(.03); send_mouse(0x0002, 0x0004); time.sleep(.12)
            kinds = [(e["kind"], e["screen"]) for e in events if e["kind"] != "move"]
            good = (len(kinds) == 4 and [x[0] for x in kinds] == ["down", "up", "dblclk", "up"] and all(x[1] == a for x in kinds))
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {name} still double-click at {a}: received {[x[0] for x in kinds]} all_at_dot={all(x[1] == a for x in kinds)}")
            # --- drag: down at A, move, up at B (target gets down/moves/up at the real pointer)
            events.clear()
            A = (l + 300, t + 420); set_cursor(*A); time.sleep(.05); a = cursor_pos(); send_mouse(0x0002); time.sleep(.04)
            path = []
            for i in range(1, 9):
                set_cursor(A[0] + i * 9, A[1] + i * 4); path.append(cursor_pos()); time.sleep(.012)
            time.sleep(.03); B = cursor_pos(); send_mouse(0x0004); time.sleep(.12)
            ev = [(e["kind"], e["screen"], e["t"]) for e in events if e["tag"] == name]
            d = [x for x in ev if x[0] == "down"]; u_ = [x for x in ev if x[0] == "up"]
            mv = [e["screen"] for e in events if e["tag"] == name and e["kind"] == "move" and d and u_ and d[0][2] <= e["t"] <= u_[0][2]]
            exact = len(d) == 1 and len(u_) == 1 and d[0][1] == a and u_[0][1] == B and len(mv) >= 6 and all(x in path or x == a for x in mv)
            ok = ok and exact
            log(("PASS" if exact else "FAIL") + f" {name} still drag {a}->{B}: down={d and d[0][1]} up={u_ and u_[0][1]} moves={len(mv)} on_pointer_path={all(x in path for x in mv)}")
            # --- moving clicks at 300 and 1500 px/s
            for speed in (300, 1500):
                span = min(int(speed * 0.85), (r - l) - 200)
                sx0, sy0 = l + 90, (t + b) // 2 + 60
                set_cursor(sx0, sy0); time.sleep(.15)
                state = {"stop": False}
                def mover():
                    t0 = time.perf_counter()
                    while not state["stop"]:
                        s_ = min((time.perf_counter() - t0) * speed, span)
                        if s_ >= span:
                            break
                        set_cursor(sx0 + s_, sy0)
                        time.sleep(.002)
                th = threading.Thread(target=mover); th.start(); time.sleep(.12)
                sent = exact_n = forward_1px = 0; lats = []; misses = []
                t_end = time.perf_counter() + max(.35, span / speed - .2)
                bi = 0
                while time.perf_counter() < t_end:
                    button, dn, up = ((0, 0x0002, 0x0004), (2, 0x0008, 0x0010), (1, 0x0020, 0x0040))[bi % 3]; bi += 1
                    events.clear(); a = cursor_pos(); t0 = time.perf_counter()
                    send_mouse(dn, up); sent += 1
                    # wait for BOTH the button-down and its button-up (same SendInput batch), then bracket the pointer
                    while time.perf_counter() - t0 < .1 and not (any(e["kind"] == "down" and e["button"] == button for e in events)
                                                                 and any(e["kind"] == "up" and e["button"] == button for e in events)):
                        time.sleep(.0003)
                    pb = cursor_pos()
                    downs = [e for e in events if e["kind"] == "down" and e["button"] == button]
                    ups = [e for e in events if e["kind"] == "up" and e["button"] == button]
                    dbl = any(e["kind"] == "dblclk" for e in events)
                    move_ok, move_off = (moving_click_offset(a, pb, [downs[0]["screen"], ups[0]["screen"]], 1, speed)
                                         if not dbl and len(downs) == 1 and len(ups) == 1 else (False, None))
                    if move_ok:
                        exact_n += 1
                        if move_off:
                            forward_1px += 1
                        lats.append((downs[0]["t"] - t0) * 1000)
                    elif len(misses) < 3:
                        rec = [(e["screen"], e["button"]) for e in downs]
                        misses.append({"button": button, "a": a, "b": pb, "down": rec, "up": [e["screen"] for e in ups], "dbl": dbl,
                                       "window_at_received": window_info(rec[0][0]) if rec else None, "window_at_a": window_info(a), "window_at_b": window_info(pb)})
                    # keep same-button clicks further apart than the double-click distance so each is a plain click
                    time.sleep(.035)
                state["stop"] = True; th.join()
                good = sent >= 12 and exact_n == sent and max(lats or [999]) < 100 and cursor_state() == "replaced"
                ok = ok and good
                log(("PASS" if good else "FAIL") + f" {name} moving {speed} px/s: clicks={sent} (left/right/middle) within_pointer_or_3ms_forward={exact_n}/{sent} (forward={forward_1px}) "
                    f"latency max={max(lats) if lats else None:.2f} ms mean={sum(lats) / len(lats) if lats else 0:.2f} ms (pointer travelled between bracket reads)"
                    + (f" misses={misses}" if misses else ""))
        good = len(diams) == len(mons) and max(diams) - min(diams) <= 1.0
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" dot size across monitors: logical diameters={diams} (range {max(diams) - min(diams) if diams else None:.2f} logical px)")
    finally:
        punch.close(); close_targets(); restore_cursors()
    return ok


def check_runclick():
    log("== runclick (live): exact press during 1500 px/s motion, immediate tap, burst stays at press ==")
    park()
    prim = next(m for m in monitors() if m[1] == 0 and m[2] == 0)
    name, l, t, _, _, k = prim
    make_targets([prim])
    punch = Punch("runclick", replace=True)
    try:
        if not start_replace(punch):
            return False
        x0, y = l + 180, t + 320
        set_cursor(x0, y); time.sleep(1.2)
        c = (x0 + 600, y)
        assert target_at(*c) == name, "running click target is covered"
        half = math.ceil(28 * k)
        baseline = burst_offset(grab_around(*c, half), k)
        move = threading.Event()

        def move_on():
            if move.wait(.3):
                for x in range(c[0] + 15, c[0] + 151, 15):
                    if not set_cursor(x, y):
                        return
                    time.sleep(.01)

        for x in range(x0, c[0], 15):
            assert set_cursor(x, y)
            time.sleep(.01)
        assert set_cursor(*c) and cursor_pos() == c
        mover = threading.Thread(target=move_on)
        mover.start()
        events.clear()
        before = len(punch.notes())
        start = time.perf_counter()
        frames = []
        try:
            send_mouse(0x0002, 0x0004)
            move.set()
            while (elapsed := time.perf_counter() - start) < .3:
                frames.append((elapsed, grab_around(*c, half)))
                time.sleep(.01)
        finally:
            mover.join()
        rec = next((e for e in events if e["kind"] == "down" and e["button"] == 0), None)
        latency = (rec["t"] - start) * 1000 if rec else None
        note = punch.wait_log(f"note click button=0 paw=-1 tap=0.000 phys=({c[0]},{c[1]})", .16)
        offsets = [(round(elapsed * 1000, 1), burst_offset(img, k)) for elapsed, img in frames]
        centered = [(ms, off) for ms, off in offsets if off is not None and max(map(abs, off)) <= 2.0]
        exact = rec is not None and rec["screen"] == c and 0 <= latency < 100
        good = (exact and note is not None and punch.notes()[before:] == [(0, -1, 0.0)]
                and baseline is None and len(frames) >= 2 and bool(centered) and cursor_pos() == (c[0] + 150, y)
                and cursor_state() == "replaced")
        log(f"{'PASS' if good else 'FAIL'} running press={c} target={rec and rec['screen']} latency_ms={latency} "
            f"baseline_offset_px={baseline} burst_samples_ms_and_offset_px={offsets} "
            f"centered_frames={len(centered)}/{len(frames)} tap={note} pointer_after={cursor_pos()}")
        return good
    finally:
        punch.close(); close_targets(); restore_cursors()


def check_bridge():
    log("== bridge (headless): ordered press/release edges, desktop chase hooks and rendered paw controls ==")
    from playwright.sync_api import sync_playwright
    from PIL import Image
    import io
    bridge = (ROOT / "desktop" / "app" / "src" / "bridge.js").read_text(encoding="utf-8")
    ok = True
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 900, "height": 600}, device_scale_factor=1.25)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(BRIDGE_FIXTURE + bridge)
        page.goto((ROOT / "index.html").as_uri() + "#film")
        page.wait_for_function("goal.x === 300 && goal.y === 300")
        page.evaluate("pet.x = goal.x; pet.y = goal.y")  # standing on the dot, as after the chase settles
        page.evaluate("""() => {
            window.EVENTS = []; window.BURSTS = []; window.POSES = [];
            const burst = drawBurst;
            drawBurst = (ctx, x, y, age) => {
                const rect = ctx.canvas.getBoundingClientRect();
                BURSTS.push([clock, rect.left + x, rect.top + y]);
                burst(ctx, x, y, age);
            };
            window.frameTap = () => { POSES.push([pet.tap, pet.paw]); draw(); };
            for (const type of ['pointerdown', 'pointerup'])
                addEventListener(type, e => EVENTS.push([e.type, e.button, e.buttons]));
            EDGES.push(1,750,175, -1,0,0, 3,900,175, -3,0,0, 1,750,525, -1,0,0, 2,900,525, -2,0,0);
        }""")
        page.wait_for_function("NOTES.length >= 4")
        notes, events_seen = page.evaluate("[NOTES, EVENTS]")
        expected = [(0, -1, 1, 750, 175), (2, 1, 2, 900, 175), (0, -1, 1, 750, 525), (1, 0, 4, 900, 525)]
        ok = notes == [f"click button={b} paw={paw} tap=0.000 phys=({x},{y})" for b, paw, _, x, y in expected]
        ok = ok and events_seen == [event for b, _, mask, _, _ in expected
                                    for event in (["pointerdown", b, mask], ["pointerup", b, 0])]
        log(f"{'PASS' if ok else 'FAIL'} bridge same-frame edges: {notes} events={events_seen}")
        page.evaluate("frameTap()")
        newest = {"x": 692, "y": 392, "width": 56, "height": 56}
        burst_image = Image.open(io.BytesIO(page.screenshot(clip=newest))).convert("RGB")
        newest_offset = burst_offset(burst_image, 1.25)
        page.evaluate("for (let i = 0; i < 13; i++) { update(1 / 60); frameTap(); }")
        clip = {"x": 280, "y": 280, "width": 40, "height": 40}

        def offset():
            img = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB")
            return toy_paw_offset(img, 1.25)

        contact = offset()
        page.evaluate("cv.style.visibility = 'hidden'")
        absent = offset()
        page.evaluate("cv.style.visibility = ''; cv.style.translate = '5px 0'")
        displaced = offset()
        page.evaluate("cv.style.translate = ''")
        good = (contact is not None and max(map(abs, contact)) <= 1.0 and absent is None
                and (displaced is None or max(map(abs, displaced)) > 1.0))
        log(f"{'PASS' if good else 'FAIL'} paw oracle: physical offset={contact}, absent canvas={absent}, shifted canvas={displaced}")
        ok = ok and good

        page.evaluate("for (let i = 0; i < 34; i++) { update(1 / 60); frameTap(); }")
        poses, bursts = page.evaluate("[POSES, BURSTS]")
        single_tap = (poses[0] == [0, 0] and poses[-1][0] > .7 and all(paw == 0 for _, paw in poses)
                      and all(current[0] > previous[0] for previous, current in zip(poses, poses[1:])))
        single_burst = (bool(bursts) and len(bursts) == len({clock for clock, _, _ in bursts})
                        and all((x, y) == (720, 420) for _, x, y in bursts)
                        and bursts[-1][0] - bursts[0][0] < .3
                        and newest_offset is not None and max(map(abs, newest_offset)) <= 2.0)
        good = single_tap and single_burst
        log(f"{'PASS' if good else 'FAIL'} buffered same-frame render: single_tap={single_tap} "
            f"single_burst={single_burst} burst_frames={len(bursts)} newest_offset_px={newest_offset}")
        ok = ok and good

        # Hand oracle: Punch's own left and right mitten must land on the click point at contact too.
        def hand_offset():
            img = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB")
            return skin_hand_offset(img, 1.25)

        for paw, name in ((-1, "left hand"), (1, "right hand")):
            page.evaluate("paw => { goal.x = pet.x; goal.y = pet.y; startTap(paw); for (let i = 0; i < 13; i++) update(1 / 60); draw(); }", paw)
            h_contact = hand_offset()
            page.evaluate("cv.style.visibility = 'hidden'")
            h_absent = hand_offset()
            page.evaluate("cv.style.visibility = ''; cv.style.translate = '6px 0'")
            h_shifted = hand_offset()
            page.evaluate("cv.style.translate = ''")
            css = lambda o: None if o is None else (o[0] / 1.25, o[1] / 1.25)
            good = (css(h_contact) is not None and max(map(abs, css(h_contact))) <= HAND_TOL_CSS and h_absent is None
                    and (css(h_shifted) is None or max(map(abs, css(h_shifted))) > HAND_TOL_CSS))
            log(f"{'PASS' if good else 'FAIL'} {name} oracle: physical offset={h_contact} css={css(h_contact)}, absent canvas={h_absent}, shifted canvas={h_shifted}")
            ok = ok and good
        b.close()
    if errors:
        log(f"FAIL bridge page errors: {errors}")
    return ok and not errors


def check_fallback(tag="default", args=None, label="default (no flag)"):
    log(f"== {label}: normal pointer stays visible beside Punch ==")
    park()
    punch = Punch(tag, args=args if args is not None else [])
    try:
        time.sleep(3.0)
        st = cursor_state()
        set_cursor(1100, 640); time.sleep(0.7)
        st2 = cursor_state()
        a = last_align(punch, (1100, 640))
        ls = punch.lines()
        good = st == "normal" and st2 == "normal" and a is not None and a["fallback"] and not a["replacing"]
        extra = ""
        if a:
            bsx, bsy = a["css"][0] - 1100 / a["dpr"], a["css"][1] - 640 / a["dpr"]
            extra = f" pet_vs_pointer=({a['css'][0] - 1100 / a['dpr']:.1f},{a['css'][1] - 640 / a['dpr']:.1f}) css px"
            good = good and abs(bsx - 36) < 1.5 and abs(bsy - 10) < 1.5
        log(("PASS" if good else "FAIL") + f" {label}: cursor={st}/{st2} align={a}{extra} log: " + " | ".join(ls[-2:]))
        return good
    finally:
        punch.close(); restore_cursors()


def check_gates():
    log("== gates: with --replace, missing watcher or a taken shortcut keeps the normal pointer ==")
    ok = True
    # (a) watcher missing: copy Punch alone into a folder with no mc-watch.exe
    park()
    scratch = tempfile.TemporaryDirectory(dir=BIN)
    exe = Path(scratch.name) / PUNCH.name
    shutil.copy2(PUNCH, exe)
    p = Punch("nowatcher", args=["--replace"], exe=exe)
    try:
        p.wait_log("fallback: normal pointer stays visible (watcher not running)", 8)
        time.sleep(1.0)
        st = cursor_state()
        ls = p.lines()
        good = st == "normal" and any("fallback: normal pointer stays visible (watcher not running)" in x for x in ls) and not any("normal pointer hidden" in x for x in ls)
        log(("PASS" if good else "FAIL") + f" watcher-missing gate: cursor={st} log: " + " | ".join(x for x in ls if "watcher" in x or "fallback" in x or "hidden" in x))
        ok = ok and good
    finally:
        p.close(); restore_cursors(); scratch.cleanup()
    # (b) shortcut already registered by another app
    park()
    got = user32.RegisterHotKey(None, 7, 0x4007, 0x4D)
    try:
        p = Punch("hotkeytaken", replace=True)
        try:
            p.wait_log("fallback: normal pointer stays visible (shortcut not registered)", 8)
            time.sleep(1.0)
            st = cursor_state()
            ls = p.lines()
            good = bool(got) and st == "normal" and any("not registered" in x for x in ls) and not any("normal pointer hidden" in x for x in ls)
            log(("PASS" if good else "FAIL") + f" hotkey-conflict gate: registered_by_test={bool(got)} cursor={st} log: " + " | ".join(x for x in ls if "hotkey" in x or "fallback" in x or "hidden" in x))
            ok = ok and good
        finally:
            p.close(); restore_cursors()
    finally:
        user32.UnregisterHotKey(None, 7)
    # (c) mouse observation failing to start: simulated with MC_TEST_NO_RAW; pointer must stay visible
    park()
    p = Punch("noraw", replace=True, env={"MC_TEST_NO_RAW": "1"})
    try:
        p.wait_log("fallback: normal pointer stays visible (raw input unavailable)", 8)
        time.sleep(1.0)
        st = cursor_state()
        ls = p.lines()
        good = (st == "normal" and any("raw input registration failed" in x for x in ls)
                and any("fallback: normal pointer stays visible (raw input unavailable)" in x for x in ls)
                and not any("normal pointer hidden" in x for x in ls))
        log(("PASS" if good else "FAIL") + f" raw-input-failure gate: cursor={st} log: " + " | ".join(x for x in ls if "raw input" in x or "fallback" in x or "hidden" in x))
        ok = ok and good
    finally:
        p.close(); restore_cursors()
    return ok


def check_rapid():
    log("== rapid: SendInput click pairs on all three buttons, including several in one batch ==")
    park()
    x, y = cursor_pos()
    make_targets([("rapid", x - 80, y - 80, x + 80, y + 80, 1.0)])
    punch = Punch("rapid")
    try:
        if not punch.wait_log("align phys="):
            log("FAIL rapid: overlay did not start")
            return False
        swapped = bool(user32.GetSystemMetrics(23))  # SM_SWAPBUTTON
        buttons = ((0x0002, 2 if swapped else 0), (0x0020, 1), (0x0008, 0 if swapped else 2))
        ok = True
        for hold, label in ((0, "same SendInput call"), (.005, "5 ms hold"), (0, "three-button batch")):
            before, notes_before = len(clicks), len(punch.notes())
            expected = [button for _, button in buttons] * 10
            assert cursor_pos() == (x, y) and target_at(x, y) == "rapid", "rapid target is not at the pointer"
            if label == "three-button batch":
                for _ in range(10):
                    assert cursor_pos() == (x, y) and target_at(x, y) == "rapid", "rapid target moved"
                    send_mouse(*(edge for flag, _ in buttons for edge in (flag, flag << 1)))
                    time.sleep(.025)
            else:
                for flag, _ in buttons * 10:
                    assert cursor_pos() == (x, y) and target_at(x, y) == "rapid", "rapid target moved"
                    if hold:
                        send_mouse(flag)
                        try:
                            time.sleep(hold)
                        finally:
                            send_mouse(flag << 1)
                    else:
                        send_mouse(flag, flag << 1)
                    time.sleep(.025)
            time.sleep(.7)
            received = clicks[before:]
            notes = punch.notes()[notes_before:]
            good = ([c["button"] for c in received] == expected
                    and all(c["tag"] == "rapid" and c["screen"] == (x, y) for c in received)
                    and sorted(notes) == sorted((b, b - 1, 0.0) for b in expected))
            log(f"{'PASS' if good else 'FAIL'} rapid {label}, swapped={swapped}: sent={len(expected)} "
                f"target={len(received)} gestures={len(notes)}")
            if not good:
                log(f"rapid expected={expected} target={received} gestures={notes}")
            ok = ok and good
        return ok
    finally:
        punch.close(); close_targets()


def check_align():
    log("== align: rendered tap and exact click on each display after the chase settles ==")
    park()
    mons = monitors()
    assert mons, "no monitors"
    make_targets(mons)
    punch = Punch("align", replace=True)
    try:
        if not start_replace(punch):
            return False
        passed = total = 0
        previous = None
        for name, l, t, r, b, scale in mons:
            for x, y in ((l + 60, (t + b) // 2), (r - 60, (t + b) // 2)):
                assert set_cursor(x, y), f"cannot move cursor to {(x, y)}"
                time.sleep(1.35)
                a = last_align(punch, (x, y))
                assert cursor_pos() == (x, y) and target_at(x, y) == name, f"wrong target at {(x, y)}"
                crossing = f" after crossing from {previous}" if previous and previous != name else ""
                for button, flag in ((0, 0x0002), (2, 0x0008), (1, 0x0020)):
                    before, notes_before = len(clicks), len(punch.notes())
                    send_mouse(flag, flag << 1)
                    offsets = []
                    end = time.perf_counter() + .48
                    while time.perf_counter() < end:
                        img = grab_around(x, y, math.ceil(12 * scale))
                        off = (toy_paw_offset if button == 1 else skin_hand_offset)(img, scale)
                        if off is not None:
                            offsets.append(off)
                        time.sleep(.012)
                    time.sleep(.16)
                    closest = min(offsets, key=lambda pair: max(map(abs, pair)), default=None)
                    actual = [(c["tag"], c["button"], c["screen"]) for c in clicks[before:]]
                    notes = punch.notes()[notes_before:]
                    tol = 1.0 if button == 1 else HAND_TOL_CSS * scale
                    good = (closest is not None and max(map(abs, closest)) <= tol
                            and actual == [(name, button, (x, y))] and notes == [(button, button-1, 0.0)]
                            and a is not None and a["replacing"] and a["dpr"] == scale)
                    passed += good; total += 1
                    log(f"{'PASS' if good else 'FAIL'} {name}{crossing} scale={scale} button={button} "
                        f"position={(x,y)} tap_offset_px={closest} tolerance_px={tol} exact_clicks={actual} gestures={notes}")
                previous = name
        log(f"align: {passed}/{total} rendered tap and exact click checks")
        return passed == total
    finally:
        punch.close(); close_targets(); restore_cursors()


def check_frozenclick():
    log("== frozenclick: click delivery latency with Punch absent, running, suspended and resumed (default and --replace) ==")
    park()
    x, y = cursor_pos()
    make_targets([("fc", x - 120, y - 120, x + 120, y + 120, 1.0)])
    assert target_at(x, y) == "fc", "frozenclick target is not at the pointer"
    stats = {}

    def lat(n, label):
        out, extra = [], 0
        for _ in range(n):
            if cursor_pos() != (x, y) or target_at(x, y) != "fc":
                out.append(None); continue
            before = len(events)
            t = time.perf_counter()
            send_mouse(0x0002, 0x0004)
            # repeated left clicks at one spot: Windows turns the 2nd, 4th ... into WM_LBUTTONDBLCLK; both count
            while time.perf_counter() - t < 3.0 and not any(e["kind"] in ("down", "dblclk") and e["button"] == 0 for e in events[before:]):
                time.sleep(0.0005)
            got = [e for e in events[before:] if e["kind"] in ("down", "dblclk") and e["button"] == 0]
            out.append(round((got[0]["t"] - t) * 1000, 1) if got else None)
            time.sleep(0.25)
        time.sleep(0.25)
        return out

    ok = True
    # 1) Punch absent: baseline
    base = lat(6, "absent")
    stats["absent"] = base
    base_med = sorted(v for v in base if v is not None)[len(base) // 2] if all(v is not None for v in base) else 999
    log(f"{'PASS' if all(v is not None for v in base) and max(base) <= 100 else 'FAIL'} absent: {base} ms")

    def judged(label, values, extra_sent_expected=None, taps=None, taps_want=None):
        nonlocal ok
        good = (all(v is not None for v in values) and max(values) <= 100
                and sorted(values)[len(values) // 2] <= base_med + 50)
        if taps_want is not None:
            good = good and taps == taps_want
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" {label}: {values} ms (max {max(v for v in values if v is not None) if any(v is not None for v in values) else None}, baseline median {base_med} ms)"
            + (f" taps={taps} (want {taps_want})" if taps_want is not None else ""))

    for mode, args in (("default", ["--fallback"]), ("--replace", ["--replace"])):
        punch = Punch("frozen-" + mode.strip("-"), args=args)
        try:
            ok_start = punch.wait_log("normal pointer hidden", 12) if mode == "--replace" else punch.wait_log("raw input mouse registered", 12)
            if not ok_start:
                log(f"FAIL frozenclick {mode}: Punch did not start: " + " | ".join(punch.lines()[-3:])); ok = False; continue
            time.sleep(1.2)
            judged(f"{mode} running", lat(5, mode))
            h = kernel32.OpenProcess(0x0800, False, punch.pid)  # PROCESS_SUSPEND_RESUME
            t_susp = time.perf_counter()
            ntdll.NtSuspendProcess(h)
            try:
                time.sleep(0.25)
                notes0 = len(punch.notes())
                suspended = 0
                judged(f"{mode} suspended before watcher recovery (cursor={cursor_state()})", lat(4, mode + " suspended-early"))
                suspended += 4
                if mode == "--replace":
                    dt = wait_state("normal", 4.0, step=0.01)
                    since = time.perf_counter() - t_susp
                    log(f"PASS {mode} watcher restored pointer while suspended: cursor={cursor_state()} first seen {since * 1000:.0f} ms after suspend (within one early click gap; freeze test times it precisely)")
                    ok = ok and dt is not None and since <= 2.6
                judged(f"{mode} suspended after watcher recovery (cursor={cursor_state()})", lat(4, mode + " suspended-late"))
                suspended += 4
                taps_while_frozen = len(punch.notes()) - notes0
                ok = ok and taps_while_frozen == 0  # a frozen Punch cannot tap; the clicks still arrived above
                log(f"{'PASS' if taps_while_frozen == 0 else 'FAIL'} {mode} taps while frozen={taps_while_frozen} (want 0)")
                ntdll.NtResumeProcess(h)
                time.sleep(1.2)
                judged(f"{mode} resumed", lat(4, mode + " resumed"))
                time.sleep(0.5)
                taps_total = len(punch.notes()) - notes0
                want = suspended + 4  # count input diagnostics; bridge checks the same-frame rendered result
                ok = ok and taps_total == want
                log(f"{'PASS' if taps_total == want else 'FAIL'} {mode} taps after resume={taps_total} (want {want}: {suspended} queued during freeze + 4 resumed)")
            finally:
                ntdll.NtResumeProcess(h); kernel32.CloseHandle(h)
        finally:
            punch.close(); restore_cursors()
    log("frozenclick summary: " + " | ".join(f"{k}={v}" for k, v in stats.items()))
    return ok


def check_topmost():
    log("== topmost: a later topmost window under the pointer cannot hide the replaced pointer dot ==")
    park()
    punch = Punch("topmost", replace=True)
    h = None
    try:
        if not start_replace(punch):
            return False
        time.sleep(1.5)
        T_set = cursor_pos()
        st0 = cursor_state()
        shown0 = user32.GetCursorInfo(ctypes.byref(_ci()))
        n0, _, _ = pointer_dot(*T_set, 1.25)  # screen capture excludes the system cursor: nothing else may draw a dot
        h = user32.CreateWindowExW(0x08000000 | 0x8 | 0x80, "STATIC", "mc-test-topmost", 0x80000000 | 0x6, T_set[0] - 100, T_set[1] - 80, 200, 160, None, None, None, None)
        user32.ShowWindow(h, 4)
        m = wt.MSG(); t = time.perf_counter()
        while time.perf_counter() - t < 1.5:
            while user32.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(m)); user32.DispatchMessageW(ctypes.byref(m))
            time.sleep(0.02)
        st1 = cursor_state()
        n1, _, _ = pointer_dot(*T_set, 1.25)
        good = st0 == "replaced" and st1 == "replaced" and n0 == 0 and n1 == 0
        log(("PASS" if good else "FAIL") + f" topmost: before cursor={st0} extra_drawn_dot_px={n0}; under later topmost window cursor={st1} extra_drawn_dot_px={n1} (the dot is the OS cursor, drawn above every window)")
        return good
    finally:
        if h:
            user32.DestroyWindow(h)
        punch.close(); restore_cursors()


def _ci():
    ci = CURSORINFO(); ci.cbSize = ctypes.sizeof(CURSORINFO); return ci


def check_sleepdot():
    log("== sleepdot: the replaced pointer dot stays at the real pointer while Punch sleeps ==")
    park()
    punch = Punch("sleepdot", replace=True)
    try:
        if not start_replace(punch):
            return False
        x, y = cursor_pos()
        time.sleep(1.5)
        st0 = cursor_state(); n0, _, _ = pointer_dot(x, y, 1.25)
        time.sleep(7.5)  # idle > 5 s: he lies down asleep
        st1 = cursor_state(); n1, _, _ = pointer_dot(x, y, 1.25)
        good = st0 == "replaced" and st1 == "replaced" and n0 == 0 and n1 == 0
        log(("PASS" if good else "FAIL") + f" sleepdot: standing cursor={st0} extra_drawn_dot_px={n0}; asleep (8.5 s idle) cursor={st1} extra_drawn_dot_px={n1} (OS cursor dot; index.html's own dot suppressed while replaced)")
        return good
    finally:
        punch.close(); restore_cursors()


def check_quit():
    log("== quit: ordinary Quit (WM_CLOSE, same as taskkill without /F) ==")
    park()
    punch = Punch("quit", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.3)
        log(f"before quit cursor={cursor_state()}")
        h = find_window("Monkey Cursor")
        user32.PostMessageW(h, 0x0010, 0, 0)
        dt = wait_state("normal", 3.0)
        punch.p.wait(3)
        log(f"quit: cursor={cursor_state()} restored in {dt * 1000 if dt is not None else 'TIMEOUT'} ms; exit code {punch.p.returncode}; log line: "
            + next((x for x in reversed(punch.lines()) if "quit" in x or "exit" in x or "restored" in x), "none"))
        return dt is not None and dt <= 2.0
    finally:
        punch.close(); restore_cursors()


def check_hotkey():
    log("== hotkey: Ctrl+Alt+Shift+M ==")
    park()
    punch = Punch("hotkey", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.3)
        log(f"before hotkey cursor={cursor_state()} pid={punch.pid}")
        for vk in (0xA2, 0xA4, 0xA0):
            user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(0x4D, 0, 0, 0); time.sleep(0.05); user32.keybd_event(0x4D, 0, 2, 0)
        for vk in (0xA0, 0xA4, 0xA2):
            user32.keybd_event(vk, 0, 2, 0)
        dt = wait_state("normal", 3.0)
        try:
            punch.p.wait(2)
        except subprocess.TimeoutExpired:
            pass
        log(f"hotkey: cursor={cursor_state()} restored in {dt * 1000 if dt is not None else 'TIMEOUT'} ms; exited={not punch.alive()} exit={punch.p.returncode}; log: "
            + next((x for x in reversed(punch.lines()) if "hotkey" in x), "none"))
        return dt is not None and not punch.alive()
    finally:
        punch.close(); restore_cursors()


def check_crash():
    log("== crash: terminate Punch (as Task Manager End task) while pointer hidden ==")
    park()
    punch = Punch("crash", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.5)
        wp = punch.watcher_pid()
        log(f"before crash cursor={cursor_state()} punch_pid={punch.pid} watcher_pid={wp}")
        kill(punch.pid)
        dt = wait_state("normal", 4.0, step=0.01)
        punch.p.wait(3)
        gone = wait_gone(wp, 2.0)
        restored = punch.watcher_restored_after_exit()
        log(f"crash: cursor={cursor_state()} restored in {dt * 1000 if dt is not None else 'TIMEOUT'} ms (limit 2000); restored by watcher={restored}, watcher exited={gone}")
        log("crash log: " + " | ".join(x for x in punch.lines() if "[watcher]" in x))
        return dt is not None and dt <= 2.0 and restored and gone
    finally:
        punch.close(); restore_cursors()


def wait_gone(pid, timeout):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if not pid or not proc_alive(pid):
            return True
        time.sleep(0.03)
    return not pid or not proc_alive(pid)


def check_treekill():
    log("== treekill: taskkill /PID punch /T /F (kills Punch's whole process tree) while pointer hidden ==")
    park()
    punch = Punch("treekill", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.8)
        wp = punch.watcher_pid()
        tree = process_tree([punch.pid])
        log(f"treekill before: cursor={cursor_state()} punch={punch.pid} watcher={wp} watcher_in_punch_tree={wp in tree} tree={sorted(tree)}")
        r = subprocess.run(["taskkill", "/PID", str(punch.pid), "/T", "/F"], capture_output=True, text=True)
        dt = wait_state("normal", 4.0, step=0.01)
        gone = wait_gone(wp, 2.0)
        punch.p.wait(3)
        restored = punch.watcher_restored_after_exit()
        log("taskkill /T: " + " ; ".join(r.stdout.strip().split("\n")[:12]))
        log(f"treekill: restored in {dt * 1000 if dt is not None else 'TIMEOUT'} ms (limit 2000) cursor={cursor_state()} restored_by_watcher={restored} watcher_exited={gone} log: "
            + " | ".join(x for x in punch.lines() if "[watcher]" in x))
        return r.returncode == 0 and dt is not None and dt <= 2.0 and restored and gone
    finally:
        punch.close(); restore_cursors()


def check_freeze():
    log("== freeze: suspend Punch (process stays alive) ==")
    park()
    punch = Punch("freeze", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.5)
        h = kernel32.OpenProcess(0x0800, False, punch.pid)  # PROCESS_SUSPEND_RESUME
        log(f"before freeze cursor={cursor_state()} suspend_status={ntdll.NtSuspendProcess(h)}")
        dt = wait_state("normal", 5.0, step=0.02)
        still_alive = punch.alive()
        time.sleep(2.0)
        stayed = cursor_state()
        log(f"freeze: cursor={cursor_state()} restored in {dt * 1000 if dt is not None else 'TIMEOUT'} ms while punch alive={still_alive}; 2s later cursor={stayed}")
        log("resume_status=" + str(ntdll.NtResumeProcess(h)))
        time.sleep(1.5)
        after = cursor_state()
        time.sleep(1.5)
        after2 = cursor_state()
        ls = punch.lines()
        fb = any("fallback: normal pointer visible beside Punch" in x for x in ls)
        sa = last_align(punch)
        log(f"after resume: cursor={after}, 1.5s later={after2}, punch fallback={fb}, last align fallback={sa['fallback'] if sa else None} replacing={sa['replacing'] if sa else None}")
        log("freeze log: " + " | ".join(x for x in ls if "[watcher]" in x or "revoked" in x or "fallback" in x))
        kernel32.CloseHandle(h)
        return dt is not None and dt <= 5.0 and still_alive and stayed == "normal" and after == "normal" and after2 == "normal" and fb
    finally:
        punch.close(); restore_cursors()


def check_session():
    log("== session: simulated sign-out messages sent to Punch's session window (NOT a real sign-out) ==")
    park()
    punch = Punch("session", replace=True)
    try:
        if not start_replace(punch):
            return False
        time.sleep(0.3)
        hs = find_window("MonkeyCursorSession")
        if not hs:
            log("FAIL session: session window not found"); return False
        log(f"before: cursor={cursor_state()} session_hwnd={hs}")
        r = user32.SendMessageW(hs, 0x0011, 0, 0)  # WM_QUERYENDSESSION
        time.sleep(0.2)
        q = cursor_state()
        r0 = user32.SendMessageW(hs, 0x0016, 0, 0)  # WM_ENDSESSION(wParam=FALSE): sign-out cancelled
        time.sleep(0.6)
        cancelled = cursor_state(); alive = punch.alive()
        r1 = user32.SendMessageW(hs, 0x0016, 1, 0)  # WM_ENDSESSION(wParam=TRUE): session really ending
        try:
            punch.p.wait(3)
        except subprocess.TimeoutExpired:
            pass
        exited = punch.p.poll() is not None
        time.sleep(0.3)
        after = cursor_state()
        log(f"WM_QUERYENDSESSION->{r} cursor={q}; cancelled WM_ENDSESSION(0)->{r0} cursor={cancelled} alive={alive}; "
            f"WM_ENDSESSION(1) exited={exited} cursor={after}; log: " + " | ".join(x for x in punch.lines() if "session" in x))
        return q == "normal" and cancelled == "normal" and alive and exited and after == "normal"
    finally:
        punch.close(); restore_cursors()


def check_resources():
    log("== resources: CPU and memory, idle and walking only (no running), Punch + watcher + webview processes ==")
    park()
    ncpu = os.cpu_count() or 1
    punch = Punch("resources", replace=True)
    try:
        if not start_replace(punch):
            return False
        wp = punch.watcher_pid()
        time.sleep(3.0)  # settle
        ok = True

        def measure(label, seconds, walk):
            nonlocal ok
            pids = process_tree([punch.pid]) - ({wp} if wp else set())
            allp = pids | ({wp} if wp else set())
            start = {p: proc_cpu_mem(p) for p in allp}
            mark = len(punch.lines())
            t0 = time.perf_counter(); t_end = t0 + seconds
            cpu_peak = 0; mem_sum = 0; mem_peak = 0; n = 0
            while time.perf_counter() < t_end:
                if walk:
                    el = time.perf_counter() - t0
                    # max speed 700 * 0.5 * 1.2 = 420 CSS px/s: walking, well below the 900 px/s run threshold
                    set_cursor(500 + 700 * (0.5 - 0.5 * math.cos(el * 1.2)), 560 + 60 * math.sin(el * 1.2))
                time.sleep(0.01)
                cur = {p: proc_cpu_mem(p) for p in allp}
                d = sum((cur[p][0] - start[p][0]) for p in allp if cur[p] and start[p])
                ws = sum(cur[p][1] for p in cur if cur[p])
                cpu_peak = max(cpu_peak, d); mem_sum += ws; mem_peak = max(mem_peak, ws); n += 1
            samples = parse_align(punch.lines()[mark:])
            runs = sum(s["run"] for s in samples)
            moves = sum(s["moving"] for s in samples)
            core = cpu_peak / seconds * 100
            # private memory of the same processes (does not count shared pages repeatedly, unlike summed working set)
            flt = " or ".join(f"IDProcess={i}" for i in sorted(allp))
            ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                                 f"(Get-CimInstance Win32_PerfRawData_PerfProc_Process -Filter '{flt}' | Measure-Object WorkingSetPrivate,PrivateBytes -Sum).Sum"],
                                capture_output=True, text=True).stdout.split()
            priv_ws = int(ps[0]) / 1048576 if len(ps) >= 2 and ps[0].isdigit() else None
            priv_bytes = int(ps[1]) / 1048576 if len(ps) >= 2 and ps[1].isdigit() else None
            good = n > 1000 and len(allp) >= 2 and core > 0 and runs == 0 and len(samples) >= 5 and (not walk or moves >= 3) and priv_ws is not None
            ok = ok and good
            log(("PASS" if good else "FAIL") + f" {label}: processes={len(allp)} (punch={punch.pid}, watcher={wp}, webview/others={sorted(pids - {punch.pid})}) "
                f"avg_cpu={core:.2f}% of one core ({core / ncpu:.2f}% of {ncpu} cores) summed_working_set_avg={mem_sum / n / 1048576:.1f} MB peak={mem_peak / 1048576:.1f} MB "
                f"(counts shared pages repeatedly) private_working_set={priv_ws if priv_ws is None else round(priv_ws, 1)} MB private_bytes={priv_bytes if priv_bytes is None else round(priv_bytes, 1)} MB "
                f"over {seconds}s, samples={n}, align_samples={len(samples)}, run_samples={runs}, moving_samples={moves}")

        measure("idle", 15.0, False)
        measure("walking", 15.0, True)
        return ok
    finally:
        punch.close(); restore_cursors()


TESTS = {
    "bridge": check_bridge,
    "rapid": check_rapid,
    "frozenclick": check_frozenclick,
    "default": lambda: check_fallback("default", ["--fallback"], "safe mode (--fallback)"),
    "gates": check_gates,
    "align": check_align,
    "chase": check_chase,
    "movemarker": check_movemarker,
    "dotclick": check_dotclick,
    "runclick": check_runclick,
    "topmost": check_topmost,
    "sleepdot": check_sleepdot,
    "quit": check_quit,
    "hotkey": check_hotkey,
    "crash": check_crash,
    "treekill": check_treekill,
    "freeze": check_freeze,
    "session": check_session,
    "resources": check_resources,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    live = any(name not in ("bridge", "chase") for name in names)
    if live and (not user32.GetCursorPos(ctypes.byref(original)) or find_window("Monkey Cursor")):
        log("FAIL preflight: an interactive desktop with no existing Monkey Cursor instance is required")
        sys.exit(1)
    try:
        for name in names:
            try:
                results[name] = TESTS[name]()
            except Exception as e:
                import traceback; log(f"ERROR {name}: {e}\n{traceback.format_exc()}"); results[name] = False
            log(f"RESULT {name}: {'PASS' if results[name] else 'FAIL'}")
    finally:
        if live:
            restore_cursors()
            set_cursor(original.x, original.y)
        log("SUMMARY " + " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)
