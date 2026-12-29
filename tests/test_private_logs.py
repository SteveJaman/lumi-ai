"""What is said out loud never reaches the saved diagnostics log (data/logs/events.log), only how long it was."""

import re
from pathlib import Path

from modules import log_hub, turn_log


def test_a_turn_line_is_saved_without_the_words(monkeypatch, capsys):
    monkeypatch.setenv("LUMI_TURN_LOG", "1")
    saved = []
    monkeypatch.setattr(log_hub, "emit", lambda signals, source, message, **kw: saved.append(message))
    turn_log.log("final", object(), text="my bank is on Elm Street", outcome="turn")
    assert "words=6" in saved[0] and "outcome='turn'" in saved[0] and "Elm" not in saved[0]
    assert "Elm" in capsys.readouterr().out            # the window in front of you still shows it


def test_the_mic_never_sends_a_transcript_to_the_log():
    src = Path(__file__).resolve().parents[1].joinpath("modules", "mic_input.py").read_text(encoding="utf-8")
    calls = re.findall(r'hub_emit\(self\.signals, "mic",.*', src)
    assert calls and not [c for c in calls if re.search(r"\{text(\[|\})", c)]
