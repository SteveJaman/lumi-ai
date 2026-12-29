import constants
from modules import speculative as sp

SYSTEM = ("You are Lumi Voidwright. You speak in first person - I, me, my. "
          "You never refer to yourself by name in a reply.")


class _Sig:
    pass


def _run(text, system=SYSTEM, error=None, built=True):
    r = sp.SpeculativeRun("remember the secret number", lambda: None)
    r.request = {"messages": [{"role": "system", "content": system},
                              {"role": "user", "content": "remember the secret number"}]} if built else None
    r.text, r.error = text, error
    r.final = "remember the secret number"
    return r


def _claim(run, monkeypatch):
    monkeypatch.setattr(constants, "SPECULATIVE_TURN_ENABLED", True, raising=False)
    monkeypatch.setattr(constants, "GAMING_MODE", False, raising=False)
    t = sp.SpeculativeTurn(_Sig())
    t.run = run
    return t.claim("remember the secret number")


def test_echoed_system_prompt_rejected(monkeypatch, capsys):
    r = _run("You are Lumi Voidwright. You speak in first person, I, me, my.")
    assert _claim(r, monkeypatch) is None
    assert "[Speculative] dropped" in capsys.readouterr().out


def test_echo_in_middle_rejected():
    assert sp.echoes_prompt("Sure! " + SYSTEM, SYSTEM)


def test_normal_reply_kept(monkeypatch):
    r = _run("Got it, four thirty seven. I'll hold onto that for you.")
    assert _claim(r, monkeypatch) is r


def test_empty_draft_not_accepted(monkeypatch):
    assert _claim(_run(""), monkeypatch) is None


def test_a_draft_not_made_on_purpose_is_not_accepted_or_reported(monkeypatch, capsys):
    monkeypatch.setattr(constants, "SPECULATIVE_TURN_ENABLED", True, raising=False)
    monkeypatch.setattr(constants, "GAMING_MODE", False, raising=False)
    t = sp.SpeculativeTurn(_Sig())
    t.run = sp.SpeculativeRun("lux is being loud today", lambda: None)
    t.run.run(None)
    assert t.on_final("lux is being loud today") is None
    assert t.claim("lux is being loud today") is None
    assert "[Speculative]" not in capsys.readouterr().out


def test_failed_or_unbuilt_not_accepted(monkeypatch):
    assert _claim(_run("hi there", error="boom"), monkeypatch) is None
    assert _claim(_run("hi there", built=False), monkeypatch) is None
