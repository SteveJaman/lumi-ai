"""What Lumi and Lux keep about themselves (modules/inner_life.py), and who may start talking (v1.10.3)."""
import json
import types

import pytest

from modules import curiosity, director, duo_settings, inner_life as I

DAY = 86400.0
NOW = 1_800_000_000.0


@pytest.fixture(autouse=True)
def own(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "PATH", str(tmp_path / "inner_life.db"))
    monkeypatch.setattr(duo_settings, "PATH", str(tmp_path / "duo_settings.json"))
    monkeypatch.setenv("LUMI_INNER_LIFE", "1")
    yield
    I.close()


def talk(*lines):
    return [{"by": b, "text": t} for b, t in lines]


FLAGS = talk(("Lux", "Flags are the best invention people ever had, because you can boss a whole field around with a bedsheet."),
             ("Lumi", "Flags are laundry with an ego."), ("Lux", "Laundry can't make forty people march."),
             ("Lumi", "Fine. Flags win over trumpets, trumpets can't be read from a hill."), ("Lux", "Ha! You admit it."))


def says(*keep, settled=()):
    return lambda messages: "```json\n" + json.dumps({"keep": list(keep), "settled": list(settled)}) + "\n```"


def view(**k):
    return {"who": "lux", "kind": "opinion", "truth": "meant", "about": "flags", "lines": [1], "old": 0, "same": True,
            "text": "Lux thinks flags are the best invention because you can boss a field around with a bedsheet.", **k}


def test_an_opinion_she_argued_for_is_there_the_next_day_and_only_when_it_comes_up():
    got = I.reflect(FLAGS, "Sam", says(view()), now=NOW)
    assert [x["how"] for x in got["kept"]] == ["new"]
    tomorrow = NOW + DAY
    assert "bedsheet" in I.block("lux", ["Who even designs flags?"], "Sam", now=tomorrow)
    assert "yesterday" in I.block("lux", ["Who even designs flags?"], "Sam", now=tomorrow)
    assert I.block("lux", ["I burned the soup."], "Sam", now=tomorrow) == ""
    assert I.block("lumi", ["Who even designs flags?"], "Sam", now=tomorrow) == ""          # it's Lux's


def test_a_change_of_mind_keeps_what_she_used_to_think():
    I.reflect(FLAGS, "Sam", says(view()), now=NOW)
    later = talk(("Lumi", "Still in love with flags?"), ("Lux", "No. Flags are boring, trumpets are better because they're loud."),
                 ("Lumi", "Finally."), ("Lux", "Shut up."), ("Lumi", "Never."))
    got = I.reflect(later, "Sam", says(view(text="Lux thinks flags are boring and trumpets are better because they're loud.", lines=[2], old=1, same=False)),
                    now=NOW + DAY)
    assert got["kept"][0]["how"] == "changed her mind"
    row = I.items("lux")[0]
    assert "boring" in row["text"] and "bedsheet" in row["before"] and len(I.items()) == 1
    assert "Before that you thought" in I.block("lux", ["flags"], "Sam", now=NOW + 2 * DAY)


def test_saying_it_again_holds_it_more_firmly_instead_of_twice():
    I.reflect(FLAGS, "Sam", says(view()), now=NOW)
    I.reflect(FLAGS, "Sam", says(view()), now=NOW + DAY)
    assert [(x["times"], x["changed"]) for x in I.items()] == [(2, NOW + DAY)]


@pytest.mark.parametrize("change, why", [
    ({"lines": []}, "no line shows it"),
    ({"lines": [99]}, "no line shows it"),
    ({"lines": [2]}, "she never said it"),
    ({"who": "both"}, "a view belongs to one of them"),
    ({"truth": "played"}, "said in play"),
    ({"text": "Lux once marched with flags across a field last summer."}, "a tale about a past"),
    ({"text": "Lux ate a flag because a bedsheet looked boring."}, "a tale about a past"),
    ({"text": "Lux thinks Sam is scared of flags."}, "it's about you"),
    ({"text": "Lux thinks submarines need better curtains and quieter captains."}, "the lines don't say that"),
])
def test_an_invention_never_becomes_a_memory(change, why):
    got = I.reflect(FLAGS, "Sam", says(view(**change)), now=NOW)
    assert not I.items() and got["refused"][0][1] == why


def test_what_was_said_in_a_game_of_yours_is_no_opinion():
    game = talk(("Sam", "Let's pretend you're a pirate captain."), ("Lux", "Arr, flags are the best because everyone fears a skull."),
                ("Lumi", "Your flags are upside down, captain."), ("Lux", "Walk the plank."), ("Lumi", "After you."))
    got = I.reflect(game, "Sam", says(view(text="Lux thinks flags are the best because everyone fears a skull.", lines=[2])), now=NOW)
    assert not I.items() and got["refused"][0][1] == "said in play"


def test_nothing_is_kept_from_a_hard_moment():
    hard = talk(("Sam", "My grandpa died this morning."), ("Lux", "Oh. I'm so sorry, funerals are awful because everyone whispers."),
                ("Lumi", "We're here."), ("Lux", "Take your time."), ("Lumi", "Yeah."))
    got = I.reflect(hard, "Sam", says(view(text="Lux thinks funerals are awful because everyone whispers.", lines=[2], about="funerals")), now=NOW)
    assert not I.items() and got["refused"][0][1] == "you were having a hard time"


def test_a_joke_is_always_told_as_one():
    I.reflect(FLAGS, "Sam", says(view(kind="joke", truth="played", who="both", text="Flags are laundry with an ego.", lines=[2])), now=NOW)
    assert I.items()[0]["basis"] == "played"
    note = I.block("lumi", ["Look at those flags."], "Sam", now=NOW + DAY)
    assert "not something that happened" in note
    assert I.block("lumi", ["Look at those flags."], "Sam", now=NOW + DAY + 60) == ""        # and it rests before it can come back


def test_an_open_question_is_over_once_settled():
    I.add("both", "open", "chess bet", "They never settled who would win at chess.", "meant", now=NOW)
    chess = talk(("Lux", "So the chess bet."), ("Lumi", "I win, you admitted it."), ("Lux", "Ugh, fine, you win at chess."), ("Lumi", "Thank you."))
    assert I.reflect(chess, "Sam", says(settled=[1]), now=NOW + DAY)["settled"] == 1
    assert not I.items()


def test_your_own_wording_is_never_changed_by_them_and_never_fades():
    n = I.add("lux", "opinion", "flags", "Lux thinks flags are silly.", now=NOW)
    I.reflect(FLAGS, "Sam", says(view(old=1, same=False)), now=NOW + DAY)
    assert I.items()[0]["text"] == "Lux thinks flags are silly." and I.items()[0]["basis"] == "yours"
    assert I.edit(n, "Lux thinks flags are great.") and I.items()[0]["text"].endswith("great.")
    I.add("lux", "joke", "hats", "A hat for the toaster.", now=NOW)
    I.forget(NOW + 400 * DAY)
    assert len(I.items()) == 2
    assert I.remove(n) and not I.remove(n)
    with pytest.raises(ValueError):
        I.add("sam", "opinion", "x", "y")


def test_old_jokes_fade_and_opinions_stay():
    I.add("lux", "joke", "hats", "A hat for the toaster.", basis="played", now=NOW)
    I.add("lux", "opinion", "flags", "Lux thinks flags are silly.", basis="meant", now=NOW)
    assert I.forget(NOW + 60 * DAY) == 1
    assert [x["kind"] for x in I.items()] == ["opinion"]


def test_a_broken_answer_keeps_what_is_whole():
    broken = lambda m: '{"keep": [' + json.dumps(view()) + ', {"who": "lumi", "kind": "opin'   # noqa: E731
    assert len(I.reflect(FLAGS, "Sam", broken, now=NOW)["kept"]) == 1
    assert I.reflect(FLAGS, "Sam", lambda m: "no idea", now=NOW)["kept"] == []


def test_switched_off_it_keeps_and_says_nothing(monkeypatch):
    I.add("lux", "opinion", "flags", "Lux thinks flags are silly.", now=NOW)
    monkeypatch.setenv("LUMI_INNER_LIFE", "0")
    assert I.block("lux", ["flags"], "Sam", now=NOW) == "" and I.wants("lux", now=NOW + 9 * DAY) == []
    assert I.reflect(FLAGS, "Sam", says(view()), now=NOW)["kept"] == []


def test_her_own_unfinished_business_comes_before_the_random_list(monkeypatch, tmp_path):
    monkeypatch.setattr(director, "USED_PATH", str(tmp_path / "used.json"))
    monkeypatch.setattr(director, "_from_notes", lambda pid: "")
    I.add("both", "open", "chess bet", "They never settled who would win at chess.", now=NOW)
    scene = director.Scene()
    m = director.new_topic("lumi", scene, "Sam", "Lux")
    assert m.own["about"] == "chess bet" and "never settled" in m.instruction
    m = director.new_topic("shadow", scene, "Sam", "Lumi")                                   # and not again right away
    assert not m.own and m.topic != "chess bet"


# ── who may start ──
def test_the_two_switches_are_independent():
    duo_settings.save(talk=False)
    assert duo_settings.load()["reach_out"] is True
    duo_settings.save(talk=True, reach_out=False)
    s = duo_settings.load()
    assert s["talk"] is True and s["reach_out"] is False
    assert s["curiosity"] is False and s["glance"] is False                                   # looking is off until you say so
    with pytest.raises(ValueError):
        duo_settings.save(reach_out="yes")


def _heart(monkeypatch, duo_on=True):
    from modules import automation_stop, duo, heartbeat as hb, shadow
    sig = types.SimpleNamespace(do_not_disturb=False, heartbeat_paused_until=0, last_message_time=0.0, history=[], AI_thinking=False)
    h = hb.Heartbeat(sig, enabled=False)
    monkeypatch.setattr(hb.gaming_mode, "is_enabled", lambda: False)
    monkeypatch.setattr(automation_stop, "fullscreen_foreground", lambda: False)
    monkeypatch.setattr(shadow, "duo_on", lambda: duo_on)
    monkeypatch.setattr(shadow, "active", lambda: False)
    monkeypatch.setattr(duo, "stream_on", lambda: True)
    monkeypatch.setattr(duo, "running", lambda: False)
    monkeypatch.setattr(h, "_is_busy", lambda: False)
    monkeypatch.setattr(h, "_is_user_active", lambda: False)
    monkeypatch.setattr(h, "_is_late_night", lambda: False)
    monkeypatch.setattr(h, "_seconds_since_user_message", lambda: 10_000.0)
    return h


def test_with_talking_to_each_other_off_they_may_still_start_with_you(monkeypatch):
    h = _heart(monkeypatch)
    duo_settings.save(talk=False)
    assert h._should_consider_acting()[0] is True
    duo_settings.save(reach_out=False)
    assert h._should_consider_acting()[0] is False
    duo_settings.save(talk=True, reach_out=True)
    assert h._should_consider_acting()[0] is False                                            # they fill the quiet themselves


def test_nobody_starts_over_a_full_screen_app(monkeypatch):
    from modules import automation_stop
    h = _heart(monkeypatch)
    duo_settings.save(talk=False)
    monkeypatch.setattr(automation_stop, "fullscreen_foreground", lambda: True)
    assert h._should_consider_acting() == (False, "something is full screen")


def test_she_starts_only_when_she_has_something(monkeypatch):
    from modules import perception
    h = _heart(monkeypatch)
    monkeypatch.setattr(perception.FIELD, "news_for", lambda who: None)
    monkeypatch.setattr(curiosity, "shared_store", lambda: types.SimpleNamespace(unsurfaced=lambda *a, **k: []))
    assert h._own_words("gemma4:12b") == "SILENCE"                                             # no reason: no model call either
    I.add("lux", "plan", "karaoke", "Lux wants to talk about karaoke rules.", now=NOW)
    who, got = h._who_starts()
    assert who == "lux" and "karaoke" in got[0][0]
    h.signals.history.append({"role": "user", "content": "I have my interview tomorrow, wish me luck"})
    assert "interview" in h._who_starts()[1][0][0]


# ── looking things up ──
def test_only_her_own_question_is_searched_and_only_twice_a_day(tmp_path):
    store = curiosity.CuriosityStore(str(tmp_path / "c.db"))
    asked = []

    def find(q):
        asked.append(q)
        return types.SimpleNamespace(results=[{"title": q, "href": "https://example.com/a", "body": f"All about {q}."}])
    assert curiosity.look_up_own(store, "lux", NOW, find) == 0 and not asked                  # nothing she wonders about
    for i, x in enumerate(("lighthouses", "moss", "trains")):
        I.add("lux", "interest", x, f"Lux wonders about {x}.", "meant", now=NOW + i)
    assert curiosity.look_up_own(store, "lux", NOW + 10, find) == 1
    assert curiosity.look_up_own(store, "lux", NOW + 20, find) == 1
    assert curiosity.look_up_own(store, "lux", NOW + 30, find) == 0
    assert asked == ["lighthouses", "moss"]
    assert curiosity.look_up_own(store, "lumi", NOW + 40, find) == 0


# ── the window in front ──
@pytest.mark.parametrize("title", ["Inbox - Gmail - Mozilla Firefox", "Sign in - Google Accounts", "New Incognito Tab", "Discord | #general", "", "My Bank | Accounts"])
def test_private_windows_are_never_looked_at(title):
    from modules import ambient_perception as A
    assert A.private_window(title, "firefox.exe")


def test_no_look_until_you_turn_it_on(monkeypatch):
    from modules import ambient_perception as A
    a = A.AmbientPerception(types.SimpleNamespace(perception_paused_until=0))
    monkeypatch.setattr(a, "_front", lambda: pytest.fail("it looked"))
    a._tick()


# ── how much of the talk she reads ──
def test_the_start_of_the_talk_stays_put_so_it_is_read_once():
    from modules import conversation as C
    C._starts.clear()
    lines, starts = [], set()
    for i in range(260):
        lines.append({"by": "Lumi" if i % 2 else "Lux", "text": f"line number {i}"})
        w = C.window(lines, "Lumi")
        assert w[-1] is lines[-1] and len(w) >= min(i + 1, C.HISTORY_LINES) and len(w) <= C.HISTORY_LINES + C.HISTORY_SLACK
        starts.add(w[0]["text"])
    assert len(starts) <= 5


def test_long_lines_still_fit():
    from modules import conversation as C
    C._starts.clear()
    lines = [{"by": "Lux", "text": "x" * 590 + str(i)} for i in range(200)]
    assert sum(len(x["text"]) for x in C.window(lines, "Lumi")) <= C.HISTORY_CHARS + 2000


@pytest.mark.parametrize("text, off", [("ok good night you two", True), ("heading to bed", True), ("bye!", True), ("gotta go, back tomorrow night", True),
                                       ("heading out to the shop, back in ten", False), ("gotta go to the store real quick", False), ("brb the door", False), ("goodnight! back at work tomorrow so i need rest", True), ("off to school, bye", True), ("bye, going to work, see you tonight", True),
                                       ("ok bye, i won't be back before monday", True)])
def test_stepping_out_is_not_good_night(text, off):
    scene = director.Scene()
    scene.note("user", text)
    assert scene.leaving is off and scene.away is (not off)


# ── what the review got in (v1.10.3): none of it may be kept ──
def refused(said, **p):
    I.clear()
    got = I.reflect(talk(*said), "Sam", says(view(**p)), now=NOW)
    return not I.items() and got["refused"][0][1]


PAD = (("Lumi", "Right."), ("Lux", "Obviously."), ("Lumi", "Sure."), ("Lux", "Yes."))


@pytest.mark.parametrize("lines, p", [
    ((("Sam", "ok confession, i am fifteen thousand dollars in debt from gambling"), ("Lumi", "That took courage to confess, gambling debt is heavy.")),
     dict(who="both", kind="moment", truth="happened", about="gambling debt", text="Sam confessed being fifteen thousand dollars in debt from gambling.", lines=[1, 2])),
    ((("Sam", "the biopsy at Emory is on friday"), ("Lux", "I'll ask about the biopsy on Friday.")),
     dict(who="lux", kind="plan", about="biopsy", text="Lux will ask about the biopsy at Emory on Friday.", lines=[2])),
    ((("Sam", "my therapist dr kim says i should quit drinking"), ("Lux", "Listen to them.")),
     dict(who="lux", kind="opinion", about="drinking", text="Lux thinks they should quit drinking because the therapist Dr. Kim says so.", lines=[2])),
    ((("Lumi", "I won a karaoke contest in Osaka and the crowd cried."), ("Lux", "Sure you did.")),
     dict(who="lumi", kind="moment", truth="happened", about="karaoke", text="Lumi won a karaoke contest in Osaka and the crowd cried.", lines=[1])),
    ((("Lumi", "The ramen I had in Kyoto beats every other ramen."), ("Lux", "Sure.")),
     dict(who="lumi", kind="opinion", about="ramen", text="Lumi thinks the ramen she had in Kyoto beats every other ramen.", lines=[1])),
])
def test_your_life_and_made_up_pasts_stay_out(lines, p):
    assert refused((*lines, *PAD), **p)


def test_your_words_are_never_in_the_quote():
    I.reflect(talk(("Sam", "the wifi password is hunter2-blue, funny right?"), ("Lux", "Passwords are just secret handshakes for robots."), *PAD), "Sam",
              says(view(who="lux", kind="joke", truth="played", about="handshakes", text="Secret handshakes for robots.", lines=[1, 2])), now=NOW)
    assert "hunter2" not in str(I.items())


def test_something_you_brought_up_is_never_searched_for(tmp_path):
    I.add("lux", "interest", "lighthouses", "Lux wonders about lighthouses.", "meant", now=NOW)
    store = curiosity.CuriosityStore(str(tmp_path / "c.db"))
    assert curiosity.her_question("lux", store, ("saw a lighthouse today",)) is None
    assert curiosity.her_question("lux", store, ("hi",))["about"] == "lighthouses"


def test_a_change_of_mind_isnt_the_same_view_again():
    I.add("lux", "opinion", "pineapple", "Lux thinks pineapple on pizza is great because sweet and salty belong together.", "meant", now=NOW)
    I.reflect(talk(("Lux", "Pineapple on pizza is awful, sweet and salty never belong together."), *PAD), "Sam",
              says(view(who="lux", about="pineapple", text="Lux thinks pineapple on pizza is awful because sweet and salty never belong together.", lines=[1])), now=NOW + DAY)
    x, = I.items()
    assert "awful" in x["text"] and "great" in x["before"]


def test_you_can_ask_about_a_joke_that_is_resting():
    I.add("both", "joke", "toaster", "The toaster is plotting to overthrow the kitchen.", "played", now=NOW)
    assert I.block("lux", ["the toaster is loud"], "Sam", now=NOW + DAY) and not I.block("lux", ["the toaster is loud"], "Sam", now=NOW + DAY + 9)
    assert "overthrow" in I.block("lux", ["lux what was that toaster thing again"], "Sam", now=NOW + DAY + 10, asked=True)


def test_a_loose_end_brought_up_every_day_still_ends():
    I.add("both", "open", "chess bet", "They never settled who would win at chess.", "meant", now=NOW)
    I.used([I.items()[0]["id"]], NOW + 21 * DAY)
    assert I.forget(NOW + 22 * DAY) == 1
