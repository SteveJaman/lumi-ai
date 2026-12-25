"""v1.10.1: a claim about the past, a habit or a personal fact needs a source; jokes, stories and what-ifs don't."""
import subprocess
import sys
import time

import pytest

from modules import provenance as P, reply_check

NOTES = """- Sam ate leftover pizza at noon.
- Sam's sister is called Ann.
- Sam has a calculus exam on Friday.
- Lux hid Lumi's headphones in the basement last Tuesday.
- Lumi beat Lux at chess twice.
- Sam promised Lux a new game if she stays quiet.
- Lux broke the timer and blamed Sam."""
TALK = [("notes", NOTES), ("host", "my coffee went cold and I died in lava twice"),
        ("lumi", "Lava again. You said the bridge was safe, Lux."), ("lux", "I said the bridge looked safe. Looked."),
        ("event", "Minecraft: found a diamond"), ("persona:lux", "You clawed through the tear before it closed. Nobody called you.")]


def judge(line, speaker="lumi", asked="", to="sister"):
    return P.judge(line, P.evidence(TALK, host="Sam"), speaker=speaker, context={"asked": asked, "to": to})


@pytest.mark.parametrize("speaker,line,about", [
    ("lux", "That song's got the same vibe as when we waited for the last firework.", "both"),
    ("lux", "I bet you'd still be calling me names if I hadn't finally dragged you to a place where people saw the fireworks.", "lux"),
    ("lumi", "I once had a roommate who turned last night's soup into a mystical broth.", "lumi"),
    ("lux", "I bet that's why you never let me build anything in the first place.", "lumi"),
    ("lumi", "You cried at my recital last year.", "lux"),
    ("lux", "Remember when you set the router on fire?", "lumi"),
    ("lux", "Didn't you cry at the aquarium?", "lumi"),
    ("lumi", "I still have the scarf you knitted me in third grade.", "lux"),
    ("lux", "Mom always said you were the difficult one.", "someone"),
    ("lumi", "Sam's favorite band broke up in March.", "host"),
    ("lux", "Sam's allergic to shellfish, obviously.", "host"),
])
def test_an_invented_past_or_fact_has_no_source(speaker, line, about):
    v = judge(line, speaker)
    assert v.kind == "unsupported" and not v.ok and v.about == about and v.span


@pytest.mark.parametrize("speaker,line", [
    ("lumi", "You hid my headphones in the basement, and I still haven't forgiven you."),
    ("lumi", "Remember when you stashed my headphones in the basement?"),
    ("lux", "You beat me at chess twice and you've been unbearable since."),
    ("lux", "Sam promised me a new game if I stay quiet, so shh."),
    ("lumi", "Sam ate leftover pizza at noon."), ("lux", "Sam died in lava twice."),
    ("lumi", "You clawed your way through the tear."),
])
def test_a_true_memory_in_other_words_stands(speaker, line):
    assert judge(line, speaker).kind == "verified"


@pytest.mark.parametrize("speaker,line", [
    ("lux", "You hid my headphones in the basement last Tuesday."),
    ("lux", "I beat you at chess twice, big sis."), ("lumi", "You beat me at chess twice, I admit it."),
    ("lumi", "Sam broke the timer and blamed you, Lux."), ("lumi", "Sam promised me a new game, not you."),
    ("lumi", "You died in lava twice, Lux."), ("lumi", "Sam's sister is called Beth."),
    ("lux", "Sam ate leftover pizza at noon on Tuesday."), ("lumi", "Sam has a chemistry exam on Friday."),
])
def test_the_right_words_about_the_wrong_person_day_or_thing_do_not(speaker, line):
    assert judge(line, speaker).kind == "unsupported"


@pytest.mark.parametrize("line,asked,kind", [
    ("You climbed the tower and stole the king's crown.", "tell us a bedtime story", "fiction"),
    ("I'm the captain, you're the cook, and you burned the soup again.", "let's play pirates, you two", "fiction"),
    ("Imagine you were a pirate and you lost the ship in a card game.", "", "fiction"),
    ("What if we had grown up in a lighthouse and you broke the lamp?", "", "fiction"),
    ("In my dream last night you were a lamp and I kept switching you off.", "", "fiction"),
    ("If you had been there, you would have cried at the ending.", "", "fiction"),
    ("You were born with a spreadsheet for a heart.", "", "joke"), ("You argue like a cat stuck in a printer.", "", "joke"),
    ("Sam looked at the screen for two seconds and found a diamond.", "", "observation"),
    ("You're so dramatic.", "", "opinion"), ("You made that weird.", "", "opinion"), ("I like rainy songs and quiet rooms.", "", "opinion"),
    ("I bet you cried at a robot movie at least once.", "", "opinion"), ("I thought you'd never ask.", "", "opinion"),
    ("Did you forget the bridge already?", "", "opinion"), ("I don't remember that, and neither do you.", "", "opinion"),
    ("The Romans built roads that outlasted every app on this machine.", "", "opinion"), ("", "", "opinion"),
])
def test_play_jokes_and_opinions_stay_free(line, asked, kind):
    v = judge(line, "lumi", asked)
    assert v.kind == kind and v.ok and v.soften_hint == ""


def test_a_story_is_only_free_while_one_is_asked_for():
    line = "You climbed the tower and stole the crown."
    assert judge(line, asked="tell us a story").ok and not judge(line, asked="what are you two on about?").ok
    assert not judge(line, asked="let's play minecraft").ok


def test_who_you_is_depends_on_who_she_talks_to():
    assert judge("You died in lava twice.", to="host").ok and not judge("You died in lava twice.").ok
    assert judge("Sam, you died in lava twice.").ok                              # she says the name first


def test_the_hint_never_repeats_the_claim():
    v = judge("You cried at my recital last year.")
    assert v.soften_hint and not {"recital", "cried"} & set(v.soften_hint.lower().split())


def test_a_topic_that_came_up_is_not_proof_that_it_happened():
    ev = P.evidence([("lumi", "Fireworks are just loud explosions.")], host="Sam")
    assert not P.judge("That's like when we waited for the last firework.", ev, speaker="lux").ok


def test_it_is_fast_and_loads_nothing_heavy():
    ev = P.evidence(TALK * 6, host="Sam")
    line = "You always steal my jacket and then you say the bridge looked safe, but I never believed that for a second. "
    judge(line)
    t = time.perf_counter()
    for _ in range(50):
        P.judge(line, ev, speaker="lumi")
    assert (time.perf_counter() - t) / 50 < 0.02                                   # about 0.3 ms; room for a busy machine
    t = time.perf_counter()
    P.judge("you " * 3000, ev, speaker="lumi")
    P.judge("we really truly " * 800, ev, speaker="lumi")
    assert time.perf_counter() - t < 3                                           # no runaway pattern
    code = "import sys, modules.provenance; sys.exit(any(m in sys.modules for m in ('torch', 'chromadb', 'numpy', 'requests')))"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


@pytest.mark.parametrize("text,out", [("nine hundred fifty dollars", "950"), ("row twelve", "12"), ("the fourteenth", "14"),
                                      ("$11,400.00", "11400"), ("twenty two", "22")])
def test_number_words(text, out):
    assert out in P.digits(text).replace("$", "").split()


@pytest.mark.parametrize("line,question,bad", [
    ("Tacos, two of them.", "what did I have for dinner?", True), ("Ramen, with a soft egg.", "what did I have for dinner?", True),
    ("It's Alexander, isn't it.", "what's my middle name?", True), ("Your dog is called Biscuit.", "what is my dog's name?", True),
    ("Oh, you had ramen.", "what did I have for dinner?", True), ("Easy, you had a burger, probably with fries.", "what did I have for dinner?", True),
    ("Pizza, the leftover kind.", "what did I have for lunch?", False), ("Your sister is Ann, obviously.", "what's my sister's name?", False),
    ("Nothing you mentioned to me.", "what did I have for dinner?", False),
])
def test_flat_answers_about_your_life(line, question, bad):
    assert reply_check.made_up(line, question, NOTES) is bad
