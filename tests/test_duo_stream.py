"""The Duo stream room (modules/room_manager.py, modules/duo.py): dead air, topic, wind-down."""

import asyncio
import queue
import time
import types

import pytest

from modules import perception, duo, gaming_mode, room_manager as rm, shadow


class Quiet(queue.Queue):
    def empty(self):              # nothing plays it in a test
        return True


@pytest.fixture
def sig(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow_state.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setenv("LUMI_DUO_STREAM", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    shadow.set_mode("duo")
    monkeypatch.setattr(rm, "ROOM", rm.RoomState())
    monkeypatch.setattr(duo.director, "USED_PATH", str(tmp_path / "topics.json"))
    monkeypatch.setattr(rm.random, "random", lambda: 0.9)    # snipes, not backchannels
    duo.director.SCENE.reset()
    monkeypatch.setattr(perception, "FIELD", perception.Field())       # not what another test's agent job left there
    monkeypatch.setattr(rm, "LINE_GAP_S", (0.0, 0.0))        # the beat between lines (its own test)
    return types.SimpleNamespace(history=[], tts_queue=Quiet(), AI_speaking=False, speech_epoch=0,
                                 save_history=lambda: None)


def scripted(lines, asked=None, on_call=None):
    it = iter(lines)

    def chat(messages):
        if asked is not None:
            asked.append(messages)
        if on_call:
            on_call(len(asked or []))
        return types.SimpleNamespace(content=next(it))
    return chat


def _quiet(r, start, seconds):
    """The monitor's once-a-second tick, `seconds` times from `start`; the last time."""
    for t in range(start, start + seconds + 1):
        r.tick_urge(now=t)
    return start + seconds


def test_the_urge_builds_in_quiet_and_fires_past_point_eight():
    r = rm.RoomState(); r.urge._interests = {"lumi": ("lumi",), "shadow": ("lux",)}
    r.note_line("user", "hello", now=1000)
    r.last_activity = 1000
    t = _quiet(r, 1000, 15)                            # 0.05 a second: 0.75 after 15 s
    assert r.dead_air_due(now=t) is None
    t = _quiet(r, t, 1)
    assert r.dead_air_due(now=t) in ("lumi", "shadow")
    r.note_user_activity(now=t)                        # you started typing: they hold, and it falls
    t = _quiet(r, t, 3)
    assert r.dead_air_due(now=t) is None and max(r.urge.score.values()) < 0.6
    for i in range(rm.WIND_DOWN_AFTER):
        r.note_line("lumi" if i % 2 else "shadow", "ha.", rm.SNIPE, now=t + 10 + i)
    assert r.locked and r.desire_to_speak == 0.0
    t = _quiet(r, t + 20, 40)                          # locked: a third as fast (0.67 after 40 s)
    assert r.dead_air_due(now=t) is None
    t = _quiet(r, t, 10)
    assert r.dead_air_due(now=t)
    for _ in range(rm.MAX_UNANSWERED):
        r.start_fill(now=0)
    assert r.dead_air_due(now=t) is None               # you've ignored two: they wait for you


def test_mentioning_her_interests_or_name_spikes_her_urge():
    r = rm.RoomState(); r.urge._interests = {"lumi": ("lumi", "spotify"), "shadow": ("lux", "minecraft")}
    r.note_line("user", "Lux, wanna play Minecraft later?", now=1000)
    assert r.urge.score["shadow"] == pytest.approx(0.6) and r.urge.score["lumi"] == 0
    r.last_activity = 1000
    t = _quiet(r, 1000, 4)                             # 0.6 + 0.2: she goes first
    assert r.dead_air_due(now=t) == "shadow"
    r.note_line("shadow", "Finally, someone with taste.", now=t)
    assert r.urge.score["shadow"] == 0 and r.dead_air_due(now=t) is None
    assert rm.load_interests("lumi")[0] == "lumi"
    r.note_line("user", "hey")
    assert r.unanswered == 0 and not r.locked and r.desire_to_speak == 1.0


def test_an_unprovoked_exchange_may_end_but_a_shot_always_gets_answered():
    r = rm.RoomState()
    r.note_line("user", "hi")
    r.note_line("lumi", "Hi.", rm.REPLY, target="User")
    assert not r.wraps_up_early(roll=0.99)             # one line: never stops there
    r.note_line("shadow", "Ugh, hi to you too.", rm.SNIPE, target="User")
    assert not r.wraps_up_early(roll=0.5)              # 70%: it keeps going
    assert r.wraps_up_early(roll=0.9) and r.locked     # 30%: that was it
    r = rm.RoomState()
    r.note_line("user", "hi")
    r.note_line("lumi", "Hi.", rm.REPLY, target="User")
    for i in range(rm.CLAPBACKS):                      # shots at each other: always answered
        who = "shadow" if i % 2 == 0 else "lumi"
        r.note_line(who, "you're wrong.", rm.SNIPE, target="Lumi" if who == "shadow" else "Lux")
        assert not r.wraps_up_early(roll=0.99)
    r.note_line("shadow", "you're wrong.", rm.SNIPE, target="Lumi")
    assert r.locked or r.wraps_up_early(roll=0.99)     # out of clap-backs: it can end


def test_targets_are_half_you_half_her_and_topics_follow_pivots():
    r = rm.RoomState()
    r.note_line("user", "What do you think of my new shirt?")
    assert "new shirt" in r.current_topic
    r.note_line("lumi", "It's a crime.", rm.SNIPE)
    assert r.decide_target("shadow", roll=0.49) == "User" and r.decide_target("shadow", roll=0.5) == "Lumi"
    r.note_line("shadow", "Forget the shirt, let's talk about your haircut.", rm.SNIPE)
    assert r.current_topic == "your haircut"


def test_the_monitor_starts_an_exchange_after_dead_air():
    r = rm.RoomState()
    r.last_activity = 0.0
    r.user_spoke_at = time.time()                      # you said something a moment ago
    signals = types.SimpleNamespace(terminate=False)
    started = []

    r.urge.score["shadow"] = 0.95                      # her urge is already past the line

    def on_dead_air(s, first):
        started.append((r.unanswered, first))
        s.terminate = True
    asyncio.run(asyncio.wait_for(rm.dead_air_monitor(signals, lambda s: True, on_dead_air, tick=0.01, room=r), 5))
    assert started == [(1, "shadow")]


def test_the_monitor_holds_while_something_else_is_going_on():
    r = rm.RoomState()
    r.last_activity = 0.0
    r.user_spoke_at = time.time()                      # you said something a moment ago
    signals = types.SimpleNamespace(terminate=False)
    checks = []

    def ready(s):
        checks.append(1)
        if len(checks) >= 3:
            s.terminate = True
        return False                                   # e.g. she's speaking, or you're typing
    r.urge.score["lumi"] = 0.95
    asyncio.run(asyncio.wait_for(rm.dead_air_monitor(signals, ready, lambda s, f: 1 / 0, tick=0.01, room=r), 5))
    assert r.unanswered == 0


def _shirt(sig):
    q = "What do you think of my new shirt?"
    sig.history.append({"role": "user", "content": q})
    rm.ROOM.note_line("user", q)
    rm.ROOM.note_main_reply("That shirt looks like a loading screen.", long_ask=False)
    sig.history.append({"role": "assistant", "content": "That shirt looks like a loading screen."})


def test_lux_jabs_and_unprovoked_it_can_end_there(sig, monkeypatch):
    """Lumi roasts the shirt, Lux jabs at you; nobody was provoked, so it may end there."""
    _shirt(sig)
    monkeypatch.setattr(rm.RoomState, "decide_target", lambda self, speaker, roll=None: "User")
    asked = []
    chat = scripted(["A loading screen would at least finish loading.", "unused"], asked)
    duo.after_reply(sig, "m", "That shirt looks like a loading screen.", chat_fn=chat, block=True)
    assert [duo.speaker_of(m) for m in sig.history[2:]] == ["shadow"]
    assert len(asked) == 1 and rm.ROOM.locked          # random 0.9: past the 70%
    first = asked[0][0]["content"]
    assert "[Current Topic:" in first and "new shirt" in first and "You are on a stream." in first
    assert "Never repeat a joke" in first


def test_they_trade_two_snipes_each_then_hand_it_back_to_you(sig, monkeypatch):
    """Ask a question: Lumi answers, then Lux and Lumi trade two snipes each, the last aimed at you
    (with the wind-down at five lines, as it was)."""
    monkeypatch.setattr(rm, "WIND_DOWN_AFTER", 5)
    _shirt(sig)
    monkeypatch.setattr(rm.RoomState, "decide_target",
                        lambda self, speaker, roll=None: "Lumi" if speaker == "shadow" else "Lux")
    asked = []
    chat = scripted(["A loading screen would at least finish, Lumi.",
                     "Says the girl whose outfit is a bug report, Lux.",
                     "At least my bugs are on purpose, big sis.",
                     "Anthony, settle this: my roast won. Also, burn the shirt.", "unused"], asked)
    duo.after_reply(sig, "m", "That shirt looks like a loading screen.", chat_fn=chat, block=True)
    assert [duo.speaker_of(m) for m in sig.history[2:]] == ["shadow", "lumi", "shadow", "lumi"]
    assert len(asked) == 4 and rm.ROOM.locked and rm.ROOM.desire_to_speak == 0.0
    assert "[Target: User]" in asked[-1][0]["content"]
    assert "winding down. Deliver a final punchline" in asked[-1][1]["content"]


def test_dead_air_is_an_opener_and_an_answer(sig, monkeypatch):
    monkeypatch.setattr(rm.RoomState, "decide_target", lambda self, speaker, roll=None: "User")
    rm.ROOM.start_fill()
    asked = []
    chat = scripted(["Anthony, you went quiet. Speaking of quiet, let's talk about your plants.",
                     "They're dead, like this conversation.", "unused"], asked)
    duo.dead_air(sig, "m", chat_fn=chat, roll=0.1)     # Lumi opens, at you
    assert [duo.speaker_of(m) for m in sig.history] == ["lumi", "shadow"]
    assert "has gone quiet." in asked[0][1]["content"]
    assert "[Target: User]" in asked[0][0]["content"]
    assert rm.ROOM.locked and len(asked) == 2
    assert rm.ROOM.current_topic == "your plants"


def test_a_very_short_reply_is_asked_once_for_a_little_more(sig):
    asked = []
    line = duo.say("lumi", sig, "m", "Answer.", scripted(["Nah.", "Nah, because your shirt is louder than you are."],
                                                         asked), turn=rm.REPLY, target="User")
    assert line == "Nah, because your shirt is louder than you are." and len(asked) == 2
    asked = []
    line = duo.say("lumi", sig, "m", "Answer.", scripted(["It's fine, honestly, it suits you.", "unused"], asked),
                   turn=rm.REPLY, target="User")
    assert line == "It's fine, honestly, it suits you." and len(asked) == 1     # concise is allowed


def test_a_message_that_starts_with_filler_still_reaches_lux():
    assert duo.addressed_to_shadow("well Lux please tell me more about your backstory")
    assert duo.addressed_to_shadow("so lux what do you think")
    assert not duo.addressed_to_shadow("Lumi, tell Lux hi") and not duo.addressed_to_shadow("luxury cars rule")
    # Only her name in it: the message is hers (one name targets that sister).
    assert duo.said_to({"role": "user", "content": "Lux is right"}) == "shadow"


@pytest.mark.usefixtures("either_style")
def test_typing_stops_their_next_line(sig):
    rm.ROOM.start_fill()
    asked = []
    chat = scripted(["So, Lux, elevators should have a couch.", "What do you want now?", "Nothing."], asked,
                    on_call=lambda n: duo.user_activity() if n == 2 else None)   # you start typing
    duo.dead_air(sig, "m", chat_fn=chat, roll=0.1)
    assert [m["content"] for m in sig.history] == ["So, Lux, elevators should have a couch."]
    assert len(asked) == 2 and not duo.running()


def test_dead_air_waits_for_quiet_and_duo(sig, monkeypatch):
    assert duo.ready_for_dead_air(sig)
    sig.AI_speaking = True
    assert not duo.ready_for_dead_air(sig)
    sig.AI_speaking = False
    duo.user_activity()
    assert not duo.ready_for_dead_air(sig)             # you're typing
    rm.ROOM.user_active_at = 0
    shadow.set_mode("lumi")
    assert not duo.ready_for_dead_air(sig)
    shadow.set_mode("duo")
    monkeypatch.setenv("LUMI_DUO_STREAM", "0")
    assert not duo.ready_for_dead_air(sig)


def test_sending_your_message_clears_typing():
    r = rm.RoomState()
    r.note_user_activity()
    assert r.user_active()
    r.note_line("user", "here it is")
    assert not r.user_active()                         # so they can answer it right away


def test_a_bare_reaction_is_not_a_snipe():
    assert duo._is_filler("ehh?") and duo._is_filler("hmph.") and duo._is_filler("mmhm, sure")
    assert not duo._is_filler("hmph, like you'd know.")


def test_asking_lux_her_backstory_gets_her_lore_and_a_real_answer(sig, monkeypatch):
    monkeypatch.setattr(shadow, "lore_block", lambda host: "=== YOUR PAST ===\nborn in a glitch\n=== END ===")
    sig.history.append({"role": "user", "content": "well Lux please tell me more about your backstory"})
    rm.ROOM.note_line("user", sig.history[-1]["content"])
    asked = []
    line = duo.shadow_turn(sig, "m", chat_fn=scripted(
        ["I was born in a glitch. Lumi found me by accident. I've been stealing her spotlight ever since.", "unused"],
        asked))
    assert line.startswith("I was born in a glitch.") and duo.speaker_of(sig.history[-1]) == "shadow"
    prompt = asked[0][1]["content"]
    assert "born in a glitch" in prompt and "You are assigned a MONOLOGUE" in prompt


def test_the_hidden_counter_caps_extra_lines_per_minute():
    r = rm.RoomState()
    for i in range(rm.MAX_LINES_PER_MIN):
        r.note_extra(now=1000 + i)
    assert r.over_budget(now=1010) and not r.may_chime_in(now=1030)
    assert not r.over_budget(now=1061)                 # a minute later the oldest have aged out
    r.last_activity = 0
    assert not r.dead_air_due(now=1010)                # no dead-air exchange while it's full


def test_lux_waits_out_a_cooldown_before_chiming_in_again(sig):
    rm.ROOM.note_extra()                               # she just said something
    rm.ROOM.note_line("user", "hi")
    assert duo.after_reply(sig, "m", "Hi there.", chat_fn=scripted(["no"]), block=True) is False
    assert sig.history == []                           # Lumi's reply stands alone
    rm.ROOM.extra_said.clear()
    assert duo.after_reply(sig, "m", "Hi there.", chat_fn=scripted(["Ugh, she's being nice again."]), block=True)
    assert duo.speaker_of(sig.history[-1]) == "shadow"


def test_lines_wait_for_the_last_one_to_be_spoken_then_a_beat(sig, monkeypatch):
    import threading
    import time
    monkeypatch.setattr(rm, "LINE_GAP_S", (0.3, 0.3))
    monkeypatch.setattr(rm.random, "random", lambda: 0.1)    # the closer comes
    rm.ROOM.note_line("user", "hi")
    rm.ROOM.note_main_reply("Hello.", long_ask=False)
    sig.AI_speaking = True                             # Lumi's reply is still playing
    ended = {}

    def finish():
        time.sleep(0.3)
        ended["at"] = time.time()
        sig.AI_speaking = False
    threading.Thread(target=finish, daemon=True).start()
    asked_at, said_at = [], []
    real = sig.tts_queue.put
    monkeypatch.setattr(sig.tts_queue, "put", lambda x: (said_at.append(time.time()), real(x))[1])

    def chat(messages):
        asked_at.append(time.time())
        return types.SimpleNamespace(content="Hello yourself, Lumi.")
    duo.after_reply(sig, "m", "Hello.", chat_fn=chat, block=True)
    assert asked_at and asked_at[0] < ended["at"]              # she thinks while listening
    assert said_at and said_at[0] - ended["at"] >= 0.2       # and speaks once it was heard to the end, after a beat


# ── who said what, to whom ──
def _talk():
    return [{"role": "user", "content": "hey both, how's it going?"},
            {"role": "assistant", "content": "Fine. You look tired."},
            {"role": "assistant", "content": "she's lying, she's bored.", "source": "duo", "speaker": "shadow",
             "to": "lumi"},
            {"role": "user", "content": "well Lux, what's your backstory?"},
            {"role": "assistant", "content": "Long story.", "source": "duo", "speaker": "shadow", "to": "user"}]


def test_every_line_is_attributed_to_a_speaker_and_an_addressee(sig):
    a = duo.attributed(_talk())
    assert [(x["by"], x["to"]) for x in a] == [("user", "both"), ("lumi", "user"), ("shadow", "lumi"),
                                               ("user", "shadow"), ("shadow", "user")]


def test_each_sister_sees_the_chat_from_her_own_side(sig):
    lumi = duo.transcript(_talk(), "Anthony", viewer="lumi", n=10).splitlines()
    assert lumi[0] == "[Anthony]: hey both, how's it going?"
    assert lumi[1] == "[Lumi]: Fine. You look tired."
    assert lumi[2] == "[Lux]: she's lying, she's bored."
    lux = duo.transcript(_talk(), "Anthony", viewer="shadow", n=10).splitlines()
    assert lux == lumi                                           # the same names from either side
    assert len(duo.transcript(_talk() * 3, "Anthony").splitlines()) == duo.CONTEXT_LINES == 8


def test_the_last_line_note_names_the_real_speaker(sig):
    h = _talk()[:3]
    note = duo.last_line_note(h, "Anthony", "lumi")
    assert note.startswith("The last line was said by Lux, to you.") and "not Anthony" in note
    assert duo.last_line_note(h, "Anthony", "shadow") == "The last line was yours."


def test_duo_lines_keep_who_they_were_for(sig):
    rm.ROOM.note_line("user", "hi")
    rm.ROOM.note_main_reply("Hi.", long_ask=False)
    sig.history += [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hi."}]
    asked = []
    duo.after_reply(sig, "m", "Hi.", chat_fn=scripted(["Ugh, Lumi, stop being nice."], asked), block=True)
    assert sig.history[-1]["to"] in ("user", "lumi")
    assert "Lumi said it, not Anthony" in asked[0][1]["content"] or "said by Lumi" in asked[0][1]["content"]
    assert "only [Anthony] lines are from Anthony" in asked[0][0]["content"]


def test_lumi_reads_lux_as_lux_and_you_as_you(sig):
    from modules.prompter import _label_duo_message
    lux = {"role": "assistant", "content": "she's bored.", "source": "duo", "speaker": "shadow", "to": "lumi"}
    out = dict(lux)
    assert _label_duo_message(out, lux) == "user"
    assert out["content"] == "(Lux, your little sister, not Anthony, said to you: she's bored.)"
    you = {"role": "user", "content": "lux, be nice"}
    out = dict(you)
    _label_duo_message(out, you)
    assert out["content"] == "(Anthony, to Lux:) lux, be nice"


def test_a_line_that_parrots_her_sister_is_redone_or_dropped(sig):
    sig.history.append({"role": "assistant", "content": "[excited] oh please, balanced pineapple is just a myth.",
                        "source": "duo", "speaker": "shadow", "to": "lumi"})
    asked = []
    line = duo.say("lumi", sig, "m", "Answer Lux.", scripted(["Oh please, balanced pineapple is just a myth.",
                                                              "Says the girl who puts ketchup on rice, Lux."], asked),
                   turn=rm.SNIPE, target="Lux")
    assert line == "Says the girl who puts ketchup on rice, Lux." and len(asked) == 2
    line = duo.say("lumi", sig, "m", "Answer Lux.", scripted(["Oh please, balanced pineapple is just a myth."] * 2),
                   turn=rm.SNIPE, target="Lux")
    assert line == ""                                  # a second copy: she says nothing



# ── repeats, name openers, "stop", and no chatter before you've spoken ──
def test_a_short_line_said_again_or_a_line_that_opens_with_one_is_a_copy(sig):
    sig.history.append({"role": "assistant", "content": 'Lumi\'s "cool and collected"?',
                        "source": "duo", "speaker": "shadow"})
    assert duo.copies_recent('Lumi\'s "cool and collected"?', sig)
    assert duo.copies_recent('Lumi\'s "cool and collected"? I\'m the one who knows entropy.', sig)
    assert not duo.copies_recent("Cool? I'm freezing your ego out.", sig)
    sig.history.append({"role": "assistant", "content": "You're dumb.", "source": "duo", "speaker": "lumi"})
    assert not duo.copies_recent("No, you're dumb.", sig)          # a comeback, not a copy


def test_a_third_line_in_a_row_drops_your_name_from_the_front(sig):
    sig.history += [{"role": "assistant", "content": "Anthony, you're the worst."},
                    {"role": "assistant", "content": "Anthony, you owe me a win."}]
    assert duo.vary_opener("Anthony, you're the worst backup singer.", sig, "Anthony") == \
        "You're the worst backup singer."
    sig.history.append({"role": "assistant", "content": "Fine."})
    assert duo.vary_opener("Anthony, pick a side.", sig, "Anthony") == "Anthony, pick a side."


def test_stop_gets_a_short_answer_then_quiet_for_five_minutes():
    for text in ("Okay, stop.", "stop", "enough", "guys, be quiet", "Lumi, chill", "shut up both of you"):
        assert rm.wants_quiet(text), text
    for text in ("stop the music", "don't stop now, tell me more", "what's the best way to stop a leak?"):
        assert not rm.wants_quiet(text), text
    r = rm.RoomState()
    r.note_line("user", "Okay, stop.", now=1000)
    assert r.quiet_asked and r.locked and not r.may_chime_in(now=1001)
    r.last_activity = 1000
    assert not r.may_fill(now=1000 + rm.HUSH_S - 1)
    r.note_line("user", "so anyway, about the game", now=1100)  # you talk again: Lux may answer you
    assert not r.quiet_asked and r.may_chime_in(now=1100)
    assert not r.may_fill(now=1100 + rm.DEAD_AIR_S)             # but no dead air until the hush ends
    assert r.may_fill(now=1000 + rm.HUSH_S + 1)


def test_no_dead_air_until_you_have_said_something_or_long_after():
    r = rm.RoomState()
    r.last_activity = 0.0
    assert not r.may_fill(now=10_000)                            # just started: nobody's there yet
    r.note_line("user", "hey", now=10_000)
    assert r.may_fill(now=10_000 + rm.DEAD_AIR_S)
    assert not r.may_fill(now=10_000 + rm.PRESENCE_S + 1)        # you left a while ago



def test_at_the_new_length_they_keep_going_for_eight_lines(sig, monkeypatch):
    monkeypatch.setattr(rm.RoomState, "decide_target",
                        lambda self, speaker, roll=None: "Lumi" if speaker == "shadow" else "Lux")
    monkeypatch.setattr(rm.RoomState, "wraps_up_early", lambda self, roll=None: False)
    monkeypatch.setattr(rm.RoomState, "over_budget", lambda self, now=None: False)
    _shirt(sig)
    lines = ["Your outfit crashed my eyes, sis.", "Mine has a patch note, yours has a recall.",
             "Big words from a beta build.", "At least I shipped, Lux.", "Shipped broken, you mean.",
             "Broken is a style choice.", "So is losing, apparently.", "Anthony, end this, she's cheating.",
             "spare one", "spare two"]  # different enough that none is taken for a copy
    chat = scripted(lines, [])
    duo.after_reply(sig, "m", "That shirt looks like a loading screen.", chat_fn=chat, block=True)
    said = [m for m in sig.history[2:] if duo.speaker_of(m) in ("lumi", "shadow")]
    assert len(said) == rm.WIND_DOWN_AFTER - 1 and rm.ROOM.locked     # Lumi's reply + 7 more


# ── voices stay their own: no borrowed phrases, no lines that trail off ──
def _said(sig, speaker, text):
    sig.history.append({"role": "assistant", "content": text, "source": "duo", "speaker": speaker})


def test_a_borrowed_phrase_or_opener_is_caught(sig):
    _said(sig, "lumi", "Ehh, like, can't you find anything more exciting than just napping?")
    assert duo.borrowed("Lumi, can't you find anything more exciting than snacks?", sig, "shadow")
    assert duo.borrowed("Ehh, like, can't stand you.", sig, "shadow") == "ehh like can't"   # same opener
    assert not duo.borrowed("Napping is a lifestyle, sis.", sig, "shadow")
    assert not duo.borrowed("can't you find anything more exciting", sig, "lumi")   # her own line
    assert not duo.borrowed("I don't know what you mean.", sig, "shadow")         # small words only


def test_unfinished_lines_are_trimmed_or_flagged():
    assert duo.trails_off("ehhh, like, that's so...") and duo.trails_off("Wait—")
    assert not duo.trails_off("Fine. Whatever.") and not duo.trails_off("Just... a snack, okay?")
    assert duo.clean("Always downplaying, huh? And then you just...", "lumi", "Anthony", rm.REPLY) == \
        "Always downplaying, huh?"
    assert duo.clean("That's so... typical.", "lumi", "Anthony", rm.SNIPE) == "That's so... typical."


def test_a_copying_line_is_asked_again_in_her_own_words(sig, monkeypatch):
    monkeypatch.setattr(rm.RoomState, "decide_target", lambda self, speaker, roll=None: "Lux")
    _said(sig, "shadow", "Can't you find anything more exciting than napping, big sis?")
    asked = []
    chat = scripted(["Can't you find anything more exciting to whine about?",
                     "I call it pacing myself."], asked)
    line = duo.say("lumi", sig, "m", "Answer Lux.", chat_fn=chat, turn=rm.SNIPE, target="Lux")
    assert line == "I call it pacing myself."
    assert "not yours" in asked[1][-1]["content"]
    assert "sound nothing like Lux" in asked[0][0]["content"]


def test_a_line_that_still_trails_off_is_dropped(sig):
    chat = scripted(["ehhh, like, that's so...", "and then..."], [])
    assert duo.say("shadow", sig, "m", "Answer Lumi.", chat_fn=chat, turn=rm.SNIPE) == ""


def test_a_filler_opener_does_not_spread(sig):
    assert duo.opener_tic("Ehh, like, seriously?") == "ehh like"
    assert duo.strip_tics("Ehh, like, you're the one who needs to up your game, Lux.", "lumi", sig) == \
        "You're the one who needs to up your game, Lux."                 # never Lumi's voice
    assert duo.strip_tics("Hmph, no fair, I was winning.", "shadow", sig) == "Hmph, no fair, I was winning."
    _said(sig, "lumi", "Ehh, whatever you say.")
    assert duo.strip_tics("Ehh, like, come on, big sis.", "shadow", sig) == "Come on, big sis."   # opened like that just now
    assert duo.strip_tics("Ehh?", "lumi", sig) == "Ehh?"                  # nothing left: kept as is
    assert "ehh" not in duo.persona("lumi", "Anthony").lower()           # no primer in her prompt


def test_each_line_is_asked_to_build_on_the_one_before(sig):
    _said(sig, "shadow", "Bet you can't name one fun thing you did today, big sis.")
    msgs = duo._messages("lumi", sig, "Answer Lux.", rm.SNIPE, "Lux")
    ask = msgs[1]["content"]
    assert 'Lux just said: "Bet you can\'t name one fun thing you did today, big sis."' in ask
    assert "Build on that line" in ask and "one new thing of your own" in ask
    assert "You are Lumi" in msgs[0]["content"] or "Lumi" in msgs[0]["content"]
    assert "bratty little sister, loud" not in msgs[0]["content"]          # only her own persona
    lux = duo._messages("shadow", sig, "Go on.", rm.SNIPE, "Lumi")
    assert "dry, flat and unbothered" not in lux[0]["content"]


def test_each_sister_knows_who_she_is(sig):
    lumi = duo.persona("lumi", "Anthony")
    assert "You are Lumi, the older sister; Lux is younger. You are talking to your sister Lux and the user Anthony." in lumi
    assert "DO NOT refer to yourself as Lux." in lumi
    assert "You are Lux, the younger sister; Lumi is older" in duo.persona("shadow", "Anthony")
    _said(sig, "shadow", "Moments my ass. You're just boring.")
    ask = duo._messages("lumi", sig, "Answer her.", rm.SNIPE, "Lux")[1]["content"]
    assert "[Lux]: Moments my ass. You're just boring." in ask and ask.endswith("[Lumi]:")


def test_she_does_not_talk_to_herself(sig):
    assert duo.drop_self_address("Lumi, one moment?", "lumi") == "One moment?"
    assert duo.drop_self_address("Lux, you're stalling.", "lumi") == "Lux, you're stalling."
    assert duo.drop_self_address("Lux, you had one moment.", "shadow") == "You had one moment."
    assert duo.drop_self_address("Lumi!", "lumi") == "Lumi!"                 # nothing left: kept
    assert duo.clean("[Lumi]: Fine. [Lux]: no way", "lumi", "Anthony", rm.REPLY) == "Fine."


def test_her_own_phrase_three_lines_running_is_redone(sig):
    _said(sig, "shadow", "Lumi, you had one moment, and I had the whole dang decade.")
    assert duo.repeats_self("You had one moment, and it was way back.", sig, "shadow") == "you had one moment"
    assert duo.repeats_self("You had one moment, and it was way back.", sig, "lumi") == ""   # not hers
    asked = []

    def chat(m, on_text=None):
        asked.append(m)
        return type("R", (), {"content": "Admit it, my decade beats your single afternoon." if len(asked) > 1
                              else "Lumi, you had one moment, and it was way back."})()
    line = duo.say("shadow", sig, "m", "Answer Lumi.", chat, turn=rm.SNIPE, target="Lumi")
    assert line == "Admit it, my decade beats your single afternoon."
    assert 'You already said "' in asked[1][-1]["content"]


def test_duo_lines_ask_ollama_for_new_words():
    assert duo.PENALTIES["frequency_penalty"] == 0.5 and duo.PENALTIES["presence_penalty"] == 0.5


def test_one_sister_at_a_time_and_dead_air_waits(capsys):
    lock = rm.TurnLock()
    assert lock.acquire("lumi") and lock.held()
    assert not lock.acquire("shadow", timeout=0.05)                     # Lux can't start meanwhile
    lock.release("shadow")                                              # not hers to release
    assert lock.held()
    lock.release("lumi")
    assert not lock.held()
    out = capsys.readouterr().out
    assert "[Duo] Lock acquired by Lumi" in out and "[Duo] Lock released by Lumi" in out


def test_urges_freeze_while_someone_speaks_and_both_reset(monkeypatch):
    room = rm.RoomState()
    room.urge.tick(0.0)
    room.urge.tick(4.0, frozen=True)
    assert room.urge.score == {"lumi": 0.0, "shadow": 0.0}             # Lumi talking: Lux's urge waits
    room.urge.tick(8.0)
    assert room.urge.score["shadow"] > 0
    room.urge.score.update(lumi=0.9, shadow=0.85)
    room.urge.reset_all()
    assert room.urge.leader() is None                                   # Lux doesn't fire right after Lumi
    room.user_spoke_at = time.time()
    room.urge.score.update(lumi=0.9)
    rm.TURN._lock.acquire()
    try:
        assert room.dead_air_due() is None                              # a line in progress: no dead air
    finally:
        rm.TURN._lock.release()
    assert room.dead_air_due() == "lumi"


def test_a_question_that_only_echoes_her_sister_is_redone(sig):
    _said(sig, "lumi", "My beef bulgogi recipe is a secret family heirloom.")
    assert duo.echoes_last("Lumi's beef bulgogi?", sig, "shadow")
    assert duo.echoes_last("Your secret family recipe?", sig, "shadow")
    assert not duo.echoes_last("Since when do you cook anything?", sig, "shadow")
    assert not duo.echoes_last("Beef bulgogi. Sure.", sig, "shadow")             # not a question
    asked = []

    def chat(m, on_text=None):
        asked.append(m)
        return type("R", (), {"content": "Heirloom? You burn toast, big sis." if len(asked) > 1
                              else "Lumi's beef bulgogi?"})()
    assert duo.say("shadow", sig, "m", "Answer Lumi.", chat, turn=rm.SNIPE, target="Lumi") == \
        "Heirloom? You burn toast, big sis."
    assert "Don't hand her words back" in asked[1][-1]["content"]


def test_your_message_names_who_answers():
    assert duo.named("Lux, what do you think?") == "shadow"
    assert duo.named("what's your favourite food, lux?") == "shadow"
    assert duo.named("I love Lumi's new hair") == "lumi"
    assert duo.named("ask shadow lumi about it") == "shadow"
    assert duo.named("Lumi and Lux, who's taller?") == "both"
    assert duo.named("what do you two want for dinner") == "both"
    assert duo.named("how's everyone doing") == ""


def _judge(raw):
    return lambda m: type("R", (), {"content": raw})()


def test_both_named_they_judge_who_answers():
    assert duo.judge("Lux, tell Lumi she's wrong", "m",
                     _judge('{"lumi": true, "lux": true, "first": "lux"}')) == ["shadow", "lumi"]
    assert duo.judge("Lumi, is Lux being annoying again?", "m",
                     _judge('Sure: {"lumi": true, "lux": false, "first": "lumi"}')) == ["lumi"]
    assert duo.judge("x", "m", _judge('{"lumi": false, "lux": true, "first": "lumi"}')) == ["shadow"]
    # nothing usable: both answer, the first one named first
    assert duo.judge("I asked Lux about Lumi", "m", _judge("dunno")) == ["shadow", "lumi"]
    assert duo.judge("is it Lumi or Lux today", "m", _judge('{"lumi": false, "lux": false}')) == ["lumi", "shadow"]


def test_spoken_to_both_they_both_answer_without_judging():
    never = lambda m: (_ for _ in ()).throw(AssertionError("no judge call"))   # noqa: E731
    assert duo.judge("Lumi and Lux, who's the better cook?", "m", never) == ["lumi", "shadow"]
    assert duo.judge("hey Lux, Lumi, dinner?", "m", never) == ["shadow", "lumi"]
    assert duo.judge("you two, who's taller", "m", never) == ["lumi", "shadow"]


def test_named_alone_nobody_follows_up(sig, monkeypatch):
    spawned = []
    monkeypatch.setattr(duo, "_spawn", lambda *a, **k: spawned.append(a))
    monkeypatch.setattr(duo.room_manager.ROOM, "grant_clapback", lambda *a, **k: True)
    sig.history.append({"role": "user", "content": "Lux, is Lumi boring?"})
    line = duo.shadow_turn(sig, "m", lambda m, on_text=None: type("R", (), {"content": "Painfully, yes."})(),
                           solo=True)
    assert line == "Painfully, yes." and spawned == []                 # no Lumi clap-back


def test_after_one_name_the_other_does_not_fill_the_quiet():
    room = rm.RoomState()
    room.user_spoke_at = time.time()
    room.urge.score.update(shadow=0.95)
    room.hold_solo()
    assert room.dead_air_due() is None
    assert room.dead_air_due(now=time.time() + rm.SOLO_HOLD_S + 1) == "shadow"


def test_named_alone_lumi_answers_you_not_lux():
    note = duo.addressed_note(["lumi"], "lumi")
    assert "talking to you, Lumi, and only you" in note and "Don't comment on Lux's last line" in note
    assert "Lux has already answered" in duo.addressed_note(["shadow", "lumi"], "lumi")
    assert duo.addressed_note(["lumi", "shadow"], "lumi") == ""      # she goes first: a normal reply
    assert duo.addressed_note([], "lumi") == ""


def test_speech_recognition_is_told_the_names():
    from modules import stt_names
    p = stt_names.initial_prompt()
    assert p.startswith("Lumi, Lux") and p.endswith(".") and len(p) < 60
    assert "," not in stt_names.hotwords()


def test_passed_on_or_compared_both_answer_without_judging():
    never = lambda m: (_ for _ in ()).throw(AssertionError("no judge call"))   # noqa: E731
    assert duo.judge("Lux, tell Lumi she's wrong", "m", never) == ["shadow", "lumi"]
    assert duo.judge("Lumi, ask Lux what she ate", "m", never) == ["lumi", "shadow"]
    assert duo.judge("I think Lux cooks better than Lumi", "m", never) == ["shadow", "lumi"]
