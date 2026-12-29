"""Chroma's built-in text model (MiniLM, on the processor), made light.

Chroma uses it for every collection without vectors of its own: saved memories, shared facts, what's between the sisters, the
library. Left alone it loads the model and its 0.7 MB word list again for each search, pads four words to 256 and runs on
every core, waiting threads included: about a second of processor time and a 0.1 s hold of everything else in Lumi, several
times a turn. install() keeps one copy on two threads and pads nothing. The vectors are the same (tests/test_minilm.py), so
nothing stored has to be made again. LUMI_LIGHT_EMBED=0 leaves Chroma as it is (docs/performance.md).
"""
from __future__ import annotations

import os
import threading

THREADS = 2
_lock = threading.Lock()
_ready: dict = {}


def _session(self):
    with _lock:
        if "model" not in _ready:
            so = self.ort.SessionOptions()
            so.log_severity_level = 3
            so.graph_optimization_level = self.ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            so.intra_op_num_threads, so.inter_op_num_threads = THREADS, 1
            so.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _ready["model"] = self.ort.InferenceSession(
                os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "model.onnx"), so, providers=["CPUExecutionProvider"])
        return _ready["model"]


def _words(self):
    with _lock:
        if "tokenizer" not in _ready:
            t = self.Tokenizer.from_file(os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "tokenizer.json"))
            t.enable_truncation(max_length=256)
            t.no_padding()
            _ready["tokenizer"] = t
        return _ready["tokenizer"]


def install() -> bool:
    """Once, before the first collection is opened. False when it's switched off or Chroma changed shape: then as Chroma does it."""
    if os.environ.get("LUMI_LIGHT_EMBED", "1") == "0":
        return False
    try:
        from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2 as M
        if getattr(M, "_lumi_light", False):
            return True
        forward = M._forward
        if not (hasattr(M, "model") and hasattr(M, "tokenizer") and hasattr(M, "DOWNLOAD_PATH") and hasattr(M, "EXTRACTED_FOLDER_NAME")):
            return False
        # One text at a time: without padding, texts of different lengths can't share a batch, and it is quicker anyway.
        M._forward = lambda self, documents, batch_size=32: forward(self, documents, batch_size=1)
        M.model, M.tokenizer = property(_session), property(_words)
        M._lumi_light = True
        return True
    except Exception as e:                           # noqa: BLE001 - only a speed-up
        print(f"MEMORY: Chroma's text model stays as it is ({type(e).__name__}: {e})")
        return False
