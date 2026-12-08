"""Draw Cushy (the Couchpad mascot, a throw pillow) and every icon made from it, from one set of shapes.

Run from the repo root after changing the drawing: python tools/make_icons.py (needs Pillow).
Writes web/icon.svg and PNGs, packaging/couchpad.ico, mobile/res and the website mascots. All are committed.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
TILE, BLUE, WHITE, INK = "#0b0b0d", "#2ba4ee", "#f3f3f5", "#04121f"
APP_BG = "#0f1620"

# Pillow outline on a 64 x 64 grid: a start point, then cubic segments (control, control, end).
BODY = [(12, 11), ((22, 15), (42, 15), (52, 11)), ((56, 9), (57, 11), (55, 14)), ((51, 22), (51, 32), (55, 40)),
        ((57, 44), (55, 46), (52, 44)), ((42, 40), (22, 40), (12, 44)), ((9, 46), (7, 44), (9, 40)),
        ((13, 32), (13, 22), (9, 14)), ((7, 11), (8, 9), (12, 11))]
SMILE = [(28, 31.5), ((30, 34.5), (34, 34.5), (36, 31.5))]
LIDS = [[(22, 25), ((23.5, 27.5), (26.5, 27.5), (28, 25))], [(36, 25), ((37.5, 27.5), (40.5, 27.5), (42, 25))]]


def face(asleep=False):
    """Shapes as (kind, data, colour): path = filled outline, line = stroked curve, rect/oval = box."""
    eyes = [("line", lid, INK) for lid in LIDS] if asleep else [
        ("oval", (22.4, 21.6, 27.6, 28.4), INK), ("oval", (36.4, 21.6, 41.6, 28.4), INK),
        ("oval", (24.6, 22.6, 26.6, 24.6), WHITE), ("oval", (38.6, 22.6, 40.6, 24.6), WHITE)]
    return [("path", BODY, BLUE), *eyes, ("line", SMILE, INK)]


MARK = [*face(), ("rect", (12, 48, 52, 55, 3.5), WHITE)]
HOLDING = [*face(), ("rect", (26, 36, 38, 56, 3), WHITE), ("rect", (28, 39, 36, 51, 1), INK),
           ("oval", (21, 41, 29, 49), BLUE), ("oval", (35, 41, 43, 49), BLUE),
           ("rect", (12, 57, 52, 62, 2.5), WHITE)]
Z = [[(50, 4), ((52, 4), (55, 4), (57, 4)), ((55, 6), (52, 9), (50, 11)), ((52, 11), (55, 11), (57, 11))]]
SLEEPING = [*face(asleep=True), ("rect", (12, 48, 52, 55, 3.5), WHITE), *[("line", z, WHITE) for z in Z]]
STROKE = 2.2


def svg(shapes, tile=False):
    def d(path):
        out = f"M{path[0][0]} {path[0][1]}"
        return out + "".join("C" + " ".join(f"{x} {y}" for x, y in seg) for seg in path[1:])

    parts = [f'<rect width="64" height="64" rx="15" fill="{TILE}"/>'] if tile else []
    for kind, data, colour in shapes:
        if kind == "path":
            parts.append(f'<path d="{d(data)}Z" fill="{colour}"/>')
        elif kind == "line":
            parts.append(f'<path d="{d(data)}" fill="none" stroke="{colour}" stroke-width="{STROKE}" '
                         'stroke-linecap="round" stroke-linejoin="round"/>')
        elif kind == "oval":
            x0, y0, x1, y1 = data
            parts.append(f'<ellipse cx="{(x0 + x1) / 2:g}" cy="{(y0 + y1) / 2:g}" rx="{(x1 - x0) / 2:g}" '
                         f'ry="{(y1 - y0) / 2:g}" fill="{colour}"/>')
        else:
            x0, y0, x1, y1, r = data
            parts.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="{r}" fill="{colour}"/>')
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">\n  ' + "\n  ".join(parts) + "\n</svg>\n"


def curve(path, steps=24):
    points = [path[0]]
    for c1, c2, end in path[1:]:
        start = points[-1]
        for i in range(1, steps + 1):
            t, u = i / steps, 1 - i / steps
            points.append(tuple(u ** 3 * start[a] + 3 * u * u * t * c1[a] + 3 * u * t * t * c2[a] + t ** 3 * end[a]
                                for a in (0, 1)))
    return points


def png(size, scale=1.0, background=None, rounded=False):
    """MARK centred on a size x size canvas, drawn 4x and shrunk for smooth edges."""
    big = size * 4
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if background:
        draw.rounded_rectangle((0, 0, big - 1, big - 1), big * 15 / 64 if rounded else 0, fill=background)
    k = big * scale / 64
    off = (big - 64 * k) / 2
    at = lambda x, y: (off + x * k, off + y * k)
    for kind, data, colour in MARK:
        if kind == "path":
            draw.polygon([at(*p) for p in curve(data)], fill=colour)
        elif kind == "line":
            pts, r = [at(*p) for p in curve(data)], STROKE * k / 2
            draw.line(pts, fill=colour, width=round(r * 2), joint="curve")
            for x, y in (pts[0], pts[-1]):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)
        elif kind == "oval":
            draw.ellipse((*at(*data[:2]), *at(*data[2:])), fill=colour)
        else:
            draw.rounded_rectangle((*at(*data[:2]), *at(*data[2:4])), data[4] * k, fill=colour)
    return img.resize((size, size), Image.LANCZOS)


def main():
    web, site, res = ROOT / "web", ROOT / "site", ROOT / "mobile" / "res"
    (web / "icon.svg").write_bytes(svg(MARK, tile=True).encode())
    for name, shapes in (("mascot.svg", HOLDING), ("mascot-sleep.svg", SLEEPING)):
        (site / name).write_bytes(svg(shapes).encode())
    (site / "icon.svg").write_bytes(svg(MARK, tile=True).encode())

    # apple-touch-icon is full bleed: iOS applies its own corner mask
    png(180, background=TILE).save(web / "icon-180.png", optimize=True)
    for size in (192, 512):
        png(size, background=TILE, rounded=True).save(web / f"icon-{size}.png", optimize=True)
    for size in (180, 512):
        (site / f"icon-{size}.png").write_bytes((web / f"icon-{size}.png").read_bytes())
    png(256, background=TILE, rounded=True).save(ROOT / "packaging" / "couchpad.ico",
                                                 sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])

    png(1024, background=TILE).convert("RGB").save(res / "icon-1024.png", optimize=True)  # no alpha on iOS
    png(2732, scale=0.25, background=APP_BG).convert("RGB").save(res / "splash.png", optimize=True)
    for name, px in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
        folder = res / "android" / f"mipmap-{name}"
        folder.mkdir(parents=True, exist_ok=True)
        png(px, background=TILE, rounded=True).save(folder / "ic_launcher.png")
        png(px, background=TILE, rounded=True).save(folder / "ic_launcher_round.png")
        png(px * 9 // 4, scale=0.7).save(folder / "ic_launcher_foreground.png")  # adaptive layer, safe zone


if __name__ == "__main__":
    main()
