"""
The PC's privacy dot and battery (after Cove's MediaUseMonitor and BatteryMonitor).

  * Camera / microphone in use: the apps Windows lists as using them right now, read from the
    privacy records Windows keeps for Settings > Privacy (HKCU ...\\CapabilityAccessManager\\
    ConsentStore). Read only. Lumi's own Python shows up on the mic while she listens.
  * Battery: percent and whether it's charging (none on a desktop). Plugging in posts a short
    "Charging" notice.
  * Bluetooth: battery of connected headphones, controllers and mice that report it (Windows'
    device property), checked every 5 min through PowerShell.

Checked every 5 s in one thread; a snapshot is pushed only when something changed.
"""

from __future__ import annotations

import os
import threading
from typing import Dict, List, Optional

POLL_S = 5.0
KEY = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
KINDS = {"camera": "webcam", "mic": "microphone"}


def _app_name(subkey: str) -> str:
    """'C:#Program Files#Zoom#bin#Zoom.exe' -> 'Zoom'; 'Microsoft.WindowsCamera_8wekyb3d8bbwe' -> 'WindowsCamera'."""
    if "#" in subkey:
        base = subkey.split("#")[-1]
        return os.path.splitext(base)[0]
    name = subkey.split("_")[0]
    return name.split(".")[-1] if "." in name else name


def _running_exes() -> set:
    try:
        import psutil
        return {(p.info.get("name") or "").lower() for p in psutil.process_iter(["name"])}
    except Exception:
        return set()


def apps_in_use(kind: str, winreg=None, running=None) -> List[str]:
    """Apps using the camera ("webcam") or microphone right now, by name. A desktop app counts
    only while its program is running: Windows leaves a crashed app's record "in use"."""
    if winreg is None:
        try:
            import winreg  # type: ignore
        except ImportError:
            return []
    found: List[str] = []

    def scan(path: str, desktop: bool) -> None:
        try:
            root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            return
        with root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if sub == "NonPackaged":
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        start = winreg.QueryValueEx(k, "LastUsedTimeStart")[0]
                        stop = winreg.QueryValueEx(k, "LastUsedTimeStop")[0]
                except OSError:
                    continue
                if start and not stop:
                    if desktop:
                        exe = sub.split("#")[-1].lower()
                        if running is None:
                            running_now = _running_exes()
                        else:
                            running_now = running
                        if exe not in running_now:
                            continue
                    name = _app_name(sub)
                    if name not in found:
                        found.append(name)

    base = f"{KEY}\\{kind}"
    scan(base, False)
    scan(base + "\\NonPackaged", True)
    return found


def battery() -> Optional[Dict[str, object]]:
    try:
        import psutil
        b = psutil.sensors_battery()
    except Exception:
        return None
    if b is None:
        return None
    return {"percent": int(round(b.percent)), "plugged": bool(b.power_plugged)}


BT_POLL_S = 300
BT_SCRIPT = ("Get-PnpDevice -Class Bluetooth -Status OK -ErrorAction SilentlyContinue | ForEach-Object { "
             "$b = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName "
             "'{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction SilentlyContinue; "
             "if ($b -and $b.Data -ne $null) { [pscustomobject]@{name=$_.FriendlyName; percent=[int]$b.Data} } } "
             "| ConvertTo-Json -Compress")


def parse_bluetooth(out: str) -> List[Dict[str, object]]:
    import json
    try:
        data = json.loads(out or "null")
    except ValueError:
        return []
    rows = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    return [{"name": str(r.get("name") or "Device")[:40], "percent": int(r.get("percent"))}
            for r in rows if isinstance(r, dict) and isinstance(r.get("percent"), int) and 0 <= r["percent"] <= 100]


def bluetooth() -> List[Dict[str, object]]:
    import subprocess
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", BT_SCRIPT],
                             capture_output=True, text=True, timeout=30,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_bluetooth(out)


_lock = threading.Lock()
_state: Dict[str, object] = {"camera": [], "mic": [], "battery": None, "bluetooth": []}


def read() -> Dict[str, object]:
    return {"camera": apps_in_use(KINDS["camera"]), "mic": apps_in_use(KINDS["mic"]), "battery": battery()}


def update(new: Dict[str, object], notify=None, touch=None) -> bool:
    """Store a reading; push when it changed, and say "Charging" on plug-in. Returns changed."""
    with _lock:
        old = dict(_state)
        changed = new != old
        _state.update(new)
    ob, nb = old.get("battery"), new.get("battery")
    if nb and ob and nb.get("plugged") and not ob.get("plugged"):
        if notify is None:
            from modules import activity_feed
            notify = activity_feed.notify
        notify(f"Charging · {nb['percent']}%", "", "info", "battery")
    elif changed:
        if touch is None:
            from modules import activity_feed
            touch = activity_feed.touch
        touch()
    return changed


def snapshot_extra() -> Dict[str, object]:
    with _lock:
        return dict(_state)


class Monitor(threading.Thread):
    def __init__(self):
        super().__init__(name="system-status", daemon=True)
        self._stop = threading.Event()

    def run(self):
        threading.Thread(target=self._bluetooth, name="bluetooth-battery", daemon=True).start()
        while not self._stop.is_set():
            try:
                update({**read(), "bluetooth": _state.get("bluetooth") or []})
            except Exception:
                pass
            self._stop.wait(POLL_S)

    def _bluetooth(self):
        while not self._stop.is_set():
            try:
                update({**snapshot_extra(), "bluetooth": bluetooth()})
            except Exception:
                pass
            self._stop.wait(BT_POLL_S)

    def stop(self):
        self._stop.set()


_monitor: Optional[Monitor] = None


def install() -> None:
    global _monitor
    if _monitor is None:
        _monitor = Monitor()
        _monitor.start()
