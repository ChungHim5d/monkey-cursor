"""Render the approved tray icons (#a-small running, #a-paused) from docs/app-design.html.

Writes 32x32 RGBA raw bytes for the Tauri tray (no PNG decoder dependency in the app) and
PNG previews under reports/. Run from the repo root: python tests/make_tray_icons.py
"""
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "docs" / "app-design.html"
ICON_DIR = ROOT / "desktop" / "app" / "icons"
REPORTS = ROOT / "reports"
SIZE = 32
STATES = [
    ("tray-running", "a-small"),
    ("tray-paused", "a-paused"),
]

SCRIPT = """(href) => {
  if (!document.getElementById('mc-tray-css')) {
    const st = document.createElement('style');
    st.id = 'mc-tray-css';
    st.textContent = 'html,body{background:transparent!important} body>*:not(.mc-tray-render){visibility:hidden!important}';
    document.head.appendChild(st);
  }
  document.querySelectorAll('.mc-tray-render').forEach(e => e.remove());
  const div = document.createElement('div');
  div.className = 'mc-tray-render';
  div.style.cssText = 'position:fixed;left:0;top:0;z-index:99999;background:transparent;';
  div.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="${SIZE}" height="${SIZE}" viewBox="0 0 16 16" style="background:transparent"><use href="#${href}"/></svg>`;
  document.body.appendChild(div);
}
""".replace("${SIZE}", str(SIZE))


def main():
    REPORTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 400, "height": 200})
        page.goto(DESIGN.as_uri())
        for name, symbol in STATES:
            page.evaluate(SCRIPT, symbol)
            svg = page.locator(".mc-tray-render svg")
            box = svg.bounding_box()
            assert box and round(box["width"]) == SIZE and round(box["height"]) == SIZE, box
            png = REPORTS / f"{name}.png"
            page.screenshot(path=str(png), omit_background=True,
                            clip={"x": box["x"], "y": box["y"], "width": SIZE, "height": SIZE})
            img = Image.open(png).convert("RGBA")
            assert img.size == (SIZE, SIZE), img.size
            (ICON_DIR / f"{name}.rgba").write_bytes(img.tobytes())
            print(f"{name}: {symbol} -> {ICON_DIR / (name + '.rgba')} ({len(img.tobytes())} bytes), preview {png}")
        browser.close()
    # preview strip: both states at 16/24/32 px on light and dark, like the design sheet
    preview = Image.new("RGB", (310, 112), "#f3f3f3")
    dark = Image.new("RGB", (310, 112), "#202020")
    preview.paste(dark, (0, 56))
    for row, bg in ((0, preview), (56, preview)):
        x = 16
        for name, _ in STATES:
            icon = Image.open(REPORTS / f"{name}.png").convert("RGBA")
            for px in (16, 24, 32):
                small = icon.resize((px, px), Image.LANCZOS)
                bg.paste(small, (x, row + 48 - px), small)
                x += px + 22
            x += 14
    preview.save(REPORTS / "tray-icons-preview.png")
    print(f"preview: {REPORTS / 'tray-icons-preview.png'}")


if __name__ == "__main__":
    main()
