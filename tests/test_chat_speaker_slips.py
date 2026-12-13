"""Chat replies stay in Lumi's own voice: no "Lumi:" label, never the user's lines.

Her prompt's example dialogues are scripts ("Anthony: ...", "Lumi: ..."), and the chat model
copied them: replies opened with "Lumi:", or were written as the user ("Hey Lumi, ...").
"""
from types import SimpleNamespace

import constants
from modules import prompter
from modules.prompter import _clean_reply, _drop_speaker_labels, _speaks_as_user, _SpokenStream

# Real replies from the chat history that showed the problem.
WRITTEN_AS_USER = [
    "ahem Lumi, focus! I asked how your day's been.",
    "You're not making much sense here Lumi! You went from 'badening' to pirate speak.",
    "Hey Lumi, just wondering if your favorite color is actually purple?",
    "You're being weirdly friendly today, Anthony! Lumi's not exactly the chatty type...",
]
HER_OWN = [
    "Lumi: [sighing] Hey. What do you want now?",
    "[laughing] Yeah right. My favorite color is dusty violet.",
    "I'm Lumi. Nice to meet you.",
    "My name is Lumi, obviously.",
    "You again? Fine.",
]


def test_replies_written_as_the_user_are_spotted():
    assert all(_speaks_as_user(t) for t in WRITTEN_AS_USER)
    assert not any(_speaks_as_user(t) for t in HER_OWN)


def test_name_label_is_dropped_and_tags_kept():
    assert _clean_reply("Lumi: [sighing] Hey. What do you want now?") == "[sighing] Hey. What do you want now?"
    assert _clean_reply("[sighing] Lumi: Hey.") == "[sighing] Hey."
    assert _clean_reply("Lumi Voidwright: Fine.") == "Fine."


def test_reply_ends_where_the_other_persons_line_starts():
    host = prompter._host_name()
    assert _drop_speaker_labels(f"[laughing] Yeah right.\n{host}: what? no\nLumi: ok").strip() == "[laughing] Yeah right."
    assert _drop_speaker_labels("Sure thing. User: wait what").strip() == "Sure thing."
    assert _drop_speaker_labels("Time: 3pm. Note: it's late.") == "Time: 3pm. Note: it's late."


def test_chat_prompt_explains_the_scripts():
    p = constants.get_chat_system_prompt()
    note = p.index("[How to read the example dialogues]")
    assert note < p.index("[Example Dialogue")
    assert 'never start it with "Lumi:"' in p


class _FakePrompter:
    def __init__(self):
        self.signals = SimpleNamespace(history=[], speech_epoch=0)
        self.said = []

    def _push_to_tts(self, sentence):
        self.said.append(sentence)


def _stream(pieces, check_slip=True):
    p = _FakePrompter()
    s = _SpokenStream(p)
    s.check_slip = check_slip
    for piece in pieces:
        if s.feed(piece) is False:
            break
    s.finish(truncated=False)
    return p, s


def test_stream_holds_back_a_reply_written_as_the_user():
    p, s = _stream(["Hey Lumi, just wondering ", "if you like purple. ", "Anyway."])
    assert s.role_slip
    assert p.said == [] and p.signals.history == []       # nothing spoken or shown


def test_stream_speaks_a_second_try_as_it_is():
    p, s = _stream(["Hey Lumi, what's up? ", "Nothing."], check_slip=False)
    assert not s.role_slip and p.said


def test_stream_drops_the_label_and_stops_at_the_users_line():
    host = prompter._host_name()
    p, s = _stream(["Lumi: [sighing] Hey. ", "What now? ", f"\n{host}: nothing much", " really."])
    assert not any("Lumi:" in x or host + ":" in x for x in p.said)
    assert p.said and p.said[0].startswith("[sighing] Hey")
    assert "nothing much" not in s.spoken
    assert p.signals.history[-1]["content"].startswith("[sighing] Hey.")


def test_an_ellipsis_does_not_cut_the_sentence_off():
    from modules.prompter import SENTENCE_SPLIT_PATTERN, limit_sentences
    said = "It fits your image. Anyways, how about something more... interesting? Like you. Or not."
    assert limit_sentences(said, 2) == "It fits your image. Anyways, how about something more... interesting?"
    # Streaming: nothing after the dots yet, so it isn't a sentence end until the next word shows.
    assert len(SENTENCE_SPLIT_PATTERN.split("how about something more... ")) == 1
    assert len(SENTENCE_SPLIT_PATTERN.split("Wait... What?")) == 2
