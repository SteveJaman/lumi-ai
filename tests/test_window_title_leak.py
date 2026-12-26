"""Window titles reach Lumi as a short phrase, never word for word.

She once said: "[laughing] Master Duel | Best Decks with Craft Prices | Updated Daily | Master
Duel Meta — Mozilla Firefox? You're really into the meta tonight." The heartbeat had handed her
the raw title as "what he's doing" and told her to anchor on it.
"""
from modules import heartbeat
from modules.context_watcher import describe_activity, leaks_title

TITLE = ("Master Duel | Best Decks with Craft Prices | Updated Daily | Master Duel Meta "
         "— Mozilla Firefox")


def test_titles_become_short_phrases():
    assert describe_activity(TITLE) == "in Firefox, on a page about Master Duel"
    assert describe_activity("prompter.py - Lumi-master - Visual Studio Code") == "in VS Code, on prompter.py"
    assert describe_activity("#general | Lumi's Lounge - Discord") == "in Discord, on #general"
    assert describe_activity("Discord") == "in Discord"
    assert describe_activity("") == ""
    assert "|" not in describe_activity(TITLE) and "Mozilla" not in describe_activity(TITLE)


def test_reading_the_title_out_is_caught():
    leaked = ("[laughing] Master Duel | Best Decks with Craft Prices | Updated Daily | Master Duel "
              "Meta — Mozilla Firefox? You're really into the meta tonight.")
    assert leaks_title(leaked, TITLE)
    assert leaks_title("Best decks with craft prices again? Really?", TITLE)
    assert not leaks_title("[sarcastic] Still on that Master Duel deck site? Your wallet must be thrilled.",
                           TITLE)
    assert not leaks_title("anything", "")


class _FakeHeartbeat:
    def __init__(self, title):
        self.signals = type("S", (), {})()
        self._title = title

    def _get_active_window_title(self):
        return self._title


def test_heartbeat_prompt_gets_the_phrase_not_the_title():
    hb = _FakeHeartbeat(TITLE)
    assert heartbeat.Heartbeat._format_active_window(hb) == "in Firefox, on a page about Master Duel"
    assert "word for word" in heartbeat.DECISION_PROMPT


def test_ambient_context_line_uses_the_phrase(monkeypatch):
    from modules import duo_settings
    monkeypatch.setattr(duo_settings, "load", lambda: {"glance": True})
    from modules.ambient_perception import AmbientPerception
    import threading, time
    amb = AmbientPerception.__new__(AmbientPerception)
    amb._lock = threading.Lock()
    amb.current_window = TITLE
    amb.last_description = "a deck list"
    amb.last_analysis_time = time.time()
    line = amb.get_context_line()
    assert "in Firefox, on a page about Master Duel" in line and "|" not in line
