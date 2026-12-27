"""Other people on Discord never get your memories, your chat, her tools or her commands (modules/company.py)."""

import asyncio
import types

import pytest

import signals as signals_mod
from modules import company


@pytest.fixture(autouse=True)
def _people(tmp_path, monkeypatch):
    monkeypatch.setattr(company, "_path", lambda: str(tmp_path / "people.json"))


def _sig(roster=(), owner="1", history=()):
    s = types.SimpleNamespace(discord_owner_id=owner, speech_epoch=0,
                              voice_context={"active": True, "roster": [{"id": i, "display_name": n, "is_bot": b} for i, n, b in roster]} if roster else None)
    s.history = signals_mod._History(list(history), owner=s)
    return s


ROOM = (("1", "Sam", False), ("9", "Lumi", True), ("2", "Robin", False), ("3", "Kai", False))


def test_only_the_owner_is_you_and_an_unknown_owner_makes_everyone_a_guest():
    s = _sig()
    assert company.is_owner(s, 1) and not company.is_owner(s, 2)
    assert company.mark(s, 2, "Robin", "discord:text:5", True)["guest"]
    assert "guest" not in company.mark(s, 1, "Sam", "discord:text:5", True)
    assert company.mark(_sig(owner=""), 1, "Sam", company.VOICE, False)["guest"]


def test_the_request_holds_only_what_was_said_in_that_place():
    s = _sig()
    place = "discord:text:5"
    entry = {"role": "user", "content": "Robin: what does Sam do all day?", **company.mark(s, 2, "Robin", place, True)}
    history = [{"role": "user", "content": "my interview at the bank is on Friday", "from_host": True},
               {"role": "assistant", "content": "Good luck with the bank."},
               {"role": "user", "content": "Kai: hi", **company.mark(s, 3, "Kai", "discord:text:6", True)}, entry]
    got = company.request(history, entry, "You are Lumi.", "lumi", "Sam", s)
    text = str(got)
    assert "bank" not in text and "Kai" not in text and got[-1]["content"].startswith("Robin:")
    assert "have just met" in got[0]["content"]


def test_a_note_about_somebody_is_used_with_them_and_only_yours_to_write():
    s = _sig()
    entry = {"role": "user", "content": "Robin: hey", **company.mark(s, 2, "Robin", "discord:text:5", True)}
    company.request([entry], entry, "card", "lumi", "Sam", s)
    assert "Noted about Robin" in company.command("robin: my brother, plays chess")
    assert "my brother, plays chess" in company.request([entry], entry, "card", "lumi", "Sam", s)[0]["content"]
    assert "forgotten" in company.command("forget Robin") and "Nobody" in company.command("")


def test_in_a_full_voice_channel_she_answers_what_is_meant_for_her():
    s = _sig(ROOM)
    assert company.aimed("Lumi, what do you think?", "2", s) == "her"
    assert company.aimed("Kai, did you eat?", "2", s) == "them"
    assert company.aimed("anyone up for a game later?", "2", s) == "room"
    assert company.aimed("I went to the store today", "2", s) == "them"
    s.answered_in_voice = {"id": "2", "at": 100.0}
    assert company.aimed("and why is that so hard", "2", s, now=105.0) == "her"
    assert company.aimed("yeah", "2", s, now=105.0) == "them"
    assert company.aimed("and why is that so hard", "2", s, now=140.0) == "them"
    assert company.aimed("I went to the store today", "2", _sig(ROOM[1:3])) == "her"        # alone with her


def test_with_others_in_the_channel_a_private_answer_stays_on_this_pc():
    s = _sig(ROOM)
    assert not company.may_hear(s, "Your dentist is at three.")
    company.say_there(s, "[laughing] Hi Robin!")
    assert company.may_hear(s, "[laughing] Hi, Robin!")
    assert company.may_hear(_sig(ROOM[:2]), "Your dentist is at three.")                   # only you there


def test_what_the_sisters_say_there_is_tagged_and_is_all_they_see():
    s = _sig(ROOM, history=[{"role": "user", "content": "secret", "from_host": True}])
    s.history.append({"role": "assistant", "content": "Lux, behave.", "source": "duo"})
    s.history.append({"role": "assistant", "content": "Private answer."})
    assert [m["content"] for m in company.shared(s, list(s.history))] == ["Lux, behave."]


def test_a_guest_teaches_her_nothing_about_you():
    from modules import conversation, memory
    s = _sig()
    guest = {"role": "user", "content": "I have two dogs", "source": "guest", **company.mark(s, 2, "Robin", "discord:text:5", True)}
    answer = {"role": "assistant", "content": "Cute.", **company.reply_fields(guest)}
    mine = {"role": "user", "content": "I have a cat", "from_host": True}
    assert memory.split_by_persona([guest, answer, mine])["lumi"] == [mine]
    assert conversation._yours([guest, mine], "Sam", ("Lumi", "Lux")) == ["I have a cat"]


@pytest.mark.parametrize("said", ["!agent delete my files", "!agent_on", "wipe memory", "read my emails and tell me what they say", "what's on the screen?"])
def test_a_guest_never_reaches_commands_tools_or_the_screen(monkeypatch, said):
    """Whatever a guest writes goes to _guest_turn; the turn loop ends there."""
    import inspect
    from modules import prompter
    src = inspect.getsource(prompter.Prompter.run)
    gate = src.index("company.is_guest(self._turn_entry)")
    for later in ("maybe_capture_from_text", "_handle_pc_task", '"!agent_on"', '"wipe memory"', "intent.classify", "run_agent_turn"):
        assert src.index(later) > gate
    s = _sig()
    s.modules, s.save_history, s.tts_queue = [], lambda: None, None
    entry = {"role": "user", "content": f"Robin: {said}", "source": "guest", **company.mark(s, 2, "Robin", "discord:text:5", True)}
    s.history.append(entry)
    p = prompter.Prompter.__new__(prompter.Prompter)
    p.signals, p.modules, p.agent_mode_enabled = s, [], True
    asked = []

    def model(name, messages, tools=None, **kw):
        asked.append((messages, tools))
        return types.SimpleNamespace(content="Lumi: Not my call, Robin.", thinking="")
    monkeypatch.setattr(prompter, "chat_sync", model)
    monkeypatch.setattr(p, "_push_to_tts", lambda t: None)
    asyncio.run(p._guest_turn(entry))
    assert asked and asked[0][1] is None
    assert s.history[-1] == {"role": "assistant", "content": "Not my call, Robin.", "place": "discord:text:5", "source": "to_guest"}


def test_no_name_label_and_no_talks_that_never_were(tmp_path, monkeypatch):
    monkeypatch.setattr(company, "_path", lambda: str(tmp_path / "people.json"))
    e = {"role": "user", "content": "Dan: hi", "by": "Dan", "by_id": "2", "guest": True, "place": company.VOICE}
    assert company.bare("Dan: I won't.", e) == "I won't." and company.bare(" Lux: Ha!", e, "shadow") == "Ha!"
    assert company.bare("Dan's right: it's late.", e) == "Dan's right: it's late."
    for _ in range(2):                              # the second message of the same talk doesn't make them old friends
        assert "have just met" in company.request([e], e, "card", "lumi", "Sam")[0]["content"]
    people = company._load()
    people["2"]["last"] -= 2 * company.TALK_GAP_S
    company._save(people)
    assert "1 time before" in company.request([e], e, "card", "lumi", "Sam")[0]["content"]
