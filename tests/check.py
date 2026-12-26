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
    fx, fy = page.evaluate("[file.x + 38, file.y + 25]")
    page.mouse.move(fx, fy)
    page.wait_for_timeout(900)
    page.mouse.down()
    says(page, "Moving your file")
    page.mouse.move(500, 300, steps=30)
    page.mouse.up()
    near(page, 500, 300)
    says(page, "Zzz")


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


def touch(browser):
    page = open_page(browser, viewport={"width": 390, "height": 700}, has_touch=True, is_mobile=True)
    page.touchscreen.tap(80, 500)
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
    for button, text in [("hug", "Walking"), ("drag", "Dragging"), ("carry", "Carrying"), ("tap", "Tap!"), ("sleep", "Zzz"), ("dizzy", "Dizzy")]:
        page.tap(f"[data-do={button}]")
        says(page, text)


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
    step("startDizzy()", 20)
    keep("dizzy wobble")
    for name, dx, dy in DIRS:   # the one spin passes every direction
        yaw = page.evaluate(f"Math.atan2({dx}, {dy})")
        step(f"startDizzy(); while (pet.dizzy < SPIN || Math.abs(wrap(pet.yaw - {yaw})) > .12) {{ update(1 / 240); if (pet.dizzy > SIT) throw Error('never faced {name}'); }}", 0)
        keep(f"dizzy spin {name}")
    step("while (pet.dizzy < SIT + .2) update(1 / 60)", 0)
    keep("dizzy thud")
    step("", 30)
    keep("dizzy sit")
    step("", 60)
    keep("after dizzy")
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
    touch(browser)
    poses(browser)
    browser.close()
assert not errors, errors
print("all good")
