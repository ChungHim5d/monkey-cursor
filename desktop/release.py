"""Release build: the programs, a check for private paths, then the Windows installer.

    python desktop/release.py

Plain `cargo build` puts this PC's user name and folders inside the programs.
"""
import os
import pathlib
import subprocess
import sys

DESKTOP = pathlib.Path(__file__).resolve().parent
ROOT = DESKTOP.parent
MAKENSIS = r"C:\Program Files (x86)\NSIS\makensis.exe"

cargo_home = os.environ.get("CARGO_HOME") or pathlib.Path.home() / ".cargo"
flags = ["-C", "target-feature=+crt-static",  # replaces .cargo/config.toml, so repeat it
         f"--remap-path-prefix={cargo_home}=cargo",
         f"--remap-path-prefix={ROOT}=monkey-cursor"]
env = dict(os.environ, CARGO_ENCODED_RUSTFLAGS="\x1f".join(flags))
subprocess.run(["cargo", "build", "--release", "--locked"], cwd=DESKTOP, env=env, check=True)
subprocess.run([sys.executable, ROOT / "tests/check_paths.py"], check=True)
subprocess.run([MAKENSIS, "-V2", "installer.nsi"], cwd=DESKTOP, check=True)
