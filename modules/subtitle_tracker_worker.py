"""Who is speaking, as the sound arrives: NVIDIA's Nemotron 3 streaming diarization (licence OpenMDW-1.1).

Runs as its own process in the tracker's own Python (subtitle_models.Tracker starts it), never inside Lumi: it needs a torch
and transformers of its own. The sound comes and goes through pipes; nothing is written.

Usage: python subtitle_tracker_worker.py <model folder>
stdin: a JSON line {"n": samples}, then that many float32 samples at 16 kHz.
stdout: {"ready": true} once, then one {"p": [[8 numbers] per 10 ms], "gb": peak graphics memory} per ask.
"""
import json
import sys


def main() -> None:
    import numpy as np
    import torch
    from transformers import AutoModelForAudioFrameClassification, AutoProcessor

    out, sys.stdout = sys.stdout, sys.stderr                  # only answers go down the pipe
    processor = AutoProcessor.from_pretrained(sys.argv[1])
    model = AutoModelForAudioFrameClassification.from_pretrained(sys.argv[1], dtype=torch.float16).to("cuda").eval()
    first, later = processor.num_samples_first_audio_chunk, processor.num_samples_per_audio_chunk
    step = processor.num_mel_frames_per_step
    audio, gone, frame, cache = np.zeros(0, np.float32), 0, 0, None       # gone: samples already dropped from the front

    def run(chunk, is_first):
        nonlocal cache
        inputs = processor(chunk, sampling_rate=16000, is_streaming=True, is_first_audio_chunk=is_first,
                           is_last_audio_chunk=False).to(model.device, dtype=model.dtype)
        with torch.inference_mode():
            got = model(**inputs, speaker_cache=cache)
        cache = got.speaker_cache
        return got.logits.sigmoid()[0].float().cpu().numpy()

    run(np.zeros(first, np.float32), True)                    # warm up, then forget it
    cache = None
    print(json.dumps({"ready": True}), file=out, flush=True)
    while True:
        head = sys.stdin.buffer.readline()
        if not head:
            return
        n = json.loads(head)["n"]
        audio = np.concatenate([audio, np.frombuffer(sys.stdin.buffer.read(n * 4), dtype=np.float32)])
        rows = []
        while True:
            start = 0 if cache is None else processor.audio_chunk_start(frame) - gone
            size = first if cache is None else later
            if len(audio) - start < size:
                break
            rows.append(run(audio[start:start + size], cache is None))
            frame += step
        if cache is not None:                                 # what is behind the next piece isn't read again
            done = max(0, processor.audio_chunk_start(frame) - gone)
            audio, gone = audio[done:], gone + done
        p = np.concatenate(rows) if rows else np.zeros((0, 8), np.float32)
        print(json.dumps({"p": np.round(p, 3).tolist(), "gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)}), file=out, flush=True)


if __name__ == "__main__":
    main()
