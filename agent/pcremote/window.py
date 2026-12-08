"""The Couchpad window on Windows: WebView2 in our own frame, so the title bar can match the app.
Runs as its own process (`Couchpad window`): the GUI loop needs the main thread, which the agent uses for asyncio."""
import ctypes
import io
from ctypes import wintypes

from .config import THEMES
from .tray import mark


def colorref(hex_colour: str) -> int:
    """#rrggbb -> the 0x00bbggrr that Windows wants."""
    r, g, b = bytes.fromhex(hex_colour[1:])
    return b << 16 | g << 8 | r


def paint_title_bar(hwnd: int, theme: str, set_attribute=None) -> None:
    """Buttons, caption and border in the theme's colours (Windows 11; Windows 10 only gets light or dark buttons)."""
    set_attribute = set_attribute or ctypes.windll.dwmapi.DwmSetWindowAttribute
    bg = THEMES[theme][0]
    dark = int(theme != "linen")
    for attribute, value in ((20, dark), (34, colorref(bg)), (35, colorref(bg)), (36, colorref(bg))):  # 36 = text: the sidebar already says Couchpad
        v = ctypes.c_int(value)
        set_attribute(wintypes.HWND(hwnd), attribute, ctypes.byref(v), ctypes.sizeof(v))


def paint_icon(hwnd: int, theme: str) -> None:
    """Title bar and taskbar logo in the theme's colours."""
    user32 = ctypes.WinDLL("user32")  # private copy: our argtypes must not leak into pywebview's calls
    user32.CreateIconFromResourceEx.restype = wintypes.HICON
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    for which, metric in ((0, 49), (1, 11)):  # ICON_SMALL / SM_CXSMICON, ICON_BIG / SM_CXICON
        size = user32.GetSystemMetrics(metric)
        png = io.BytesIO()
        mark(theme, size).save(png, "PNG")
        data = png.getvalue()
        icon = user32.CreateIconFromResourceEx(data, len(data), True, 0x00030000, size, size, 0)
        if icon:
            user32.SendMessageW(hwnd, 0x0080, which, icon)  # WM_SETICON


class Bridge:
    """The one thing the page may ask the window to do: recolour title bar and icon when the colour is changed."""

    def __init__(self, paint):
        self._paint = paint

    def theme(self, name):
        if name in THEMES:
            self._paint(name)


def show(url: str, theme: str) -> None:
    """Block until the window is closed. Raises when this PC cannot run it (no WebView2), so the caller can fall back."""
    import webview
    from webview.platforms import winforms
    if winforms.renderer != "edgechromium":
        raise RuntimeError("WebView2 is not installed")
    def paint(name):
        hwnd = window.native.Handle.ToInt64()
        paint_title_bar(hwnd, name)
        paint_icon(hwnd, name)

    window = webview.create_window("Couchpad", url, width=1200, height=820, min_size=(640, 480),
                                   background_color=THEMES[theme][0], text_select=True, zoomable=True,
                                   js_api=Bridge(paint))
    window.events.shown += lambda: paint(theme)
    webview.start(gui="edgechromium")
