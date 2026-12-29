"""Step D part 2 (volume only) evidence: real Windows system volume up/down/mute.

Usage: python tests/volume_test.py [visual|sources|coalesce|paused|clicks|all]
Sources tested: synthetic keyboard media keys (VK_VOLUME_UP/DOWN/MUTE, the same Windows
volume-key path as a hardware keyboard) and direct default-endpoint changes through Core
Audio (the endpoint state the Windows volume slider changes). The app itself is asked only
to listen. Each live test saves and restores the user's original volume and mute state.
Log: reports/volume-evidence.log (override with MC_TEST_LOG).
"""
import ctypes, ctypes.wintypes as wt, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MC_TEST_LOG", str(ROOT / "reports" / "volume-evidence.log"))
sys.path.insert(0, str(HERE))
import tray_test as tt

dt, log = tt.dt, tt.log
user32, ole32 = dt.user32, ctypes.windll.ole32
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wt.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.c_long


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


def guid(s):
    a, b, c, d, e = s.strip("{}").split("-")
    g = GUID()
    g.Data1 = int(a, 16); g.Data2 = int(b, 16); g.Data3 = int(c, 16)
    g.Data4[:] = bytes.fromhex(d + e)
    return g


def vcall(ptr, idx, restype, argtypes, *args):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[idx])(ptr, *args)


class Endpoint:
    """The real default playback endpoint (same object the Windows volume slider drives)."""

    CLSID = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
    IID_ENUM = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
    IID_EP = guid("5CDF2C82-841E-4546-9722-0CF74078229A")

    def __init__(self):
        assert ole32.CoInitializeEx(None, 0) in (0, 1)
        enum = ctypes.c_void_p()
        assert ole32.CoCreateInstance(ctypes.byref(self.CLSID), None, 23, ctypes.byref(self.IID_ENUM), ctypes.byref(enum)) == 0
        dev = ctypes.c_void_p()
        assert vcall(enum, 4, ctypes.c_long, [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)], 0, 1, ctypes.byref(dev)) == 0
        ep = ctypes.c_void_p()
        hr = vcall(dev, 3, ctypes.c_long, [ctypes.POINTER(GUID), wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
                   ctypes.byref(self.IID_EP), 23, None, ctypes.byref(ep))
        assert hr == 0, hex(hr & 0xffffffff)
        self.ep = ep

    def level(self):
        v = ctypes.c_float()
        assert vcall(self.ep, 9, ctypes.c_long, [ctypes.POINTER(ctypes.c_float)], ctypes.byref(v)) >= 0
        return v.value

    def mute(self):
        v = wt.BOOL()
        assert vcall(self.ep, 15, ctypes.c_long, [ctypes.POINTER(wt.BOOL)], ctypes.byref(v)) >= 0
        return bool(v.value)

    def set_level(self, x):
        assert vcall(self.ep, 7, ctypes.c_long, [ctypes.c_float, ctypes.c_void_p], float(x), None) >= 0

    def set_mute(self, m):
        assert vcall(self.ep, 14, ctypes.c_long, [ctypes.c_int, ctypes.c_void_p], int(bool(m)), None) >= 0


def press_key(vk):
    """Synthetic keyboard volume-key press; Windows shell applies it to the default endpoint."""
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk, 0, 2, 0)


def starts(p):
    return [x for x in p.lines() if "note volume start" in x]


def detected(p, word=None):
    return [x for x in p.lines() if "volume: detected " in x and (word is None or f"detected {word}" in x)]


def ignored_paused(p):
    return [x for x in p.lines() if "volume: detected " in x and "while paused (ignored)" in x]


def wait_starts(p, n, timeout=2.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if len(starts(p)) >= n:
            return True
        time.sleep(0.02)
    return len(starts(p)) >= n


def start_app(tag, replace=True, level=0.35):
    dt.park()
    ep = Endpoint()
    ep.set_mute(False)
    ep.set_level(level)
    time.sleep(0.25)
    p = dt.Punch(tag, replace=replace)
    ok = p.wait_log("volume: watching system volume", 8) is not None
    return ep, p, ok


def finish(ep, orig, p):
    try:
        p.close()
    finally:
        ep.set_mute(orig[1])
        ep.set_level(orig[0])
        dt.restore_cursors()


def check_visual():
    log("== visual: desktop volume words, rendered hands and mouth, chase and timing ==")
    from playwright.sync_api import sync_playwright

    bridge = (ROOT / "desktop/app/src/bridge.js").read_text(encoding="utf-8")
    fixture = """window.__notes = []; window.__TAURI__ = {core:{invoke:(c,a) => {
        if (c === 'note') __notes.push(a.msg);
        return new Promise(() => {});
    }}};"""
    render = """({length, events, speed, stop, click}) => {
      pet.x = goal.x = 240; pet.y = goal.y = 360;
      const paintText = g.fillText.bind(g), paintHead = punchHead, paintHand = hand;
      let frame;
      g.fillText = (word, ...a) => {
        if (g.globalAlpha > .05 && /^(ooh|aah|aaah)/i.test(word)) frame.words.push(word);
        paintText(word, ...a);
      };
      punchHead = (...a) => { frame.head = view(a[0]); frame.open = a[5]; paintHead(...a); };
      hand = (...a) => { frame.hands.push(view(a[1])); paintHand(...a); };
      const move = (type, x, button = 0) => document.body.dispatchEvent(new PointerEvent(type,
        {bubbles: true, pointerType: 'mouse', clientX: x, clientY: 360, button}));
      const frames = [];
      let e = 0, x = 240;
      for (let i = 0; i < length * 60; i++) {
        const t = i / 60;
        if (speed && t < stop) { x += speed / 60; move('pointermove', x); }
        while (e < events.length && events[e][0] <= t) {
          const say = events[e++][1];
          if (say === 'pause' || say === 'resume') __mcSetPaused(say === 'pause');
          else __mcVolume(say);
        }
        if (i === click) move('pointerdown', x);
        update(1 / 60);
        frame = {words: [], hands: []};
        draw();
        frames.push({t, words: frame.words, open: frame.open, mouthHands: frame.hands.map(h =>
          Math.hypot(h[0] - frame.head[0], h[1] - frame.head[1])),
          call: pet.call, down: pet.down, voice: pet.voice, say: pet.say, tap: pet.tap, gap: Math.abs(pet.x - x)});
      }
      return {frames, starts: __notes.filter(n => n.startsWith('volume start')).length};
    }"""
    results, errors = [], []

    def check(name, good, detail):
        results.append(bool(good))
        log(f"{'PASS' if good else 'FAIL'} visual {name}: {detail}")

    def seated(frame):
        return frame["call"] > .9 and frame["down"] > .95

    def covered(frame):
        return seated(frame) and not frame["words"] and max(frame["mouthHands"]) < 25

    def up(frame):
        return any(word == "AAAH!" for word in frame["words"])

    def down(frame):
        return any(word.startswith("aah") for word in frame["words"])

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(fixture + bridge)

        def run(events, length=3, speed=0, stop=0, click=-1):
            url = (ROOT / "index.html").as_uri() + "#film"
            if page.url.startswith((ROOT / "index.html").as_uri()):
                page.reload()   # same-URL hash navigation does not reload; start each run fresh
            else:
                page.goto(url)
            return page.evaluate(render, dict(events=events, length=length, speed=speed, stop=stop, click=click))

        held = run([(i / 30, 1) for i in range(120)], length=5)
        fs = held["frames"]
        plateau = [f for f in fs if 1.7 <= f["t"] <= 4]
        end = max(f["t"] for f in fs if f["words"])
        check("held words and mouth", held["starts"] == 1 and all(up(f) and f["open"] > .8 and seated(f)
              and abs(f["voice"] - 1.6) < .04 for f in plateau) and 4.2 < end < 4.35,
              f"starts={held['starts']} held_frames={len(plateau)} last_words_s={end:.3f}")

        r = run([[0, 1], [.8, -1], [.86, 1], [1, -1], [1.22, -1]])
        fs = r["frames"]
        switch = next((f["t"] for f in fs if any(w.startswith("ooh") for w in f["words"])), None)
        check("direction debounce", r["starts"] == 1 and switch is not None and 1.13 <= switch <= 1.18
              and any(down(f) and seated(f) for f in fs if f["t"] >= 1.15),
              f"first down words_s={switch} starts={r['starts']}")

        r = run([[0, 1], [1.2, 0]])
        f = r["frames"][72]
        check("mute takeover", r["starts"] == 1 and f["say"] == 0 and not f["words"]
              and any(covered(f) for f in r["frames"][72:86]), f"words_on_mute={f['words']} starts={r['starts']}")

        for say, words in ((1, up), (-1, down)):
            # One call while moving lets Original reach its approved seated call after stopping;
            # a repeated call ends on the quiet timer while fast movement is still decelerating.
            r = run([[0, say]], length=4, speed=230, stop=1.35)
            fs = r["frames"]
            moving = [f for f in fs if 1.15 <= f["t"] < 1.35]
            calling = [f for f in fs if f["t"] >= 1.35 and words(f) and seated(f)]
            final = fs[-1]
            good = (r["starts"] == 1 and len(moving) > 0 and len(calling) > 0
                    and all(words(f) and f["gap"] < 30 for f in moving)
                    and all(f["gap"] < 1 for f in calling)
                    and final["gap"] < .05 and not final["words"]
                    and final["call"] < .05 and final["down"] < .05)
            check(f"moving words and then sit ({say})", good,
                  f"starts={r['starts']} moving_gap_px={max(f['gap'] for f in moving):.2f} "
                  f"seated_call_frames={len(calling)} seated_gap_px={max((f['gap'] for f in calling), default=float('inf')):.3f} "
                  f"final_gap_px={final['gap']:.3f} final_call={final['call']:.2f} final_down={final['down']:.2f} "
                  f"final_words={final['words']}")

        for stop in (1.7, 2.2):
            r = run([[0, 0]], length=4, speed=210, stop=stop)
            frames = r["frames"]
            mouth = next((f["t"] for f in frames if covered(f)), None)
            check(f"moving mute stop at {stop}s", (mouth is not None and stop <= mouth < stop + .9)
                  if stop < 2 else mouth is None, f"first covered mouth_s={mouth}")

        r = run([[0, 1], [.8, 1], [1, 'pause'], [1.1, 0], [1.2, 'resume']])
        check("pause clears volume", r["starts"] == 1 and not any(f["words"] for f in r["frames"][60:]),
              f"starts={r['starts']}")
        r = run([[0, 1]], click=72)
        f = r["frames"][72]
        check("click interrupts rendered words", up(r["frames"][71]) and not f["words"] and f["tap"] < .03,
              f"tap={f['tap']:.3f} words_after={f['words']}")
        r = run([[-1, None]], length=1)
        check("no valid volume change", r["starts"] == 0 and not any(f["words"] or f["call"] for f in r["frames"])
              and not errors, f"starts={r['starts']} page_errors={errors}")
        browser.close()

    log(f"visual totals: {sum(results)} PASS, {len(results) - sum(results)} FAIL")
    return all(results)


def check_sources():
    log("== sources: no reaction at app start; real system volume changes from media keys and endpoint/slider changes trigger the approved animation ==")
    ep = Endpoint()
    orig = (ep.level(), ep.mute())
    time.sleep(0.3)
    _, p, watching = start_app("vol-sources", replace=True, level=0.35)
    ok = watching
    try:
        good = watching and abs(ep.level() - 0.35) < 0.002 and not ep.mute()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" watching log={p.wait_log('volume: watching system volume', 1)}; endpoint left untouched at launch level={ep.level():.3f} muted={ep.mute()}")
        time.sleep(1.2)
        good = len(starts(p)) == 0 and len(detected(p)) == 0
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" no reaction at app start after 1.2 s: starts={len(starts(p))} detections={len(detected(p))}")
        # --- volume up key (synthetic media key through Windows)
        lv0 = ep.level()
        press_key(VK_VOLUME_UP)
        got = wait_starts(p, 1)
        lv1 = ep.level()
        good = got and len(starts(p)) == 1 and "say=1" in starts(p)[0] and len(detected(p, "up")) >= 1 and lv1 > lv0
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" volume-up key: system level {lv0:.3f}->{lv1:.3f}; starts={len(starts(p))} detected_up={len(detected(p, 'up'))} start={starts(p)[0].split('] ')[-1] if starts(p) else None}")
        # --- volume down key, after the first reaction finished (not restarted)
        time.sleep(2.6)
        lv0 = ep.level()
        press_key(VK_VOLUME_DOWN)
        got = wait_starts(p, 2)
        lv1 = ep.level()
        good = got and len(starts(p)) == 2 and "say=-1" in starts(p)[1] and len(detected(p, "down")) >= 1 and lv1 < lv0
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" volume-down key: system level {lv0:.3f}->{lv1:.3f}; starts={len(starts(p))} detected_down={len(detected(p, 'down'))} start={starts(p)[1].split('] ')[-1] if len(starts(p)) > 1 else None}")
        # --- mute key: mutes and covers mouth (say=0)
        time.sleep(2.6)
        press_key(VK_VOLUME_MUTE)
        got = wait_starts(p, 3)
        muted = ep.mute()
        good = got and muted and len(starts(p)) == 3 and "say=0" in starts(p)[2] and len(detected(p, "mute")) >= 1
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" mute key: system muted={muted}; starts={len(starts(p))} detected_mute={len(detected(p, 'mute'))} start={starts(p)[2].split('] ')[-1] if len(starts(p)) > 2 else None}")
        # --- unmute key alone: no approved reaction, no extra start
        time.sleep(2.6)
        n_before = len(starts(p))
        press_key(VK_VOLUME_MUTE)
        time.sleep(0.8)
        unmuted = not ep.mute()
        good = unmuted and len(starts(p)) == n_before
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" unmute key alone: system muted={ep.mute()} starts {n_before}->{len(starts(p))} (no unmute animation)")
        # --- endpoint changes (what the Windows volume slider drives): up, then down
        time.sleep(0.4)
        cur = ep.level()
        ep.set_level(min(0.9, cur + 0.08))
        got_up = wait_starts(p, n_before + 1)
        lvl = ep.level()
        time.sleep(2.6)
        ep.set_level(max(0.1, lvl - 0.08))
        got_down = wait_starts(p, n_before + 2)
        good = got_up and got_down and "say=1" in starts(p)[n_before] and "say=-1" in starts(p)[n_before + 1]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" endpoint (slider) changes: starts {n_before}->{len(starts(p))} say=1 then say=-1; level {cur:.3f}->{lvl:.3f}->{ep.level():.3f}")
        # --- endpoint mute (slider/flyout mute button) and unmute alone
        time.sleep(2.6)
        n_before = len(starts(p))
        ep.set_mute(True)
        got_mute = wait_starts(p, n_before + 1)
        time.sleep(2.6)
        ep.set_mute(False)
        time.sleep(0.8)
        good = got_mute and "say=0" in starts(p)[n_before] and len(starts(p)) == n_before + 1 and not ep.mute()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" endpoint mute/unmute: starts {n_before}->{len(starts(p))} say=0 on mute, none on unmute; muted={ep.mute()}")
    finally:
        finish(ep, orig, p)
    return ok


def check_coalesce():
    log("== coalesce: held/repeated changes form one continuous reaction, finish shortly after changes stop, never restart each step ==")
    ep = Endpoint()
    orig = (ep.level(), ep.mute())
    time.sleep(0.3)
    _, p, watching = start_app("vol-coalesce", replace=True, level=0.30)
    ok = watching
    try:
        time.sleep(0.8)
        n0 = len(starts(p))
        # --- rapid burst: 12 endpoint steps 50 ms apart (0.6 s)
        d0 = len(detected(p))
        t0 = time.perf_counter()
        for i in range(12):
            ep.set_level(0.31 + 0.01 * i)
            time.sleep(0.05)
        burst_end = time.perf_counter()
        got = wait_starts(p, n0 + 1, 1.5)
        time.sleep(0.6)
        d1 = len(detected(p))
        good = got and len(starts(p)) == n0 + 1 and "say=1" in starts(p)[n0] and d1 - d0 >= 6
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" rapid burst ({d1 - d0} system changes in {burst_end - t0:.2f} s): starts +{len(starts(p)) - n0} (one reaction), first within {burst_end - t0:.2f} s")
        # after the animation has finished, a new change starts a fresh reaction (not before)
        time.sleep(max(0.0, 2.5 - (time.perf_counter() - t0)))
        ep.set_level(0.30)
        got2 = wait_starts(p, n0 + 2, 1.5)
        good = got2 and "say=-1" in starts(p)[n0 + 1]
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" change after idle: new reaction starts={len(starts(p)) - n0}")
        # --- long held-like stream: 42 endpoint changes, 80 ms apart (3.4 s)
        time.sleep(2.5)
        n1 = len(starts(p))
        d0 = len(detected(p))
        stream_start = time.perf_counter()
        for i in range(42):
            ep.set_level(0.25 if i % 2 == 0 else 0.55)
            time.sleep(0.08)
        stream_end = time.perf_counter()
        time.sleep(2.7)
        total = len(starts(p)) - n1
        d1 = len(detected(p))
        good = total == 1 and d1 - d0 >= 30
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" held stream ({d1 - d0} system changes over {stream_end - stream_start:.2f} s): reactions={total} (expected 1)")
        # next single change after everything settled starts fresh
        wait_starts(p, n1 + total + 1, 0.1)
        ep.set_level(0.40)
        got3 = wait_starts(p, n1 + total + 1, 1.5)
        good = got3
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" fresh reaction after stream settles: starts total={len(starts(p))}")
    finally:
        finish(ep, orig, p)
    return ok


def check_paused():
    log("== paused: no volume reaction while paused, nothing queued on Resume, a reaction interrupted by Pause starts fresh after Resume ==")
    ep = Endpoint()
    orig = (ep.level(), ep.mute())
    time.sleep(0.3)
    _, p, watching = start_app("vol-paused", replace=True, level=0.35)
    ok = watching
    try:
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        time.sleep(0.6)
        labels, clicked = tt.choose(tray, "Pause")
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.4)
        n0 = len(starts(p))
        # changes while paused from both sources
        press_key(VK_VOLUME_UP); time.sleep(0.25)
        press_key(VK_VOLUME_DOWN); time.sleep(0.25)
        cur = ep.level()
        ep.set_level(min(0.9, cur + 0.07)); time.sleep(0.25)
        press_key(VK_VOLUME_MUTE); time.sleep(0.25)
        if ep.mute():
            ep.set_mute(False); time.sleep(0.25)
        time.sleep(1.0)
        good = labels == tt.EXPECTED_RUN and clicked and plog and len(starts(p)) == n0 and len(ignored_paused(p)) >= 3
        good = good and dt.cursor_state() == "normal" and not tt.overlay_visible() and p.alive()
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" while paused: ignored detections={len(ignored_paused(p))}, starts stayed {n0}, cursor={dt.cursor_state()}, overlay hidden={not tt.overlay_visible()}")
        # Resume: nothing queued
        labels, clicked = tt.choose(tray, "Resume")
        rlog = p.wait_log("resumed", 3)
        hlog = p.wait_log("normal pointer hidden (watcher ready, shortcut registered)", 3)
        time.sleep(1.1)
        good = labels == tt.EXPECTED_PAUSED and clicked and rlog and hlog and len(starts(p)) == n0 and dt.cursor_state() == "replaced"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: no queued reaction (starts {n0}->{len(starts(p))}), cursor={dt.cursor_state()}")
        # fresh change after Resume reacts
        ep.set_level(min(0.9, ep.level() + 0.06))
        got = wait_starts(p, n0 + 1)
        good = got
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" first change after Resume: starts {n0}->{len(starts(p))} ({starts(p)[-1].split('] ')[-1] if starts(p) else None})")
        # Pause in the middle of a reaction cancels it; change shortly after Resume must react fresh
        t_start = time.perf_counter()
        time.sleep(0.4)
        tt.choose(tray, "Pause")
        p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.5)
        tt.choose(tray, "Resume")
        p.wait_log("resumed", 3)
        time.sleep(0.25)
        elapsed = time.perf_counter() - t_start
        n_before = len(starts(p))
        ep.set_level(max(0.1, ep.level() - 0.05))
        got = wait_starts(p, n_before + 1, 1.5)
        good = got and elapsed < 1.8
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause cancels active reaction: change {elapsed:.2f} s after original start still starts fresh (starts {n_before}->{len(starts(p))})")
    finally:
        finish(ep, orig, p)
    return ok


def check_clicks():
    log("== clicks+recovery: volume reaction does not delay or move clicks; pointer restore on Pause/Quit still works ==")
    ep = Endpoint()
    orig = (ep.level(), ep.mute())
    dt.park()
    primary = next(m for m in dt.monitors() if m[1] == 0 and m[2] == 0)
    name, l, t, r, b, _ = primary
    dt.make_targets([primary])
    pt = ((l + r) // 2 + 40, (t + b) // 2)
    time.sleep(0.3)
    p = None
    try:
        ep.set_mute(False)
        ep.set_level(0.35)
        time.sleep(0.25)
        p = dt.Punch("vol-clicks", replace=True)
        ok = p.wait_log("volume: watching system volume", 8) is not None
        if not dt.start_replace(p):
            return False
        tray = tt.find_tray_hwnd(p.pid)
        for button, dn, up, nm in ((0, 0x0002, 0x0004, "left"), (2, 0x0008, 0x0010, "right"), (1, 0x0020, 0x0040, "middle")):
            assert dt.set_cursor(pt[0] - 140, pt[1])
            time.sleep(.6)
            before = len(starts(p))
            ep.set_level(ep.level() + .04)
            reacting = wait_starts(p, before + 1)
            time.sleep(.35)
            for x in range(pt[0] - 140, pt[0], 10):
                assert dt.set_cursor(x, pt[1])
                time.sleep(.01)
            assert dt.set_cursor(*pt)
            point = dt.cursor_pos()
            hwnd = user32.GetAncestor(user32.WindowFromPoint(wt.POINT(*point)), 2)
            title = ctypes.create_unicode_buffer(256)
            classname = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, len(title))
            user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
            user32.GetClassNameW(hwnd, classname, len(classname))
            if point != pt or dt.target_at(*point) != name:
                ok = False
                log(f"FAIL moving {nm}: expected={pt} pointer={point} actual=None "
                    f"window_hwnd={hwnd} class={classname.value!r} title={title.value!r}; click skipped")
                continue
            dt.events.clear()
            tap_before = len(p.notes())
            t0 = time.perf_counter()
            tt.send_mouse(dn, up)
            # Move on once Windows accepts the input, without waiting for Punch's tap.
            assert dt.set_cursor(pt[0] + 20, pt[1])
            end = t0 + .2
            while time.perf_counter() < end and not any(e["kind"] == "up" and e["button"] == button for e in dt.events):
                time.sleep(.001)
            downs = [e for e in dt.events if e["kind"] == "down" and e["button"] == button]
            ups = [e for e in dt.events if e["kind"] == "up" and e["button"] == button]
            elapsed = (downs[0]["t"] - t0) * 1000 if downs else None
            actual = [e["screen"] for e in downs]
            exact = actual == [pt] and len(ups) == 1 and ups[0]["screen"] == pt
            time.sleep(.08)
            tap = p.notes()[tap_before:] == [(button, button - 1, 0.0)]
            good = reacting and exact and elapsed is not None and 0 <= elapsed < 100 and tap and dt.cursor_state() == "replaced"
            ok = ok and good
            log(f"{'PASS' if good else 'FAIL'} moving {nm}: expected={pt} pointer={point} actual={actual} "
                f"window_hwnd={hwnd} class={classname.value!r} title={title.value!r} latency_ms={elapsed} immediate_tap={tap}")
        # Pause during a reaction: pointer restored, animation/click handling stopped
        ep.set_level(0.55)
        time.sleep(0.3)
        labels, clicked = tt.choose(tray, "Pause")
        dtr = dt.wait_state("normal", 2.0, step=0.01)
        plog = p.wait_log("paused: was_replacing=true normal pointer restored=true", 3)
        time.sleep(0.3)
        hidden = not tt.overlay_visible()
        good = labels == tt.EXPECTED_RUN and clicked and dtr is not None and plog and hidden and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Pause during reaction: normal pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms, overlay hidden={hidden}")
        tt.choose(tray, "Resume")
        p.wait_log("resumed", 3)
        replaced = dt.wait_state("replaced", 4.0, step=0.01)
        good = replaced is not None
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Resume: pointer replaced in {replaced * 1000 if replaced is not None else 'TIMEOUT'} ms")
        # Quit during a fresh reaction: pointer restored and processes exit
        ep.set_level(0.30)
        wait_starts(p, len(starts(p)) + 1, 2.0)
        time.sleep(0.3)
        wp = p.watcher_pid()
        labels, clicked = tt.choose(tray, "Quit")
        dtr = dt.wait_state("normal", 3.0, step=0.01)
        try:
            p.p.wait(3)
        except Exception:
            pass
        exited = not p.alive()
        gone = dt.wait_gone(wp, 2.5)
        good = clicked and dtr is not None and dtr <= 2.0 and exited and gone and dt.cursor_state() == "normal"
        ok = ok and good
        log(("PASS" if good else "FAIL") + f" Quit during reaction: normal pointer in {dtr * 1000 if dtr is not None else 'TIMEOUT'} ms (limit 2000), exited={exited}, watcher exited={gone}")
    finally:
        if p is not None:
            try:
                p.close()
            finally:
                dt.close_targets()
        ep.set_mute(orig[1])
        ep.set_level(orig[0])
        dt.restore_cursors()
    return ok


TESTS = {
    "visual": check_visual,
    "sources": check_sources,
    "coalesce": check_coalesce,
    "paused": check_paused,
    "clicks": check_clicks,
}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(TESTS) if which == "all" else which.split(",")
    results = {}
    original = wt.POINT()
    live = any(name != "visual" for name in names)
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
