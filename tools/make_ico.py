"""Build packaging/couchpad.ico from web/icon-512.png (Pillow). Run from the repo root: python tools/make_ico.py"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]


def main() -> Path:
    out = ROOT / "packaging" / "couchpad.ico"
    Image.open(ROOT / "web" / "icon-512.png").convert("RGBA").save(out, sizes=SIZES)
    return out


if __name__ == "__main__":
    print(main())
