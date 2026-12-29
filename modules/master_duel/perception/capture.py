"""
A picture of the Master Duel window's client area, and of nothing else.

PrintWindow asks the window for its own pixels, so whatever lies over it (a chat, a notification) is
not in the picture. There is deliberately no screen-grab fallback: no picture is better than one of
something else.
"""

from __future__ import annotations

import ctypes

TITLE = "masterduel"
WINDOW_CLASS = "UnityWndClass"


class WindowCapture:
    def __init__(self, title: str = TITLE, window_class: str = WINDOW_CLASS):
        self.title, self.window_class = title.casefold(), window_class

    def find(self):
        """The window's handle, or None. Both the title and the class must match exactly."""
        import win32gui
        found = []

        def one(hwnd, _):
            if (win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == self.window_class
                    and win32gui.GetWindowText(hwnd).casefold() == self.title):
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
