"""
Native Windows UI Automation behind the policy (Phase 4): read a window's controls, click an
accessible control. Tried before vision (modules/vision_actor.py), after the browser extension
and the APIs.

  inspect(title)            read-only: the named controls of a window
  click(title, control)     needs the policy: an approval callback, unless the standing rules
                            already allow it. Windows on the blocked list (banks, password
                            managers, sign-in dialogs; windows_agent.blocked_reason) are refused.

The backend is injected so the policy is testable without a desktop. The default backend is
pywinauto (already a dependency of windows_agent.py), imported only when used.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from modules import standing_rules as sr


class Backend:
    """What the module needs from a desktop. Real one: `PywinautoBackend`."""

    def find(self, title: str):
        raise NotImplementedError

    def process(self, window) -> Tuple[str, int]:
        raise NotImplementedError

    def controls(self, window) -> List[Tuple[str, str]]:
        raise NotImplementedError

    def click(self, window, control: str) -> None:
        raise NotImplementedError


class PywinautoBackend(Backend):
    def find(self, title):
        from modules import windows_agent
        return windows_agent.find_window(title)

    def process(self, window):
        from modules import windows_agent
        pid = int(window.process_id())
        return windows_agent.process_name(pid), pid

    def controls(self, window):
        from modules import windows_agent
        out = []
        for el in windows_agent._iter_descendants(window):
            name = (el.window_text() or "").strip()
            if name:
                out.append((name, el.element_info.control_type or ""))
        return out[:200]

    def click(self, window, control):
        for el in window.descendants():
            if (el.window_text() or "").strip() == control:
                el.click_input()
                return
        raise LookupError(f"no control named {control!r}")


def _blocked(title: str, backend: Backend, window) -> Optional[str]:
    from modules import windows_agent
    proc, pid = backend.process(window)
    return windows_agent.blocked_reason(title, proc, pid)


def inspect(title: str, backend: Optional[Backend] = None) -> Dict:
    """Read-only. {'ok', 'controls': [{'name','type'}]} or {'ok': False, 'reason'}."""
    backend = backend or PywinautoBackend()
    win = backend.find(title)
    if win is None:
        return {"ok": False, "reason": f"no window matches {title!r}"}
    blocked = _blocked(title, backend, win)
    if blocked:
        return {"ok": False, "reason": blocked}
    return {"ok": True, "controls": [{"name": n, "type": t} for n, t in backend.controls(win)]}


def click(title: str, control: str, approve: Optional[Callable[[str], bool]] = None,
          backend: Optional[Backend] = None, db_path: Optional[str] = None) -> Dict:
    """Click an accessible control. `approve(summary) -> bool` is asked unless the standing rules
    allow the call outright. Returns {'ok', 'reason'}."""
    args = {"window": title, "control": control}
    decision = sr.classify("desktop_click", args, db_path)
    if decision.tier == sr.USER_TAKEOVER:
        return {"ok": False, "reason": "a person needs to do this step (login, password, code or payment)"}
    if decision.tier != sr.AUTO_ALLOW:
        if approve is None or not approve(f"Click '{control}' in {title}"):
            return {"ok": False, "reason": "not approved"}
    backend = backend or PywinautoBackend()
    win = backend.find(title)
    if win is None:
        return {"ok": False, "reason": f"no window matches {title!r}"}
    blocked = _blocked(title, backend, win)
    if blocked:
        return {"ok": False, "reason": blocked}
    try:
        backend.click(win, control)
    except Exception as e:
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    return {"ok": True, "reason": "clicked"}
