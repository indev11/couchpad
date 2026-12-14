import sys

import segno


def pairing_url(ip: str, port: int, pin: str, key: str | None = None, scheme: str = "http") -> str:
    return f"{scheme}://{ip}:{port}/#pin={pin}" + (f"&k={key}" if key else "")  # k: see unlock.fingerprint


def render(url: str) -> str:
    """Half-block QR, light modules filled (reads right on dark consoles)."""
    m = [list(r) for r in segno.make(url, error="l").matrix_iter(scale=1, border=2)]
    if len(m) % 2:
        m.append([0] * len(m[0]))
    ch = {(1, 1): " ", (1, 0): "▄", (0, 1): "▀", (0, 0): "█"}
    return "\n".join("".join(ch[(a, b)] for a, b in zip(m[i], m[i + 1])) for i in range(0, len(m), 2))


def print_qr(url: str, out=print) -> bool:
    """Print the QR; skip silently if the console can't show block characters."""
    text = render(url)
    try:
        text.encode(getattr(sys.stdout, "encoding", None) or "ascii")
    except UnicodeEncodeError:
        return False
    out(text)
    return True
