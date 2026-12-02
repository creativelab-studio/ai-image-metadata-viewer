import ctypes
import sys
from ctypes import wintypes


WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084

HTCLIENT = 1
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

SM_CXSIZEFRAME = 32
SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_ROUND = 2


class MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


class PWINDOWPOS(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("hwndInsertAfter", wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", ctypes.c_uint),
    ]


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [
        ("rgrc", wintypes.RECT * 3),
        ("lppos", ctypes.POINTER(PWINDOWPOS)),
    ]


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hWnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


_WIN_FUNCS_INITIALIZED = False


def _ensure_win_funcs():
    global _WIN_FUNCS_INITIALIZED
    if _WIN_FUNCS_INITIALIZED or not sys.platform.startswith("win"):
        return
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    if ctypes.sizeof(ctypes.c_void_p) == 8:
        long_ptr = ctypes.c_longlong
    else:
        long_ptr = ctypes.c_long

    if hasattr(user32, "GetWindowLongPtrW"):
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = long_ptr
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, long_ptr]
        user32.SetWindowLongPtrW.restype = long_ptr

    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]
    user32.ScreenToClient.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    if hasattr(user32, "GetDpiForWindow"):
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        user32.GetDpiForWindow.restype = ctypes.c_uint
    if hasattr(user32, "GetSystemMetricsForDpi"):
        user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, ctypes.c_uint]
        user32.GetSystemMetricsForDpi.restype = ctypes.c_int

    dwmapi.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.POINTER(MARGINS)]
    dwmapi.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
    dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long

    _WIN_FUNCS_INITIALIZED = True


def _hex_to_colorref(hex_color: str) -> int:
    value = (hex_color or "").lstrip("#")
    if len(value) != 6:
        return 0xFFFFFFFF
    r = int(value[0:2], 16)
    g = int(value[2:4], 16)
    b = int(value[4:6], 16)
    return (b << 16) | (g << 8) | r


def _get_window_dpi(hwnd: int) -> int:
    try:
        user32 = ctypes.windll.user32
        dpi = user32.GetDpiForWindow(hwnd)
        if dpi > 0:
            return dpi
    except Exception:
        pass
    return 96


def _get_resize_frame_thickness(hwnd: int) -> tuple[int, int]:
    user32 = ctypes.windll.user32
    dpi = _get_window_dpi(hwnd)
    try:
        padded = user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
        fx = user32.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi) + padded
        fy = user32.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + padded
        return fx, fy
    except Exception:
        padded = user32.GetSystemMetrics(SM_CXPADDEDBORDER)
        fx = user32.GetSystemMetrics(SM_CXSIZEFRAME) + padded
        fy = user32.GetSystemMetrics(SM_CYSIZEFRAME) + padded
        return fx, fy


def apply_windows_frameless_style(hwnd: int, dark_mode: bool, border_hex: str | None = None):
    """Enable native Win10/Win11 shadow, rounded corners, Aero Snap, and dark border without the title bar."""
    if not sys.platform.startswith("win") or not hwnd:
        return

    try:
        _ensure_win_funcs()
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi

        if hasattr(user32, "GetWindowLongPtrW"):
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            desired = style | WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU
            if desired != style:
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, desired)

        # Extend 1px shadow frame into bottom edge so DWM keeps native drop shadow
        # and Win11 rounded corners without creating a bright line across the top bar.
        margins = MARGINS(0, 0, 0, 1)
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

        update_windows_chrome_theme(hwnd, dark_mode, border_hex)

        user32.SetWindowPos(
            hwnd,
            None,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
    except Exception:
        pass


def update_windows_chrome_theme(hwnd: int, dark_mode: bool, border_hex: str | None = None):
    """Sync Win10/Win11 DWM immersive dark mode, rounded corners, and 1px frame border color."""
    if not sys.platform.startswith("win") or not hwnd:
        return

    try:
        _ensure_win_funcs()
        dwmapi = ctypes.windll.dwmapi
        use_dark = ctypes.c_int(1 if dark_mode else 0)
        res = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(use_dark),
            ctypes.sizeof(use_dark),
        )
        if res != 0:
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_USE_IMMERSIVE_DARK_MODE_OLD,
                ctypes.byref(use_dark),
                ctypes.sizeof(use_dark),
            )

        corner_pref = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner_pref),
            ctypes.sizeof(corner_pref),
        )

        if border_hex:
            colorref = wintypes.DWORD(_hex_to_colorref(border_hex))
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_BORDER_COLOR,
                ctypes.byref(colorref),
                ctypes.sizeof(colorref),
            )
    except Exception:
        pass


def handle_windows_native_event(window, event_type, message, is_caption_pos, resize_border_logical: int = 6):
    """Process WM_NCCALCSIZE and WM_NCHITTEST for a unified custom-titlebar window."""
    if not sys.platform.startswith("win") or event_type != b"windows_generic_MSG":
        return None

    try:
        _ensure_win_funcs()
        msg = wintypes.MSG.from_address(int(message))
    except Exception:
        return None

    hwnd = msg.hWnd
    if not hwnd:
        return None

    user32 = ctypes.windll.user32

    if msg.message == WM_NCCALCSIZE:
        if msg.wParam:
            params = NCCALCSIZE_PARAMS.from_address(msg.lParam)
            if user32.IsZoomed(hwnd) and not window.isFullScreen():
                fx, fy = _get_resize_frame_thickness(hwnd)
                rect = params.rgrc[0]
                rect.left += fx
                rect.right -= fx
                rect.top += fy
                rect.bottom -= fy
        return True, 0

    if msg.message == WM_NCHITTEST:
        x = ctypes.c_short(msg.lParam & 0xFFFF).value
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value

        win_rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(win_rect)):
            return None

        dpr = window.devicePixelRatioF() or 1.0
        is_maximized = bool(user32.IsZoomed(hwnd))
        is_fullscreen = window.isFullScreen()

        if not is_maximized and not is_fullscreen:
            border = max(5, int(round(resize_border_logical * dpr)))
            on_left = x < win_rect.left + border
            on_right = x >= win_rect.right - border
            on_top = y < win_rect.top + border
            on_bottom = y >= win_rect.bottom - border

            if on_top and on_left:
                return True, HTTOPLEFT
            if on_top and on_right:
                return True, HTTOPRIGHT
            if on_bottom and on_left:
                return True, HTBOTTOMLEFT
            if on_bottom and on_right:
                return True, HTBOTTOMRIGHT
            if on_left:
                return True, HTLEFT
            if on_right:
                return True, HTRIGHT
            if on_top:
                return True, HTTOP
            if on_bottom:
                return True, HTBOTTOM

        pt = POINT(x, y)
        if user32.ScreenToClient(hwnd, ctypes.byref(pt)):
            local_x = int(round(pt.x / dpr))
            local_y = int(round(pt.y / dpr))
            if is_caption_pos(local_x, local_y):
                return True, HTCAPTION
            return True, HTCLIENT

        return None

    return None
