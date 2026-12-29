"""What a ! command prints goes into the chat; what another part of her prints meanwhile doesn't."""

import sys
import threading
from types import SimpleNamespace as NS

from modules.prompter import Prompter


def _run(fn):
    p = Prompter.__new__(Prompter)
    p.signals = NS(history=[])
    before = sys.stdout
    p._run_command_and_capture(fn)
    assert sys.stdout is before
    return "".join(e["content"] for e in p.signals.history)


def test_only_the_commands_own_words_are_kept():
    def command():
        print("Lux is on.")
        t = threading.Thread(target=lambda: print("[Turn] final text='something private'"))
        t.start()
        t.join()
    said = _run(command)
    assert "Lux is on." in said and "private" not in said


def test_a_command_that_fails_says_so():
    def command():
        raise ValueError("no such song")
    assert "no such song" in _run(command)


def test_a_closed_minecraft_costs_next_to_nothing(monkeypatch):
    """Windows keeps knocking on a closed port until the time is up: it was 0.3 s on every message."""
    import time
    from modules import mc_token
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setattr(mc_token, "BOT_API", f"http://127.0.0.1:{s.getsockname()[1]}")
        started = time.perf_counter()
        assert Prompter.__new__(Prompter)._body_status() is None
        assert time.perf_counter() - started < 0.2
