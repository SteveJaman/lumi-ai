"""Who speaks next in Duo and why (modules/director.py), its settings, and sessions."""
import types

import pytest

from modules import director, duo, duo_settings, gaming_mode, heard, perception, room_manager as rm, shadow


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now
OWN = {"reach_out": True, "own_memory": True, "curiosity": False, "glance": False}     # what they may do on their own (v1.10.3)


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setattr(duo_settings, "PATH", str(tmp_path / "duo.json"))
    monkeypatch.setattr(director, "USED_PATH", str(tmp_path / "topics.json"))
    monkeypatch.setattr(perception, "FIELD", perception.Field())
    monkeypatch.setattr(rm, "ROOM", rm.RoomState())
    monkeypatch.setenv("LUMI_DUO_STREAM", "1")
    return rm.ROOM


def test_being_asked_makes_her_want_the_line_more_than_having_just_spoken(room):
    s = director.Scene()
    room.note_line("shadow", "Lumi, would you eat a cloud?", target="Lumi")
    assert director.bid("lumi", s, room, roll=0.5) > director.bid("shadow", s, room, roll=0.5) + 0.3


def test_the_quiet_one_wants_in_and_the_talker_holds_back(room):
    s = director.Scene()
    for i in range(8):
        s.note("shadow", f"point {i}")
    room.note_line("user", "hello you two")
    assert director.bid("lumi", s, room, roll=0.5) > director.bid("shadow", s, room, roll=0.5)


def test_nobody_has_to_answer_every_line(room, monkeypatch):
    s = director.Scene()
    s.begin(5, "clouds")
    s.topic_lines = s.topic_len
    room.note_line("lumi", "Anyway.")
    monkeypatch.setattr(director, "bid", lambda *a, **k: 0.2)
    assert director.next_move(s, room, "Anthony") is None
    assert director.next_move(s, room, "Anthony", may_pause=False) is not None
    s.pauses = 2
    assert director.quiet_bid(s, room, roll=0.5) < 0.2                # one pause, not a fade-out


def test_the_same_sister_may_carry_on(room, monkeypatch):
    s = director.Scene()
    room.note_line("lumi", "Clouds are just shy lakes.")
    monkeypatch.setattr(director, "bid", lambda sp, *a, **k: 0.9 if sp == "lumi" else 0.1)
    m = director.next_move(s, room, "Anthony")
    assert (m.speaker, m.kind) == ("lumi", "continue")


def test_a_question_gets_an_answer_and_a_shot_gets_one_back(room):
    s = director.Scene()
    room.note_line("lumi", "Would you live on the moon?", target="Lux")
    assert director.choose("shadow", s, room, "Anthony").kind == "answer"
    room.note_line("shadow", "You're so dumb, Lumi, shut up.", target="Lumi")
    room.heat = 0.0
    assert director.choose("lumi", s, room, "Anthony").kind == "shot"


def test_a_long_fight_can_end(room, monkeypatch):
    s = director.Scene()
    room.note_line("shadow", "You're so dumb, Lumi, shut up.", target="Lumi")
    room.heat = 0.9
    monkeypatch.setattr(director.random, "random", lambda: 0.1)
    assert director.choose("lumi", s, room, "Anthony").kind == "soften"


def test_something_on_screen_beats_the_subject(room):
    s = director.Scene()
    e = perception.FIELD.note("screen", "changed", "a game over screen", 0.8)
    room.note_line("lumi", "Clouds, then.")
    m = director.choose("shadow", s, room, "Anthony")
    assert m.kind == "react" and m.event_id == e.id and "game over" in m.instruction
    perception.FIELD.reacted(e.id, "lux")
    assert "already said something" in director.choose("lumi", s, room, "Anthony").instruction


def test_a_subject_wears_out_and_is_not_picked_twice(room):
    s = director.Scene()
    s.begin(30, "clouds")
    s.topic_lines = s.topic_len
    room.note_line("lumi", "Fine, clouds.")
    m = director.choose("shadow", s, room, "Anthony")
    assert m.kind == "topic" and m.topic
    seen = [director.new_topic("lumi", s, "Anthony", "Lux").topic for _ in range(25)]
    assert len(set(seen)) == len(seen)


def test_repeats_and_worn_words():
    s = director.Scene()
    s.note("lumi", "The moon keeps terrible office hours for everyone.")
    assert s.repeats("Honestly the moon keeps terrible office hours too.", "shadow")
    assert not s.repeats("I would rather visit a lighthouse.", "shadow")
    s.note("user", "I want to visit a small lighthouse tomorrow morning.")
    assert not s.repeats("Fine, visit a small lighthouse tomorrow then.", "lumi")      # your words are yours to answer
    for i in range(4):
        s.note("shadow", f"glitter number {i}")
    assert "glitter" in s.worn()


def test_notes_keep_jokes_and_skip_quotes():
    s = director.Scene()
    s.note("shadow", "Ugh, like they'd rather eat a whole candle than share")
    s.notes({"about": "candles", "lumi_thinks": "against", "jokes": ["the candle diet"],
             "open": ["like they'd rather eat a whole candle", "whether Lux owes her a lamp"]})
    assert s.jokes == ["the candle diet"] and s.open == ["whether Lux owes her a lamp"]
    assert s.stance["lumi"] == "against" and s.callback()


def test_settings_are_checked_and_scale_the_room(room):
    assert duo_settings.load() == {"initiative": "normal", "minutes": 10, "talk": True, **OWN}
    duo_settings.save(initiative="high", minutes=45)
    assert duo_settings.load() == {"initiative": "high", "minutes": 45, "talk": True, **OWN}
    assert duo_settings.level().lines > duo_settings.LEVELS["normal"].lines
    for bad in ({"initiative": "max"}, {"minutes": 0}, {"minutes": True}, {"talk": 1}, {"x": 1}):
        with pytest.raises(ValueError):
            duo_settings.save(**bad)


# ---- what was heard ----
def test_a_line_cut_short_keeps_what_was_heard():
    entry = {"role": "assistant", "content": "One. Two. Three.", "source": "duo"}
    d = heard.Delivery(entry)
    for x in ("One.", "Two.", "Three."):
        d.add(x)
    d.played(0)
    d.playing(1)
    assert d.cancel() == 1 and d.skip(2) and not d.skip(1) and not d.done()
    assert d.trim("[cut off by Lux]") and entry["content"] == "One. Two. [cut off by Lux]"
    d.played(1)
    assert d.done() and not d.trim("again")


def test_talking_over_them_trims_the_open_lines():
    entry = {"role": "assistant", "content": "One. Two.", "source": "duo"}
    d = heard.track(heard.Delivery(entry))
    d.add("One.")
    d.add("Two.")
    d.played(0)
    assert heard.cut_open(types.SimpleNamespace(history=[entry])) == 1
    assert entry["content"] == f"One. {heard.INTERRUPTED}"


# ---- sessions ----
@pytest.fixture
def sig(room, tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "STATE_PATH", str(tmp_path / "shadow.json"))
    monkeypatch.setitem(shadow._hooks, "push", None)
    monkeypatch.setitem(shadow._hooks, "vts", None)
    monkeypatch.setenv("LUMI_SHADOW", "1")
    monkeypatch.setattr(gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(duo, "_pause", lambda s, alive: alive())
    monkeypatch.setattr(director, "_from_notes", lambda pid: "")
    monkeypatch.setattr(director, "_headline", lambda used: "")
    shadow.set_mode("duo")
    director.SCENE.reset()
    yield types.SimpleNamespace(history=[], tts_queue=None, AI_speaking=False, speech_epoch=0, save_history=lambda: None)
    director.SCENE.reset()


WORDS = ("anchor basil cactus dynamo ember fjord garnet hammock igloo jigsaw kettle lantern marble nectar opal pepper quartz "
         "ribbon saddle thimble umbrella velvet walnut xylophone yogurt zipper almond banjo copper dragonfly").split()


def writer():
    n = {"i": 0}

    def chat(messages, on_text=None):
        i = n["i"]
        n["i"] += 1
        a, b, c = WORDS[i % 30], WORDS[(i * 7 + 3) % 30], WORDS[(i * 11 + 5) % 30]
        text = f"{a.title()} beats {b} because {c} never lasts {i} winters."
        if on_text:
            on_text(text)
        return types.SimpleNamespace(content=text)
    return chat


@pytest.mark.usefixtures("either_style")
def test_a_session_runs_stops_at_its_limit_and_can_be_picked_up_again(sig):
    assert duo.banter(sig, "m", "3m old lighthouses", lines=12, chat_fn=writer(), block=True) == ""
    who = [duo.speaker_of(m) for m in sig.history]
    assert len(who) == 12 and set(who) == {"lumi", "shadow"}
    s = duo.status()
    assert s["session"] and 0 < s["left_s"] <= 180 and s["lines"] == 12
    now = rm.ROOM.last_activity + duo.RESUME_AFTER_S + 1
    assert duo.resume_due(sig, now) or rm.ROOM.user_active()
    duo.banter(sig, "m", "stop")
    assert not duo.status()["session"] and not duo.resume_due(sig, now)


def test_a_dry_spell_is_a_break_not_the_end(sig, monkeypatch):
    monkeypatch.setattr(duo, "DRY_BREAK_S", 0.0)
    monkeypatch.setattr(rm.RoomState, "decide_turn_type", lambda self, speaker, **k: rm.SNIPE)
    monkeypatch.setattr(director.random, "random", lambda: 0.5)         # no speech: it would swallow the scripted line
    monkeypatch.setattr(duo, "_pause", lambda s, alive: alive())
    tries, lines = [], iter(["Clouds are only lakes that got too shy to stay.", "Rain is just gravity showing off for everybody tonight."])

    def model(m, on_text=None):
        tries.append(1)
        return types.SimpleNamespace(content="" if len(tries) <= duo.DRY_LIMIT + 2 else next(lines, ""))
    duo.banter(sig, "m", "clouds", chat_fn=model, block=True, lines=2)
    assert len(sig.history) == 2 and director.SCENE.active()


def test_an_event_she_has_nothing_to_say_about_is_let_go(sig, monkeypatch):
    monkeypatch.setattr(duo, "_pause", lambda s, alive: alive())
    perception.note("music", "track", "now playing: a slow city pop song", salience=.9)
    kinds, real = [], director.next_move
    monkeypatch.setattr(director, "next_move", lambda *a, **k: (lambda m: (kinds.append((m.speaker, m.kind) if m else None), m)[1])(real(*a, **k)))
    duo.banter(sig, "m", "clouds", chat_fn=lambda m, on_text=None: types.SimpleNamespace(content=""), block=True)
    assert max(kinds.count((s, "react")) for s in ("lumi", "shadow")) <= 1


def test_a_dead_model_ends_the_session_instead_of_spinning(sig, monkeypatch):
    monkeypatch.setattr(duo, "_pause", lambda s, alive: alive())
    duo.banter(sig, "m", "clouds", chat_fn=lambda m, on_text=None: types.SimpleNamespace(content=""), block=True)
    assert sig.history == [] and not director.SCENE.active()


def test_initiative_from_the_chat(sig):
    assert "off" in duo.banter(sig, "m", "initiative")
    duo.banter(sig, "m", "initiative low")
    assert duo_settings.load()["initiative"] == "low"
    assert "must be" in duo.banter(sig, "m", "initiative loud")


@pytest.mark.usefixtures("either_style")
def test_the_switch_stops_them_and_they_only_answer_you(sig, monkeypatch):
    from modules import stage
    monkeypatch.setitem(stage._refs, "signals", sig)
    cut = []
    sig.tts_instance = types.SimpleNamespace(enabled=False, interrupt=lambda source: cut.append(source))
    monkeypatch.setitem(duo._delivery, "last", types.SimpleNamespace(done=lambda: False))
    duo_settings.save(initiative="high")
    director.SCENE.begin(10, "clouds")
    ticket = duo._run["n"]
    stage.set_duo({"talk": False})
    assert cut == ["duo off"] and duo._run["n"] > ticket            # the line on air and the talk behind it
    assert not duo.status()["session"] and duo.status()["talk"] is False
    monkeypatch.setitem(duo._delivery, "last", None)

    say = lambda m, on_text=None: types.SimpleNamespace(content="A line.")   # noqa: E731
    sig.history.append({"role": "user", "content": "hi you two"})
    before = len(sig.history)
    assert duo.after_reply(sig, "m", "Hello yourself.", chat_fn=say, roll=0.0, block=True) is False
    assert not duo.ready_for_dead_air(sig) and not duo.resume_due(sig) and len(sig.history) == before
    sig.history.append({"role": "user", "content": "Lux, is Lumi right?"})
    assert duo.shadow_turn(sig, "m", chat_fn=say, block=True)        # she still answers you
    assert len(sig.history) == before + 2                            # and Lumi doesn't answer her

    stage.set_duo({"talk": True})
    assert duo_settings.load() == {"initiative": "high", "minutes": 10, "talk": True, **OWN}
    with pytest.raises(ValueError):
        stage.set_duo({"talk": "no"})


@pytest.mark.usefixtures("either_style")
def test_the_switch_by_command_and_asking_for_a_talk_turns_it_on(sig):
    duo.banter(sig, "m", "off")
    assert not duo_settings.talking()
    duo.banter(sig, "m", "stop")
    assert not duo_settings.talking()
    duo.banter(sig, "m", "clouds", lines=1, block=True,
               chat_fn=lambda m, on_text=None: types.SimpleNamespace(content="Clouds are shy lakes."))
    assert duo_settings.talking()
    duo.banter(sig, "m", "off")
    duo.banter(sig, "m", "on")
    assert duo_settings.talking()


def test_a_made_up_past_is_sent_back(sig):
    assert duo.invented("Remember when Anthony set the kitchen on fire?", sig)
    assert not duo.invented("Kitchens are just slow fires with drawers.", sig)
    sig.history.append({"role": "user", "content": "last week the kitchen caught fire"})
    assert not duo.invented("Remember when the kitchen caught fire?", sig)


def test_a_question_does_not_bounce_back_and_forth(sig):
    sc = director.SCENE
    sc.note("shadow", "Sugar is bad for my teeth. Want a soda?")
    assert duo.prune("Fine, lands again. Want a soda?") == "Fine, lands again."          # said already
    assert duo.prune("Fine, lands again. Want a pickle?") == "Fine, lands again."        # and no question on a question
    assert duo.prune("Want a pickle?") == "Want a pickle?"
    sc.note("lumi", "No.")
    sc.note("shadow", "Rude.")
    assert duo.prune("Fine, lands again. Want a pickle?").endswith("pickle?")


def test_a_rejected_draft_is_not_shown_to_the_model_again():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    again = duo._again(msgs, "New words.")
    assert [m["role"] for m in again] == ["system", "user"] and again[-1]["content"] == "u\n\nNew words."
    assert msgs[-1]["content"] == "u"


def test_a_new_subject_leaves_the_old_one_behind(sig):
    for sp, t in (("lumi", "The floor remembers my footprints."), ("shadow", "Lava has a nice view."), ("lumi", "Shoes, then.")):
        sig.history.append({"role": "assistant", "speaker": "shadow" if sp == "shadow" else "", "content": t})
    m = director.Move("shadow", "topic", "Change the subject.", target="Lumi", topic="tea")
    asked = duo._messages("shadow", sig, m.instruction, "", "Lumi", m)[-1]["content"]
    assert "footprints" not in asked and "Lava" not in asked and "Shoes, then." in asked and "just said" not in asked
    asked = duo._messages("shadow", sig, "x", "", "Lumi", None)[-1]["content"]
    assert "footprints" in asked and "just said" in asked


def test_an_opening_that_only_asks_is_written_again(sig):
    from types import SimpleNamespace
    said = iter(["Best thing about leftovers?", "Leftovers beat dinner, since nobody is watching you eat at midnight."])
    out = duo.say("lumi", sig, "m", "x", chat_fn=lambda m, **k: SimpleNamespace(content=next(said)),
                  turn="REPLY", move=director.Move("lumi", "topic", "x", topic="leftovers"))
    assert out.startswith("Leftovers beat dinner")


def test_agreeing_the_same_way_twice_is_cut_to_the_point(sig):
    line = "You're right, chaos is the fuel here."
    assert duo.drop_nod(line, sig) == line
    sig.history.append({"role": "assistant", "content": "You\u2019re not wrong about that, but I like it."})
    assert duo.drop_nod(line, sig) == "Chaos is the fuel here."
    assert duo.drop_nod("You're right, sorry.", sig) == "You're right, sorry."          # nothing would be left
    assert duo.drop_nod("You're right-handed and so is she.", sig).startswith("You're")


def test_a_spoken_dash_is_a_comma():
    say = lambda t: duo.clean(t, "lumi", "Sam", "REPLY")       # noqa: E731
    assert say("Mine\u2014like yours \u2014 is loud.") == "Mine, like yours, is loud."
    assert say("It was 1990\u20132000 or so.") == "It was 1990\u20132000 or so."


def test_an_old_subject_stays_behind():
    s = director.Scene()
    for i, sp in enumerate(["lumi", "shadow"] * 4):
        s.note(sp, f"that loot is mine, version {i}" if i < 3 else f"sentence number {i} about robots")
    assert s.lines_on_topic(8) == 8 and "loot" not in s.worn()          # the first subject: all of it, not worn yet
    s.note("lumi", "rain makes everything sound like a drum", topic="rain")
    assert s.lines_on_topic(8) == 1 and "loot" in s.worn() and "rain" not in s.worn()
    s.note("shadow", "rain ruins hair")
    assert s.lines_on_topic(8) == 2


def test_the_same_opening_again_and_again_is_noticed():
    s = director.Scene()
    for t in ("You're loud today", "I like tea a lot", "You're late again", "You're so dramatic"):
        s.note("lumi", t)
    assert s.opening_habit("lumi") == "you" and s.opening_habit("shadow") == ""


def test_a_stray_colon_is_not_spoken():
    from modules import duo
    assert duo.clean(": You're just loud.", "shadow", "Sam") == "You're just loud."


def test_what_is_left_of_a_bad_line_is_checked_too(monkeypatch):
    from modules import duo
    monkeypatch.setattr(director, "SCENE", director.Scene())
    old = "You’re just trying to make chaos sound poetic so you don’t have to write an ending."
    director.SCENE.note("shadow", old)
    kinds = iter([("borrowed", "again"), ("borrowed", "again")])
    monkeypatch.setattr(duo, "_problem", lambda *a, **k: next(kinds, ("", "")))
    monkeypatch.setattr(duo, "drop_borrowed", lambda line, *a: old.replace("’", "'"))
    sig = types.SimpleNamespace(history=[])
    new = lambda m: types.SimpleNamespace(content="I would take the chain letter over that any day.")      # noqa: E731
    assert duo._revise("I'd rather take the chain letter.", "shadow", sig, [{"role": "user", "content": "x"}], new, "", "Sam") == ""


def test_a_speech_leaves_out_her_sisters_sentence(monkeypatch):
    from modules import duo
    monkeypatch.setattr(director, "SCENE", director.Scene())
    theirs = "I prank people because they're the only ones who'll laugh."
    director.SCENE.note("lumi", theirs)
    sig = types.SimpleNamespace(history=[{"role": "assistant", "content": theirs}], duo_thinking="")
    monkeypatch.setattr(duo, "_messages", lambda *a, **k: [{"role": "system", "content": ""}, {"role": "user", "content": "x"}])
    out, reply = [], theirs + " Mine are art. Yours come with a manual. Nobody reads the manual."
    line = duo.say("shadow", sig, "m", "", chat_fn=lambda m: types.SimpleNamespace(content=reply), turn=rm.MONOLOGUE,
                   on_sentence=out.append)
    assert theirs not in out and " ".join(out) == line and line.startswith("Mine are art.")


@pytest.mark.parametrize("said, topic", [
    ("Can we talk about music instead?", "music"), ("let's talk about the ocean now", "ocean"), ("talk about night trains", "night trains"),
    ("I don't want to talk about it", ""), ("that's funny", ""), ("What are you two on about?", "")])
def test_you_can_change_the_subject(said, topic):
    s = director.Scene()
    s.note("lumi", "ramen is a spell", topic="ramen")
    s.note("user", said)
    assert s.topic == (topic or "ramen")


def test_a_worn_phrase_is_named():
    s = director.Scene()
    for x in ("hides the snacks", "started this", "lost the bet"):
        s.note("shadow", f"You're the one who {x}")
    assert s.worn_phrases() == ["you're the one who"]


def test_an_old_joke_comes_back_only_where_it_belongs_and_once():
    s = director.Scene()
    s.jokes, s.open = ["the glue on the fingers"], ["whether trains beat planes"]
    s.note("lumi", "Deep sea fish have no bedtime.")
    assert s.callback() == ""
    s.note("shadow", "At least a fish never waits for trains.")
    assert s.callback() == "whether trains beat planes"
    s.take_back("whether trains beat planes")
    assert s.callback() == "" and s.jokes


def test_what_you_said_holds_the_floor(monkeypatch, room):
    s = director.Scene()
    s.begin(5, "studying at night")
    s.topic_len = 2
    for sp in ("lumi", "shadow", "lumi"):
        s.note(sp, "Highlighters are a way of not reading.")
    s.points = ["The library closes when you finally understand something."]
    s.note("user", "I repainted the whole kitchen today. It took nine hours.")
    monkeypatch.setattr(director.random, "random", lambda: 0.1)
    for i in range(director.YOURS_LINES):
        who, other = ("lumi", "Lux") if i % 2 == 0 else ("shadow", "Lumi")
        assert director.choose(who, s, rm.ROOM, "Sam").kind not in ("topic", "point")
        s.note(who, "One exam is one bad morning, not a verdict.")
        rm.ROOM.note_line(who, "One exam is one bad morning, not a verdict.", rm.REPLY, target=other)
    assert director.choose("lumi", s, rm.ROOM, "Sam").kind == "topic"


# ── v1.10.5: a subject that's been said, and your story while it's still going ──
def test_two_short_yeses_in_a_row_mean_it_has_been_said():
    done = [("shadow", "I named him Gerald! Obviously."), ("lumi", "[laughing] It's a solid name.")]
    assert director.settled(done)
    assert not director.settled(done[:1])
    assert not director.settled([("shadow", "It's the best one."), ("lumi", "No, it isn't.")])               # that's an argument
    assert not director.settled([("shadow", "It's the best one."), ("lumi", "Is it?")])
    assert not director.settled([("lumi", "It's fine."), ("lumi", "Good enough.")])                          # one sister, twice
    assert not director.settled([("user", "I like it."), ("lumi", "Good name.")])
    assert not director.settled([("shadow", "I named him that because he waved at us from the glass."), ("lumi", "Good name.")])


def test_a_spent_subject_moves_on_or_leaves_you_the_floor(room, monkeypatch):
    s = director.SCENE
    s.reset()
    s.recent.extend([("lumi", "Good name."), ("shadow", "Hard to beat.")])
    room.last_speaker, room.last_text = "shadow", "Hard to beat."
    s.topic, s.lines, s.topic_len = "names", 4, 99
    assert director.choose("lumi", s, room, "Sam").kind == "topic"
    s.yours = 2
    assert director.next_move(s, room, "Sam") is None                      # still your subject: they wait for you
    s.pauses = 1
    assert any(director.next_move(s, room, "Sam") for _ in range(20))       # once, not for ever


def test_a_new_subject_is_not_over_after_its_first_short_line(room):
    """Two short lines without a question counted as "said", also when the second one had just opened the subject: they jumped every line."""
    s = director.SCENE
    s.reset()
    for i in range(6):
        s.note(("lumi", "shadow")[i % 2], "Printers need a minimum speed.")
    s.note("lumi", "Mint is the colour of peace.", "topic", topic="mint")
    s.topic_len = 99
    ends = []
    for i in range(4):
        ends.append(director.spent(s))
        s.note(("shadow", "lumi")[i % 2], "It smells like toothpaste.")
    assert ends == [False, False, False, True]


def test_nobody_wanders_off_while_your_story_is_going(room, monkeypatch):
    s = director.SCENE
    s.reset()
    s.recent.append(("shadow", "The dragon hid in a cave full of socks and mushrooms, obviously."))
    room.last_speaker, room.last_text = "shadow", "The dragon hid in a cave full of socks and mushrooms, obviously."
    s.lines, s.topic_len = 3, 99
    s.yours = 3
    assert not {director.choose("lumi", s, room, "Sam").kind for _ in range(300)} & {"tangent", "scheme", "topic"}


def test_a_moment_both_have_reacted_to_is_over_unless_it_started_something(room):
    s = director.SCENE
    s.reset()
    s.kinds.extend([("lumi", "react"), ("shadow", "react")])
    s.recent.extend([("lumi", "You actually found one, Sam. That's a nice bit of luck for your stash."),
                     ("shadow", "Finally! They're actually getting some good stuff for once.")])
    s.topic, s.lines, s.topic_len = "group chats", 6, 99
    room.last_speaker, room.last_text = s.recent[-1]
    assert director.spent(s) and director.choose("lumi", s, room, "Sam").kind == "topic"
    for more in ("Pretty doesn't pay the rent, Lumi!", "How do you even do that?", "No, that was brilliant."):
        s.recent[-1] = ("shadow", more)
        assert not director.spent(s), more
    s.kinds[-1] = ("shadow", "tease")
    s.recent[-1] = ("shadow", "Finally! They're actually getting some good stuff for once.")
    assert not director.spent(s)
