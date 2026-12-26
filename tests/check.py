"""Behaviour checks, then a sheet of every pose in docs/poses.png."""
import base64, io
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").as_uri()
DIRS = [("left", -1, 0), ("down-left", -1, 1), ("down", 0, 1), ("down-right", 1, 1),
        ("right", 1, 0), ("up-right", 1, -1), ("up", 0, -1), ("up-left", -1, -1)]
errors = []


def open_page(browser, url=URL, **options):
    page = browser.new_context(**options).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "assert") else None)
    page.goto(url)
    page.wait_for_timeout(300)
    return page


def says(page, text):
    page.wait_for_function("t => document.getElementById('state').textContent.includes(t)", arg=text, timeout=9000)


def near(page, x, y):
    fx, fy = page.evaluate("[file.x, file.y]")
    assert abs(fx + 38 - x) < 2 and abs(fy + 25 - y) < 2, f"file at {fx + 38}, {fy + 25}, wanted {x}, {y}"


def mouse(browser):
    page = open_page(browser, viewport={"width": 900, "height": 600})
    page.mouse.move(300, 300)
    page.mouse.move(680, 345, steps=30)
    page.wait_for_timeout(700)
    x, y = page.evaluate("[pet.x, pet.y]")
    assert abs(x - 680) < 1 and abs(y - 345) < 1, "he is not on the pointer"
    page.mouse.click(680, 345)
    says(page, "Tap!")
    assert page.evaluate("pet.paw") == -1, "left click used the wrong hand"
    page.evaluate("pet.tap = 9")
    page.mouse.click(680, 345, button="middle")
    says(page, "Tap!")
    assert page.evaluate("pet.paw") == 0, "middle click did not use the toy"
    page.evaluate("pet.tap = 9; addEventListener('contextmenu', e => window.menu = e.defaultPrevented)")
    page.mouse.click(680, 345, button="right")
    says(page, "Tap!")
    assert page.evaluate("pet.paw") == 1, "right click used the wrong hand"
    assert page.evaluate("window.menu"), "the browser menu covers him"
    for turn, text in ((-100, "Climbing"), (100, "Sliding down")):
        page.mouse.wheel(0, turn)
        says(page, text)
        page.wait_for_timeout(200)
        x, y = page.evaluate("[pet.x, pet.y]")
        assert abs(x - 680) < 1 and abs(y - 345) < 1, "scrolling moved him off the pointer"
    page.mouse.click(680, 345)
    says(page, "Tap!")
    page.mouse.wheel(0, -100)
    says(page, "Climbing")
    page.wait_for_function("pet.set === 1 && pet.high > 0")
    page.wait_for_function("pet.set === 0")
    assert page.evaluate("pet.scroll > HANG && pet.vine === 0 && pet.high === 0"), "he took the toy before he was back on the ground"
    page.evaluate("pet.load = 60")
    says(page, "Loading")
    page.mouse.move(640, 330, steps=20)
    page.wait_for_function("pet.wheel === 0")   # he still follows the pointer and clicks while the computer is busy
    says(page, "Loading")
    x, y = page.evaluate("[pet.x, pet.y]")
    assert abs(x - 640) < 1 and abs(y - 330) < 1, "loading left the pointer behind"
    page.mouse.click(640, 330)
    says(page, "Tap!")
    says(page, "Loading")
    page.wait_for_timeout(5500)
    assert page.evaluate("pet.wheel === 1 && pet.rest === 0"), "he sat down or slept while loading"
    page.evaluate("pet.load = 0")
    says(page, "Cuddling")
    for say, text in ((1, "Volume up"), (-1, "Volume down"), (0, "Muted")):
        page.evaluate(f"startVoice({say})")
        says(page, text)
        page.wait_for_function("pet.call === 1")
    page.mouse.click(640, 330)
    says(page, "Tap!")
    page.wait_for_function("pet.call === 0 && pet.tap > .6")
    fx, fy = page.evaluate("[file.x + 38, file.y + 25]")
    page.mouse.move(fx, fy)
    page.wait_for_timeout(900)
    page.mouse.down()
    says(page, "Moving your file")
    page.mouse.move(500, 300, steps=30)
    page.mouse.wheel(0, -100)
    page.wait_for_timeout(100)
    assert page.evaluate("got && pet.set === 0"), "he climbed with a file in his hand"
    page.mouse.up()
    near(page, 500, 300)
    says(page, "Zzz")
    page.wait_for_function("pet.rest === 1")
    page.mouse.move(560, 330, steps=8)
    says(page, "Waking up")
    page.wait_for_function("pet.wake > PICK")
    x, y = page.evaluate("[pet.x, pet.y]")
    assert abs(x - 560) < 1 and abs(y - 330) < 1, "waking moved him off the pointer"
    page.wait_for_function("pet.wake > WOKEN + .3")
    assert page.evaluate("pet.rest === 0 && pet.lay === 0"), "not back to normal after waking"
    page.evaluate("idle = 5; pet.rest = 1")
    page.wait_for_timeout(100)
    page.mouse.move(600, 330, steps=8)
    says(page, "Waking up")
    page.mouse.down()
    says(page, "Tap!")
    page.mouse.up()


def shake(browser):
    page = open_page(browser, viewport={"width": 900, "height": 600})
    dizzy = lambda: page.evaluate("pet.dizzy < DAZED")
    sweep = lambda pause: [(page.mouse.move(x, 300), page.wait_for_timeout(pause)) for x in [350, 550] * 4]
    sweep(300)
    assert not dizzy(), "slow back and forth made him dizzy"
    page.evaluate("grab = [0, 0]")
    sweep(20)
    assert not dizzy(), "dizzy while holding a file"
    page.evaluate("drop(); file.x = file.y = 20")
    page.wait_for_timeout(900)
    sweep(20)
    says(page, "Dizzy")
    page.mouse.move(620, 320)
    page.wait_for_timeout(400)
    x, y = page.evaluate("[pet.x, pet.y]")
    assert abs(x - 620) < 1 and abs(y - 320) < 1, "dizzy moved him off the pointer"
    page.wait_for_function("pet.dizzy > DAZED + .6")
    rest, daze, drag = page.evaluate("[pet.rest, pet.daze, pet.drag]")
    assert rest == daze == drag == 0, "not back to normal after dizzy"
    page.mouse.click(620, 320)
    says(page, "Tap!")


def run(browser):
    page = open_page(browser, viewport={"width": 900, "height": 600})
    def cross(step):   # to the right in small steps, one a frame
        page.mouse.move(60, 200)
        page.wait_for_timeout(700)
        ran = page.evaluate("""step => new Promise(done => {
            let x = 60, ran = false;
            const go = () => { x += step; dispatchEvent(new PointerEvent('pointermove', {pointerType: 'mouse', clientX: x, clientY: 200})); ran ||= pet.running; x < 800 ? setTimeout(go, 16) : done(ran); };
            go();
        })""", step)
        return ran
    assert not cross(4), "he ran after a slow mouse"
    assert cross(30), "he did not run after a fast mouse"
    page.wait_for_timeout(700)
    x, y, still_running = page.evaluate("[pet.x, pet.y, pet.run]")
    assert abs(x - 810) < 31 and abs(y - 200) < 1 and still_running == 0, "he did not stop on the pointer"
    page.evaluate("grab = [0, 0]")
    assert not cross(30), "he ran with a file"


def touch(browser):
    page = open_page(browser, viewport={"width": 390, "height": 700}, has_touch=True, is_mobile=True)
    page.tap("[data-do=dizzy]")   # before he has ever moved
    page.wait_for_function("pet.dizzy > -.7")
    page.tap("[data-do=tap]")
    page.wait_for_timeout(100)
    assert page.evaluate("pet.trail.every(isFinite)"), "a tap in the middle of the spin lost the toy"
    page.wait_for_function("label.textContent !== 'Tap!'")
    page.touchscreen.tap(80, 420)
    says(page, "Tap!")
    fx, fy = page.evaluate("[file.x + 38, file.y + 25]")
    cdp = page.context.new_cdp_session(page)
    send = lambda kind, *points: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in points]})
    send("touchStart", (fx, fy))
    says(page, "Moving your file")
    for i in range(1, 31):
        send("touchMove", (fx + i * 4, fy + i * 5))
        page.wait_for_timeout(14)
    send("touchEnd")
    near(page, fx + 120, fy + 150)
    page.wait_for_timeout(400)   # Chromium can swallow the click of a tap right after a drag
    for button, text in [("hug", "Walking"), ("drag", "Dragging"), ("carry", "Carrying"), ("run", "Running"), ("tap", "Tap!"), ("middle", "Tap!"), ("right", "Tap!"), ("up", "Climbing"), ("down", "Sliding down"), ("load", "Loading"), ("louder", "Volume up"), ("softer", "Volume down"), ("mute", "Muted"), ("sleep", "Zzz"), ("dizzy", "Dizzy"), ("wake", "Waking up")]:
        page.tap(f"[data-do={button}]")
        says(page, text)
        assert page.evaluate("pet.paw") == {"middle": 0, "right": 1}.get(button, -1) or button not in ("tap", "middle", "right"), f"{button} used the wrong hand"
        page.wait_for_function("label.textContent !== 'Tap!'")


def poses(browser):
    page = open_page(browser, URL + "#film", viewport={"width": 390, "height": 600})
    shots = []

    def step(js, frames):
        page.evaluate(f"() => {{ {js}; for (let i = 0; i < {frames}; i++) update(1 / 60); draw(); }}")

    def keep(name):
        data = page.evaluate("cv.toDataURL()")
        art = Image.open(io.BytesIO(base64.b64decode(data.split(",")[1])))
        shot = Image.new("RGB", art.size, "#e8f3df")
        shot.paste(art, mask=art)
        ImageDraw.Draw(shot).text((8, 6), name, fill="#2f3b25")
        shots.append(shot)

    step("goal.x = pet.x = 190; goal.y = pet.y = 300; goal.slow = true", 30)
    keep("stand")
    for walk, before in [("drag", "hug"), ("carry", "drag"), ("hug", "carry")]:
        for name, dx, dy in DIRS:
            step(f"pet.mode = '{before}'; pet.moving = false; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
            keep(f"{walk} {name}")
    step("goal.x = pet.x; goal.y = pet.y", 80)
    step("startTap()", 13)
    keep("tap")
    step("", 140)
    keep("sit")
    step("idle = 5", 180)
    keep("sleep")
    step("idle = 0", 60)
    for name, dx, dy in DIRS:   # he hugs the toy, spins three times, ends facing you, then never turns again
        step(f"pet.dizzy = 9; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
        step("startDizzy()", 14)
        keep(f"dizzy from {name}")
        page.evaluate("startDizzy()")
        assert page.evaluate("() => { while (pet.dizzy < -.9) update(1 / 60); return pet.drag + pet.carry; }") == 0, f"toy not hugged in the turn from {name}"
        page.evaluate("startDizzy()")
        turned, after = page.evaluate("() => { const sum = [0, 0]; while (pet.dizzy < DAZED) { const y = pet.yaw, i = +(pet.dizzy >= 0); update(1 / 60); sum[i] += Math.abs(wrap(pet.yaw - y)); } return sum; }")
        assert 18.5 < turned < 22.3 and after < .1, f"dizzy from {name} turned {turned:.1f}, then {after:.1f} radians"
        assert page.evaluate("pet.rest") > .9, "he did not fall onto the toy"
    step("", 60)
    step("startDizzy()", 0)
    for name, at in [("spin", -.6), ("drop 1", -.2), ("drop 2", -.12), ("drop 3", -.04), ("sway", .3), ("sway back", .6), ("knees go", .85), ("plop", 1.25), ("falls", 1.4), ("lands on the toy", 1.6), ("stars", 2.2)]:
        step(f"while (pet.dizzy < {at}) update(1 / 60)", 0)
        keep(f"dizzy {name}")
    step("", 70)
    keep("after dizzy")
    for name, dx, dy in DIRS:   # two moments of each stride
        chase = f"goal.slow = false; const go = () => {{ goal.x = pet.x + {dx} * 60; goal.y = pet.y + {dy} * 60; update(1 / 60); }}; "
        step(chase + "for (let i = 0; i < 60; i++) go(); while (sin(pet.step) < .95) go()", 0)
        keep(f"run {name}")
        step(chase + "while (sin(pet.step) > -.95) go()", 0)
        keep(f"run {name} push")
    step("goal.x = pet.x; goal.y = pet.y; pet.wake = -1.9", 0)
    for name, at in [("sits up", .2), ("yawn", .8), ("scratch", 1.75), ("reach", 2.5), ("pick up 1", 2.65), ("pick up 2", 2.75), ("pick up 3", 2.9), ("stand", 3.1)]:
        step(f"while (pet.wake < {at}) update(1 / 60)", 0)
        keep(f"wake {name}")
    for name, dx, dy in DIRS:   # the mouse keeps going while he wakes, then he sets off after it
        step(f"pet.rest = 1; idle = 6; for (let i = 0; i < 2 || pet.wake < WOKEN + .2; i++) {{ goal.x = pet.x + {dx} * 9; goal.y = pet.y + {dy} * 9; update(1 / 60); if (i > 400) throw Error('never woke'); }}", 0)
        keep(f"woken, off {name}")
    page.evaluate("""() => { const paint = hand; hand = (from, p, s, lift) => {   // note where each hand is drawn
        const q = view(p); (window.offVine ||= {})[s] = Math.abs(q[0] - SPOT[0]); (window.hands ||= {})[s] = hypot(q[0] - SPOT[0], q[1] + SPOT[1]); paint(from, p, s, lift); };
        const dot = ballAt; ballAt = (q, r, col, lift) => {   // and the toy's nearest paw
        if (col === PAD && r === 6.8) hands[0] = min(hands[0] ?? 999, hypot(q[0] - SPOT[0], q[1] + SPOT[1])); dot(q, r, col, lift); }; window.hands = {}; }""")
    for paw, click in ((-1, "left"), (1, "right"), (0, "middle")):
        for name, dx, dy in DIRS:
            step(f"pet.tap = pet.wake = 9; pet.mode = 'carry'; pet.moving = false; goal.slow = true; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
            step(f"goal.x = pet.x; goal.y = pet.y; startTap({paw}); hands = {{}}", 14)
            off = page.evaluate(f"hands[{paw}]")
            assert off < 5, f"{click} click from {name} lands {off:.1f}px off"
            if paw == 0:
                assert 8 < page.evaluate("hands[-1]") < 22, f"his hand is not on the toy's wrist, middle click from {name}"
            if paw >= 0:
                keep(f"{click} click from {name}")
    for way, move in ((1, "scroll up"), (-1, "scroll down")):
        for name, dx, dy in DIRS:
            step(f"pet.tap = pet.scroll = 9; pet.mode = 'drag'; pet.moving = false; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
            step(f"goal.x = pet.x; goal.y = pet.y; startScroll({way}, -1)", 85)
            off = page.evaluate("max(offVine[-1], offVine[1])")
            assert off < 5, f"{move} from {name}: a hand is {off:.1f}px off the vine"
            assert page.evaluate("pet.high === TOP && pet.set === 1"), f"{move} from {name}: he did not leave the toy and climb"
            keep(f"{move} from {name}")
            if way > 0:
                step("while (pet.set > .5) update(1 / 60)", 0)
                keep(f"picks up, from {name}")
    for name, dx, dy in DIRS:
        step(f"pet.tap = pet.scroll = 9; pet.load = 0; pet.mode = 'drag'; pet.moving = false; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
        step("goal.x = pet.x; goal.y = pet.y; pet.load = 9", 90)
        assert page.evaluate("pet.wheel === 1 && pet.walk > .9 && pet.drag + pet.carry + pet.rest === 0"), f"loading from {name}: he is not jogging in the ring"
        keep(f"loading from {name}")
    page.evaluate("() => { const write = g.fillText.bind(g); g.fillText = (...a) => { (window.sizes ||= []).push(parseFloat(g.font.split(' ')[1])); write(...a); }; }")
    page.evaluate("""() => {   // note the toy's height at both ends, and whether its body jumps in front of or behind his while they overlap
        const up = q => q[1] * cos(PITCH) + q[2] * sin(PITCH), head = toyHead, dot = ballAt, body = boneAt; let front;
        toyHead = (q, ax) => { ends.push(up(q)); head(q, ax); };
        ballAt = (q, r, col, lift) => { if (col === PAD && r === 7) ends.push(up(q)); dot(q, r, col, lift); };
        boneAt = (ps, d, col, lift) => {
            if (d === 44) { window.ends = []; const now = (ps[0][2] + ps[1][2]) / 2 > parts[0][0], over = min(ps[0][0], ps[1][0]) < 40; if (over && pet.down > 0 && pet.down < 1 && front !== undefined && now !== front) window.clips = (window.clips || 0) + 1; front = now; }
            body(ps, d, col, lift); }; }""")
    for say, move in ((1, "volume up"), (-1, "volume down"), (0, "mute")):
        for name, dx, dy in DIRS:
            step(f"pet.tap = pet.voice = 9; pet.load = 0; pet.mode = 'drag'; pet.moving = false; goal.x = pet.x + {dx * 2000}; goal.y = pet.y + {dy * 2000}", 64)
            step(f"goal.x = pet.x = 190; goal.y = pet.y = 300; startVoice({say}); window.sizes = []; window.clips = 0; for (let i = 0; i < 60; i++) {{ update(1 / 60); draw(); }} window.sizes = []", 30)
            sizes = page.evaluate("sizes")
            assert sizes == sorted(sizes, reverse=say < 0) and len(set(sizes)) == (3 if say else 0), f"{move} from {name}: word sizes {sizes}"
            assert page.evaluate("pet.call === 1 && pet.drag + pet.carry === 0 && pet.rest > .4"), f"{move} from {name}: he is not sitting by the toy"
            assert page.evaluate("pet.down === 1 && max(...ends) < 30"), f"{move} from {name}: the toy is not lying flat"
            keep(f"{move} from {name}")
            step("while (pet.voice < VOICE + .6) { update(1 / 60); draw(); }", 0)
            assert page.evaluate("clips === 0 && pet.down === 0"), f"{move} from {name}: the toy cuts through him"
    w, h = shots[0].size
    sheet = Image.new("RGB", (w * 4, h * -(-len(shots) // 4)), "#e8f3df")
    for i, shot in enumerate(shots):
        sheet.paste(shot, (i % 4 * w, i // 4 * h))
    (ROOT / "docs").mkdir(exist_ok=True)
    sheet.save(ROOT / "docs" / "poses.png")


with sync_playwright() as p:
    browser = p.chromium.launch()
    mouse(browser)
    shake(browser)
    run(browser)
    touch(browser)
    poses(browser)
    browser.close()
assert not errors, errors
print("all good")
