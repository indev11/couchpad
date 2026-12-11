"""Draw the app icons and splash images from the same shapes as web/icon.svg. Run once after changing the mark:
python mobile/make_icons.py (needs Pillow); the results in mobile/res are committed."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "res"
BG, BODY, DOT = "#242321", "#2d2c29", "#d3a066"  # amber, the default theme


def mark(size: int, scale: float, background: str | None) -> Image.Image:
    """The 512-unit mark centred on a size x size canvas, drawn 4x and shrunk for smooth edges."""
    big = size * 4
    img = Image.new("RGBA", (big, big), background or (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = big * scale / 512
    off = (big - 512 * k) / 2
    p = lambda *v: [off + x * k for x in v]
    d.rounded_rectangle(p(96, 140, 416, 372), 48 * k, fill=BODY)
    d.ellipse(p(284, 204, 352, 272), fill=DOT)
    return img.resize((size, size), Image.LANCZOS)


OUT.mkdir(exist_ok=True)
mark(1024, 1.0, BG).convert("RGB").save(OUT / "icon-1024.png")  # iOS rounds it itself; no alpha allowed
mark(2732, 0.25, BG).convert("RGB").save(OUT / "splash.png", optimize=True)
for name, px in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
    folder = OUT / "android" / f"mipmap-{name}"
    folder.mkdir(parents=True, exist_ok=True)
    mark(px, 1.0, BG).save(folder / "ic_launcher.png")
    mark(px, 1.0, BG).save(folder / "ic_launcher_round.png")
    mark(px * 9 // 4, 0.75, None).save(folder / "ic_launcher_foreground.png")  # adaptive layer is 108dp of 48dp
