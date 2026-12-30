"""
A picture of the Master Duel window's client area, and of nothing else.

PrintWindow asks the window for its own pixels, so whatever lies over it (a chat, a notification) is
not in the picture. There is deliberately no screen-grab fallback: no picture is better than one of
something else.
"""

from __future__ import annotations

import ctypes
from pathlib import Path

TITLE = "masterduel"
WINDOW_CLASS = "UnityWndClass"
STEAM_ID = "1449850"


def steam_client():
    """Locate the Steam executable from library metadata, without launching Steam or reading game data."""
    from modules import steam
    root = steam.root()
    if not root:
        return None
    for folder in steam._folders(root):
        apps = Path(folder) / "steamapps"
        manifest = steam.parse_vdf(steam._read(str(apps / f"appmanifest_{STEAM_ID}.acf")))
        app = manifest.get("appstate", {})
        if not isinstance(app, dict) or app.get("appid") != STEAM_ID:
            continue
        directory = app.get("installdir")
        if not isinstance(directory, str) or not directory or Path(directory).name != directory:
            continue
        exe = apps / "common" / directory / "masterduel.exe"
        if exe.is_file():
            return exe
    return None


def steam_window(hwnd, exe):
    """Only compare the owning executable path. No process memory access."""
    import psutil
    import win32process
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return Path(psutil.Process(pid).exe()).samefile(exe)
    except (OSError, psutil.Error):
        return False


class WindowCapture:
    def __init__(self, title: str = TITLE, window_class: str = WINDOW_CLASS, *, steam_only=False):
        self.title, self.window_class = title.casefold(), window_class
        self.steam_only = steam_only

    def find(self):
        """The window's handle, or None. Both the title and the class must match exactly."""
        import win32gui
        exe = steam_client() if self.steam_only else None
        if self.steam_only and not exe:
            return None
        found = []

        def one(hwnd, _):
            if (win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == self.window_class
                    and win32gui.GetWindowText(hwnd).casefold() == self.title
                    and (not self.steam_only or steam_window(hwnd, exe))):
                found.append(hwnd)
            return True

        win32gui.EnumWindows(one, None)
        return found[0] if found else None

    def grab(self):
        """A PIL image, or None when the window is missing, minimised or gives only black."""
        import win32gui
        hwnd = self.find()
        if not hwnd or win32gui.IsIconic(hwnd):
            return None
        # A private user32, so the argument types set here touch no one else's.
        user32 = ctypes.WinDLL("user32")
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        old = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, not scaled ones
        try:
            return self._print(user32, hwnd)
        finally:
            if old:
                user32.SetThreadDpiAwarenessContext(old)

    @staticmethod
    def _print(user32, hwnd):
        import win32gui
        import win32ui
        from PIL import Image

        left, top, right, bottom = win32gui.GetClientRect(hwnd)
        width, height = right - left, bottom - top
        if width <= 0 or height <= 0:
            return None
        hdc = win32gui.GetDC(hwnd)
        source = memory = bitmap = None
        try:
            source = win32ui.CreateDCFromHandle(hdc)
            memory = source.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(source, width, height)
            memory.SelectObject(bitmap)
            user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            if not user32.PrintWindow(hwnd, memory.GetSafeHdc(), 1 | 2):  # CLIENTONLY | RENDERFULLCONTENT
                return None
            image = Image.frombuffer("RGB", (width, height), bitmap.GetBitmapBits(True),
                                     "raw", "BGRX", 0, 1)
            return image if any(high for _, high in image.getextrema()) else None
        finally:
            if memory is not None:
                memory.DeleteDC()
            if bitmap is not None and bitmap.GetHandle():
                win32gui.DeleteObject(bitmap.GetHandle())
            if source is not None:
                source.DeleteDC()
            win32gui.ReleaseDC(hwnd, hdc)
