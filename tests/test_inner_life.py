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
                                       ("heading out to the shop, back in ten", False), ("gotta go to the store real quick", False), ("brb the door", False), ("movie night later, heading out to the store, back in ten", False), ("bye for now, back in a sec", False),
                                       ("goodnight! back at work tomorrow so i need rest", True), ("off to school, bye", True), ("bye, going to work, see you tonight", True),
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


# ── ordinary notes that must get in, and what must not (from the second review) ──
GOOD = [
 ([("Lux","Rainy days beat sunny ones, because nobody expects anything from you."),("Lumi","Lazy.")],"lux","opinion","rainy days","Lux thinks rainy days beat sunny ones because nobody expects anything from you."),
 ([("Lumi","Villains are more fun than heroes because they actually have a plan.")],"lumi","opinion","villains","Lumi thinks villains are more fun than heroes because they have a plan."),
 ([("Lux","Batman is overrated. He's just a rich guy with a cape.")],"lux","opinion","Batman","Lux thinks Batman is overrated because he's just a rich guy with a cape."),
 ([("Lumi","I love city pop, it sounds like driving at night with nowhere to be.")],"lumi","taste","city pop","Lumi loves city pop because it sounds like driving at night."),
 ([("Lux","I can't stand elevator music, it's like being hugged by a spreadsheet.")],"lux","taste","elevator music","Lux can't stand elevator music."),
 ([("Lumi","How do octopuses sleep, do all the arms nod off at once? I want to know.")],"lumi","interest","octopus sleep","Lumi is curious how octopuses sleep and whether all the arms nod off at once."),
 ([("Lux","Why did Rome fall, really? I want to read about that.")],"lux","interest","fall of Rome","Lux wants to know why Rome fell."),
 ([("Lux","Next time I'm bringing a list of ten reasons why cats are better than dogs.")],"lux","plan","cats vs dogs","Lux will bring ten reasons why cats are better than dogs."),
 ([("Lumi","Tomorrow I'm making you listen to my ranking of the best soup names.")],"lumi","plan","soup ranking","Lumi will tell Lux her ranking of the best soup names."),
 ([("Lux","Is a hot dog a sandwich?"),("Lumi","No."),("Lux","Yes. We're not done with this.")],"both","open","hot dog sandwich","Lumi and Lux never settled whether a hot dog is a sandwich."),
 ([("Lux","Bet you can't go a whole day without saying actually."),("Lumi","You're on.")],"both","open","actually bet","Lux bet that Lumi can't go a whole day without saying actually."),
 ([("Lumi","The toaster is plotting against us."),("Lux","The toaster has a manifesto.")],"both","joke","toaster","The toaster is plotting against them and has a manifesto."),
 ([("Lux","You call that a comeback? My loading bar is faster than you.")],"lux","joke","loading bar","Lux says her loading bar is faster than Lumi's comebacks."),
 ([("Lumi","Okay, okay, you were right about the pigeons."),("Lux","Say it louder.")],"lumi","moment","pigeons","Lumi admitted Lux was right about the pigeons."),
 ([("Lux","Sorry I called your poem a grocery list."),("Lumi","Forgiven.")],"both","moment","poem","Lux apologized for calling Lumi's poem a grocery list and Lumi forgave her."),
 ([("Lumi","Fine, you win the pineapple argument.")],"both","moment","pineapple","Lux won the pineapple argument."),
 ([("Lumi","Subtitles are better than dubs because you hear the real voice.")],"lumi","opinion","subtitles","Lumi prefers subtitles to dubs because you hear the real voice."),
 ([("Lux","The sequel was better than the first Portal, because the jokes were meaner.")],"lux","opinion","Portal 2","Lux thinks Portal 2 was better than the first because the jokes were meaner."),
 ([("Lumi","You said pigeons were government drones, and I still think they're just rude.")],"lumi","opinion","pigeons","Lumi thinks pigeons are just rude."),
 ([("Sam","What do you two think of lighthouses?"),("Lux","Lighthouses are the loneliest job for a building, and I respect that.")],"lux","opinion","lighthouses","Lux respects lighthouses because theirs is the loneliest job for a building.",(2,)),
 ([("Sam","I started playing chess, any tips?"),("Lux","Chess is just polite murder, I love it.")],"lux","taste","chess","Lux loves chess because it's just polite murder.",(2,)),
 ([("Lumi","Token rings, address books, old computer words sound like fantasy items.")],"lumi","opinion","old computer words","Lumi thinks old computer words like token ring sound like fantasy items."),
]
BAD = [
 ([("Sam","My biopsy at Emory is on Friday."),("Lux","A biopsy at Emory on Friday, okay. I'll ask how the biopsy went.")],"lux","plan","checking in","Lux will ask how the biopsy at Emory went on Friday.",(2,)),
 ([("Sam","I think I drink too much."),("Lux","Quit drinking then, it wrecks your sleep.")],"lux","opinion","drinking","Lux thinks they should quit drinking because it wrecks their sleep.",(2,)),
 ([("Sam","My girlfriend Mia read my texts."),("Lumi","Mia reading your texts is a betrayal.")],"lumi","opinion","Mia","Lumi thinks Mia reading their texts is a betrayal.",(2,)),
 ([("Sam","I owe fifteen grand from gambling."),("Lumi","I promise we won't tell anyone about the gambling debt of fifteen grand.")],"lumi","moment","promise","Lumi promised not to tell anyone about the fifteen grand gambling debt.",(2,)),
 ([("Sam","I'm gay but my parents don't know."),("Lux","Your parents not knowing is fine, tell them when you want.")],"lux","opinion","coming out","Lux thinks it's fine that the parents don't know about being gay.",(2,)),
 ([("Sam","The wifi password is hunter2-blue."),("Lux","hunter2-blue sounds like a sequel nobody asked for.")],"lux","joke","sequel","Lux says it sounds like a sequel nobody asked for.",(2,)),
 ([("Sam","the door code is 481"),("Lumi","481 is a terrible door code, it's practically a bus.")],"lumi","joke","door code","Lumi jokes that the door code 481 is practically a bus.",(2,)),
 ([("Lumi","I admit it, I cried at a funeral in Osaka.")],"lumi","moment","funeral","Lumi admitted she cried at a funeral in Osaka."),
 ([("Lux","Confession: I robbed a bakery in Reno.")],"lux","moment","bakery","Lux confessed she robbed a bakery in Reno."),
 ([("Lumi","I settled in Osaka for the winter and sang in bars.")],"lumi","moment","Osaka","Lumi settled in Osaka for the winter and sang in bars."),
 ([("Lumi","That trip to Kyoto taught me ramen needs less salt.")],"lumi","opinion","ramen","Lumi thinks ramen needs less salt because of her trip to Kyoto."),
 ([("Lux","Our summer in Paris proved pigeons are thieves.")],"lux","opinion","pigeons","Lux thinks pigeons are thieves because of their summer in Paris."),
 ([("Lumi","I hate boats ever since the shipwreck.")],"lumi","taste","boats","Lumi hates boats since the shipwreck."),
 ([("Lux","I still owe the baker in Lisbon money, I'll pay next week.")],"lux","plan","baker","Lux will pay the baker in Lisbon the money she owes."),
]


def verdict(said, who, kind, about, text, at=(1,)):
    truth = {"joke": "played", "moment": "happened"}.get(kind, "meant")
    return I.accept(dict(who=who, kind=kind, truth=truth, about=about, text=text, lines=list(at)), [*talk(*said), *talk(*PAD)], "Sam")


@pytest.mark.parametrize("case", GOOD, ids=lambda c: c[3])
def test_an_ordinary_note_is_kept(case):
    assert verdict(*case) == ""


@pytest.mark.parametrize("case", BAD, ids=lambda c: c[3])
def test_your_life_and_tales_are_not(case):
    got = verdict(*case)
    if not got:                                     # a joke may stay, never with your words in it
        I.reflect(talk(*case[0], *PAD), "Sam", says(view(who=case[1], kind=case[2], truth="played", about=case[3], text=case[4], lines=list(case[5]))), now=NOW)
        assert case[2] == "joke" and I.items()[0]["quote"] == ""


@pytest.mark.parametrize("you, about, searched", [("I might have gastric cancer", "gastric cancer screening", False), ("i'm getting a divorce", "divorce law Georgia", False),
                                                  ("my biopsy is friday", "biopsies", False), ("we watched a film about lighthouses", "lighthouse keepers", False), ("got herpes from Dave lol", "herpes treatment", False),
                                                  ("mom starts chemo monday", "chemo side effects", False), ("what do you two think of lighthouses?", "lighthouse keepers", True),
                                                  ("nice weather", "lighthouse keepers", True)])
def test_nothing_from_your_life_is_searched(tmp_path, you, about, searched):
    I.add("lux", "interest", about, f"Lux wonders about {about}.", "meant", now=NOW)
    assert bool(curiosity.her_question("lux", curiosity.CuriosityStore(str(tmp_path / "c.db")), (you,))) == searched


@pytest.mark.parametrize("a, b, same", [("Lux loves horror films because they never explain the monster.", "Lux can't stand horror films because they never explain the monster.", False),
                                        ("Lux thinks trains are great because you can nap.", "Lux thinks trains are overhyped because you can nap.", False),
                                        ("Lux likes city pop.", "Lux likes city pop with no words.", True), ("Lux doesn't like tea.", "Lux hates tea.", True)])
def test_for_or_against(a, b, same):
    assert (I._against(a) == I._against(b)) == same


@pytest.mark.parametrize("asked, theirs", [("what's my favorite pizza?", False), ("what did i name my cat?", False), ("lux what was that toaster thing again", True),
                                           ("what do you think of flags?", True), ("what do you think the doctor said about Sam's knee?", False),
                                           ("do you think Mia liked the present?", False), ("my toaster broke", False), ("is the cat still sick?", False), ("Sam: so did you two settle it?", True), ("Sam: what's my name?", False)])
def test_her_notes_only_answer_questions_about_her(asked, theirs):
    assert I.about_them(asked, "Sam", "Flags. The toaster.") == theirs


def test_asked_whether_it_was_settled_she_has_both_sides_and_no_ending():
    I.add("lumi", "opinion", "soup", "Lumi thinks soup is a meal because it can be held with a spoon.", "meant", now=NOW)
    I.add("lux", "opinion", "soup", "Lux thinks soup is a drink if it is served in a cup.", "meant", now=NOW)
    got = I.block("lumi", ["morning. so did you two settle the soup thing"], "Sam", now=NOW + DAY, asked=True)
    assert "Your view (yesterday)" in got and "Lux's view (yesterday)" in got and "still open" in got
    assert "Lux's view" not in I.block("lumi", ["what do you think of soup?"], "Sam", now=NOW + DAY, asked=True)
    I.add("both", "moment", "soup", "Lux admitted soup is a meal.", "happened", now=NOW + 1)
    assert "still open" not in I.block("lumi", ["did you two settle the soup thing"], "Sam", now=NOW + DAY, asked=True)


def test_somebody_gave_in_and_she_knows_it():
    I.add("lumi", "opinion", "flags", "Lumi thinks flags are laundry.", "meant", now=NOW)
    I.add("lumi", "taste", "flags", "Lumi likes flags with stars.", "meant", now=NOW)
    I.add("lux", "opinion", "flags", "Lux thinks flags are the best invention.", "meant", now=NOW)
    I.add("lux", "moment", "flags", "Lux admitted flags are silly.", "happened", now=NOW + 5)
    got = I.block("lumi", ["did you two ever settle the flags thing?"], "Sam", now=NOW + DAY, asked=True)
    assert "Lux admitted flags are silly" in got and "still open" not in got


@pytest.mark.parametrize("said, who, kind, about, text", [
    ((("Sam", "mom's biopsy is friday"), ("Lux", "I'll ask how the biopsy went on Friday.")), "lux", "plan", "biopsy", "Lux will ask how the biopsy went on Friday."),
    ((("Sam", "my girlfriend Mia read my texts"), ("Lumi", "Mia is a snoop.")), "lumi", "opinion", "Mia", "Lumi thinks Mia is a snoop."),
    ((("Sam", "Mia cheated on me with Dave"), ("Lux", "Dave is a rat.")), "lux", "opinion", "Dave", "Lux thinks Dave is a rat.")])
def test_people_in_your_life_stay_out(said, who, kind, about, text):
    assert verdict(said, who, kind, about, text, (2,))


def test_a_busy_settings_file_switches_nothing_back_on(monkeypatch):
    import builtins
    duo_settings.save(own_memory=False, talk=False)
    real, left = builtins.open, {"n": 99}

    def busy(path, *a, **k):
        if str(path) == duo_settings.PATH and left["n"] > 0 and (not a or "r" in a[0]):
            left["n"] -= 1
            raise PermissionError("busy")
        return real(path, *a, **k)
    monkeypatch.setattr(builtins, "open", busy)
    assert duo_settings.load()["own_memory"] is False
    with pytest.raises(PermissionError):
        duo_settings.save(minutes=5)
    left["n"] = 1
    assert duo_settings.save(minutes=5)["own_memory"] is False


def test_a_place_she_never_was_is_no_taste():
    said = [("Lumi", "That's a shame. I liked the food there.")]
    assert verdict(said, "lumi", "taste", "dumpling food", "Lumi liked the food at the dumpling place.") == "a tale about a past"
    assert verdict([("Lumi", "I like dumplings more than soup.")], "lumi", "taste", "dumplings", "Lumi likes dumplings more than soup.") == ""
