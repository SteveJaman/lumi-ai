"""Barge-in keeps only what you heard (modules/heard.py)."""
from modules.heard import INTERRUPTED, HeardLog

STORY = ["Once there was a fox.", "She lived by a river.", "One day it froze.",
         "She walked across it.", "And found a new home."]


def test_a_cut_reply_keeps_the_sentences_that_finished():
    log = HeardLog()
    for s in STORY:
        log.pushed(s)
    log.played(STORY[0])
    log.played(STORY[1])
    assert log.unheard()
    assert log.cut(" ".join(STORY)) == f"Once there was a fox. She lived by a river. {INTERRUPTED}"


def test_tts_splitting_or_cleaning_a_chunk_still_lines_up():
    log = HeardLog()
    log.pushed("Okay, so — first thing: the fox! Then the river.")
    log.played("Okay so, first thing the fox!")          # half the chunk: not heard yet
    assert log.heard_text() == ""
    log.played("Then the river")
    assert log.heard_text().startswith("Okay") and not log.unheard()


def test_other_voices_and_nothing_spoken():
    log = HeardLog()
    log.pushed(STORY[0])
    log.played("Lux: big sis, stop.")                      # a Duo line, not this reply
    assert log.heard_text() == "" and log.cut("x") == INTERRUPTED
    empty = HeardLog()                                     # muted: nothing went to the voice
    assert empty.cut("Full text.") == f"Full text. {INTERRUPTED}"


def test_a_written_reply_is_shortened_only_if_you_missed_some():
    log = HeardLog()
    entry = {"role": "assistant", "content": " ".join(STORY[:2])}
    for s in STORY[:2]:
        log.pushed(s)
    log.attach(entry)
    log.played(STORY[0])
    assert log.cut_attached() is entry and entry["content"] == f"{STORY[0]} {INTERRUPTED}"
    assert entry["interrupted"] and log.cut_attached() is None
    done = HeardLog()
    whole = {"role": "assistant", "content": STORY[0]}
    done.pushed(STORY[0]); done.attach(whole); done.played(STORY[0])
    assert done.cut_attached() is None and whole["content"] == STORY[0]
