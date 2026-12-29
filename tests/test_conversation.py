"""The short prompt Lumi and Lux talk from (modules/conversation.py), in Duo and in chat."""
import types

import pytest

from modules import conversation as C
from modules import director, duo, room_manager as rm, router as R, shadow

PLAIN = "gemma4:12b-it-qat"


@pytest.fixture
def sig(monkeypatch):
    monkeypatch.delenv("LUMI_TALK_STYLE", raising=False)
    monkeypatch.setattr(duo, "_host", lambda: "Sam")
    monkeypatch.setattr(duo.perception, "FIELD", duo.perception.Field())       # not what another test's agent job left there
    director.SCENE.reset()
    duo._facts.clear()
    s = types.SimpleNamespace(history=[], memory=None)
    yield s
    director.SCENE.reset()
    duo._facts.clear()


def said(who, text, **k):
    return {"role": "user", "content": text} if who == "Sam" else \
        {"role": "assistant", "content": text, "source": "duo", **({"speaker": "shadow"} if who == "Lux" else {}), **k}


def test_which_models_get_it(monkeypatch):
    monkeypatch.delenv("LUMI_TALK_STYLE", raising=False)
    assert C.plain(PLAIN) and C.plain("gemma4:26b-a4b-it-qat")
    assert not any(C.plain(m) for m in ("gemma4:e2b", "qwen3:8b", "qwen2.5:7b-instruct", "", None))
    monkeypatch.setenv("LUMI_TALK_STYLE", "classic")
    assert not C.plain(PLAIN)
    monkeypatch.setenv("LUMI_TALK_STYLE", "plain")
    assert C.plain("qwen3:8b")


def test_each_sister_hears_the_talk_from_her_own_side(sig):
    sig.history = [said("Sam", "what are you two up to?"), said("Lumi", "Nothing much."), said("Lux", "She's sulking.")]
    lumi = duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)
    lux = duo._messages("shadow", sig, "", rm.REPLY, "Lumi", model=PLAIN)
    assert [m["role"] for m in lumi] == ["system", "user", "assistant", "user"]
    assert lumi[2]["content"] == "Nothing much." and lumi[3]["content"].startswith("Lux: She's sulking.")
    assert [m["role"] for m in lux] == ["system", "user", "assistant", "user"]
    assert "Lumi: Nothing much." in lux[1]["content"] and lux[2]["content"] == "She's sulking."
    assert "You are Lumi" in lumi[0]["content"] and "You are Lux" in lux[0]["content"]


def test_a_small_model_keeps_the_older_prompt(sig):
    sig.history = [said("Sam", "hi")]
    assert "The conversation so far:" in duo._messages("lumi", sig, "x", rm.REPLY, "User", model="qwen3:8b")[1]["content"]
    assert "The conversation so far:" in duo._messages("lumi", sig, "x", rm.REPLY, "User")[1]["content"]


def test_what_she_knows_is_there_on_every_line_and_looked_up_once(sig):
    asked = []
    sig.memory = types.SimpleNamespace(recall_block=lambda who, q: asked.append(who) or
                                       "Lumi remembers these relevant details:\n- Sam's plant is called Gerald.\nEnd of memory recall.")
    sig.history = [said("Sam", "hi")] + [said("Lux", f"line {i}") for i in range(6)]
    for _ in range(3):
        text = duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[0]["content"]
    assert "- Sam's plant is called Gerald." in text and "End of memory recall" not in text and asked == ["lumi"]
    sig.history.append(said("Sam", "what's my plant called?"))
    duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)
    assert asked == ["lumi", "lumi"]                                       # you spoke: looked up again


def test_nothing_known_is_said_plainly(sig):
    text = duo._messages("shadow", sig, "", rm.REPLY, "Lumi", model=PLAIN)[0]["content"]
    assert "Nothing about Sam's life outside this chat." in text


def test_no_order_for_an_ordinary_line_and_one_for_a_new_subject(sig, monkeypatch):
    sig.history = [said("Lumi", "Elevators are fine.")]
    monkeypatch.setattr(C, "length_note", lambda *a, **k: "")
    tease = director.Move("shadow", "tease", "Tease Lumi about the exact thing she just said.")
    last = duo._messages("shadow", sig, tease.instruction, rm.SNIPE, "Lumi", tease, model=PLAIN)[-1]["content"]
    assert "Tease" not in last and last.endswith("Lumi: Elevators are fine.")
    new = director.Move("shadow", "topic", "Change the subject.", topic="the worst version of rain", subject="rain")
    last = duo._messages("shadow", sig, new.instruction, rm.REPLY, "Lumi", new, model=PLAIN)[-1]["content"]
    assert "Bring up something else: rain." in last


def test_a_line_is_tried_again_once_without_being_told_why(sig):
    sig.history = [said("Lux", "Rain is just the sky giving up on being useful.")]
    director.SCENE.note("shadow", "Rain is just the sky giving up on being useful.")
    seen, answers = [], iter(["Rain is just the sky giving up on being useful.", "I like the sound of it."])

    def chat(messages, **k):
        seen.append(messages)
        return types.SimpleNamespace(content=next(answers))
    assert duo.say("lumi", sig, PLAIN, "", chat, turn=rm.REPLY, target="Lux") == "I like the sound of it."
    assert seen[0] == seen[1]


def test_the_same_slip_twice_is_silence(sig):
    director.SCENE.note("shadow", "Rain is just the sky giving up on being useful.")
    chat = lambda m, **k: types.SimpleNamespace(content="Rain is just the sky giving up on being useful.")   # noqa: E731
    assert duo.say("lumi", sig, PLAIN, "", chat, turn=rm.REPLY, target="Lux") == ""


def test_a_short_answer_may_stay_short(sig):
    chat = lambda m, **k: types.SimpleNamespace(content="Sure.")   # noqa: E731
    assert duo.say("lumi", sig, PLAIN, "", chat, turn=rm.REPLY, target="Lux") == "Sure."


def test_length_notes_follow_how_long_they_have_been(sig):
    long = [{"by": "Lumi", "text": "word " * 40}, {"by": "Lux", "text": "word " * 40}]
    quick = [{"by": "Lumi", "text": "yes"}] * 3
    assert C.length_note(long, ("Lumi", "Lux"), roll=0.1) == C.QUICK
    assert C.length_note(quick, ("Lumi", "Lux"), roll=0.1) == C.ONE                 # never two quick ones in a row
    assert C.length_note(long, ("Lumi", "Lux"), roll=0.7) == C.ONE                  # they've been wordy
    assert C.length_note(quick, ("Lumi", "Lux"), roll=0.7) == ""


@pytest.mark.parametrize("asked, kind", [
    ("Tell me a story about a lighthouse", "story"), ("What toy should I get for my cat?", "answer"), ("Why is the sky blue?", "answer"),
    ("Remember when we went to the zoo?", ""), ("Where do I live?", ""), ("What did I tell you about my grandmother?", ""),
    ("hey", ""), ("Tea or coffee?", ""), ("I finally beat that boss after three weeks!", "news")])
def test_what_a_message_calls_for(asked, kind):
    assert C.called_for(asked) == kind


def test_only_a_model_that_runs_short_is_told_what_a_message_calls_for():
    assert "real answer" in C.call_note("gemma4:e4b-it-qat", "What toy should I get for my cat?", "Sam")
    assert C.call_note("gemma4:12b-it-qat", "What toy should I get for my cat?", "Sam") == ""
    assert C.called_for("And how does it end?", "Tell me a story about a dragon") == "next" and C.called_for("And how does it end?") == "answer"
    assert C.called_for("I got fired this morning.", hurt=True) == "hurt"
    assert C.sampling("gemma4:12b-it-qat", "answer") == C.OPTIONS
    assert C.sampling("gemma4:e4b-it-qat", "answer")["temperature"] < C.sampling("gemma4:e4b-it-qat")["temperature"] < C.OPTIONS["temperature"]


def test_the_older_model_stands_in_until_the_new_one_is_there(monkeypatch):
    monkeypatch.setenv("LUMI_MODEL_ROSTER", "1")
    monkeypatch.setattr(R, "roster", lambda path=None: dict(R.DEFAULT_ROSTER))
    monkeypatch.setattr(R, "installed", lambda m: m in ("qwen3:8b", "qwen2.5:7b-instruct"))
    assert R.duo_model().model == "qwen3:8b" and R.mouth().model == "qwen2.5:7b-instruct"
    monkeypatch.setattr(R, "installed", lambda m: True)
    assert R.duo_model().model == R.mouth().model == "gemma4:e4b-it-qat"
    monkeypatch.setattr(R, "roster", lambda path=None: {**R.DEFAULT_ROSTER, "DUO": R.RosterEntry("my-own:7b", "5m")})
    monkeypatch.setattr(R, "installed", lambda m: m != "my-own:7b")
    assert R.duo_model() is None                                           # your own choice isn't swapped behind your back


def test_notes_lose_what_was_written_for_a_smaller_model():
    text = ("=== SYSTEM CLOCK — AUTHORITATIVE ===\nThe current local time is: x\n=== END SYSTEM CLOCK ===\nLumi remembers these "
            "relevant details:\n- Sam likes tea.\n=== IDENTITY ANCHOR ===\nYou are Lumi. in your own voice, in first person, as Lumi.\n\nMore")
    got = C.chat_notes(text, "It's Friday.", "")
    assert "It's Friday." in got and "Sam likes tea" in got and "More" in got and "CLOCK" not in got and "ANCHOR" not in got


def test_lux_card_has_no_settings_and_no_heading():
    text = shadow.persona_prompt("Sam", plain=True)
    assert text.startswith("You are Lux") and "pause_ms" not in text and "{host}" not in text


NOTES = "Lumi remembers these relevant details:\n- Sam's dog Biscuit ate sand at the beach.\n- Sam's birthday is October 9.\nEnd of memory recall."


@pytest.mark.parametrize("asked, kind", [
    ("Do you remember our first movie night?", "blank"), ("What did I tell you about my grandmother?", "blank"),
    ("Do you remember what my dog did at the beach?", "- Sam's dog Biscuit ate sand at the beach."),
    ("When did I say my birthday was?", "- Sam's birthday is October 9."),
    ("How are you?", "")])
def test_whether_there_is_anything_to_remember_is_looked_up(asked, kind):
    want = C.BLANK.format(host="Sam") if kind == "blank" else C.LOOK.format(host="Sam") if kind == "look" else C.FOUND.format(host="Sam", lines=kind) if kind else ""
    assert C.recall_note(asked, NOTES, [said("Sam", asked)], "Sam") == want


def test_your_question_and_their_words_are_no_evidence():
    history = [said("Sam", "Do you remember our first movie night?"), said("Lux", "The movie night was great, we saw a shark movie."),
               said("Sam", "What did I tell you about that movie?")]
    assert C.recall_note("What did I tell you about that movie?", NOTES, history, "Sam") == C.BLANK.format(host="Sam")
    history.insert(0, said("Sam", "I watched a shark movie yesterday."))
    assert "In this chat Sam said: I watched a shark movie yesterday." in C.recall_note("What did I tell you about that movie?", NOTES, history, "Sam")


def test_the_first_one_is_told_and_the_other_doesnt_repeat_it(sig):
    sig.history = [said("Sam", "Do you two remember our first movie night?")]
    assert C.BLANK.format(host="Sam") in duo._messages("lumi", sig, "", rm.REPLY, "User", model=PLAIN)[-1]["content"]
    sig.history.append(said("Lumi", "I don't, no."))
    assert C.AFTER_HER.format(host="Sam", other="Lumi") in duo._messages("shadow", sig, "", rm.REPLY, "User", model=PLAIN)[-1]["content"]
    sig.history.append(said("Lux", "Me neither."))
    assert "already answered that" not in duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]
    assert C.BLANK.format(host="Sam") not in duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]


def test_something_on_your_screen_is_yours(sig):
    note = C.event_note("Minecraft: the player fell into lava.", "Sam", "Lux")
    assert "Minecraft: Sam fell into lava." in note and "never you or Lux" in note and "a stranger when it's a video" in note
    assert "Lux already reacted" in C.event_note("x", "Sam", "Lux", second=True)


def test_mood_tags_and_whole_sentences():
    assert C.turns([{"by": "Lux", "text": "[proud] I win. [laughing] Again."}], "Lumi")[0]["content"] == "Lux: I win. Again."
    s = director.Scene()
    s.note("shadow", "[proud] The vending machine at the station is a liar. Ha!")
    assert s.word_for_word("Fine. The vending machine at the station is a liar!") and not s.word_for_word("Ha! Vending machines lie a lot.")
    for i in range(400):
        s.note("lumi", f"line number {i} is here")
    assert s.word_for_word("The vending machine at the station is a liar.")          # an hour later too


def test_her_own_past_is_there_when_you_ask_for_it(sig, monkeypatch):
    from modules import persona_registry
    sig.history = [said("Sam", "Lux, tell me your backstory.")]
    real = persona_registry.persona_transform
    monkeypatch.setattr(duo._reg, "persona_transform", lambda who, stage, p: {**real(who, stage, p), "lore_block": "Born in a glitch."}
                        if p.get("want_lore") else real(who, stage, p))
    assert "Born in a glitch." in duo._messages("shadow", sig, "", rm.REPLY, "User", model=PLAIN)[0]["content"]



@pytest.mark.parametrize("said_, known, history, want", [
    ("Thanks for helping me pick that jacket yesterday!", "", [], "CLAIMED"),
    ("You were the one who recommended that place.", "", [], "CLAIMED"),
    ("What's the meanest thing Lumi ever did to you?", "", [], "SISTERS_NOW"), ("What did you two do yesterday?", "", [], "SISTERS_NOW"),
    ("How did you and Lux meet?", "", [], "SISTERS"), ("What did you two do yesterday?", "- Lux beat Lumi at chess.", [], "SISTERS"),
    ("Do you two like jazz?", "", [], ""),
    ("You said trains are boring.", "", [said("Lumi", "Nobody needs that much railway.")], "CLAIM_LOOK"),
    ("Remember to buy milk.", "", [], ""), ("I'm thinking about dinner.", "", [], ""), ("Thanks, you two.", "", [], ""),
])
def test_what_you_take_for_granted_is_looked_up_too(said_, known, history, want):
    assert C.recall_note(said_, known, history, "Sam") == (getattr(C, want).format(host="Sam") if want else "")


def test_a_memory_says_how_old_it_is():
    from modules import memory
    import datetime
    old = (datetime.datetime.now() - datetime.timedelta(days=400)).isoformat()
    assert memory._age_of({"timestamp": old}).startswith(" (") and memory._age_of({}) == "" and memory._age_of(None) == ""


def test_what_you_said_here_is_handed_to_her_and_strangers_are_strangers():
    chat = [said("Sam", "I want to learn the cello one day."), said("Lumi", "Pick something with fewer strings.")]
    assert "In this chat Sam said: I want to learn the cello one day." in C.recall_note("What did I say I wanted to learn?", "", chat, "Sam")
    mark = "- Sam's coworker Mark studies law at night."
    assert C.recall_note("What does my cousin Marc study?", mark, [], "Sam", True) == C.NEAR.format(host="Sam", name="Marc")
    assert mark in C.recall_note("What does my coworker Mark study?", mark, [], "Sam", True)
    assert "- Sam likes tea." in C.recall_note("I told you I hate tea, didn't I?", "- Sam likes tea.", [], "Sam")
    lied = [said("Lumi", "Sam failed that driving test."), said("Sam", "Lumi says I failed my driving test. Is that true?")]
    assert C.recall_note(lied[1]["content"], "", lied, "Sam") == C.UNSURE.format(host="Sam")


def test_of_two_memories_that_disagree_the_newer_comes_last():
    note = C.recall_note("Where do I live these days?", "- Sam lives in Leeds. (1w ago)\n- Sam lives in York. (5mo ago)", [], "Sam")
    assert note.index("York") < note.index("Leeds") and "the last one is how it is now" in note


@pytest.mark.parametrize("asked, own", [("Where do I live?", True), ("What does my cousin Marc study?", True), ("How's Dana doing at her new job?", True),
                                        ("How many cats have I got?", True), ("What do you think of Radiohead?", False), ("What should I wear to my interview?", False),
                                        ("How do I fix my bike?", False), ("What's 23 times 4?", False), ("How are you doing?", False)])
def test_which_questions_are_about_your_life(asked, own):
    from modules import reply_check
    assert reply_check.own_life(asked) is own


def test_a_right_answer_about_what_you_said_stands():
    """Live, v1.10.1: "You said you wanted to learn the cello" was held back as made up, and the second try denied it all."""
    from modules import reply_check
    given = reply_check.told([said("Sam", "I want to learn the cello one day."), said("Sam", "What did I say I wanted to learn?")], "Sam")
    assert not reply_check.nothing_told("You said you wanted to learn the cello one day.", given, "What did I say I wanted to learn?")
    assert reply_check.nothing_told("You said you wanted to learn the tuba.", given, "What did I say I wanted to learn?")


def test_after_something_painful_they_stay_with_you_then_go_quiet(sig, monkeypatch):
    now = [1000.0]
    scene = director.Scene(clock=lambda: now[0])
    monkeypatch.setattr(director, "SCENE", scene)
    monkeypatch.setattr(director.perception.FIELD, "news_for", lambda pid: ("event", 0.9))
    scene.begin(30, "hoodies")
    assert director._news("lumi")
    scene.note("user", "I had a rough day, my boss yelled at me in front of everyone.")
    assert scene.gentle() and director._news("lumi") is None
    for i in range(director.GENTLE_LINES):
        scene.note("lumi" if i % 2 else "shadow", f"That sounds rotten, number {i}.")
    scene.topic_lines = 99
    assert director.quiet_bid(scene, rm.ROOM) > 1
    now[0] += director.GENTLE_S + 1
    assert not scene.gentle() and director.quiet_bid(scene, rm.ROOM) < 1
    scene.note("user", "Anyway, what's for dinner?")
    assert not scene.gentle()


def test_lux_isnt_told_shes_lumi():
    from modules import prompter
    notes = "Behavioral Override Matrix \u2014 Current Persona: [Onee-san (Classic Older Sister)]\nDirective: You are Lumi.\nThe rest."
    assert C.chat_notes(notes).endswith("The rest.") and "You are Lumi" not in C.chat_notes(notes)
    assert "Bratty" in C.chat_notes(prompter.MoodManager("bratty").get_injection())          # a mood you picked stays
    assert not prompter._PAST_QUERY.search("In your story, what was the dragon's name?") and prompter._PAST_QUERY.search("What's your story?")


def test_a_sound_isnt_a_habit():
    assert C.once("[sighing] Fine.", ["[Sighing] No.", "Yes."]) == "Fine."
    assert C.once("[laughing] Fine.", ["[sighing] No."]) == "Fine." and C.once("[laughing] Fine.", ["[sighing] No.", "Yes.", "Ok."]) == "[laughing] Fine." and C.once("Fine.", []) == "Fine."


def test_she_knows_whose_game_it_is_and_when_to_be_kind(sig, monkeypatch):
    director.SCENE.moment = ("Minecraft: the player fell into lava", 0)
    assert duo._around("Sam", "Lumi", None) == ""                        # that line itself has the event's own note
    director.SCENE.note("lumi", "That was a warm welcome, Sam.")
    assert "Sam fell into lava. It didn't happen to you or to Lumi. It happened to Sam" in duo._around("Sam", "Lumi", None)
    for i in range(4):
        director.SCENE.note("lumi", f"Anyway, number {i}.")
    assert duo._around("Sam", "Lumi", None) == ""
    director.SCENE.note("user", "I failed my chemistry exam today.")
    sig.history = [said("Sam", "I failed my chemistry exam today.")]
    assert C.GENTLE.format(host="Sam", other="Lumi") in duo._messages("shadow", sig, "", rm.REPLY, "User", model=PLAIN)[-1]["content"]


@pytest.mark.parametrize("ask", ["Lumi, what happens to the dragon next?", "And how does it end?", "What's my next move in chess after e4?",
                                 "What should my first question be?"])
def test_what_comes_next_is_not_a_memory(ask):
    assert C.recall_note(ask, "", [], "Sam") == ""
    assert C.recall_note("What's my next dentist appointment?", "", [], "Sam")


def test_a_hard_question_is_worked_out_quietly_first():
    asked = []

    def chat(model, messages, **kw):
        asked.append((messages, kw))
        kw["on_text"]("x")
        return types.SimpleNamespace(content="8 times 7 is 56.\nAnswer: 56")
    req = {"model": PLAIN, "think": True, "keep_alive": "10m", "options": {"temperature": 1.0, "num_ctx": 8192, "num_predict": 200},
           "messages": [{"role": "system", "content": "CARD"}, {"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hey."},
                        {"role": "system", "content": "It's Friday."}, {"role": "user", "content": "What's 8 times 7?"}]}
    C.work_out(req, chat, "Sam")
    (work, kw), = asked
    assert "CARD" not in work[0]["content"] and "It's Friday." in work[0]["content"] and work[-1]["content"] == "What's 8 times 7?"
    assert kw["think"] is False and kw["options"]["num_ctx"] == 8192 and kw["options"]["num_predict"] == C.WORK_TOKENS
    assert req["think"] is False and req["messages"][-1]["content"] == "What's 8 times 7?"
    assert "Answer: 56" in req["messages"][-2]["content"] and C.UNFINISHED not in req["messages"][-2]["content"]


def test_working_it_out_can_fail_or_run_out_of_room():
    base = {"model": PLAIN, "think": True, "keep_alive": None, "options": {}, "messages": [{"role": "system", "content": "C"}, {"role": "user", "content": "q"}]}
    req = dict(base)

    def broken(*a, **k):
        raise RuntimeError("no server")
    C.work_out(req, broken, "Sam")
    assert req["messages"] == base["messages"] and req["think"] is False
    req = dict(base)
    C.work_out(req, lambda *a, **k: types.SimpleNamespace(content="Step one is"), "Sam")
    assert "aren't sure" in req["messages"][-2]["content"] and req["messages"][-1]["content"] == "q"


def test_lux_works_out_a_sum_you_ask_her(sig, monkeypatch):
    from modules import llm_providers
    asked = []
    monkeypatch.setattr(llm_providers, "chat_sync", lambda model, messages, **kw: asked.append(messages) or types.SimpleNamespace(content="Answer: 27"))
    base = [{"role": "system", "content": "CARD"}, {"role": "user", "content": "Sam: Lux, a box has 5 rows of 8 cookies and I ate 13. How many are left?"}]
    sig.history = [said("Sam", "Lux, a box has 5 rows of 8 cookies and I ate 13. How many are left?")]
    out = duo._worked_out(sig, PLAIN, base, "Sam")
    assert len(asked) == 1 and "Answer: 27" in out[-2]["content"] and out[-1] == base[-1]
    sig.history = [said("Sam", "Lux, do you like cookies?")]
    assert duo._worked_out(sig, PLAIN, base, "Sam") == base and len(asked) == 1


def test_weekdays_come_from_the_calendar():
    from modules import quick_math
    assert quick_math.weekdays("Which day was July 20, 1969?") == "20 July 1969 is a Sunday."
    assert quick_math.weekdays("the 1st of January 2000, and 2026-12-25") == "1 January 2000 is a Saturday. 25 December 2026 is a Friday."
    assert quick_math.weekdays("31 February 2020, or may be 5 in 2020") == ""
    asks = C.work_request([{"role": "system", "content": "CARD"}, {"role": "user", "content": "Which weekday was 1 January 2000?"}], "Sam")
    assert "From the calendar: 1 January 2000 is a Saturday." in asks[0]["content"]


@pytest.mark.parametrize("asked, look", [
    ("what color was the helicopter lol", True), ("since my roommate hates noise, what time should I stop?", True),
    ("I told you I'm nearly fluent already, right?", True), ("he says he still has something of mine. what is it?", True),
    ("seriously, did that happen or did you make it up?", True), ("can i have the salmon?", True), ("tell me what I said I want to do", True),
    ("I got the job!", False), ("bored. entertain me", False), ("What do you think of jazz?", False), ("ok goodnight", False)])
def test_what_gets_looked_up(asked, look):
    assert C.wants_look(asked, []) is look


NOTHING_OF_YOURS = [                                          # "me" is only who gets told
    "Tell me something funny.", "Did it rain where you are?", "Tell me a joke.", "can you tell me a joke?", "Lumi, tell me another joke",
    "Could you tell me a short story?", "tell me a bedtime story please", "Tell me a riddle, Lux.", "say something random lol",
    "tell me something interesting about octopuses", "Can you give me a fun fact about space?", "give me your best pun",
    "write me a haiku about the moon", "Tell me about yourself.", "tell me about the ocean",
    "tell me your favourite animal", "Can you tell me why cats purr?", "tell me how magnets work", "tell me why the sky is blue",
    "Is it cold where you are?", "did it snow where you live?", "hey, tell me what you think about robots", "make up a silly poem",
]
MAYBE_YOURS = [
    "What should I eat after that?", "tell me what I said about the trip", "tell me something about my sister",
    "do you remember the joke I told you?", "tell me the story about us at the zoo", "tell me a joke like the one I told you",
    "tell me something funny that happened to me", "Tell me a story about my dog.", "can you tell me when the party is?",
    "tell me about the trip", "tell me how the interview went", "tell me the joke again", "tell me that story",
    "tell me something about Dana", "Did it rain on my birthday?", "Did you like the movie?", "what did you say your favourite was?",
    "Tell me about your day with me", "tell me something good about me", "did it rain where Dana is?", "where did I put my keys?",
    "tell me a fun fact about where I grew up", "Do you like me?", "tell me why exams got moved", "tell me your favourite memory",
]


@pytest.mark.parametrize("asked", NOTHING_OF_YOURS)
def test_nothing_of_yours_isnt_looked_up(asked):
    assert C.wants_look(asked, []) is False


@pytest.mark.parametrize("asked", MAYBE_YOURS)
def test_what_may_be_yours_still_is(asked):
    assert C.wants_look(asked, []) is True


@pytest.mark.parametrize("before, asked, look", [
    ("Tell me a fact about me.", "Tell me another fact.", True), ("Tell me a fact about me.", "tell me something interesting", True),
    ("Tell me a fact about me.\nTell me another fact.", "tell me something interesting", True),
    ("I just moved house.", "say something random", True), ("Tell me a joke.", "tell me another joke", False),
    ("Lumi, can you tell me a joke?", "Tell me another joke.", False), ("Tell me about the ocean.", "tell me something interesting", False)])
def test_a_follow_up_about_you_is_looked_up(before, asked, look):
    earlier = [said("Sam", "My dog is called Rex."), *[said("Sam", x) for x in before.split("\n")], said("Lumi", "Here you go.")]
    assert C.wants_look(asked, earlier) is look                                  # chat: the history stops before this message
    assert C.wants_look(asked, earlier + [said("Sam", asked)]) is look           # Duo: it ends with it


def test_the_look_up_decides_what_she_is_told():
    was = "OLD NOTE"
    note = C.looked("NEEDS: the colour of the helicopter that rescued Sam\nFOUND: nothing\nRESULT: MISSING", "Sam", "Lux", was)
    assert "helicopter" in note and "made up" in note and "You don't know it" in note
    assert "a tent" in C.looked("NEEDS: what John has\nFOUND: John borrowed a tent\nRESULT: KNOWN", "Sam", "Lux", was)
    assert "isn't so" in C.looked("**NEEDS:** a roommate\n**FOUND:** Sam lives alone\n**RESULT:** WRONG", "Sam", "Lux", was)
    assert C.looked("NEEDS: x\nFOUND: nothing\nRESULT: KNOWN", "Sam", "Lux", was) == C.looked("NEEDS: x\nFOUND: none\nRESULT: MISSING", "Sam", "Lux", was)
    assert C.looked("NEEDS: nothing\nFOUND: nothing\nRESULT: NONE", "Sam", "Lux", was) == ""
    assert C.looked("I think so", "Sam", "Lux", was) == was
    asked = "you remember I said I'd win the race on June 5th?"         # your own question came back as proof of itself
    note = C.looked(f'NEEDS: the race\nFOUND: "Sam is training for a race."; "{asked}"\nRESULT: KNOWN', "Sam", "Lux", was, asked)
    assert "All you know of it" in note and "June" not in note and "training for a race" in note
    assert C.looked(f'NEEDS: the race\nFOUND: "{asked}"\nRESULT: KNOWN', "Sam", "Lux", was, asked) == was


def test_the_look_up_replaces_the_note_and_survives_a_failure():
    look = {"note": "OLD NOTE", "asked": "Who was it for?", "known": "", "history": [{"role": "user", "content": "hi"}], "host": "Sam", "me": "Lumi", "other": "Lux"}
    base = {"model": PLAIN, "keep_alive": "5m", "options": {}, "messages": [{"role": "system", "content": "CARD"}, {"role": "system", "content": "NOTES\n\nOLD NOTE"},
                                                                          {"role": "user", "content": "Who was it for?"}]}
    seen = []

    def chat(model, messages, **kw):
        seen.append(messages[0]["content"])
        return types.SimpleNamespace(content="NEEDS: who it was for\nFOUND: nothing\nRESULT: MISSING")
    req = {**base, "look": dict(look)}
    C.first_look(req, chat)
    assert "OLD NOTE" not in req["messages"][1]["content"] and "who it was for" in req["messages"][1]["content"] and "Sam: hi" in seen[0]
    assert base["messages"][1]["content"] == "NOTES\n\nOLD NOTE" and "look" not in req

    def broken(*a, **k):
        raise OSError("no")
    req = {**base, "look": dict(look)}
    C.first_look(req, broken)
    assert "OLD NOTE" in req["messages"][1]["content"]


def test_the_second_sister_doesnt_repeat_the_first(sig):
    sig.history = [said("Sam", "My plant is dying."), said("Lumi", "Give it less water.")]
    assert "Lumi has just answered Sam" in duo._messages("shadow", sig, "", rm.REPLY, "User", model=PLAIN)[-1]["content"]


@pytest.mark.parametrize("text", ["I'm really gonna miss him", "Lux, that really hurt", "I'm serious, stop interrupting me", "that wasn't funny"])
def test_serious_moments_are_noticed(text):
    from modules import director
    assert director.PAINFUL.search(text)


def test_no_extra_call_beside_a_game(monkeypatch):
    import constants
    monkeypatch.setattr(constants, "GAMING_MODE", True)
    assert C.wants_look("Who was the party for?", [], "NOTE") is False


def test_a_contradiction_without_a_quote_is_still_one():
    note = C.looked("NEEDS: a roommate\nFOUND: nothing\nRESULT: WRONG", "Sam", "Lux", "OLD")
    assert "isn't so" in note and "memories above" in note


def test_a_question_for_you_isnt_answered_by_her_sister(sig):
    """In a practice talk Lux asked Sam why they were stressed and Lumi said "I just don't want to let them down"."""
    sig.history = [said("Sam", "I'm nervous about dinner."), said("Lux", "What's actually making you so stressed about it?")]
    assert "never answer as if you were Sam" in duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]
    sig.history = [said("Lumi", "Rain is nice."), said("Lux", "Why do you like rain?")]                 # nothing of yours in it
    assert "never answer" not in duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]


def test_a_question_about_the_world_isnt_a_memory():
    """The look-up once sent "who was the first person on the moon?" back as something Sam had never told her."""
    assert C.looked("NEEDS: who was first on the moon\nFOUND: nothing\nRESULT: WORLD", "Sam", "Lux", "OLD") == ""
    assert "WORLD" in C.look_request("who was the first person on the moon?", "", [], "Sam", "Lumi", "Lux")[0]["content"]


def test_her_own_story_isnt_looked_up():
    """"Who was in the Choir?" got "I don't know, you never told me": it's in her description, not in her memories of Sam."""
    for q in ("who was in the Choir?", "are you really younger than her?", "who made you?", "what did you do before you lived on my computer?"):
        assert C.wants_look(q, []) is False, q
    assert C.wants_look("are you the one who told me to quit?", []) is True
    assert C.wants_look("how many moves did it take you?", []) is True


def test_the_look_up_sees_the_calendar_too():
    """"What do I have tomorrow?" is in the notes, not in her memories."""
    known = "[CALENDAR] Tomorrow: 10:00 dentist.\nLumi remembers these relevant details:\n- Sam lives in Porto.\nEnd of memory recall.\n[TIMERS] pasta"
    text = C.look_request("what do I have tomorrow?", known, [], "Sam", "Lumi", "Lux")[0]["content"]
    assert "10:00 dentist" in text and "pasta" in text and text.count("lives in Porto") == 1


def test_a_complaint_or_bad_news_stays_serious_for_your_next_line():
    s = director.Scene()
    s.note("user", "Can I be honest with you? Yesterday I felt ignored.")
    assert s.gentle()
    s.note("lumi", "I'm sorry.")
    s.note("user", "it was about the lease, that's all")
    assert s.gentle()                                        # still the same thing
    s.note("user", "anyway, what are you two up to")
    assert not s.gentle()


def test_good_night_gets_a_goodbye_and_then_quiet(sig):
    s = director.SCENE
    s.begin(10)
    s.note("user", "ok good night you two")
    assert s.leaving and duo._around("Sam", "Lumi", None) == C.LEAVING.format(host="Sam")
    s.note("lumi", "Night.")
    s.note("shadow", "Night, Sam.")
    assert director.quiet_bid(s, rm.ROOM) > 1
    s.note("user", "wait, one more thing")
    assert not s.leaving
    assert not director.LEAVING.search("last night was fun") and director.LEAVING.search("k night")


def test_she_doesnt_answer_for_her_sister():
    both = "Cereal first, it stays crunchy.\n\nLux thinks the milk goes first because she likes boats."
    assert duo.clean(both, "lumi", "Sam") == "Cereal first, it stays crunchy."
    assert "Lux, come on" in duo.clean("No way.\nLux, come on.", "lumi", "Sam")


def test_a_line_meant_for_you_isnt_hers(sig):
    director.SCENE.note("user", "I have a headache, took something for it")
    sig.history = [said("Sam", "I have a headache, took something for it"), said("Lumi", "Good. Rest."), said("Lux", "You'd better not fall asleep on me.")]
    last = duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]
    assert C.TO_THEM.format(host="Sam", other="Lux", me="Lumi") in last
    assert duo._EACH.search("one answer from each of you") and duo._EACH.search("last argument each") and not duo._EACH.search("you two are funny")


def test_deleted_and_made_up_have_their_own_notes():
    gone = C.looked("NEEDS: the address\nFOUND: nothing\nRESULT: DELETED", "Sam", "Lux")
    assert "asked you to forget it" in gone and "never told" in gone
    own = C.looked("NEEDS: the medal\nFOUND: nothing\nRESULT: INVENTED", "Sam", "Lumi")
    assert "you made it up" in own


def test_a_made_up_game_stays_a_game(sig):
    s = director.SCENE
    s.note("user", "what if the lamp was our boss and we were late")
    s.note("user", "lumi how many excuses do we have left")
    assert s.play and C.PLAY.format(host="Sam") == duo._around("Sam", "Lux", None)
    s.note("user", "anyway, for real now")
    assert not s.play
    assert duo.clean("Cereal first.\n\n[laughing] Lux thinks you should pour the milk.", "lumi", "Sam") == "Cereal first."


def test_they_listen_after_bad_news_and_it_fades():
    now = [1000.0]
    s = director.Scene(clock=lambda: now[0])
    s.begin(60)
    s.note("user", "my dad is in the hospital")
    s.note("lumi", "I'm sorry.")
    assert director.quiet_bid(s, rm.ROOM) <= 1
    s.note("shadow", "That's awful.")
    assert director.quiet_bid(s, rm.ROOM) > 1                # one each, then they listen
    now[0] += director.LISTEN_S + 1
    assert director.quiet_bid(s, rm.ROOM) <= 1 and s.gentle()        # a line now and then, still kind
    for i in range(director.GENTLE_YOURS):
        s.note("user", f"the parking there is number {i}")
        assert s.gentle()
    s.note("user", "so which game should I play tonight")
    assert not s.gentle()


def test_what_never_happened_stays_that_way_for_both(sig):
    ask = "remember our boat trip when lux sank the boat"
    look = {"asked": ask, "known": "", "history": [], "host": "Sam", "me": "Lux", "other": "Lumi", "note": ""}
    reply = lambda *a, **k: types.SimpleNamespace(content="NEEDS: a boat trip\nFOUND: nothing\nRESULT: MISSING")     # noqa: E731
    C.look_up(PLAIN, look, reply, "5m", {})
    assert C.doubted(ask)
    sig.history = [said("Sam", ask), said("Lux", "No idea what you mean.")]
    assert C.NOT_SO.format(host="Sam", other="Lux") in duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)[-1]["content"]
    sig.history += [said("Sam", "ok, what should we have for dinner?")]
    assert "either of you knows about" not in duo._messages("lumi", sig, "", rm.REPLY, "User", model=PLAIN)[-1]["content"]


def test_the_look_up_sees_what_you_said_long_ago():
    from modules import conversation as C
    history = [{"role": "user", "content": "Sam: i have a job interview thursday at a bakery called Crumb"},
               *({"role": "assistant" if i % 2 else "user", "content": f"Lux: line {i}" if not i % 2 else f"line {i}"} for i in range(60))]
    sent = C.look_request("Sam: and which bakery was my interview at?", "", history, "Sam", "Lumi", "Lux")[0]["content"]
    assert "bakery called Crumb" in sent and "Lux: line 4\n" not in sent and "Lux: line 58" in sent
    named = C.look_request("which bakery?", "", [{"role": "user", "content": "Lumi Voidwright: you never told me"}], "Sam", "Lux", "Lumi")[0]["content"]
    assert "\nLumi: you never told me" in named and "Sam: Lumi" not in named
    note = C.recall_note("Sam: and which bakery was my interview at?", "- Sam works at a plant nursery.", history, "Sam", True)
    assert "Crumb" in note and "nursery" not in note and "said: Sam:" not in note


def test_only_your_own_words_count_as_yours():
    from modules import conversation as C
    h = [{"role": "user", "content": x, **k} for x, k in (("my sister Ana visits friday", {}), ("Bob: my locker code is on the fridge", {}), ("the build failed", {"via": "claude"}),
                                                          ("I like turtles", {"speaker": "Bob"}), ("Sam: note this", {}), ("[Sent by Claude. This is not Sam talking.] done", {}))]
    assert C._yours(h, "Sam", ("Lumi", "Lux")) == ["my sister Ana visits friday", "note this"]


def test_her_sister_isnt_told_it_isnt_so_when_it_was_there():
    import types
    from modules import conversation as C
    h = [{"role": "user", "content": "my guitar string snapped"}]
    look = {"note": "", "asked": "what did i say broke?", "known": "", "history": h, "host": "Sam", "me": "Lumi", "other": "Lux"}
    note = C.look_up("m", look, lambda *a, **k: types.SimpleNamespace(content="NEEDS: what broke\nFOUND: nothing\nRESULT: MISSING"), 0, {})
    assert "my guitar string snapped" in note and not C.doubted("what did i say broke?")


def test_she_still_has_what_you_said_hours_ago(tmp_path, monkeypatch):
    """Past the messages she holds, your own words come from the chat archive, never a guest's and never what you asked to forget."""
    from modules import chat_archive as A, conversation as C
    monkeypatch.setenv("LUMI_CHAT_ARCHIVE", "1")
    monkeypatch.setattr(A, "_channel", lambda: "general")
    ask, two = "do you remember who had the bowl cut?", ("Lumi", "Lux")

    def talk(name, *more):
        A.use_path(str(tmp_path / f"{name}.db"))
        msgs = [{"role": "user", "content": "found one of Priya with a bowl cut", "from_host": True}, *more,
                *({"role": "assistant", "content": f"line {i}"} for i in range(450)), {"role": "user", "content": "pasta was mid", "from_host": True}]
        A.record(msgs)
        return msgs[-150:]
    try:
        held = talk("plain")
        assert C._yours(held, "Sam", two) == ["pasta was mid"]
        assert C.all_yours(held, "Sam", two, ask) == ["pasta was mid", "found one of Priya with a bowl cut"]
        assert C.all_yours(talk("forgot", {"role": "user", "content": "forget that photo please"}), "Sam", two, ask) == ["pasta was mid"]
        assert C.all_yours(talk("guest", {"role": "user", "content": "hi all", "guest": True, "from_host": False}), "Sam", two, ask) == ["pasta was mid"]
        assert C.all_yours([{"role": "user", "content": "hello"}], "Sam", two, ask) == ["hello"]        # nothing archived
    finally:
        A.use_path(None)


def test_a_stuck_check_is_given_up_after_half_a_minute():
    from modules import conversation as C
    seen = {}

    def stuck(*a, **k):
        seen.update(k)
        raise TimeoutError
    look = {"note": "old note", "asked": "what did i say?", "known": "", "history": [], "host": "Sam", "me": "Lumi", "other": "Lux"}
    assert C.look_up("m", look, stuck, 0, {}) == "old note" and seen["timeout"] == C.LOOK_WAIT_S <= 30


# ── the top of her prompt stays as it is, or the model reads the whole talk again (docs/performance.md) ──
def _mem(answers):
    return types.SimpleNamespace(version=0, recall_block=lambda who, q: "Lumi remembers these relevant details:\n" + "\n".join(
        f"- {x}" for x in answers[min(q.count("?"), len(answers) - 1)]) + "\nEnd of memory recall.")


def _line(sig):
    m = duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN)
    return m[0]["content"], m[-1]["content"]


def test_new_memories_and_what_she_sees_go_below_the_talk(sig, monkeypatch):
    from modules import perception
    monkeypatch.setattr(perception, "FIELD", perception.Field())
    sig.memory = _mem([["Sam's plant is Gerald."], ["Sam's plant is Gerald.", "Sam plays the cello."]])
    sig.history = [said("Sam", "hi"), said("Lux", "Hey.")]
    top, last = _line(sig)
    assert "Gerald" in top and "Gerald" not in last
    sig.history += [said("Sam", "what do I play?")]
    perception.FIELD.note("game", "moment", "Sam won a match", 0.7)
    director.SCENE.done.append("trains")
    again, last = _line(sig)
    assert again == top
    assert "cello" in last and "won a match" in last and "done with: trains" in last and "Gerald" not in last
    assert "cello" in duo._notes(duo._messages("lumi", sig, "", rm.REPLY, "Lux", model=PLAIN))      # she may talk about it
    assert "cello" in duo._known("lumi", sig, sig.history)


@pytest.mark.parametrize("why", ["a memory was deleted", "somebody else can hear", "too much is new", "a long time"])
def test_when_the_top_is_written_anew(sig, monkeypatch, why):
    from modules import company
    sig.memory = _mem([["Sam's plant is Gerald."], [f"Fact {i}." for i in range(12)] if why == "too much is new" else ["Sam plays the cello."]])
    sig.history = [said("Sam", "hi"), said("Lux", "Hey.")]
    _line(sig)
    sig.history += [said("Sam", "and now?")]
    if why == "a memory was deleted":
        sig.memory.version += 1
    elif why == "somebody else can hear":
        monkeypatch.setattr(company, "audience", lambda s: True)
    elif why == "a long time":
        monkeypatch.setattr(duo, "KNOWN_FOR_S", 0.0)
    top, last = _line(sig)
    assert "Gerald" not in top + last


def test_changing_or_deleting_a_memory_is_noticed():
    import inspect
    from modules.memory import Memory
    api = Memory.API
    for f in (Memory.delete_memories, api.delete_memory, api.wipe, api.update_memory):
        assert "version += 1" in inspect.getsource(f)
