"""
Lite Mode (v1.0.1): a low-VRAM / Raspberry Pi profile, picked once at boot.

Lite when any of:
  - LUMI_LITE=1 (LUMI_LITE=0 forces the full profile; tests set it),
  - LUMI_ENV=pi,
  - the GPU has under LITE_VRAM_GB (6) GB: LUMI.md `## Model` `vram_gb` if set, else
    nvidia-smi; no NVIDIA GPU counts as 0 GB only on an ARM board (a Mac or an AMD card
    with no nvidia-smi isn't assumed to be small).

What lite changes (constants.py applies it before any module reads a model name):
  - chat, fast and agent models, every roster role but Claude Code, and the harness chains:
    the first installed of LUMI.md `lite_models`, else LITE_MODELS (qwen2.5:1.5b, then
    llama3.2:1b). None installed: the first, with an `ollama pull` hint in the boot line.
  - voice: Piper (local, CPU) instead of Fish Audio when piper-tts and a voice model
    (LUMI_PIPER_VOICE, or the first .onnx in data/voices/piper/) are there; else Fish as before.
  - no VTube Studio module, and the web avatar (Live2D / VRM) stays off: text and audio only.
  - memory vectors in sqlite-vec instead of ChromaDB's vector collection when sqlite-vec is
    installed (modules/rag/vec_store.py); ChromaDB stays the store of record.

This module imports nothing from Lumi (constants.py imports it). The decision is cached in
LUMI_PROFILE for child processes.
"""

from __future__ import annotations

import glob
import importlib.util
import json
import os
import platform
import re
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Callable, Iterable, List, Mapping, Optional

LITE_VRAM_GB = 6.0
LITE_MODELS = ("qwen2.5:1.5b-instruct", "qwen2.5:1.5b", "llama3.2:1b")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LUMI_MD = os.path.join(ROOT, "LUMI.md")
PIPER_DIR = os.path.join(ROOT, "data", "voices", "piper")
OLLAMA = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")


@dataclass
class Profile:
    name: str = "full"                    # "full" | "lite"
    reason: str = ""
    vram_gb: Optional[float] = None
    model: Optional[str] = None           # lite: the one local model for every role
    model_installed: bool = True
    tts: str = ""                         # lite: "piper" or "fish"
    piper_voice: str = ""
    avatar: bool = True                   # web Live2D / VRM
    vts: bool = True                      # VTube Studio module
    vector_store: str = "chroma"          # "chroma" | "sqlite-vec"
    notes: List[str] = field(default_factory=list)

    @property
    def lite(self) -> bool:
        return self.name == "lite"

    def boot_line(self) -> str:
        if not self.lite:
            gpu = f"{self.vram_gb} GB VRAM" if self.vram_gb is not None else "VRAM unknown"
            return f"PROFILE: full ({gpu})"
        parts = [f"PROFILE: LITE ({self.reason})", f"model {self.model}"
                 + ("" if self.model_installed else f" (not installed: ollama pull {self.model})"),
                 f"voice {self.tts}", "avatar off", "VTube Studio off",
                 f"vectors {self.vector_store}"]
        return " | ".join(parts + self.notes)


# ── what the machine has ─────────────────────────────────────────────────────

def _lumi_md_setting(key: str, path: str = LUMI_MD) -> Optional[str]:
    """A `key: value` from LUMI.md's `## Model` section."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"^##\s+Model\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return None
    for line in m.group(1).splitlines():
        kv = re.match(rf"^\s*(?:[-*]\s*)?`?{re.escape(key)}`?\s*[:=]\s*`?([^`#]+?)`?\s*(?:#.*)?$", line, re.I)
        if kv:
            return kv.group(1).strip()
    return None


def detect_vram_gb() -> Optional[float]:
    """LUMI.md vram_gb, else the first NVIDIA GPU's memory, else None."""
    try:
        v = _lumi_md_setting("vram_gb")
        if v:
            return float(v)
    except ValueError:
        pass
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return round(float((out.stdout or "").strip().splitlines()[0]) / 1024, 1)
    except Exception:
        return None


def installed_models(timeout: float = 1.5) -> List[str]:
    try:
        import requests
        r = requests.get(f"{OLLAMA}/api/tags", timeout=timeout)
        return [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        return []


def find_piper_voice(env: Mapping[str, str] = os.environ) -> str:
    path = env.get("LUMI_PIPER_VOICE", "")
    if path and os.path.isfile(path):
        return path
    found = sorted(glob.glob(os.path.join(PIPER_DIR, "*.onnx")))
    return found[0] if found else ""


def has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _norm(name: str) -> str:
    name = name.strip().lower()
    return name if ":" in name else name + ":latest"


# ── the decision (pure: tests call this) ─────────────────────────────────────

def select_profile(env: Mapping[str, str], vram_gb: Optional[float], *, machine: str = "",
                   installed: Iterable[str] = (), lite_models: Iterable[str] = LITE_MODELS,
                   piper: bool = False, piper_voice: str = "", sqlite_vec: bool = False) -> Profile:
    forced = str(env.get("LUMI_LITE", "")).strip().lower()
    arm = machine.lower() in ("aarch64", "arm64", "armv7l", "armv6l") and platform.system() != "Darwin"
    if forced in ("0", "false", "off", "no"):
        return Profile(reason="LUMI_LITE=0", vram_gb=vram_gb)
    if forced in ("1", "true", "on", "yes"):
        reason = "LUMI_LITE=1"
    elif str(env.get("LUMI_ENV", "")).strip().lower() == "pi":
        reason = "LUMI_ENV=pi"
    elif vram_gb is not None and vram_gb < LITE_VRAM_GB:
        reason = f"{vram_gb} GB VRAM < {LITE_VRAM_GB:g} GB"
    elif vram_gb is None and arm:
        reason = f"no NVIDIA GPU on {machine}"
    else:
        return Profile(reason="enough VRAM" if vram_gb is not None else "VRAM unknown", vram_gb=vram_gb)

    have = {_norm(n) for n in installed}
    chain = [m for m in lite_models if m]
    model = next((m for m in chain if _norm(m) in have), None)
    p = Profile(name="lite", reason=reason, vram_gb=vram_gb, model=model or chain[0],
                model_installed=model is not None, avatar=False, vts=False,
                tts="piper" if (piper and piper_voice) else "fish", piper_voice=piper_voice if piper else "",
                vector_store="sqlite-vec" if sqlite_vec else "chroma")
    if not (piper and piper_voice):
        p.notes.append("Piper not set up (pip install piper-tts, a voice .onnx in data/voices/piper/)"
                       if not piper else "no Piper voice (.onnx in data/voices/piper/ or LUMI_PIPER_VOICE)")
    return p


# ── boot ─────────────────────────────────────────────────────────────────────

_profile: Optional[Profile] = None


def profile(env: Mapping[str, str] = os.environ, probe: Optional[Callable[[], dict]] = None) -> Profile:
    """The profile for this process, decided once (and inherited from LUMI_PROFILE)."""
    global _profile
    if _profile is not None:
        return _profile
    cached = env.get("LUMI_PROFILE", "")
    if cached and str(env.get("LUMI_LITE", "")).strip() == "":
        try:
            _profile = Profile(**{k: v for k, v in json.loads(cached).items() if k in Profile.__annotations__})
            return _profile
        except (ValueError, TypeError):
            pass
    forced_off = str(env.get("LUMI_LITE", "")).strip().lower() in ("0", "false", "off", "no")
    if forced_off:
        _profile = Profile(reason="LUMI_LITE=0")
        return _profile
    facts = probe() if probe else {"vram_gb": detect_vram_gb(), "machine": platform.machine()}
    p = select_profile(env, facts.get("vram_gb"), machine=facts.get("machine", ""))
    if p.lite:                                             # only lite needs the rest
        raw = _lumi_md_setting("lite_models") or ""
        chain = [n.strip() for n in raw.split(",") if n.strip()] or list(LITE_MODELS)
        voice = find_piper_voice(env)
        p = select_profile(env, facts.get("vram_gb"), machine=facts.get("machine", ""),
                           installed=facts.get("installed", installed_models()), lite_models=chain,
                           piper=facts.get("piper", has_module("piper")), piper_voice=facts.get("piper_voice", voice),
                           sqlite_vec=facts.get("sqlite_vec", has_module("sqlite_vec")))
    _profile = p
    try:
        os.environ["LUMI_PROFILE"] = json.dumps(asdict(p))
    except Exception:
        pass
    return p


def active() -> bool:
    """Is this process in Lite Mode?"""
    return profile().lite


def reset_for_tests() -> None:
    global _profile
    _profile = None
