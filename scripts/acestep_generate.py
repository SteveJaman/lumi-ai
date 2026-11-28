"""
Make one song with ACE-Step 1.5. Runs inside ACE-Step's own environment (its .venv python), with
the ACE-Step folder as the working directory; Lumi starts it from modules/song_generator.py.

Reads a JSON job on stdin, prints progress to stderr and one line to stdout:
    LUMI_RESULT {"ok": true, "path": ..., "seed": ..., "key": ..., "seconds": ...}
One process per song, so every byte of VRAM it used is freed when it exits.
"""

import json
import os
import sys
import time


def main() -> int:
    job = json.load(sys.stdin)
    root = os.getcwd()
    started = time.time()
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music

    use_bf16_on_old_gpu(job.get("precision", "auto"))
    dit, llm = AceStepHandler(), LLMHandler()
    msg, ok = dit.initialize_service(project_root=root, config_path=job.get("model", "acestep-v15-turbo"),
                                     device="cuda", offload_to_cpu=True)
    if not ok:
        return _fail(f"couldn't load the ACE-Step model: {msg}")
    use_lm = bool(job.get("use_lm", True))
    if use_lm:
        msg, ok = llm.initialize(checkpoint_dir=os.path.join(root, "checkpoints"),
                                 lm_model_path=job.get("lm_model", "acestep-5Hz-lm-0.6B"),
                                 backend=job.get("lm_backend", "pt"), device="cuda", offload_to_cpu=True)
        if not ok:
            print(f"[lumi] LM unavailable ({msg}); generating without it", file=sys.stderr)
            use_lm = False
    params = GenerationParams(
        caption=job["prompt"], lyrics=job.get("lyrics") or "[Instrumental]",
        instrumental=bool(job.get("instrumental")), bpm=job.get("bpm"), keyscale=job.get("key") or "",
        vocal_language=job.get("language") or "unknown", duration=float(job.get("seconds", 60)),
        seed=int(job.get("seed", -1)), inference_steps=8, shift=3.0, thinking=use_lm)
    config = GenerationConfig(batch_size=1, audio_format=job.get("format", "flac"),
                              use_random_seed=int(job.get("seed", -1)) < 0)
    result = generate_music(dit, llm, params, config, save_dir=job["save_dir"])
    if not result.success or not result.audios:
        return _fail(f"generation failed: {result.error}")
    audio = result.audios[0]
    print("LUMI_RESULT " + json.dumps({
        "ok": True, "path": audio["path"], "seed": audio.get("params", {}).get("seed"),
        "key": audio.get("key"), "seconds": round(time.time() - started, 1), "used_lm": use_lm}))
    return 0


def use_bf16_on_old_gpu(precision: str = "auto") -> bool:
    """On pre-Ampere cards (RTX 20xx and older) ACE-Step falls back to float16, which overflows
    to NaN on songs with vocals ("Generation produced NaN or Inf latents"). bfloat16 has float32's
    range, so it can't; those cards run it emulated (slower, but correct). ACE-Step's own
    ACESTEP_DTYPE override exists only for ROCm, so the capability check it reads is set here,
    before the model loads. precision: "auto" (pre-Ampere only), "bf16" (always) or "native"."""
    import torch
    from acestep import gpu_config
    if precision == "native" or not torch.cuda.is_available():
        return False
    if precision == "auto" and torch.cuda.get_device_capability()[0] >= 8:
        return False
    gpu_config.cuda_supports_bfloat16 = lambda *a, **k: True
    print("[lumi] using bfloat16 (float16 overflows on this GPU)", file=sys.stderr)
    return True


def _fail(why: str) -> int:
    print("LUMI_RESULT " + json.dumps({"ok": False, "error": why}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
