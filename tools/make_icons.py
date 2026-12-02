"""Render web/icon.svg to the PNG icons. Stdlib only; understands <rect rx> and <circle> with flat fills.

Run from the repo root: python tools/make_icons.py
icon-180 (apple-touch-icon) is full bleed: iOS applies its own corner mask.
"""
import math
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


def shapes(svg_path):
    root = ET.parse(svg_path).getroot()
    vb = float(root.get("viewBox").split()[2])
    out = []
    for el in root:
        tag = el.tag.split("}")[-1]
        f = el.get("fill").lstrip("#")
        rgb = tuple(int(f[i:i + 2], 16) for i in (0, 2, 4))
        a = {k: float(v) for k, v in el.attrib.items() if k not in ("fill",)}
        if tag == "rect":
            out.append(("rect", a["x"], a["y"], a["width"], a["height"], a.get("rx", 0.0), rgb))
        elif tag == "circle":
            out.append(("circle", a["cx"], a["cy"], a["r"], rgb))
    return vb, out


def sdf(s, x, y):
    if s[0] == "circle":
        return math.hypot(x - s[1], y - s[2]) - s[3]
    _, rx0, ry0, w, h, r, _ = s
    qx = abs(x - (rx0 + w / 2)) - (w / 2 - r)
    qy = abs(y - (ry0 + h / 2)) - (h / 2 - r)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def render(size, full_bleed=False):
    vb, sh = shapes(WEB / "icon.svg")
    if full_bleed:  # drop the outer corner radius
        sh[0] = sh[0][:5] + (0.0,) + sh[0][6:]
    k = vb / size
    rows = []
    for py in range(size):
        row = bytearray([0])
        for px in range(size):
            x, y = (px + 0.5) * k, (py + 0.5) * k
            r = g = b = a = 0.0
            for s in sh:
                cov = min(max(0.5 - sdf(s, x, y) / k, 0.0), 1.0)  # 1px analytic antialias
                if cov:
                    c = s[-1]
                    r, g, b = (c[0] * cov + r * (1 - cov), c[1] * cov + g * (1 - cov), c[2] * cov + b * (1 - cov))
                    a = cov + a * (1 - cov)
            if a:
                row += bytes((round(r / a), round(g / a), round(b / a), round(a * 255)))  # r,g,b are premultiplied
            else:
                row += b"\0\0\0\0"
        rows.append(bytes(row))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    for size, bleed in ((180, True), (192, False), (512, False)):
        (WEB / f"icon-{size}.png").write_bytes(render(size, bleed))
        print(f"icon-{size}.png")
