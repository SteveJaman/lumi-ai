"""
What plays on this PC, without a microphone and without Lumi's own voice.

Windows (10 2004 and later) can hand over the sound of one program, or of everything except one program
(process loopback). `open_loopback(exclude=pid)` uses the second with Lumi's own process, so a video can be
subtitled while Lumi and Lux talk. Where that isn't there, SoundCard's loopback of the default speaker is used and
`own_voice_left_out` is False: the caller then has to pause while she speaks.

16 kHz mono float32, in memory only. Nothing here starts by itself.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from typing import Optional

import numpy as np

RATE = 16000
_LOOPBACK, _EVENT, _CONVERT, _QUALITY = 0x00020000, 0x00040000, 0x80000000, 0x08000000
_SILENT = 0x2


class NoLoopback(RuntimeError):
    pass


def _activate(pid: int, exclude: bool):
    """An IAudioClient on the sound of `pid` and its children, or of everything else."""
    import comtypes
    from comtypes import COMMETHOD, COMObject, GUID, HRESULT, IUnknown
    from ctypes import POINTER, byref, c_int, c_uint, c_void_p, wintypes
    from pycaw.api.audioclient import IAudioClient

    class IAgileObject(IUnknown):
        _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
        _methods_ = []

    class IOperation(IUnknown):
        _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
        _methods_ = [COMMETHOD([], HRESULT, "GetActivateResult", (["out"], POINTER(ctypes.c_long), "result"), (["out"], POINTER(POINTER(IUnknown)), "unknown"))]

    class IHandler(IUnknown):
        _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
        _methods_ = [COMMETHOD([], HRESULT, "ActivateCompleted", (["in"], POINTER(IOperation), "operation"))]

    done = threading.Event()

    class Handler(COMObject):
        _com_interfaces_ = [IHandler, IAgileObject]

        def ActivateCompleted(self, operation):
            done.set()
            return 0

    class Params(ctypes.Structure):
        _fields_ = [("kind", c_int), ("pid", wintypes.DWORD), ("mode", c_int)]

    class Blob(ctypes.Structure):                       # PROPVARIANT holding VT_BLOB
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                    ("size", c_uint), ("data", c_void_p)]

    params = Params(1, pid, 1 if exclude else 0)
    blob = Blob(0x41, 0, 0, 0, ctypes.sizeof(params), ctypes.addressof(params))
    start = ctypes.WinDLL("Mmdevapi").ActivateAudioInterfaceAsync
    start.argtypes = [ctypes.c_wchar_p, c_void_p, c_void_p, POINTER(IHandler), POINTER(POINTER(IOperation))]
    start.restype = ctypes.c_long
    handler, op = Handler(), POINTER(IOperation)()
    hr = start("VAD\\Process_Loopback", ctypes.addressof(IAudioClient._iid_), ctypes.addressof(blob), handler.QueryInterface(IHandler), byref(op))
    if hr < 0 or not done.wait(5):
        raise NoLoopback(f"Windows didn't open it ({hr & 0xFFFFFFFF:#x})")
    result, unknown = op.GetActivateResult()
    if result < 0 or not unknown:
        raise NoLoopback(f"Windows didn't open it ({result & 0xFFFFFFFF:#x})")
    return unknown.QueryInterface(IAudioClient)


class ProcessLoopback:
    """`read()` waits up to `wait` seconds and returns what arrived; empty while nothing plays."""
    own_voice_left_out = True

    def __init__(self, pid: int, exclude: bool = True):
        if sys.platform != "win32" or sys.getwindowsversion().build < 19041:
            raise NoLoopback("needs Windows 10 version 2004 or later")
        import comtypes
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
        from ctypes import POINTER, c_uint32, c_uint64, wintypes
        from pycaw.api.audioclient.depend import WAVEFORMATEX

        class ICapture(IUnknown):
            _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
            _methods_ = [
                COMMETHOD([], HRESULT, "GetBuffer", (["out"], POINTER(POINTER(ctypes.c_byte)), "data"), (["out"], POINTER(c_uint32), "frames"),
                          (["out"], POINTER(wintypes.DWORD), "flags"), (["in"], POINTER(c_uint64), "position"), (["in"], POINTER(c_uint64), "counter")),
                COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "frames")),
                COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(c_uint32), "frames"))]

        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:                                  # this thread has COM already, the other way: fine for this
            pass
        self._client = _activate(pid, exclude)
        f = WAVEFORMATEX()
        f.wFormatTag, f.nChannels, f.nSamplesPerSec, f.wBitsPerSample, f.nBlockAlign, f.nAvgBytesPerSec, f.cbSize = 1, 1, RATE, 16, 2, RATE * 2, 0
        self._client.Initialize(0, _LOOPBACK | _EVENT | _CONVERT | _QUALITY, 2_000_000, 0, ctypes.pointer(f), None)
        self._k32 = ctypes.WinDLL("kernel32")
        self._k32.CreateEventW.restype = wintypes.HANDLE
        self._event = wintypes.HANDLE(self._k32.CreateEventW(None, False, False, None))
        self._client.SetEventHandle(self._event)
        self._capture = self._client.GetService(ICapture._iid_).QueryInterface(ICapture)
        self._client.Start()

    def read(self, wait: float = 0.2) -> np.ndarray:
        out, until = [], time.monotonic() + wait         # Windows holds 30 ms only, so each piece is fetched as it comes
        while (left := until - time.monotonic()) > 0:
            if self._k32.WaitForSingleObject(self._event, max(1, int(left * 1000))) != 0:
                break                                    # nothing plays
            while self._capture.GetNextPacketSize():
                data, frames, flags = self._capture.GetBuffer(None, None)
                if flags & _SILENT:
                    out.append(np.zeros(frames, dtype=np.int16))
                else:
                    out.append(np.frombuffer(ctypes.string_at(data, frames * 2), dtype=np.int16))
                self._capture.ReleaseBuffer(frames)
        return np.concatenate(out).astype(np.float32) / 32768.0 if out else np.zeros(0, dtype=np.float32)

    def close(self) -> None:
        try:
            self._client.Stop()
        except Exception:
            pass
        self._capture = self._client = None
        if self._event:
            self._k32.CloseHandle(self._event)
            self._event = None


class SpeakerLoopback:
    """The default speaker's sound, Lumi's voice included; follows you to another speaker."""
    own_voice_left_out = False

    def __init__(self):
        import soundcard
        self._sc, self._rec, self._ctx = soundcard, None, None
        self._open()

    def _open(self) -> None:
        self.close()
        spk = self._sc.default_speaker()
        self._id, self._at = spk.id, time.time()
        self._ctx = self._sc.get_microphone(spk.id, include_loopback=True).recorder(samplerate=RATE, channels=1, blocksize=RATE // 10)
        self._rec = self._ctx.__enter__()

    def read(self, wait: float = 0.2) -> np.ndarray:
        if time.time() - self._at > 10:
            self._at = time.time()
            if self._sc.default_speaker().id != self._id:
                self._open()
        return self._rec.record(numframes=max(1, int(RATE * wait))).reshape(-1)

    def close(self) -> None:
        if self._ctx is not None:
            self._ctx.__exit__(None, None, None)
        self._ctx = self._rec = None


def open_loopback(own_voice: bool = False, pid: Optional[int] = None):
    """This PC's sound: without Lumi's process, unless `own_voice` (you want her subtitled too)."""
    if not own_voice:
        try:
            return ProcessLoopback(pid or os.getpid(), exclude=True)
        except Exception as e:                           # an older Windows, a missing package: the ordinary way
            print(f"[subtitles] Lumi's own voice can't be left out here ({type(e).__name__}: {e}); pausing while she talks instead.", flush=True)
    return SpeakerLoopback()


def programs() -> list:
    """Programs with a sound session right now, by name, without Lumi: what you can pick instead of everything."""
    return sorted({n for n, _, _ in _sessions()}, key=str.lower)


def _sessions() -> list:
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        return [(s.Process.name(), s.ProcessId, s.State == 1) for s in AudioUtilities.GetAllSessions() if s.Process and s.ProcessId != os.getpid()]
    except Exception:                                    # not Windows, or no sound device
        return []


def open_source(program: str = "", own_voice: bool = False):
    if not program:
        return open_loopback(own_voice)
    rows = sorted((r for r in _sessions() if r[0].lower() == program.lower()), key=lambda r: not r[2])
    if not rows:
        raise NoLoopback(f"{program} isn't playing sound")
    return ProcessLoopback(rows[0][1], exclude=False)


def speaker_level() -> float:
    """How loud the default speaker is right now, 0 to 1."""
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        got = AudioUtilities.GetSpeakers()
        dev = getattr(got, "_dev", got)
        return float(dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None).QueryInterface(IAudioMeterInformation).GetPeakValue())
    except Exception:
        return 0.0
