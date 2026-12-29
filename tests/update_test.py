"""Version 1.3.0 settings sheet: real version beside Check for updates, update states, Download,
auto-check switch, and the Light/Dark theme (which follows Windows until one is picked).

Usage: python tests/update_test.py
Drives desktop/app/src/settings.html in Chromium with a stand-in for the app's invoke
channel. No app is launched and no owner settings are touched.
"""
import json
import pathlib
import sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = (ROOT / "desktop" / "app" / "src" / "settings.html").as_uri()
errors = []
STUB = """
window.__calls = [];
window.__pendingCheck = null;
window.__settings = {pointer:'dot', size:'medium', walks:{drag:true,carry:true,hug:true}, volume:true,
  autostart:false, blocked:false, 'when.battery':true, 'when.present':true, captures:true, 'captures.note':'',
  'when.typing':false, 'update.auto':true, theme:'system', version:'1.3.0', apps:[]};
window.__TAURI__ = {core:{invoke:(name, args) => {
  window.__calls.push([name, args || null]);
  if (name === 'get_settings') return Promise.resolve(JSON.stringify(window.__settings));
  if (name === 'open_apps') return Promise.resolve([]);
  if (name === 'check_update') return new Promise(res => { window.__pendingCheck = res; });
  if (name === 'set_setting') {
    const {key, value} = args;
    if (key.startsWith('walk.')) window.__settings.walks[key.slice(5)] = value === 'true';
    else if (key.startsWith('when.') || ['volume', 'captures', 'autostart', 'update.auto'].includes(key)) window.__settings[key] = value === 'true';
    else window.__settings[key] = value;
    return Promise.resolve(JSON.stringify(window.__settings));
  }
  return Promise.resolve('');
}}};
"""


def open_page(b, color_scheme="light", settings=None, forced=None):
    pg = b.new_page(viewport={"width": 960, "height": 640}, color_scheme=color_scheme)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.add_init_script(STUB)
    if settings:
        pg.add_init_script("Object.assign(window.__settings || {}, %s);" % json.dumps(settings))
    if forced:
        pg.add_init_script("window.__mcTheme = %s;" % json.dumps(forced))   # what the app injects for a saved theme
    pg.goto(PAGE)
    pg.wait_for_timeout(250)
    return pg


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = open_page(b)
        out = {}
        out["version"] = pg.locator("#version").text_content()
        # everything in the settings sheet is reached with the gear: real version sits beside Check for updates
        out["dialog_closed_first"] = not pg.locator("#settings").evaluate("e => e.open")
        pg.locator("#open-settings").click()
        pg.wait_for_timeout(150)
        out["dialog_opened"] = pg.locator("#settings").evaluate("e => e.open")
        cb, vb = pg.locator("#check-updates").bounding_box(), pg.locator("#version").bounding_box()
        out["version_beside_check"] = bool(vb) and abs((vb["y"] + vb["height"] / 2) - (cb["y"] + cb["height"] / 2)) < 12 and 0 <= vb["x"] - (cb["x"] + cb["width"]) < 60
        out["auto_on"] = pg.locator("#update-auto").is_checked()
        out["download_hidden_initial"] = not pg.locator("#download").is_visible()
        # checking → newest
        pg.locator("#check-updates").click()
        pg.wait_for_function("document.querySelector('#update-state').textContent === 'Checking…'")
        out["checking"] = pg.locator("#update-state").text_content()
        out["disabled_while_checking"] = pg.locator("#check-updates").is_disabled()
        pg.evaluate("(() => { const r = window.__pendingCheck; window.__pendingCheck = null; r(JSON.stringify({status:'newest'})); })()")
        pg.wait_for_function("document.querySelector('#update-state').textContent === 'You have the newest version.'")
        out["newest"] = pg.locator("#update-state").text_content()
        out["download_hidden_newest"] = not pg.locator("#download").is_visible()
        out["enabled_after"] = not pg.locator("#check-updates").is_disabled()
        # newer (above 1.4.0): version + Download opens the release page
        pg.locator("#check-updates").click()
        pg.wait_for_function("window.__pendingCheck !== null")
        pg.evaluate("(() => { const r = window.__pendingCheck; window.__pendingCheck = null; r(JSON.stringify({status:'newer', version:'1.4.1'})); })()")
        pg.wait_for_function("document.querySelector('#update-state').textContent === 'Version 1.4.1 is available.'")
        out["newer"] = pg.locator("#update-state").text_content()
        out["download_shown"] = pg.locator("#download").is_visible()
        pg.locator("#download").click()
        pg.wait_for_timeout(50)
        out["download_called"] = ["open_release_page", None] in pg.evaluate("window.__calls")
        # error
        pg.locator("#check-updates").click()
        pg.wait_for_function("window.__pendingCheck !== null")
        pg.evaluate("(() => { const r = window.__pendingCheck; window.__pendingCheck = null; r(JSON.stringify({status:'error'})); })()")
        pg.wait_for_function("document.querySelector('#update-state').textContent === 'Could not check. Try again later.'")
        out["error"] = pg.locator("#update-state").text_content()
        # switch off saves update.auto=false
        pg.locator("#update-auto").click()
        pg.wait_for_timeout(100)
        calls = pg.evaluate("window.__calls")
        out["saved_off"] = ["set_setting", {"key": "update.auto", "value": "false"}] in calls
        # setting update.auto false is shown as off; missing field defaults on
        pg.evaluate("(() => { window.__settings['update.auto'] = false; window.__settings.version = '1.3.0'; })()")
        pg.wait_for_timeout(1100)
        out["auto_off_shown"] = not pg.locator("#update-auto").is_checked()
        pg.evaluate("(() => { delete window.__settings['update.auto']; })()")
        pg.wait_for_timeout(1100)
        out["auto_missing_on"] = pg.locator("#update-auto").is_checked()
        pg.close()

        # theme: follows Windows until Light or Dark is picked; picking applies at once and saves
        pg = open_page(b, color_scheme="dark", settings={"theme": "system"})
        out["follows_dark"] = pg.evaluate("document.documentElement.dataset.theme") == "dark" and pg.locator("#theme-dark").is_checked()
        pg.locator("#open-settings").click()
        out["dialog_still_dark"] = pg.evaluate("document.documentElement.dataset.theme") == "dark"
        pg.locator("label:has(#theme-light)").click()
        pg.wait_for_timeout(150)
        calls = pg.evaluate("window.__calls")
        out["pick_light"] = (pg.evaluate("document.documentElement.dataset.theme") == "light"
                             and ["set_setting", {"key": "theme", "value": "light"}] in calls)
        pg.locator("label:has(#theme-dark)").click()
        pg.wait_for_timeout(150)
        out["pick_dark"] = (pg.evaluate("document.documentElement.dataset.theme") == "dark"
                            and ["set_setting", {"key": "theme", "value": "dark"}] in pg.evaluate("window.__calls"))
        pg.locator("#back").click()
        out["closes_with_back"] = not pg.locator("#settings").evaluate("e => e.open")
        out["theme_stays_after_close"] = pg.evaluate("document.documentElement.dataset.theme") == "dark"
        pg.close()
        pg = open_page(b, color_scheme="dark", settings={"theme": "light"})
        out["saved_light_beats_os_dark"] = pg.evaluate("document.documentElement.dataset.theme") == "light" and pg.locator("#theme-light").is_checked()
        pg.close()
        pg = open_page(b, color_scheme="light", settings={"theme": "system"})
        out["follows_light"] = pg.evaluate("document.documentElement.dataset.theme") == "light" and pg.locator("#theme-light").is_checked()
        pg.close()
        # a saved Light/Dark starts forced to it: clicking the other theme then back must change the screen each time
        for saved, other in (("light", "dark"), ("dark", "light")):
            pg = open_page(b, color_scheme=other, settings={"theme": saved}, forced=saved)
            out[f"{saved}_starts_forced"] = pg.evaluate("document.documentElement.dataset.theme") == saved and pg.locator(f"#theme-{saved}").is_checked()
            pg.locator("#open-settings").click()
            pg.locator(f"label:has(#theme-{other})").click()
            pg.wait_for_timeout(150)
            out[f"{saved}_to_{other}"] = (pg.evaluate("document.documentElement.dataset.theme") == other
                                          and pg.locator(f"#theme-{other}").is_checked()
                                          and ["set_setting", {"key": "theme", "value": other}] in pg.evaluate("window.__calls"))
            pg.locator(f"label:has(#theme-{saved})").click()
            pg.wait_for_timeout(150)
            out[f"{saved}_to_{saved}_again"] = (pg.evaluate("document.documentElement.dataset.theme") == saved
                                                 and pg.locator(f"#theme-{saved}").is_checked()
                                                 and ["set_setting", {"key": "theme", "value": saved}] in pg.evaluate("window.__calls"))
            pg.close()
        b.close()
    good = (out["version"] == "Version 1.3.0" and out["dialog_closed_first"] and out["dialog_opened"] and out["version_beside_check"]
            and out["auto_on"] and out["download_hidden_initial"]
            and out["checking"] == "Checking…" and out["disabled_while_checking"]
            and out["newest"] == "You have the newest version." and out["download_hidden_newest"] and out["enabled_after"]
            and out["newer"] == "Version 1.4.1 is available." and out["download_shown"] and out["download_called"]
            and out["error"] == "Could not check. Try again later." and out["saved_off"]
            and out["auto_off_shown"] and out["auto_missing_on"]
            and out["follows_dark"] and out["dialog_still_dark"] and out["pick_light"] and out["pick_dark"]
            and out["closes_with_back"] and out["theme_stays_after_close"] and out["saved_light_beats_os_dark"] and out["follows_light"]
            and all(out[f"{s}_starts_forced"] and out[f"{s}_to_{o}"] and out[f"{s}_to_{s}_again"] for s, o in (("light", "dark"), ("dark", "light")))
            and not errors)
    print(json.dumps(out, indent=2))
    print("errors:", errors)
    print("PASS" if good else "FAIL", "settings sheet: update footer and theme")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
