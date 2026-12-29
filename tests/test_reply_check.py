"""v1.10.1: a reply that says an old answer again, or a dropped subject, is held back and asked for once more."""
import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

import signals as signals_mod
from modules import chat_archive, duo, reply_check
from modules.prompter import _settle_reply, _SpokenStream

CAKE = "[soft tone]...You're still trying to make me feel guilty about the cake, aren't you? I'll have you know it's not even real chocolate."


def u(t):
    return {"role": "user", "content": t}


def a(t, **k):
    return {"role": "assistant", "content": t, **k}


@pytest.mark.parametrize("said,subjects", [
    ("No, forget about the cake.", ["cake"]),
    ("Other than Python, what else do you know?", []), ("I always forget the password", []),
    ("we don't talk about work much, do we", []), ("I'll forget the milk again", []), ("did you forget the milk", []), ("can you forget about the milk", ["milk"]),
    ("Oh, guys, let's not try to fight over cake. It's a celebration.", ["cake"]),
    ("can you stop talking about my sleep schedule please", ["sleep", "schedule"]),
    ("Enough about the controllers already", ["controller"]),
    ("don't mention the frosting again", ["frosting"]),
    ("stop", []), ("forget it", []), ("What's the best cake?", []), ("Don't forget the milk", []),
    ("don't forget about the meeting tomorrow", []),
])
def test_what_you_asked_to_drop(said, subjects):
    assert reply_check.dropped([u(said)]) == subjects


def test_a_dropped_subject_comes_back_when_you_bring_it_up():
    h = [u("forget about the cake"), a("Okay."), u("what about the snacks?")]
    assert reply_check.dropped(h) == ["cake"]
    assert reply_check.dropped(h + [u("fine, tell me about the cake")]) == []


def test_a_closed_subject_outlasts_a_long_talk_between_them():
    h = [u("forget about the cake")] + [a(f"Line {i} about trains.") for i in range(45)]
    assert reply_check.dropped(h) == ["cake"]
    assert reply_check.dropped(h + [u("Okay, other than the cake, how do you celebrate?")]) == ["cake"]
    late = h[-30:] + [a("Cake was better.")]
    assert reply_check.readable(late, reply_check.dropped(h)) == h[-30:]


def test_the_model_does_not_read_repeats_or_a_dropped_subject():
    h = [u("hi"), a("The cake is mine."), a("Cake thief!", speaker="shadow"), u("forget about the cake"),
         a("Fine. New subject, then, whatever you like."), u("ok"), a("[sighing] Fine. New subject, then, whatever you like.")]
    assert [m["content"] for m in reply_check.readable(h)] == [
        "hi", "forget about the cake", "Fine. New subject, then, whatever you like.", "ok"]
    plain = [u("hi"), a("Hello there."), u("bye")]
    assert reply_check.readable(plain) is plain


def test_the_same_answer_to_something_else_is_stale():
    h = [u("let's not fight"), a(CAKE), u("Is that true, Lumi?")]
    start = "[soft tone]...You're still trying to make me feel guilty about the cake,"
    assert reply_check.stale(start, h) == "repeat"
    assert reply_check.stale(start, h, speaker="shadow") == ""                      # Lux never said it
    assert reply_check.stale("Yes, it is.", h + [a("Yes, it is.")]) == ""             # short ones may come back
    assert reply_check.stale(start, h[:-1] + [u("say that again?")]) == ""            # you asked to hear it again
    assert reply_check.stale(start, [u("Is it cake?"), a(CAKE), u("is it cake")]) == ""   # same question, same answer


def test_a_line_she_said_second_and_is_asked_about_is_not_said_again():
    line = "Lux is being loud, same as usual."
    h = [u("hi"), a("Yeah, I hear you. " + line), u("Why did you say that?")]
    assert reply_check.stale(line, h) == "repeat"
    assert reply_check.maybe_repeat("Lux is being loud,", h)
    assert reply_check.stale(line, h[:-1] + [u("say that again?")]) == ""


def test_a_dropped_subject_in_the_draft_is_stale_unless_you_just_said_it():
    h = [u("forget about the cake"), a("Okay."), u("how was your day?")]
    assert reply_check.stale("Still thinking about that cake, honestly.", h) == "dropped"
    assert reply_check.stale("Quiet, mostly. I read.", h) == ""
    assert reply_check.stale("Fine, no more cake.", h[:1]) == ""


def _stream(history, pieces):
    said = []
    p = SimpleNamespace(signals=SimpleNamespace(history=history, speech_epoch=0), _push_to_tts=said.append)
    s = _SpokenStream(p, max_sentences=3)
    for x in pieces:
        if s.feed(x) is False:
            break
    s.finish(False)
    return s, said


@pytest.mark.parametrize("pieces", [[CAKE], [CAKE[:40], CAKE[40:80], CAKE[80:]], [CAKE.split("?")[0] + "?"]])
def test_nothing_of_a_stale_draft_is_said_or_shown(pieces):
    h = signals_mod._History([u("hi"), a(CAKE), u("Is that true, Lumi?")])
    s, said = _stream(h, pieces)
    assert s.stale == "repeat" and s.entry is None and said == [] and len(h) == 3


def test_a_fresh_reply_is_spoken_as_before():
    h = signals_mod._History([u("hi"), a(CAKE), u("Is that true, Lumi?")])
    s, said = _stream(h, ["Partly. I moved her snacks, ", "I didn't steal them."])
    assert not s.stale and "".join(said) and h[-1]["content"].startswith("Partly.")


def test_asking_again_hides_the_old_copies():
    msgs = [{"role": "system", "content": "you"}, u("hi"), a(CAKE), u("Is that true?")]
    again = reply_check.ask_again(msgs, "repeat", CAKE, "Sam")
    assert all("guilty" not in m["content"] for m in again) and "Sam" in again[-1]["content"]


def test_the_turn_asks_once_more_and_then_takes_the_answer():
    from modules.prompter import Prompter
    p = object.__new__(Prompter)
    seen = []

    async def run(req, text, tier, **kw):
        seen.append((req["messages"], kw))
        return "fresh"
    p._run_chat_request = run
    stream = SimpleNamespace(role_slip=False, stale="repeat", text=CAKE)
    out = asyncio.run(p._ask_again({"messages": [u("hi"), a(CAKE), u("true?")]}, stream, "true?", "sonnet"))
    assert out == "fresh" and len(seen) == 1 and seen[0][1]["slip_retry"] is False
    assert CAKE not in [m["content"] for m in seen[0][0]]


def test_duo_sends_a_dropped_subject_back(monkeypatch):
    sig = SimpleNamespace(history=[u("forget about the frosting, you two")])
    kind, ask = duo._problem("I would still win any frosting fight.", "lumi", sig, "")
    assert kind == "dropped" and "frosting" not in ask             # naming it only brings it back
    assert duo._salvage("dropped", "I would still win any frosting fight.", "lumi", sig) == ""
    assert duo._problem("I would still win any chess match.", "lumi", sig, "")[0] != "dropped"


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_CHAT_ARCHIVE", "1")
    path = str(tmp_path / "a.db")
    chat_archive.use_path(path)
    yield path
    chat_archive.use_path(None)


def test_a_streamed_reply_is_one_message_everywhere(archive):
    sig = SimpleNamespace()
    h = signals_mod._History([], owner=sig)
    told = []
    sig.history_listeners = [lambda kind, i, m: told.append(kind)]
    h.append(u("hi"))
    live = a("Good timing!", streaming=True)
    h.append(live)
    done = _settle_reply(h, SimpleNamespace(entry=live), a("Good timing! I was bored."))
    chat_archive.sync(h)
    assert done is live and len(h) == 2 and "streaming" not in live
    assert told == ["append", "append", "edit"]                    # the bubble changes; the chat isn't redrawn
    rows = sqlite3.connect(archive).execute("SELECT content, body FROM messages ORDER BY id").fetchall()
    assert [r[0] for r in rows] == ["hi", "Good timing! I was bored."] and "streaming" not in rows[1][1]
    plain = _settle_reply(h, None, a("Not streamed."))
    assert h[-1] is plain


def test_old_half_copies_are_left_out_when_reading(archive):
    chat_archive.record([u("q"), a("Good timing!", streaming=True), a("Good timing! I was bored."),
                         u("q2"), a("Still writing this", streaming=True)], channel="general")
    got = [m["content"] for m in chat_archive.older(999, channel="general")["history"]]
    assert got == ["q", "Good timing! I was bored.", "q2", "Still writing this"]
    assert [m["content"] for m in chat_archive.since(0)] == got


def test_nothing_new_is_said_while_she_shuts_down(monkeypatch):
    monkeypatch.setattr(duo.shadow, "duo_on", lambda: True)
    sig = SimpleNamespace(history=[], speech_epoch=0, terminate=False)
    assert duo._alive(sig, duo._run["n"], 0, 0)
    sig.closing = True
    assert not duo._alive(sig, duo._run["n"], 0, 0) and not duo._room_free(sig)


# ── idle nudges ──
def _heart(history):
    from modules.heartbeat import Heartbeat
    return Heartbeat(SimpleNamespace(history=history, last_message_time=1.0))


def test_an_idle_line_is_not_said_twice():
    hb = _heart([u("bug"), a("[sighing] Still on that bug, or did you finally give up?")])
    assert hb._said_before("[whispering] Still on that bug, or did you finally give up?")
    assert not hb._said_before("[curious] Did the playlist ever load?")


def test_two_unanswered_lines_and_she_waits():
    line = a("[bored] It got quiet.", source="heartbeat")
    assert _heart([u("hi"), line, line])._unanswered() == 2
    assert _heart([u("hi"), line, line, u("back")])._unanswered() == 0
    from modules.heartbeat import DECISION_PROMPT
    assert "Still on that bug" not in DECISION_PROMPT                # an example is what she copied


@pytest.mark.parametrize("said,quiet", [
    ("stop talking to each other", True), ("can you two be quiet please", True), ("Lux, Lumi, stop fighting for a bit", True),
    ("could you both stop arguing with each other now", True), ("stop", True),
    ("stop the music", False), ("can you two stop by the shop later", False), ("can you stop the timer", False),
    ("what do you two talk about with each other", False),
])
def test_more_ways_to_ask_for_quiet(said, quiet):
    from modules.room_manager import wants_quiet
    assert wants_quiet(said) is quiet


NOTES = "Lumi remembers these relevant details:\n- Sam ate leftover pizza at noon.\n- Sam's sister is called Ann."


@pytest.mark.parametrize("line, question, bad", [
    ("[indifferent] You had a rice bowl with spicy bulgogi and some roasted veggies.", "what did I have for lunch today?", True),
    ("Your blood type is O negative, obviously.", "what's my blood type?", True),
    ("You had that leftover pizza, cold.", "what did I have for lunch today?", False),          # she was told
    ("Your sister is Ann.", "what's my sister's name?", False),
    ("You had something, I guess. No idea what.", "what did I have for lunch today?", False),   # owns up
    ("You didn't tell me, so how would I know?", "what did I have for lunch today?", False),
    ("Your guess is as good as mine.", "what did I have for lunch today?", False),
    ("Your favorite is pizza, you've said it often enough.", "what is my favorite food?", False),   # only the claim counts
    ("Your chances are slim.", "what are my chances?", False),                                  # her opinion
    ("Your best move is knight to f3.", "what is my best move here?", False),
    ("Beats me, I was asleep on the keyboard.", "what did I have for lunch today?", False),
])
def test_a_made_up_answer_about_your_life_is_asked_again(line, question, bad):
    assert reply_check.made_up(line, question, NOTES) is bad


def test_only_questions_about_your_own_life_are_checked():
    from modules import prompter
    msgs = [{"role": "system", "content": NOTES}, {"role": "user", "content": "what did I have for lunch today?"}]
    q, held = prompter._given("what did I have for lunch today?", msgs)
    assert "pizza" in held and prompter._given("what should we have for lunch?", msgs) is None
    again = reply_check.ask_again(msgs, "made_up", "You had soup.", "Sam")
    assert "nowhere in your memories" in again[-1]["content"] and "never told you this" in again[-2]["content"]
    assert msgs[-1]["content"] == "what did I have for lunch today?"            # the chat itself is untouched


def test_after_stop_a_second_try_writes_nothing(monkeypatch):
    from modules import prompter as P
    sig = SimpleNamespace(speech_epoch=0, history=[{"role": "user", "content": "what did I have for lunch?"}])
    p = object.__new__(P.Prompter)
    p.signals, p._turn_epoch, p.modules = sig, 0, []
    p._push_to_tts = lambda s: None
    calls = []

    def chat(model, messages, **kw):
        calls.append(1)
        kw["on_text"]("You had a tuna sandwich.")
        sig.speech_epoch += 1                                       # Stop, just as it finishes
        return SimpleNamespace(content="You had a tuna sandwich.", tool_calls=[], raw={}, provider="x", model="x", latency_ms=1)
    monkeypatch.setattr(P, "chat_sync", chat)
    req = dict(model="m", label="local", think=False, keep_alive="1", options={}, reply_cap=100, max_sentences=None, tier=None,
               messages=[{"role": "system", "content": "persona"}, {"role": "user", "content": "what did I have for lunch?"}])
    asyncio.run(p._run_chat_request(req, "what did I have for lunch?", None))
    assert len(calls) == 1 and len(sig.history) == 1


@pytest.mark.parametrize("line,bad", [
    ("You didn’t study for two weeks, you just sat there and stared at the same notes.", True),
    ("I haven't forgotten what happened last time you tried to sneak a candy bar into the library.", True),
    ("Two weeks is a lot of work, so the exam doesn't get to call you stupid.", False),
    ("You studied for two weeks, that counts for something.", False),
    ("Make some tea and show me the question that got you.", False),
    ("You'll do better next time.", False),
])
def test_your_own_past_is_yours_to_tell(line, bad):
    given = reply_check.told([{"role": "system", "content": "Sam likes ramen."},
                              {"role": "user", "content": "I failed my chemistry exam today."},
                              {"role": "user", "content": "I studied for two weeks though."}], "Sam")
    assert reply_check.untrue(line, given, "I studied for two weeks though.") is bad
