"""Writes docs/LICENCES.md, docs/THIRD-PARTY-LICENCES.txt and docs/RUST-STD-COPYRIGHT.html.

Run from anywhere after a dependency or toolchain change:  python tests/make_licences.py
Stops with an error if a shipped crate has no licence text.
"""
import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
UPSTREAM = DOCS / "licences"  # texts the published packages do not carry
NSIS = pathlib.Path(r"C:\Program Files (x86)\NSIS\COPYING")
TARGET = "x86_64-pc-windows-msvc"
BORROWED = {
    "alloc-stdlib": "alloc-stdlib.txt",
    "webview2-com": "webview2-rs.txt",
    "webview2-com-sys": "webview2-rs.txt",
}
NAMES = ("licen", "copying", "copyright", "unlicense", "notice")


def run(*args):
    return subprocess.run(args, cwd=ROOT / "desktop", check=True,
                          capture_output=True, encoding="utf-8").stdout


def text(path):
    return path.read_text(encoding="utf-8", errors="strict").replace("\r\n", "\n").strip() + "\n"


def block(title, body):
    return f"\n{'=' * 78}\n{title}\n{'=' * 78}\n\n{body}"


# Only what ends up inside the programs: no build scripts' or macros' dependencies.
tree = run("cargo", "tree", "--locked", "--offline", "--target", TARGET, "-e", "normal,no-proc-macro",
           "-p", "monkey-cursor", "-p", "mc-watch", "--prefix", "none", "-f", "{p}")
shipped = {(w[0], w[1][1:]) for w in (line.split() for line in tree.splitlines()) if w}
packages = json.loads(run("cargo", "metadata", "--locked", "--offline", "--format-version", "1",
                          "--filter-platform", TARGET))["packages"]
crates = sorted((p for p in packages if (p["name"], p["version"]) in shipped and p["source"]),
                key=lambda p: (p["name"], p["version"]))
assert len(crates) == len(shipped) - 2, "every shipped crate except our two must be found"

rows, out = [], []
for p in crates:
    name, version = p["name"], p["version"]
    folder = pathlib.Path(p["manifest_path"]).parent
    files = sorted(f for f in folder.iterdir() if f.is_file()
                   and f.name.lower().startswith(NAMES) and f.suffix != ".spdx")
    if not files:
        files = [UPSTREAM / BORROWED[name]]  # KeyError: find the real text first
    rows.append(f"| {name} | {version} | {p['license']} |")
    source = f"Source: https://crates.io/crates/{name}/{version}\n"
    out.append(block(f"{name} {version} ({p['license']})",
                     source + "".join(f"\n--- {f.name} ---\n\n{text(f)}" for f in files)))

rust = pathlib.Path(subprocess.check_output(["rustc", "--print", "sysroot"], text=True).strip()) / "share/doc/rust"
rustc = subprocess.check_output(["rustc", "--version"], text=True).strip()
other = [
    (f"Rust standard library, {rustc} (MIT OR Apache-2.0)",
     "Copyright The Rust Project Developers. Notices for everything inside it: RUST-STD-COPYRIGHT.html\n\n"
     + text(rust / "licenses/MIT.txt") + "\n" + text(rust / "licenses/Apache-2.0.txt")),
    ("Microsoft WebView2 loader, SDK 1.0.3800.47: LICENSE", text(UPSTREAM / "webview2-sdk-LICENSE.txt")),
    ("Microsoft WebView2 loader, SDK 1.0.3800.47: NOTICE", text(UPSTREAM / "webview2-sdk-NOTICE.txt")),
    ("NSIS (installer and uninstaller)", text(NSIS)),
]
head = "Licence texts for third-party software shipped with Monkey Cursor. List: LICENCES.md\n"
(DOCS / "THIRD-PARTY-LICENCES.txt").write_text(
    head + "".join(block(t, b) for t, b in other) + "".join(out), encoding="utf-8", newline="\n")
shutil.copyfile(rust / "COPYRIGHT-library.html", DOCS / "RUST-STD-COPYRIGHT.html")
(DOCS / "LICENCES.md").write_text(f"""# Licences of what we ship

Monkey Cursor itself is MIT (`LICENSE`). Full third-party texts: `THIRD-PARTY-LICENCES.txt`
and `RUST-STD-COPYRIGHT.html`; both are installed with the program.

- Rust standard library ({rustc}), MIT OR Apache-2.0.
- Microsoft WebView2 loader (SDK 1.0.3800.47, linked into `monkey-cursor.exe`), BSD-3-Clause.
- Microsoft Visual C++ runtime, linked into both programs under the Visual Studio licence terms
  for distributable code; it has no separate notice file.
- NSIS (installer and uninstaller), zlib/libpng licence.
- The WebView2 runtime is part of Windows and is not shipped.

The {len(crates)} Rust crates compiled into the programs (MPL-2.0 ones are unmodified; their source
is at `https://crates.io/crates/<name>/<version>`):

| Crate | Version | Licence |
|---|---|---|
""" + "\n".join(rows) + "\n", encoding="utf-8", newline="\n")
print(f"{len(crates)} crates")
