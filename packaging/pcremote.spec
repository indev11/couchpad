# PyInstaller one-folder build. Run from the repo root:  pyinstaller packaging/pcremote.spec --noconfirm
# Output: dist/Couchpad/Couchpad.exe (+ _internal/ with web/ as data).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
hidden = collect_submodules("pcremote")
if sys.platform == "win32":
    # now-playing imports winrt lazily inside a function, so static analysis misses all of these
    for pkg in ("winrt", "pystray"):
        hidden += collect_submodules(pkg)
    hidden += ["winrt.windows.media.control", "winrt.windows.storage.streams", "winrt.windows.foundation",
               "winrt.windows.foundation.collections"]
icon = ROOT / "packaging" / "couchpad.ico"

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "agent")],
    datas=[(str(ROOT / "web"), "web"), (str(ROOT / "desktop"), "desktop")],  # *.test.mjs ride along: harmless, a few KB
    hiddenimports=hidden,
    excludes=["tkinter", "unittest", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Couchpad", console=False,
          icon=str(icon) if icon.exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="Couchpad")
