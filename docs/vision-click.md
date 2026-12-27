# Clicking by sight

`vision_click(target)` is Lumi's last resort for something no other tool can reach: she looks at the screen, finds
the target and, after you approve, clicks it. It is off unless `LUMI_VISION_ACTOR=1`. The checks are described in
[autonomy-phases-3-5.md](history/autonomy-phases-3-5.md).

## Which model looks

1. `LUMI_VISION_ACTOR_MODEL`, if you set it.
2. `lumi-reflex`, if it is in Ollama.
3. `qwen3.5:9b`.

`lumi-reflex` is [Open-Skydive-Reflex-4B v5.0](https://huggingface.co/zachreichert2000/Open-Skydive-Reflex-4B-v5.0-GGUF)
(Q4_K_M, Apache 2.0), a small model that only finds where to click. She asks it in its careful mode, which can answer
that the target isn't there or that a security prompt or CAPTCHA is in the way; then nothing is clicked. Only when it
says several things match does she ask once more for its best guess.

## Installing it

Download `Open-Skydive-Reflex-4B-v5.0-Q4_K_M.gguf` (2.96 GB) and `mmproj-Open-Skydive-Reflex-4B-v5.0-bf16.gguf`
(0.84 GB) into one folder with this `Modelfile`, then run `ollama create lumi-reflex -f Modelfile` there:

```
FROM ./Open-Skydive-Reflex-4B-v5.0-Q4_K_M.gguf
FROM ./mmproj-Open-Skydive-Reflex-4B-v5.0-bf16.gguf
TEMPLATE """{{- range .Messages }}<|im_start|>{{ .Role }}
{{ .Content }}<|im_end|>
{{ end }}<|im_start|>assistant
"""
PARAMETER temperature 0
PARAMETER num_ctx 4096
PARAMETER stop <|im_end|>
```

To remove it: `ollama rm lumi-reflex`. She goes back to `qwen3.5:9b` by herself.

## Why it was chosen

Both were asked to find 40 things on ten web pages, plus 10 that weren't there, in 1280 x 704 pictures on an
RTX 2080 Ti (2026-12-22). The way of asking was fixed before these pages were used. `qwen3.5:9b` was asked with this
tool's own prompt.

| | Right spot | Clicked something that wasn't there | Typical time |
|---|---|---|---|
| `qwen3.5:9b` | 26 of 40 | 9 of 10 | 5.0 s |
| `lumi-reflex` | 31 of 40 | 0 of 10 | 2.5 s |

Of its nine misses, six were "I can't find it" and three were wrong spots. Loading it takes 5 to 8 seconds more the
first time. Desktop apps weren't part of this test.

PC control doesn't use it. There her own model has to pick the steps too, and only one large model fits on an 11 GB
card, so each click by sight would add about 10 seconds of swapping.
