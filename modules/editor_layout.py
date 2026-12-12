"""
Where VS Code's (or Cursor's) terminal is on screen, for the desktop pet.

    terminal_place(hwnd) -> {"panel": [l, t, r, b], "window": [l, t, r, b]} | None

Read through Windows UI Automation (comtypes, already a dependency of
pywinauto). Only the layout is read: the editor area and status bar by their
VS Code ids (workbench.parts.editor / .statusbar) and the panel's tab names,
to see whether the Terminal tab is the one showing. No text from the editor
or the terminal is read, and nothing leaves this PC; the rectangles go to
the island, which moves the pet beside the panel.

None when it isn't an Electron workbench, the terminal isn't showing, or
anything fails: the pet then keeps its plain top-right "coding" spot.
Rectangles are physical pixels, like the pet window's position.
"""

from __future__ import annotations

import sys
import threading
from typing import Optional

_UIA_AUTOMATION_ID = 30011
_UIA_CONTROL_TYPE = 30003
_UIA_TAB_ITEM = 50019
_UIA_IS_SELECTED = 30079
_EDGE = 6          # px of slack when comparing edges

_local = threading.local()


def _automation():
    """One IUIAutomation per thread (COM objects stay on their thread)."""
    auto = getattr(_local, "auto", None)
    if auto is None:
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass  # already initialised on this thread
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation
        auto = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
        _local.auto = auto
    return auto


def foreground_hwnd() -> int:
    if sys.platform != "win32":
        return 0
    import ctypes
    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def _rect(el):
    r = el.CurrentBoundingRectangle
    return [int(r.left), int(r.top), int(r.right), int(r.bottom)]


def _empty(r) -> bool:
    return not r or r[2] - r[0] < 20 or r[3] - r[1] < 20


def panel_from(editor, status, window, tab) -> Optional[list]:
    """The panel's rectangle from the parts around it. `tab` is the Terminal
    tab's rectangle; the panel is below, right of or left of the editor."""
    if _empty(editor) or not tab or _empty(window):
        return None
    bottom = status[1] if status and status[1] > editor[1] else window[3]
    if tab[1] >= editor[3] - _EDGE:                      # panel at the bottom (the default)
        panel = [editor[0], editor[3], editor[2], bottom]
    elif tab[0] >= editor[2] - _EDGE:                    # panel on the right
        panel = [editor[2], editor[1], window[2], bottom]
    elif tab[2] <= editor[0] + _EDGE:                    # panel on the left
        panel = [max(window[0], tab[0] - _EDGE), editor[1], editor[0], bottom]
    else:
        return None
    return None if _empty(panel) else panel


def terminal_place(hwnd: int) -> Optional[dict]:
    if not hwnd or sys.platform != "win32":
        return None
    try:
        from comtypes.gen.UIAutomationClient import TreeScope_Descendants
    except Exception:
        try:
            _automation()
            from comtypes.gen.UIAutomationClient import TreeScope_Descendants
        except Exception:
            return None
    try:
        auto = _automation()
        root = auto.ElementFromHandle(hwnd)

        def by_id(aid):
            el = root.FindFirst(TreeScope_Descendants, auto.CreatePropertyCondition(_UIA_AUTOMATION_ID, aid))
            return _rect(el) if el else None

        editor = by_id("workbench.parts.editor")
        if editor is None:
            return None
        status = by_id("workbench.parts.statusbar")
        window = _rect(root)
        tabs = root.FindAll(TreeScope_Descendants,
                            auto.CreatePropertyCondition(_UIA_CONTROL_TYPE, _UIA_TAB_ITEM))
        tab = None
        for i in range(tabs.Length):
            el = tabs.GetElement(i)
            if (el.CurrentName or "").lower().startswith("terminal") and el.GetCurrentPropertyValue(_UIA_IS_SELECTED):
                tab = _rect(el)
                break
        panel = panel_from(editor, status, window, tab)
        return {"panel": panel, "window": window} if panel else None
    except Exception:
        return None
