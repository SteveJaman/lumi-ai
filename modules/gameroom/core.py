"""What a game is. A game holds rules and nothing else: no threads, no model, no clock, no files.

State is plain JSON data (dicts, lists, strings, numbers, bools, None; dict keys are strings), so a match can be
saved and carried on. Seats are numbers from 0. `now` is the match's own clock in seconds: it stands still while the
match is paused, so a game may keep "until" times in its state. All luck comes from the `rng` a method is given.

The rule that keeps hidden things hidden: `view()` is all a player ever gets. The web page, the guests, the sisters and
the computer opponents all work from it. Whatever isn't in a seat's view can't leak, so be strict there.
"""

from __future__ import annotations

import importlib
import pkgutil
import random
import re
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

THINK = 1.0                                       # a computer opponent that searches for t seconds searches for t * core.THINK (tests: less)

State = Dict[str, Any]
Action = Dict[str, Any]


class Illegal(ValueError):
    """Not a move you can make now. The message is shown to the player (and to a sister, who then tries again)."""


class Option(NamedTuple):
    key: str
    label: str
    choices: Tuple[Tuple[Any, str], ...]          # (value, label)
    default: Any


def event(kind: str, text: str, seat: Optional[int] = None, big: int = 0, to: Optional[List[int]] = None, **data) -> Dict[str, Any]:
    """Something that happened. text: "{0} takes {1}'s knight": numbers become names. big: 0 a normal move, 1 worth a remark,
    2 a turning point. to: only these seats get to see it (None: everybody)."""
    return {"kind": kind, "text": text, "seat": seat, "big": big, "to": to, "data": data}


class Game:
    id = ""
    name = ""
    blurb = ""                                    # one plain sentence for the library
    category = "Strategy"                         # Strategy, Words, Party, Cards and dice, Co-op
    rules = ""                                    # how to play, a few short sentences: for people and for the sisters
    seats = (2, 2)                                # fewest and most players
    team_sizes: Tuple[int, ...] = ()              # team play offered with this many a side, e.g. (2,)
    needs_teams = False                           # always two sides; seats alternate unless the teams are given
    uneven = False                                # may the sides differ in size?
    coop = False                                  # everybody wins or loses together (may also depend on an option: is_coop)
    options: Tuple[Option, ...] = ()
    levels = ("easy", "medium", "hard")           # of the computer opponent
    assist = ""                                   # what "Assisted" consults, e.g. "the built-in chess engine"; "" = not offered
    trained: Optional[bool] = None                # is there a game brain (pro) for her? None: where there's an engine or solver to consult
    keeps_plan = True                             # does what she had in mind last turn help her? not where a single turn changes everything
    hidden = False                                # does a seat know things others don't?
    reply_tokens = 160                            # room for a sister's answer
    spoken = ""                                   # an example of a move you can say, e.g. "knight f3"

    # ---- rules ----
    def setup(self, seats: int, opts: Dict[str, Any], teams: List[int], rng: random.Random) -> State:
        """teams[seat] is that seat's side; without team play every seat is its own."""
        raise NotImplementedError

    def turn(self, s: State) -> List[int]:
        """Seats that may act now. More than one when they act at the same time."""
        raise NotImplementedError

    def free(self, s: State) -> List[int]:
        """Seats that may also act although nobody is waiting for them (say something, vouch, mark a note). The framework never
        asks a computer player or a sister to act because of this; people can."""
        return []

    def play(self, s: State, seat: int, action: Action, rng: random.Random, now: float) -> List[Dict[str, Any]]:
        """Check the action completely, then change s and return the events. Raise Illegal for anything not allowed: the action
        comes from outside, so trust neither its types nor its size."""
        raise NotImplementedError

    def legal(self, s: State, seat: int) -> Optional[List[Action]]:
        """Every action this seat could take, or None when they can't be listed (free text, a drawing, a clue)."""
        return None

    def chance(self, view: Dict[str, Any], seat: int, rng: random.Random) -> Optional[Action]:
        """For games without a list: a move picked blindly, for a sister who found none herself. None: there's no such thing here."""
        return None

    def instead(self, view: Dict[str, Any], seat: int) -> str:
        """After a move that can't be played: what can, in a few words and by the rules only, never what's good."""
        return ""

    def over(self, s: State) -> Optional[Dict[str, Any]]:
        """None while it goes on, else {"winners": [seats], "why": "checkmate", "scores": {"0": 12} or {}}. No winners is a draw,
        or in a co-op game a loss together."""
        raise NotImplementedError

    def deadline(self, s: State) -> Optional[float]:
        """When time runs out next, on the match's clock."""
        return None

    def expire(self, s: State, rng: random.Random, now: float) -> List[Dict[str, Any]]:
        """Time ran out: change s so that deadline() moves on (or the game is over)."""
        return []

    def is_coop(self, opts: Dict[str, Any]) -> bool:
        return self.coop

    # ---- what a seat knows ----
    def view(self, s: State, seat: Optional[int]) -> Dict[str, Any]:
        """Everything this seat may know, and nothing else. None: somebody watching. When the game is over, show all. In a real
        match "names" is added: the players' names by seat (use view.get("names"), tests call you without it)."""
        raise NotImplementedError

    def secrets(self, s: State, seat: int) -> List[str]:
        """Words this seat must not say at the table (the word to draw). A remark with one of them in it is thrown away."""
        return []

    # ---- a sister's turn (mind.py) ----
    def brief(self, view: Dict[str, Any], seat: int) -> str:
        """The position in as few words as will do. Work out for her what a player sees at a glance (what is attacked, what a word
        rules out); never what the best move is."""
        raise NotImplementedError

    def how(self, view: Dict[str, Any], seat: int) -> str:
        """What to write after MOVE:, with an example that isn't a hint."""
        raise NotImplementedError

    def read(self, text: str, view: Dict[str, Any], seat: int) -> Action:
        """The action in what she wrote after MOVE:. Forgiving about form; Illegal if there's no move in it."""
        raise NotImplementedError

    def hint(self, view: Dict[str, Any], seat: int, rng: random.Random) -> str:
        """Assisted: what the engine or solver tells her, e.g. "Engine: Nf3 (+0.4), d4 (+0.3)". She still decides."""
        return ""

    def pace(self, view: Dict[str, Any], seat: int) -> float:
        """Seconds a computer player waits before acting again (0: its turn comes round by itself)."""
        return 0.0

    def picture(self, view: Dict[str, Any], seat: int) -> Optional[bytes]:
        """A PNG for a move that needs eyes."""
        return None

    # ---- computer opponent: no model, only the view ----
    def bot(self, view: Dict[str, Any], seat: int, level: str, rng: random.Random) -> Action:
        raise NotImplementedError

    # ---- a sister's game brain: her seat's view, no model. The page always says that it moved, not she (docs/game-room.md) ----
    @property
    def brain(self) -> bool:
        return bool(self.assist) if self.trained is None else self.trained

    def glance(self, view: Dict[str, Any], seat: int) -> Optional[Tuple[bytes, str]]:
        """A picture her game brain has to look at before it moves, and what to ask her eyes about it. The answer comes to `pro` as `seen`."""
        return None

    def pro(self, view: Dict[str, Any], seat: int, rng: random.Random) -> Optional[Action]:
        """The best this game can do from what the seat knows."""
        return self.bot(view, seat, self.levels[-1], rng)

    # ---- the rest ----
    def heard(self, text: str, view: Dict[str, Any], seat: int) -> Optional[Action]:
        """A move you said or typed ("knight to f3"), or None when it isn't clearly one. Never guess."""
        return None

    def feats(self, s: State, seat: int) -> List[str]:
        """Achievements earned in this match, as short names ("Solved in two")."""
        return []

    def false_claim(self, line: str, view: Dict[str, Any], seat: Optional[int]) -> bool:
        """Does this remark state something about the game that isn't so? ("check!" when it isn't)"""
        return False


# ---- helpers the games share ----
def clean_text(value: Any, most: int) -> str:
    """Text from outside: one line, no control characters, at most `most` long."""
    if not isinstance(value, str):
        raise Illegal("That isn't text.")
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    text = re.sub(r"[\u201c\u201d\u201e\"]", "'", text)          # it's shown and told in quotes: nobody closes them and goes on as somebody else
    if len(text) > most:
        raise Illegal(f"Keep it under {most} characters.")
    return text


def whole(value: Any, low: int, high: int, what: str = "number") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Illegal(f"The {what} must be from {low} to {high}.")
    return value


NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
NUMBERS.update({"to": 2, "too": 2, "for": 4, "won": 1, "ate": 8})


def number_in(word: str) -> Optional[int]:
    word = word.lower().strip(".,!?")
    return int(word) if word.isdigit() and len(word) < 4 else NUMBERS.get(word)


_games: Dict[str, Game] = {}
ORDER = ("chess", "wordle", "liars_dice", "card_chaos", "drawing", "defusal", "word_agents", "battleship", "ultimate", "trivia",
         "mystery", "social")


def games() -> Dict[str, Game]:
    """id -> game, in the library's order. Every module in games/ with a GAME."""
    if not _games:
        from modules.gameroom import games as package
        found = {}
        for m in pkgutil.iter_modules(package.__path__):
            if not m.name.startswith("_"):
                try:
                    g = getattr(importlib.import_module(f"{package.__name__}.{m.name}"), "GAME", None)
                except Exception as e:               # one broken game must not close the others
                    print(f"[GameRoom] {m.name} can't be opened: {type(e).__name__}: {e}")
                    continue
                if g is not None:
                    found[g.id] = g
        _games.update(sorted(found.items(), key=lambda x: ORDER.index(x[0]) if x[0] in ORDER else 99))
    return _games


def game(gid: Any) -> Game:
    g = games().get(gid) if isinstance(gid, str) else None
    if g is None:
        raise Illegal("I don't have that game.")
    return g


def checked_options(g: Game, given: Any) -> Dict[str, Any]:
    given = given if isinstance(given, dict) else {}
    out = {}
    for o in g.options:
        v = given.get(o.key, o.default)
        if not any(v == c[0] and type(v) is type(c[0]) for c in o.choices):
            raise Illegal(f"{o.label}: pick one of {', '.join(c[1] for c in o.choices)}.")
        out[o.key] = v
    return out


def named(text: str, names: List[str]) -> str:
    """"{0} takes the pot" with the names in."""
    return re.sub(r"\{(\d+)\}", lambda m: names[int(m.group(1))] if int(m.group(1)) < len(names) else m.group(0), text)
