"""Load the speech recorder without what Lumi never uses.

RealtimeSTT imports torch, openwakeword (scikit-learn), Porcupine and halo at the top of its file, and
ctranslate2 imports transformers for its model converters. Lumi needs none of them: Whisper runs in
ctranslate2 on its own, wake words are modules/wake_word.py, and torch was only there to run Silero, the voice
detector, which faster-whisper already ships as an ONNX file. On Windows each of the recorder's two worker
processes also re-imported main.py, so the whole app was in memory three times.

    recorder_class()   RealtimeSTT's AudioToTextRecorder: Silero through onnxruntime, small worker processes
    light_whisper()    call before the first `import faster_whisper`: the same Whisper, without transformers
    LUMI_LIGHT_SPEECH=0   the libraries' own loading, as before (docs/performance.md)

The stand-ins are in sys.modules only while the library is being imported, so a later `import torch` or
`import openwakeword` anywhere else gets the real thing.
"""
from __future__ import annotations

import contextlib
import importlib.util
import multiprocessing
import os
import sys
import threading
import time
import types

PROBE = "from modules import speech_workers as w; w._child_imports('_transcription_worker')"   # scripts/perf_bench.py
_lock = threading.RLock()
_recorder = None


def enabled() -> bool:
    return os.environ.get("LUMI_LIGHT_SPEECH", "1") != "0"


@contextlib.contextmanager
def _standing_in(**mods):
    """These names in sys.modules for the length of an import; whatever was there before comes back."""
    names = {k.replace("__", "."): v for k, v in mods.items()}
    old = {k: sys.modules[k] for k in names if k in sys.modules}
    sys.modules.update(names)
    try:
        yield
    finally:
        for k in names:
            sys.modules.pop(k, None)
        sys.modules.update(old)


def _module(name, **attrs):
    m = types.ModuleType(name)
    m.__path__ = []
    m.__dict__.update(attrs)
    return m


def _cuda_dlls() -> None:
    """ctranslate2 finds NVIDIA's cuBLAS in torch's folder, which importing torch used to put on the search path."""
    if sys.platform != "win32":
        return
    spec = importlib.util.find_spec("torch")
    lib = os.path.join(os.path.dirname(spec.origin), "lib") if spec and spec.origin else ""
    if os.path.isdir(lib):
        os.add_dll_directory(lib)
        os.environ["PATH"] = lib + os.pathsep + os.environ.get("PATH", "")


def light_whisper() -> None:
    """Import faster_whisper (and ctranslate2) without transformers and torch. Safe to call again."""
    with _lock:
        if not enabled() or "ctranslate2" in sys.modules:
            return
        if "torch" not in sys.modules:
            _cuda_dlls()
        with _standing_in(ctranslate2__converters=_module("ctranslate2.converters"),
                          **({} if "torch" in sys.modules else {"torch": None})):      # None: "not installed"
            import faster_whisper  # noqa: F401


class Silero:
    """The voice detector, called the way RealtimeSTT calls torch's: (512 samples, 16000) -> .item()."""

    def __init__(self):
        import numpy as np
        from faster_whisper.vad import get_vad_model
        self._np, self._run = np, get_vad_model().session.run
        self.reset_states()

    def reset_states(self, *_):
        np = self._np
        self._h = np.zeros((1, 1, 128), "float32")
        self._c = np.zeros((1, 1, 128), "float32")
        self._tail = np.zeros((1, 64), "float32")

    def __call__(self, audio, rate=16000):
        x = self._np.concatenate([self._tail, self._np.asarray(audio, "float32").reshape(1, -1)], 1)
        out, self._h, self._c = self._run(None, {"input": x, "h": self._h, "c": self._c})
        self._tail = x[:, -64:]
        return out.reshape(-1)[-1]                       # a numpy number: has .item()


def _torch_shim():
    from importlib.machinery import ModuleSpec
    mp = _module("torch.multiprocessing", **{k: getattr(multiprocessing, k) for k in (
        "Value", "Queue", "Event", "Pipe", "get_start_method", "set_start_method")}, Process=_process)
    t = _module("torch", multiprocessing=mp, from_numpy=lambda a: a, cuda=types.SimpleNamespace(is_available=_has_cuda),
                hub=types.SimpleNamespace(load=lambda *a, **k: (Silero(), None)))
    t.__spec__ = ModuleSpec("torch", None)
    return t, mp


def _has_cuda() -> bool:
    import ctranslate2
    return ctranslate2.get_cuda_device_count() > 0


def _unused(name):
    return _module(name, Model=None, Halo=None)


def _load_scipy(tries=4, wait_s=0.25):
    """The recorder needs scipy, which writes a temporary file while it loads. Windows sometimes refuses that file for a
    moment (a virus scanner has it, a busy PC), and she had no microphone for the whole session. A second try works."""
    for left in reversed(range(tries)):
        try:
            return importlib.import_module("scipy.signal")
        except OSError as e:
            if not left:
                raise
            print(f"[speech] a temporary file was refused, trying again: {e}")
            time.sleep(wait_s)


def _import_recorder():
    _load_scipy()
    t, mp = _torch_shim()
    with _standing_in(torch=t, torch__multiprocessing=mp, openwakeword=_unused("openwakeword"),
                      openwakeword__model=_unused("openwakeword.model"), pvporcupine=_unused("pvporcupine"), halo=_unused("halo")):
        from RealtimeSTT import audio_recorder
    return audio_recorder


# ── worker processes ──
def _child_imports(kind):
    if kind == "_audio_data_worker":                     # moves sound from the mic to a queue: no Whisper in there
        with _standing_in(faster_whisper=_module("faster_whisper")):
            return _import_recorder()
    light_whisper()
    return _import_recorder()


def _end_with_parent():
    """A Lumi that crashes or is closed by force can't stop her helpers: without this each one stayed, with 275 MB."""
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def wait():
        parent.join()
        os._exit(0)
    threading.Thread(target=wait, name="lumi-parent-gone", daemon=True).start()


def _child(kind, args):
    _end_with_parent()
    getattr(_child_imports(kind).AudioToTextRecorder, kind)(*args)


def _process(target=None, args=()):
    return _Worker(target=_child, args=(target.__name__, args), daemon=True)


class _Worker(multiprocessing.Process):
    def start(self):
        """Without re-running main.py in the new process (what Windows and macOS do by default)."""
        from multiprocessing import spawn
        with _lock:
            real = spawn.get_preparation_data
            spawn.get_preparation_data = lambda name: {k: v for k, v in real(name).items() if not k.startswith("init_main")}
            try:
                super().start()
            finally:
                spawn.get_preparation_data = real


def recorder_class():
    """RealtimeSTT's AudioToTextRecorder, or its own unchanged version with LUMI_LIGHT_SPEECH=0."""
    global _recorder
    with _lock:
        if _recorder is None:
            if enabled():
                light_whisper()
                _recorder = _import_recorder().AudioToTextRecorder
            else:
                from RealtimeSTT import AudioToTextRecorder
                _recorder = AudioToTextRecorder
        return _recorder
