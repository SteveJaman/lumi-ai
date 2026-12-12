# Circle-to-Ask (screen lasso)

Circle anything on your screen and Lumi answers about it, out loud and in the chat.

1. Press **Alt+Shift+C**. The monitor under your mouse freezes, dimmed, with a hint at the top.
2. Drag a loop around what you mean: a math problem, an error, a word, a chart.
3. Let go. The overlay closes and a small preview of what you circled shows next to it for
   2 seconds. Lumi then answers in a few sentences. **Esc** or a right click cancels.

## Asking by voice

To ask your own question instead of "Analyze what I circled on my screen and answer or solve it
concisely.", do one of these while the preview is up:

- click **🎤 Ask by voice** on the preview,
- keep holding **Alt+Shift+C** while you let go of the mouse, or
- press **Alt+Shift+C** again.

The pill turns red ("Listening… say your question") and the next thing you say is the question,
e.g. "is this right?" or "translate this". It uses the same microphone and Whisper as talking to
her, so what you say there doesn't also become a chat message. Click the pill again to skip, Esc to
cancel. With the mic off (or muted with `\`), or after 12 s of silence, she asks the default question.

Her answer appears in the web chat and on Lumi Island, and she says it sentence by sentence.
Your message shows as "(circled part of my screen) …" so the chat keeps the thread.

## What happens to the picture

The capture and the crop stay in memory and are dropped after the answer. Nothing is saved to
disk and nothing leaves this PC: the crop goes to your local Ollama only. The answer passes the
same secret filter as Lumi's other screen looks, so a key or password the model reads out is not
shown or spoken.

## Model and VRAM

`qwen3.5:9b` (vision) answers, with thinking off. It loads for the answer and unloads 30 seconds
later (at once in Gaming Mode), so it doesn't hold VRAM between lassos. Without `qwen3.5:9b`,
Lumi uses the screen-look model (`qwen2.5vl`). Crops larger than 1280 px are scaled down first.

## Settings

| Environment variable | Effect |
|---|---|
| `LUMI_LASSO=0` | Turns the hotkey off |
| `LUMI_LASSO_HOTKEY` | Another hotkey, in pynput form, e.g. `<ctrl>+<alt>+l` |
| `LUMI_LASSO_MODEL` | Another vision model from Ollama |

## Code and tests

`modules/screen_lasso.py`, started from `main.py`. Tests (no screen needed):

    C:/Users/anguy/anaconda3/envs/lumi/python.exe -m pytest tests/test_screen_lasso.py -q
