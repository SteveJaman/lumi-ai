# Lite Mode

Lite Mode (v1.0.1) is a profile for small machines: a GPU with under 6 GB of
VRAM, or a Raspberry Pi. It's decided once at boot (`modules/lite_mode.py`,
applied in `constants.py` before any module reads a model name), and the boot
log says which profile is active:

```text
PROFILE: full (11.0 GB VRAM)
PROFILE: LITE (4.0 GB VRAM < 6 GB) | model qwen2.5:1.5b-instruct | voice piper | avatar off | VTube Studio off | vectors sqlite-vec
```

## When it turns on

| Condition | Profile |
|---|---|
| `LUMI_LITE=0` | full, whatever else is true |
| `LUMI_LITE=1` | lite |
| `LUMI_ENV=pi` | lite |
| VRAM under 6 GB (`vram_gb` in `LUMI.md` `## Model` if set, else `nvidia-smi`) | lite |
| No NVIDIA GPU on an ARM board (Raspberry Pi) | lite |
| No NVIDIA GPU on a PC or a Mac | full (unknown isn't assumed small; set `vram_gb` or `LUMI_LITE=1`) |

## What changes

| | Full | Lite |
|---|---|---|
| Chat, agent and harness models, every roster role | as configured | one small model: the first installed of `lite_models` in `LUMI.md` `## Model` (comma-separated), else `qwen2.5:1.5b-instruct`, `qwen2.5:1.5b`, `llama3.2:1b`. None installed: the first, and the boot line says `ollama pull …`. Claude Code hand-offs are unchanged |
| Voice | Fish Audio | Piper, local on the CPU, when `pip install piper-tts` is done and a voice model is there (`LUMI_PIPER_VOICE`, or the first `.onnx` in `data/voices/piper/`); otherwise Fish Audio as before |
| VTube Studio | connects | the module is off: no probing |
| Web avatar (Live2D / VRM) | shows when VTS is down | off: the avatar status endpoints say there's no model, so the chat stays text and audio |
| Memory vectors | ChromaDB `<name>_v2` | sqlite-vec (`data/memories/vectors_lite.sqlite3`) when `pip install sqlite-vec` is done; ChromaDB stays the store of record |

The profile is cached in `LUMI_PROFILE` for child processes. Vision (photos,
screen looks) still uses its own model; on a small card send fewer photos.
