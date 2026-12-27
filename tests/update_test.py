"""Version 1.2.0 settings footer: real version, Check for updates states, Download, auto-check switch.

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
  'when.typing':false, 'update.auto':true, version:'1.2.0', apps:[]};
window.__TAURI__ = {core:{invoke:(name, args) => {
  window.__calls.push([name, args || null]);
  if (name === 'get_settings') return Promise.resolve(JSON.stringify(window.__settings));
  if (name === 'check_update') return new Promise(res => { window.__pendingCheck = res; });
  if (name === 'set_setting') return Promise.resolve(JSON.stringify(window.__settings));
  return Promise.resolve('');
}}};
"""


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 920, "height": 940})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.add_init_script(STUB)
        pg.goto(PAGE)
        pg.wait_for_timeout(200)
        out = {}
        out["version"] = pg.locator("#version").text_content()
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
        # newer: version + Download opens the release page
        pg.locator("#check-updates").click()
        pg.wait_for_function("window.__pendingCheck !== null")
        pg.evaluate("(() => { const r = window.__pendingCheck; window.__pendingCheck = null; r(JSON.stringify({status:'newer', version:'1.3.0'})); })()")
        pg.wait_for_function("document.querySelector('#update-state').textContent === 'Version 1.3.0 is available.'")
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
        pg.evaluate("(() => { window.__settings['update.auto'] = false; window.__settings.version = '1.2.0'; })()")
        pg.wait_for_timeout(1100)
        out["auto_off_shown"] = not pg.locator("#update-auto").is_checked()
        pg.evaluate("(() => { delete window.__settings['update.auto']; })()")
        pg.wait_for_timeout(1100)
        out["auto_missing_on"] = pg.locator("#update-auto").is_checked()
        b.close()
    good = (out["version"] == "Version 1.2.0" and out["auto_on"] and out["download_hidden_initial"]
            and out["checking"] == "Checking…" and out["disabled_while_checking"]
            and out["newest"] == "You have the newest version." and out["download_hidden_newest"] and out["enabled_after"]
            and out["newer"] == "Version 1.3.0 is available." and out["download_shown"] and out["download_called"]
            and out["error"] == "Could not check. Try again later." and out["saved_off"]
            and out["auto_off_shown"] and out["auto_missing_on"] and not errors)
    print(json.dumps(out, indent=2))
    print("errors:", errors)
    print("PASS" if good else "FAIL", "settings update footer")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
