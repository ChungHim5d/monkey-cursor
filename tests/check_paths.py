"""Fails if a built program holds this PC's user name, profile folder or project folder.

python tests/check_paths.py [files...]   (default: the release programs)
"""
import getpass
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
release = ROOT / "desktop/target/release"
files = [pathlib.Path(a) for a in sys.argv[1:]] or [release / "monkey-cursor.exe", release / "mc-watch.exe"]
needles = {getpass.getuser(), str(pathlib.Path.home()), str(ROOT), ROOT.parent.name, ".rustup\\toolchains"}
bad = 0
for f in files:
    data = f.read_bytes().lower().replace(b"/", b"\\")
    for n in sorted(needles):
        n = n.lower().replace("/", "\\")
        for enc in ("utf-8", "utf-16-le"):
            # "chunghim5d" is the public GitHub name in the update link, not the Windows user.
            tail = "(?!him5d)" if n == getpass.getuser().lower() else ""
            hits = [m.start() for m in re.finditer(re.escape(n.encode(enc)) + tail.encode(enc), data)]
            if hits:
                bad += 1
                sample = data[max(0, hits[0] - 40):hits[0] + 80].decode("latin-1").replace("\0", "")
                print(f"{f.name}: {len(hits)} x {n!r} ({enc}) e.g. {sample!r}")
print("FAIL" if bad else "PASS", "private paths in", ", ".join(f.name for f in files))
sys.exit(1 if bad else 0)
