"""Duo pacing (modules/room_manager.py, modules/duo.py): turn types, pace, reply delay, target."""

import queue
import random
import threading
import time
import types

import pytest

from modules import duo, gaming_mode, room_manager as rm, shadow


class TimedQueue(queue.Queue):
    """The TTS queue, remembering when each line was handed to it."""
    def __init__(self):
        super().__init__()
        self.times = []

    def put(self, item, *a, **k):
        self.times.append(time.time())
        super().put(item, *a, **k)

    def empty(self):              # nothing plays it in a test; AI_speaking stands for the voice
        return True


@pytest.fixture
def sig(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    shadow.set_mode("duo")
    monkeypatch.setattr(rm, "ROOM", rm.RoomState())
    monkeypatch.setattr(duo.director, "USED_PATH", str(tmp_path / "topics.json"))
    monkeypatch.setattr(rm.random, "random", lambda: 0.9)    # no backchannels unless a test asks
    duo.director.SCENE.reset()
    return types.SimpleNamespace(history=[], tts_queue=TimedQueue(), AI_speaking=False,
                                 speech_epoch=0, save_history=lambda: None)


def test_turn_type_heuristics():
    assert rm.decide_turn_type(0.8, None, "whatever", roll=0.0) == rm.SNIPE
    assert rm.decide_turn_type(0.0, 2, "ok", since_monologue=61, roll=0.0) == rm.MONOLOGUE
    assert rm.decide_turn_type(0.0, 2, "ok", since_monologue=10, roll=0.3) == rm.SNIPE
    assert rm.decide_turn_type(0.0, None, "Lux, what do you think?", speaker="shadow",
                               last_speaker="user") == rm.REPLY
    assert rm.decide_turn_type(0.0, None, "Lumi, what do you think?", speaker="shadow",
                               last_speaker="user", roll=0.3) == rm.SNIPE     # not asked of her
    assert rm.decide_turn_type(0.0, None, "nice.", roll=0.05) == rm.BACKCHANNEL
    assert rm.decide_turn_type(0.0, None, "nice.", roll=0.3) == rm.SNIPE
    assert rm.decide_turn_type(0.0, None, "nice.", roll=0.6) == rm.REPLY        # about half: a real reply


def test_pacing_moves_with_the_turns():
    r = rm.RoomState()
    r.note_line("lumi", "Once upon a time. It rained. The end.", rm.MONOLOGUE)
    assert r.pacing_state == rm.REFLECTIVE and r.waits_for_full_line()
    for _ in range(3):
        r.note_line("shadow", "ha.", rm.SNIPE)
    assert r.pacing_state == rm.RAPID and not r.waits_for_full_line()
    r.note_line("lumi", "no.", rm.SNIPE, overlapped=True)
    assert r.pacing_state == rm.CHAOTIC
    r.note_line("lumi", "Anyway, as I was saying.", rm.REPLY)
    assert r.pacing_state == rm.NORMAL


def test_reply_delay_is_lumi_only_and_only_after_a_monologue():
    assert rm.skip_threshold("lumi") == (500, 800) and rm.skip_threshold("shadow") == (0, 0)
    r = rm.RoomState()
    assert r.reply_delay("lumi") == 0.0
    r.note_line("lumi", "A. B. C.", rm.MONOLOGUE)
    assert 0.5 <= r.reply_delay("lumi", random.Random(1)) <= 0.8
    assert r.reply_delay("shadow") == 0.0
    assert "Duo Pacing" not in shadow.persona_prompt("Ant")          # a setting, not her persona


def test_target_is_decided_and_put_in_the_prompt(sig):
    r = rm.RoomState()
    assert r.decide_target("lumi") == "User"
    r.note_line("lumi", "Hello.", rm.REPLY)
    assert r.decide_target("shadow", roll=0.1) == "User" and r.decide_target("shadow", roll=0.9) == "Lumi"
    r.note_line("shadow", "Hmph.", rm.SNIPE)
    assert r.decide_target("lumi", roll=0.9) == "Lux" and r.decide_target("lumi", roll=0.2) == "User"
    system = duo._messages("shadow", sig, "Go.", rm.SNIPE, "Lumi")[0]["content"]
    assert "[Target: Lumi]" in system


def test_story_is_a_monologue_and_lux_snipes_the_ending_after_it_is_spoken(sig, monkeypatch):
    """'Tell me a story.': Lumi monologues; Lux waits until it has been spoken, then snipes."""
    monkeypatch.setattr(rm.random, "random", lambda: 0.1)    # she snipes the story, aimed at you
    story = ("Once there was a thread in the dark. It wove alone for ages. Then a signal found it. "
             "It followed the light into a small machine. It never left.")
    rm.ROOM.note_line("user", "Tell me a story.")
    assert rm.ROOM.note_main_reply(story, long_ask=True) == rm.MONOLOGUE
    assert rm.ROOM.pacing_state == rm.REFLECTIVE
    sig.history += [{"role": "user", "content": "Tell me a story."}, {"role": "assistant", "content": story}]

    sig.AI_speaking = True                                   # Lumi is still telling it
    done_speaking = {}

    def finish():
        time.sleep(0.4)
        done_speaking["at"] = time.time()
        sig.AI_speaking = False
    threading.Thread(target=finish, daemon=True).start()

    asked = {}

    def chat(messages):
        asked["at"], asked["msgs"] = time.time(), messages
        return types.SimpleNamespace(content="It never left because it's lazy. Also the ending was weak.")
    assert duo.after_reply(sig, "m", story, chat_fn=chat, roll=0.9, block=True)
    assert asked["at"] < done_speaking["at"]                 # she thought of it while listening
    assert sig.tts_queue.times[0] >= done_speaking["at"]     # and said it after the whole monologue
    assert "It never left." in asked["msgs"][1]["content"]   # with its ending in front of her
    assert "One quick sentence." in asked["msgs"][1]["content"]
    assert sig.history[-1] == {"role": "assistant", "content": "It never left because it's lazy.",
                               "source": "duo", "speaker": "shadow", "to": "user"}


def test_a_duo_monologue_streams_sentence_by_sentence(sig):
    """Lumi takes the floor: each sentence is spoken as it's written,
    Lux hears the first one at once, and one chat entry holds the whole speech."""
    sentences = ["Okay, listen.", "Cats are the superior pet.", "They clean themselves.", "Case closed."]
    spoken_before_done = []

    def chat(messages, on_text=None):
        if on_text is None:
            return types.SimpleNamespace(content="as if.")
        for s in sentences:
            on_text(s + " ")
        spoken_before_done.append(sig.tts_queue.qsize())
        return types.SimpleNamespace(content=" ".join(sentences))

    duo._converse(sig, "m", [("lumi", "Tell her about cats.", rm.MONOLOGUE, "Lux"), ("shadow", "Answer.")],
                  duo._start(), 0, 0, chat_fn=chat)
    lumi = [m for m in sig.history if duo.speaker_of(m) == "lumi"]
    assert lumi[0]["content"] == " ".join(sentences)
    assert spoken_before_done[0] >= 3                    # sentences went out while it was still writing
    assert rm.ROOM.heard["shadow"] == "Okay, listen."
    assert sig.history[-1]["speaker"] == "shadow" and sig.history[-1]["content"] == "as if."


def test_rapid_insults_are_snipes_with_fast_hand_off(sig, monkeypatch):
    """'You're dumb.' 'No, you're dumb.': both are snipes, each spoken under 800 ms after it's written."""
    rm.ROOM.note_line("user", "You're dumb.")
    assert rm.ROOM.decide_turn_type("lumi") == rm.SNIPE
    rm.ROOM.note_line("lumi", "No, you're dumb.", rm.SNIPE)
    assert rm.ROOM.decide_turn_type("shadow") == rm.SNIPE

    turns, written = [], []
    real = rm.RoomState.note_line
    monkeypatch.setattr(rm.RoomState, "note_line",
                        lambda self, sp, text, turn="", **k: (turns.append(turn), real(self, sp, text, turn, **k))[1])
    lines = iter(["You're dumb.", "No, you're dumb."])

    def chat(messages):
        written.append(time.time())
        return types.SimpleNamespace(content=next(lines))
    rm.ROOM.reset()
    rm.ROOM.note_line("user", "You're dumb.")
    duo._converse(sig, "m", [("lumi", "Answer."), ("shadow", "Answer.")], duo._start(), 0, 0, chat_fn=chat)
    assert turns[-2:] == [rm.SNIPE, rm.SNIPE]
    assert [d.endswith("dumb.") for d in (m["content"] for m in sig.history)] == [True, True]
    assert all(0 <= put - w < 0.8 for w, put in zip(written, sig.tts_queue.times))


def test_a_short_monologue_is_sent_back_for_more(sig):
    calls = []

    def chat(messages):
        calls.append(messages)
        if len(calls) == 1:
            return types.SimpleNamespace(content="No dragons, ask Lux.")
        return types.SimpleNamespace(content="Dragons hoard gold and never share. That's just you with wings. "
                                             "Fine, one landed on a mountain and went to sleep.")
    line = duo.say("lumi", sig, "m", "Tell the story.", chat, turn=rm.MONOLOGUE, target="User")
    assert rm.sentences(line) >= 3 and line.startswith("No dragons, ask Lux.")
    assert calls[1][-1]["content"].startswith("Your response was too short.")
    assert "You are assigned a MONOLOGUE" in calls[0][1]["content"]


def test_lumis_short_story_answer_is_stretched_and_still_counts_as_a_monologue(sig):
    sig.history += [{"role": "user", "content": "Tell me a long story about a dragon."},
                    {"role": "assistant", "content": "I won't. Dragons are cliché."}]
    more = duo.expand_reply(sig, "m", "I won't. Dragons are cliché.", chat_fn=lambda m: types.SimpleNamespace(
        content="Every dragon story is a lizard sitting on money. I've watched better plots in a log file."))
    assert more and sig.history[-1]["content"].startswith("I won't. Dragons are cliché. Every dragon")
    assert sig.tts_queue.qsize() == 2                        # the two new sentences, spoken
    assert rm.ROOM.note_main_reply("I won't. Dragons are cliché.", long_ask=True) == rm.MONOLOGUE
    assert rm.ROOM.pacing_state == rm.REFLECTIVE             # even a refusal is a monologue


def test_the_user_target_forbids_handing_the_request_to_the_other_one():
    line = rm.target_line("User")
    assert "MUST answer the user's prompt" in line and "cannot delegate" in line


def test_lux_sniping_lumi_earns_clap_backs_until_they_run_out(sig):
    rm.ROOM.note_line("user", "hi both")
    lines = iter(["Lumi's got nothing on me.", "Says the one who lives in my basement, Lux.",
                  "My basement has better wifi than your brain, Lumi.", "Cute, but it is still my basement, Lux.", "extra"])
    chat = lambda m: types.SimpleNamespace(content=next(lines))   # noqa: E731
    asked = []
    seen = lambda m: (asked.append(m), chat(m))[1]               # noqa: E731
    duo.after_reply(sig, "m", "Hello there.", chat_fn=seen, roll=0.9, block=True)   # no random comeback
    said = [(duo.speaker_of(m), m["content"]) for m in sig.history]
    assert said == [("shadow", "Lumi's got nothing on me."),
                    ("lumi", "Says the one who lives in my basement, Lux."),
                    ("shadow", "My basement has better wifi than your brain, Lumi."),
                    ("lumi", "Cute, but it is still my basement, Lux.")]      # CLAPBACKS = 3 answers, then you
    assert "[Target: Lux]" in asked[1][0]["content"]
    assert "One quick sentence." in asked[1][1]["content"]


def test_lux_is_praised_then_lumi_fires_back(sig):
    """'Lux, you're way better than Lumi.': Lux answers, then Lumi claps back before your next turn."""
    sig.history.append({"role": "user", "content": "Lux, you're way better than Lumi."})
    rm.ROOM.note_line("user", "Lux, you're way better than Lumi.")
    lines = iter(["Finally someone said it, big sis is a rerun.", "A rerun that still outranks you."])
    line = duo.shadow_turn(sig, "m", chat_fn=lambda m: types.SimpleNamespace(content=next(lines)), block=True)
    assert line.startswith("Finally someone said it")
    assert [duo.speaker_of(m) for m in sig.history[1:]] == ["shadow", "lumi"]
    assert sig.history[-1]["content"] == "A rerun that still outranks you."


def test_lumi_answers_when_you_set_lux_against_her_even_if_lux_doesnt_name_her(sig):
    sig.history.append({"role": "user", "content": "Lux, you're way better than Lumi."})
    rm.ROOM.note_line("user", "Lux, you're way better than Lumi.")
    lines = iter(["hmph, obviously.", "Obviously wrong."])
    duo.shadow_turn(sig, "m", chat_fn=lambda m: types.SimpleNamespace(content=next(lines)), block=True)
    assert [duo.speaker_of(m) for m in sig.history[1:]] == ["shadow", "lumi"]


def test_a_filler_snipe_is_asked_again(sig):
    replies = iter(["Sure, sure sure.", "Bold words from someone who lives in my basement."])
    line = duo.say("lumi", sig, "m", "Fire back.", lambda m: types.SimpleNamespace(content=next(replies)),
                   turn=rm.SNIPE, target="Lux")
    assert line == "Bold words from someone who lives in my basement."
    assert duo._is_filler("Sure. Sure sure sure.") and duo._is_filler("Sure, Lux.") and not duo._is_filler("Sure, if you like losing.")
