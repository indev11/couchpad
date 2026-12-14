"""The Couchpad window on Windows: WebView2 in our own frame, so the title bar can match the app.
Runs as its own process (`Couchpad window`): the GUI loop needs the main thread, which the agent uses for asyncio."""
import ctypes
import io
import threading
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


EDGE = 4  # the strip left above the page, at 96 dpi: it resizes the window from the top
# WM_SYSCOMMAND: posted, so it is safe from any thread and keeps Windows' own animations
COMMANDS = {"minimize": 0xF020, "maximize": 0xF030, "restore": 0xF120, "close": 0xF060}
WNDPROC = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
_procs = []  # Windows calls these for as long as the window lives


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT),
                ("minimized", wintypes.POINT), ("maximized", wintypes.POINT), ("normal", wintypes.RECT)]


def remove_caption(hwnd: int) -> None:
    """Drop the title bar but keep the sizing frame, so snapping, shadow and rounded corners stay native."""
    user32 = ctypes.WinDLL("user32")
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallWindowProcW.restype = ctypes.c_ssize_t
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user32.IsZoomed.argtypes = user32.IsIconic.argtypes = user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWPLACEMENT)]
    away = False  # maximized or minimized

    def proc(h, message, wparam, lparam):
        nonlocal away
        def default():
            return user32.CallWindowProcW(old, h, message, wparam, lparam)
        if message == 0x0083 and wparam:  # WM_NCCALCSIZE: keep the sides and bottom Windows worked out, not the top
            rect = wintypes.RECT.from_address(lparam)
            top, result = rect.top, default()
            dpi = user32.GetDpiForWindow(h)
            if user32.IsZoomed(h):  # a maximized window hangs off the screen by the frame's thickness
                rect.top = top + user32.GetSystemMetricsForDpi(33, dpi) + user32.GetSystemMetricsForDpi(92, dpi)
            else:
                rect.top = top + EDGE * dpi // 96
            return result
        if message == 0x0047:  # WM_WINDOWPOSCHANGED
            was, away = away, bool(user32.IsZoomed(h) or user32.IsIconic(h))
            if was and not away:  # WinForms adds a caption's height when it restores; put Windows' own size back
                placement = WINDOWPLACEMENT(length=ctypes.sizeof(WINDOWPLACEMENT))
                user32.GetWindowPlacement(h, ctypes.byref(placement))
                result, r = default(), placement.normal
                user32.SetWindowPos(h, None, 0, 0, r.right - r.left, r.bottom - r.top, 0x0016)  # NOMOVE | NOZORDER | NOACTIVATE
                return result
        if message == 0x0084 and not user32.IsZoomed(h):  # WM_NCHITTEST
            window = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(window))
            x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short(lparam >> 16 & 0xFFFF).value
            edge = EDGE * user32.GetDpiForWindow(h) // 96
            if y - window.top < edge:  # top-left, top-right, top
                return 13 if x - window.left < edge * 4 else 14 if window.right - x < edge * 4 else 12
        return default()

    callback = WNDPROC(proc)
    _procs.append(callback)
    old = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(callback, ctypes.c_void_p))  # GWLP_WNDPROC
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0027)  # FRAMECHANGED | NOZORDER | NOMOVE | NOSIZE


def allow_drag_regions(edge_chrome) -> None:
    """Let the page mark its own title bar with CSS `app-region: drag` (drag, double-click and snap included)."""
    ready = edge_chrome.on_webview_ready

    def on_ready(self, sender, args):
        if args.IsSuccess:
            try:
                sender.CoreWebView2.Settings.IsNonClientRegionSupportEnabled = True
                self.pywebview_window.drag_regions = True
            except Exception:  # an old WebView2 runtime: the window keeps its ordinary title bar
                pass
        ready(self, sender, args)

    edge_chrome.on_webview_ready = on_ready


class Bridge:
    """What the page may ask of its window: recolour it, and work the three title bar buttons."""

    def __init__(self, paint, hwnd=lambda: 0, framed=lambda: False, post=None, zoomed=None):
        self._paint, self._hwnd, self._framed = paint, hwnd, framed
        self._post, self._zoomed = post, zoomed

    def theme(self, name):
        if name in THEMES:
            self._paint(name)

    def framed(self):
        """True when Windows' title bar is gone and the page has to draw the buttons."""
        return self._framed()

    def command(self, name):
        if name in COMMANDS:
            post = self._post or ctypes.windll.user32.PostMessageW
            post(wintypes.HWND(self._hwnd()), 0x0112, COMMANDS[name], 0)

    def maximized(self):
        zoomed = self._zoomed or ctypes.windll.user32.IsZoomed
        return bool(zoomed(wintypes.HWND(self._hwnd())))


def show(url: str, theme: str) -> None:
    """Block until the window is closed. Raises when this PC cannot run it (no WebView2), so the caller can fall back."""
    import webview
    from webview.platforms import winforms
    if winforms.renderer != "edgechromium":
        raise RuntimeError("WebView2 is not installed")
    from webview.platforms.edgechromium import EdgeChrome
    allow_drag_regions(EdgeChrome)

    def handle():
        return window.native.Handle.ToInt64()

    def paint(name):
        paint_title_bar(handle(), name)
        paint_icon(handle(), name)

    framed = threading.Event()

    def loaded():  # by now the web view is up, so we know whether it can take drag regions
        if not decided.is_set() and getattr(window, "drag_regions", False):
            remove_caption(handle())
            framed.set()
        decided.set()

    decided = threading.Event()

    def ask_framed():
        decided.wait(10)  # the page can ask before the window has been shown
        return framed.is_set()

    window = webview.create_window("Couchpad", url, width=1200, height=820, min_size=(640, 480),
                                   background_color=THEMES[theme][0], text_select=True, zoomable=True,
                                   js_api=Bridge(paint, handle, ask_framed))
    window.events.shown += lambda: paint(theme)
    window.events.loaded += loaded
    webview.start(gui="edgechromium")
