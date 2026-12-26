"""Duo (modules/duo.py): Lumi and Lux in one conversation."""

import asyncio
import queue
import types
from pathlib import Path

import pytest

from modules import duo, gaming_mode, island_bridge, room_manager, shadow, stage

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def sig(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    shadow.set_mode("duo")
    monkeypatch.setattr(room_manager, "ROOM", room_manager.RoomState())
    duo.director.SCENE.reset()
    monkeypatch.setattr(duo.director, "USED_PATH", str(tmp_path / "topics.json"))
    # These tests are about who speaks when; every line is a plain reply here
    # (turn types and pacing: tests/test_duo_pacing.py).
    monkeypatch.setattr(room_manager.RoomState, "decide_turn_type",
                        lambda self, speaker, roll=None, now=None: room_manager.REPLY)
    s = types.SimpleNamespace(history=[{"role": "user", "content": "hi both"}], tts_queue=queue.Queue(),
                              AI_speaking=False, speech_epoch=0, save_history=lambda: None)
    s.tts_queue.empty = lambda: True             # nothing drains the queue in a test
    return s


def fake_chat(lines):
    it = iter(lines)
    seen = []

    def chat(messages):
        seen.append(messages)
        return types.SimpleNamespace(content=next(it))
    return chat, seen


def test_modes_are_exclusive(sig):
    assert shadow.mode() == "duo" and not shadow.active()
    shadow.set_active(True)
    assert shadow.mode() == "shadow" and not shadow.duo_on()
    assert stage.set_shadow(mode="lumi") == "Just Lumi." and shadow.mode() == "lumi"
    with pytest.raises(ValueError):
        shadow.set_mode("both")


def test_shadow_answers_lumi_and_lumi_may_come_back(sig):
    chat, seen = fake_chat(["Lux: how sweet. disgusting.", "Lumi: go back to your basement."])
    assert duo.after_reply(sig, "m", "Hi! Good to see you.", chat_fn=chat, roll=0.0, block=True)
    said = sig.history[1:]
    assert [(m.get("speaker"), m["content"]) for m in said] == [
        ("shadow", "how sweet. disgusting."), (None, "go back to your basement.")]
    assert "[Lux]: how sweet." in seen[1][1]["content"]              # Lumi heard who said it
    first, _, second = (sig.tts_queue.get() for _ in range(3))      # her line goes out a sentence at a time
    assert first.speaker == "shadow" and second.speaker == "lumi"


@pytest.mark.usefixtures("either_style")
def test_off_outside_duo_and_stops_when_you_speak(sig):
    chat, _ = fake_chat(["one", "two", "three"])
    shadow.set_mode("lumi")
    assert not duo.after_reply(sig, "m", "Hello.", chat_fn=chat, block=True)
    shadow.set_mode("duo")

    def interrupting(messages):
        sig.history.append({"role": "user", "content": "wait"})
        return types.SimpleNamespace(content="a late line")
    duo.after_reply(sig, "m", "Hello.", chat_fn=interrupting, roll=0.9, block=True)
    assert [m["content"] for m in sig.history if m["role"] == "assistant"] == []


def test_banter_switches_to_duo_and_both_speak_their_mind(sig):
    duo.director.random.seed(1)                    # one draw in 60 rejects the fourth line (the same before 1.10.1)
    shadow.set_mode("lumi")
    chat, _ = fake_chat(["Cats own the house.", "Dogs earn their keep.", "Fish judge everybody quietly.",
                         "Parrots would sell your secrets."])
    assert duo.banter(sig, "m", "cats", lines=4, chat_fn=chat, block=True) == ""
    assert shadow.mode() == "duo"
    said = [duo.speaker_of(m) for m in sig.history[1:]]
    assert len(said) == 4 and set(said) == {"lumi", "shadow"}       # nobody has a fixed turn
    assert duo.director.SCENE.active()
    assert duo.banter(sig, "m", "stop") == "Alright, break it up." and not duo.director.SCENE.active()


def test_addressing_cleaning_and_labels(sig):
    assert duo.addressed_to_shadow("shadow, what do you think?") and duo.addressed_to_shadow("Hey Lux!") and duo.addressed_to_shadow("Hey Shadow Lumi!")
    assert not duo.addressed_to_shadow("shadows look nice today") and not duo.addressed_to_shadow("hi lumi")
    assert duo.clean("Lumi: Fine.\nLux: no it isn't", "lumi", "Ant") == "Fine."
    from modules.prompter import _label_duo_message
    msg = {"role": "assistant", "content": "mwahaha", "source": "duo", "speaker": "shadow"}
    expanded = dict(msg)
    assert _label_duo_message(expanded, msg) == "user" and "Lux, your little sister" in expanded["content"]
    assert island_bridge.shape(1, msg)["speaker"] == "shadow"


def test_shadow_turn_and_island_mode(sig, monkeypatch):
    chat, _ = fake_chat(["you rang?"])
    assert duo.shadow_turn(sig, "m", chat_fn=chat) == "you rang?"
    assert sig.history[-1]["speaker"] == "shadow"
    handlers, sent = {}, []

    async def send(ws, m):
        sent.append(m)
    shadow.install(lambda n, f: handlers.__setitem__(n, f), send, None)
    monkeypatch.setattr(shadow, "_is_remote", lambda ws: False)
    asyncio.run(handlers["shadow_set"]("pc", {"id": 1, "mode": "shadow"}))
    assert sent[-1]["mode"] == "shadow" and shadow.active()


def test_clients_have_the_switch():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'id="duo-bar"' in app and "setupDuoBar()" in app and "from-shadow" in app
    assert "lumi-stage-part" in (ROOT / "web" / "stage_page.js").read_text(encoding="utf-8")
    assert 'id="duo-seg"' in (ROOT / "island" / "src" / "index.html").read_text(encoding="utf-8")


def test_her_finished_reply_keeps_her_name(sig):
    from modules.prompter import _clean_reply, _label_duo_message, _reply_entry
    entry = _reply_entry("mean is my middle name.", True)
    assert island_bridge.shape(1, entry)["speaker"] == "shadow"
    assert "speaker" not in _reply_entry("hi.", False)
    assert _clean_reply("Lux: fine.") == "fine."
    shadow.set_mode("lumi")                              # back to Lumi: the line stays hers, not Lumi's own
    assert _label_duo_message(dict(entry), entry) == "user"


def test_addressed_reply_is_posted_once(sig, monkeypatch):
    import asyncio
    from modules.prompter import Prompter

    async def look(text):
        return None, None
    me = types.SimpleNamespace(
        signals=sig, _route_and_look_up=look, _note_route=lambda req: None, _code_heavy_reason=lambda t: None,
        conversational_request=lambda t, tier=None: {"tier": None, "model": "m"}, _reply_posted=False)
    monkeypatch.setattr(duo, "say", lambda *a, **k: "you rang?")
    out = asyncio.run(Prompter.run_conversational(me, "lux, you there?"))
    assert out == "you rang?" and me._reply_posted
    assert [m["content"] for m in sig.history if m.get("speaker") == "shadow"] == ["you rang?"]


def test_no_stray_colon_after_a_voice_tag():
    assert duo.clean("Lumi: [calm]: It was the lava.", "lumi", "Sam") == "[calm] It was the lava."
    assert duo.clean("[calm] Well: no.", "lumi", "Sam") == "[calm] Well: no."


def test_a_loose_end_is_not_the_subject_they_just_left():
    scene = duo.director.Scene()
    for i in range(4):
        scene.note("lumi" if i % 2 else "shadow", f"Lava round {i}, and you still fell in.")
    scene.open = ["Who was right about the lava?", "Whether trains beat planes"]
    assert scene.loose_end() == "Whether trains beat planes" and scene.loose_end() == ""
    assert scene.open == ["Who was right about the lava?"]             # kept for later


@pytest.mark.usefixtures("either_style")
def test_flipping_the_talk_switch_fast_leaves_nothing_running(sig, monkeypatch, tmp_path):
    """v1.10.1: on and off twenty times while they talk; after the last off no new line may be written, and it stays
    off after a restart (a fresh read of the file)."""
    import threading
    import time
    from modules import duo_settings
    monkeypatch.setattr(duo_settings, "PATH", str(tmp_path / "duo.json"))
    monkeypatch.setattr(duo, "_pause", lambda s, alive: alive())
    n = iter(range(10_000))

    def slow(messages):
        time.sleep(0.02)                                   # a model that is mid-line whenever the switch moves
        i = next(n)
        return types.SimpleNamespace(content=f"Thought {i}: the {i * 7}th star is louder than number {i * 3}.")
    for _ in range(20):
        duo.set_talking(sig, True)
        threading.Thread(target=duo.banter, args=(sig, "m", "stars"), kwargs={"minutes": 1, "chat_fn": slow}, daemon=True).start()
        time.sleep(0.03)
        duo.set_talking(sig, False)
    left = len(sig.history)
    time.sleep(0.8)
    assert len(sig.history) == left and not duo.status()["session"]
    assert duo_settings.talking() is False and not duo._conv.locked()


def _turn(sig, monkeypatch, text, reply=None):
    """One chat turn through run_conversational; `reply` is Lumi's model call."""
    import asyncio
    from modules.prompter import Prompter

    async def look(t):
        return None, None

    async def run(req, t, tier):
        return reply()
    sig.history.append({"role": "user", "content": text})
    me = types.SimpleNamespace(
        signals=sig, _route_and_look_up=look, _note_route=lambda req: None, _code_heavy_reason=lambda t: None,
        conversational_request=lambda t, tier=None: {"tier": None, "model": "m", "max_sentences": None},
        _reply_posted=False, _run_chat_request=run, _turn_epoch=getattr(sig, "speech_epoch", 0))
    return asyncio.run(Prompter.run_conversational(me, text)), me


@pytest.mark.usefixtures("either_style")
def test_stopping_her_while_she_thinks_ends_the_turn(sig, monkeypatch):
    """Live, v1.10.1: Ctrl+Alt+M while she was thinking, and ten seconds later she said the whole answer: the cut
    reply ("...") looked like a short story, so Duo asked for the rest."""
    called = []
    monkeypatch.setattr(duo, "expand_reply", lambda *a, **k: called.append("more") or "A lighthouse is a lamp.")
    monkeypatch.setattr(duo, "after_reply", lambda *a, **k: called.append("chime"))

    def stopped():
        sig.speech_epoch = getattr(sig, "speech_epoch", 0) + 1
        return "..."
    out, _ = _turn(sig, monkeypatch, "Explain how a lighthouse works.", stopped)
    assert out == "..." and called == []
    out, _ = _turn(sig, monkeypatch, "Explain how a lighthouse works.", lambda: "It's a lamp. It turns. Ships look.")
    assert called == ["more", "chime"]                                  # not stopped: as before


@pytest.mark.usefixtures("either_style")
def test_stopping_the_rest_of_a_short_story_drops_it(sig):
    sig.history += [{"role": "user", "content": "Tell me a story."}, {"role": "assistant", "content": "No."}]

    def chat(_m):
        sig.speech_epoch = getattr(sig, "speech_epoch", 0) + 1
        return types.SimpleNamespace(content="Fine. There was a dragon. It left. The end came later.")
    assert duo.expand_reply(sig, "m", "No.", chat_fn=chat) == "" and sig.history[-1]["content"] == "No."
    assert sig.tts_queue.empty()


@pytest.mark.usefixtures("either_style")
def test_stopping_lux_before_her_first_word_keeps_her_quiet_and_lumi_doesnt_step_in(sig, monkeypatch):
    def say(*a, **k):
        sig.speech_epoch = getattr(sig, "speech_epoch", 0) + 1
        return "you rang?"
    monkeypatch.setattr(duo, "say", say)
    out, me = _turn(sig, monkeypatch, "lux, you there?", lambda: "Lumi's here instead.")
    assert out == "..." and not me._reply_posted
    assert not [m for m in sig.history if m["role"] == "assistant"]


# ---- the same point in other words, and claims about her sister ----
def _scene(*lines):
    duo.director.SCENE.reset()
    for sp, t in lines:
        duo.director.SCENE.note(sp, t)
    return types.SimpleNamespace(history=[])


def test_a_point_already_made_is_sent_back_in_other_words_too(monkeypatch):
    monkeypatch.setenv("LUMI_DUO_MEANING", "1")
    duo._vectors.clear()
    duo._vectors_down["until"] = 0
    about = lambda t: [1.0, 0.1, 0.0] if "drink" in t or "soda" in t else [0.0, 0.1, 1.0]   # noqa: E731
    monkeypatch.setattr("modules.researcher.embed", lambda texts, **k: [about(t) for t in texts])
    _scene(("shadow", "I steal every energy drink before anyone wakes up."), ("lumi", "The kitchen door squeaks, so we all know."),
           ("shadow", "Then I will climb in through the window instead."), ("lumi", "That window has been painted shut for years."))
    assert duo.same_point("All the soda is mine long before you open your eyes.", "shadow")
    assert duo.same_point("All the soda is mine long before you open your eyes.", "lumi")       # her sister's, a while ago
    duo.director.SCENE.reset()
    assert not duo.same_point("All the soda is mine long before you open your eyes.", "shadow")


def test_what_her_sister_just_said_is_not_a_repeat(monkeypatch):
    monkeypatch.setenv("LUMI_DUO_MEANING", "1")
    duo._vectors.clear()
    duo._vectors_down["until"] = 0
    monkeypatch.setattr("modules.researcher.embed", lambda texts, **k: [[1.0, 0.0] for _ in texts])
    _scene(("lumi", "Night trains make every small town look secret."))
    assert not duo.same_point("Small towns look better from a train at night.", "shadow")
    assert duo.same_point("Small towns look better from a train at night.", "lumi")


def test_no_embedding_model_means_no_meaning_check_and_no_waiting(monkeypatch):
    monkeypatch.setenv("LUMI_DUO_MEANING", "1")
    duo._vectors.clear()
    duo._vectors_down["until"] = 0
    calls = []

    def down(texts, **k):
        calls.append(1)
        raise ConnectionError("Ollama is away")
    monkeypatch.setattr("modules.researcher.embed", down)
    _scene(("lumi", "Night trains make every small town look secret."))
    for _ in range(3):
        assert not duo.same_point("Small towns look better from a train at night.", "lumi")
    assert len(calls) == 1
    duo._vectors_down["until"] = 0


@pytest.mark.parametrize("line,made_up", [
    ("You're the one who always said lava was just a metaphor for comfort.", True),
    ("You're the one who paid for the box and then acted like it was a spa day.", True),
    ("You told me the escape room was easy.", True),
    ("You said maps are boring, and I still disagree.", False),           # she did say that
    ("If you stole my snacks I'd write it in the ledger.", False),
    ("You would have screamed at the first ghost.", False),
    ("Would you have paid for that box?", False),
    ("Maps are only honest about rivers.", False),
])
def test_words_and_deeds_put_on_her_sister_need_a_source(line, made_up):
    sig = _scene(("lumi", "Maps are boring when every street has a name."), ("shadow", "Boring? I collect them."))
    assert bool(duo.invented(line, sig, "shadow")) is made_up


@pytest.mark.parametrize("raw,said", [
    ("I'm not crying, I'm *thriving*, and that's with a keyboard in one hand.", "I'm not crying, I'm thriving, and that's with a keyboard in one hand."),
    ("They eat cold pizza and call it *balance*, so obviously they're fine.", "They eat cold pizza and call it balance, so obviously they're fine."),
    ("*smirks* Fine, you win.", "Fine, you win."),
    ("Whatever *shrugs*. I still win.", "Whatever. I still win."),
    ("You lost again *rolls eyes*", "You lost again"),
])
def test_a_stressed_word_stays_and_a_stage_direction_goes(raw, said):
    assert duo.clean(raw, "shadow", "Sam", room_manager.REPLY).replace(" .", ".") == said


@pytest.mark.usefixtures("either_style")
def test_stop_while_her_story_is_stretched_means_nobody_follows(sig, monkeypatch):
    import asyncio
    from modules.prompter import Prompter
    calls = []
    monkeypatch.setattr(duo, "after_reply", lambda *a, **k: calls.append("after_reply"))
    def expand(signals, model, reply, chat_fn=None):
        signals.speech_epoch += 1          # you press stop while the rest is being written
        return ""
    monkeypatch.setattr(duo, "expand_reply", expand)

    async def route(t): return "daily", None
    async def run(req, text, tier): return "Short story."
    me = types.SimpleNamespace(signals=sig, _route_and_look_up=route, _turn_lookup=None,
        conversational_request=lambda t, tier=None: {"tier": "daily", "model": "m", "max_sentences": None, "label": "x"},
        _note_route=lambda r: None, _code_heavy_reason=lambda t: None, _reply_posted=False,
        _run_chat_request=run, _turn_epoch=sig.speech_epoch)
    sig.history[:] = [{"role": "user", "content": "tell me a story"}]
    asyncio.run(Prompter.run_conversational(me, "tell me a story"))
    assert calls == []


@pytest.mark.usefixtures("either_style")
def test_a_stopped_monologue_keeps_only_what_was_said(sig):
    sig.history[:] = [{"role": "user", "content": "lux, tell me your backstory"}]
    heard = []
    def chat(messages, on_text=None):
        if on_text:
            on_text("I came out of a locked folder. ")
            sig.speech_epoch += 1          # stop; no TTS entry to trim
            on_text("Nobody asked me first. Then I learned to bite. ")
        return types.SimpleNamespace(content="I came out of a locked folder. Nobody asked me first. Then I learned to bite.")
    duo.shadow_turn(sig, "m", chat_fn=chat, solo=True)
    assert [m["content"] for m in sig.history[1:]] == ["I came out of a locked folder."]


def test_a_stressed_word_stays_and_a_stage_direction_goes():
    clean = lambda t: duo.clean(t, "lumi", "Sam", room_manager.REPLY)      # noqa: E731
    assert clean("That is the whole *point*.") == "That is the whole point."
    assert clean("Oh, *please*.") == "Oh, please."
    assert "smirks" not in clean("Fine *smirks*.") and "leaning" not in clean("Sure *leaning in*. Go on.")


def test_her_own_memories_count_as_known_and_idioms_are_no_claims(sig):
    notes = [{"role": "system", "content": "Lumi remembers these relevant details:\n- Lux dropped the toaster in the bath."}]
    line = "You dropped the toaster in the bath."
    assert duo.invented(line, sig, "lumi") and not duo.invented(line, sig, "lumi", notes)
    for x in ("You've lost it.", "You bet I'm judging that pizza.", "You broke the mood."):
        assert not duo.invented(x, sig, "lumi"), x
    assert duo.invented("You wrote a love letter to the microwave.", sig, "lumi")


@pytest.mark.parametrize("line,made_up", [
    ("I once got stuck in a vending machine for an hour.", False),                       # her own tall tale: character
    ("I have kept the same umbrella for years out of spite.", False),
    ("I stole your ribbon last week and you cried for an hour.", True),                  # her sister was there: a shared past
    ("Remember when we slept on the roof of the train station?", True),
    ("Sam's already on a dairy-free diet, so they'd side-eye me.", True),
    ("Imagine if we slept on the roof of the train station.", False),
])
def test_tall_tales_about_herself_are_hers_and_a_shared_past_is_not(line, made_up, monkeypatch):
    monkeypatch.setattr(duo, "_host", lambda: "Sam")
    assert bool(duo.invented(line, _scene(("lumi", "Umbrellas are a promise nobody keeps.")), "shadow")) is made_up


def test_a_story_about_they_is_a_story_about_you(monkeypatch):
    monkeypatch.setattr(duo, "_host", lambda: "Sam")
    sig = _scene(("lumi", "You sure Sam didn't just fall into the lava?"))
    sig.history = [{"role": "assistant", "content": "You sure Sam didn't just fall into the lava?"}]
    assert duo.invented("No, but they did sleep in a mob spawn area for three days straight.", sig, "shadow")
    sig.history = [{"role": "assistant", "content": "Robots in films are always broken."}]
    assert not duo.invented("They always looked like they had a spine made of glass.", sig, "shadow")


def test_no_stray_colon_is_left_in_front():
    duo.director.SCENE.reset()
    sig = types.SimpleNamespace(history=[], save_history=lambda: None)
    line = duo._revise(": I'm not surprised, ninja cats eat a lot.", "shadow", sig, [], lambda m: None, "", "Sam")
    assert line == "I'm not surprised, ninja cats eat a lot."


@pytest.mark.parametrize("text, answer, gentle", [("they're cutting my hours at work", "**2**", True), ("i'm dead, that was so funny", "The answer is **0**", False),
                                                  ("my cat is in the hospital", None, True), ("evening. long day, someone returned a dead cactus", "0", False)])
def test_hard_news_is_noticed_by_meaning(monkeypatch, text, answer, gentle):
    import types
    from modules import conversation, director, duo, llm_providers

    def chat(*a, **k):
        if answer is None:
            raise TimeoutError()
        return types.SimpleNamespace(content=answer)
    monkeypatch.setattr(llm_providers, "chat_sync", chat)
    monkeypatch.setattr(conversation, "plain", lambda m: True)
    monkeypatch.setitem(duo._noticed, "text", "")
    director.SCENE.reset()
    director.SCENE.note("user", text)
    duo._notice(types.SimpleNamespace(history=[{"role": "user", "content": text}]), "gemma4:12b-it-qat")
    assert director.SCENE.gentle() == gentle
    director.SCENE.reset()


def test_moving_on_ends_the_serious_mood_and_your_last_message_is_shown(monkeypatch):
    from modules import conversation, director, duo, llm_providers
    asked = []
    monkeypatch.setattr(llm_providers, "chat_sync", lambda m, msgs, **k: asked.append(msgs[0]["content"]) or types.SimpleNamespace(content="3" if len(asked) in (1, 3) else "0"))
    monkeypatch.setattr(conversation, "plain", lambda m: True)
    monkeypatch.setitem(duo._noticed, "text", "")
    sig = types.SimpleNamespace(history=[])
    director.SCENE.reset()
    for text, gentle in (("my dog died this morning", True), ("ok back to rubbish. cables, final ruling", False), ("i no longer have a job lol", True),
                         ("eight years. the slide had a little sunset on it", True), ("found my other glove in the car", False)):
        sig.history.append({"role": "user", "content": text})
        director.SCENE.note("user", text)
        duo._notice(sig, "gemma4:12b-it-qat")
        assert director.SCENE.gentle() == gentle
    assert "Message before" not in asked[0].split("Answer with")[1] and 'Message before: "my dog died this morning"' in asked[1]
    director.SCENE.reset()


def test_the_serious_mood_lasts_as_long_as_the_hard_news_does(monkeypatch):
    """"slept on the sofa" was read without the divorce in view, and they joked about it."""
    from modules import conversation, director, duo, llm_providers
    asked = []

    def chat(m, msgs, **k):
        text = msgs[0]["content"]
        asked.append(text)
        if "STILL or ELSE" in text:
            return types.SimpleNamespace(content="ELSE" if "goose" in text.split("Now they write")[1] else "STILL")
        return types.SimpleNamespace(content="3" if 'Last message: "we' in text else "0")
    monkeypatch.setattr(llm_providers, "chat_sync", chat)
    monkeypatch.setattr(conversation, "plain", lambda m: True)
    monkeypatch.setitem(duo._noticed, "text", "")
    sig = types.SimpleNamespace(history=[])
    director.SCENE.reset()
    for text, gentle in (("we're getting divorced", True), ("nobody did anything really", True), ("slept on the sofa", True), ("lay on it anyway", True),
                         ("no idea what to say to the kids", True), ("goose or swan, who wins", False), ("the goose is meaner", False)):
        sig.history.append({"role": "user", "content": text})
        director.SCENE.note("user", text)
        duo._notice(sig, "gemma4:12b-it-qat")
        assert director.SCENE.gentle() == gentle, text
    assert all("we're getting divorced" in x for x in asked if "STILL or ELSE" in x) and sum("STILL or ELSE" in x for x in asked) == 5
    director.SCENE.reset()
