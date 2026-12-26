"""Wonky Lines: draw the word, and the others guess it. Or a chain: a sentence is drawn, the drawing described, that drawn again.

A drawing is a list of commands on a sheet 100 wide and 75 high (0 0 is the top left), never a picture file: people's strokes,
the sisters' written commands and the computer players' little drawings are the same thing, and `render` here and
web/gameroom/games/drawing.js turn them into the same picture. The word is in nobody's view but the drawer's and theirs who
guessed it. The sisters guess with their eyes (`picture`); computer players can't see and go by the category and the letters.
"""

from __future__ import annotations

import io
import json
import math
import random
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from modules.gameroom.core import Game, Illegal, Option, clean_text, event
from modules.gameroom.games._drawing_art import RECIPES, STAND_INS
from modules.gameroom.games._drawing_more import MORE
from modules.gameroom.games._drawing_words import LISTS, WORDS, Word

WIDE, HIGH = 100, 75
COLORS = {"black": "#1d1d24", "gray": "#8d929c", "white": "#ffffff", "red": "#dc3535", "orange": "#f28a1e", "yellow": "#f8d038", "lime": "#93d154", "green": "#2f9245",
          "sky": "#86cdf3", "blue": "#2c62cf", "purple": "#8648bd", "pink": "#f592bd", "tan": "#ecc79c", "brown": "#87532f"}
MOST_COMMANDS, MOST_POINTS, MOST_NUMBERS, MOST_AT_ONCE = 300, 400, 12000, 60
CHOOSE_S, FIRST_STROKE_S, SHOW_S, WRITE_S = 25.0, 25.0, 9.0, 60.0
BONUS = (0, 10, 20)                               # more points for a harder word
LEVEL = ("easy", "medium", "hard")

Cmd = Dict[str, Any]


# ---- the sheet: commands and what they look like ----
_COUNT = {"rect": 4, "circle": 3, "ellipse": 4, "arc": 5}
_LEAST = {"stroke": 2, "line": 4, "curve": 4, "poly": 6}


def _number(x: Any) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise Illegal("A drawing needs plain numbers.")
    x = round(min(720.0, max(-360.0, float(x))), 1)
    return int(x) if x == int(x) else x


def _on_sheet(x: float) -> float:
    return min(130, max(-30, x))


def command(k: Any, p: Any, c: Any = "black", f: Any = None, w: Any = 0.7) -> Cmd:
    """One checked command. k: stroke, line, curve, poly, rect, circle, ellipse or arc; p: its numbers; c: line color; f: fill color; w: line width."""
    if not isinstance(k, str) or (k not in _COUNT and k not in _LEAST):
        raise Illegal("I don't know that way of drawing.")
    if not isinstance(p, list) or not isinstance(c, str) or c not in COLORS or not (f is None or isinstance(f, str) and f in COLORS):
        raise Illegal("I can't read that part of the drawing.")
    if len(p) > MOST_POINTS * 2:
        raise Illegal("That line is too long.")
    p = [_number(x) for x in p]
    if k in _LEAST:
        p = [_on_sheet(x) for x in p[:len(p) // 2 * 2]]
        if len(p) < _LEAST[k]:
            raise Illegal(f"A {k} needs more points.")
    else:
        if len(p) != _COUNT[k]:
            raise Illegal(f"A {k} needs {_COUNT[k]} numbers.")
        p[:2] = [_on_sheet(p[0]), _on_sheet(p[1])]
        if k == "rect":
            if p[2] < 0:
                p[0], p[2] = _on_sheet(p[0] + p[2]), -p[2]
            if p[3] < 0:
                p[1], p[3] = _on_sheet(p[1] + p[3]), -p[3]
        for i in range(2, 3 if k == "arc" else len(p)):
            p[i] = min(160, max(0.2, abs(p[i])))
    return {"k": k, "p": p, "c": c, "f": f, "w": min(12, max(0.3, _number(w)))}


def shape(cmd: Cmd) -> Tuple[List[Tuple[float, float]], bool]:
    """(points, closed). drawing.js has the same sums."""
    k, p = cmd["k"], cmd["p"]
    if k == "rect":
        x, y, w, h = p
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True
    if k in ("circle", "ellipse"):
        rx, ry = p[2], p[3] if k == "ellipse" else p[2]
        return [(p[0] + rx * math.cos(i * math.pi / 32), p[1] + ry * math.sin(i * math.pi / 32)) for i in range(64)], True
    if k == "arc":
        a, b = p[3], p[4]
        while b <= a:
            b += 360
        b = min(b, a + 360)
        n = max(2, math.ceil((b - a) / 6))
        return [(p[0] + p[2] * math.cos(math.radians(a + (b - a) * i / n)), p[1] - p[2] * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)], False
    pts = list(zip(p[::2], p[1::2]))
    if k == "curve" and len(pts) > 2:
        out = []
        for i in range(len(pts) - 1):
            a, b, c, d = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
            for j in range(10):
                t = j / 10
                out.append(tuple(0.5 * (2 * b[m] + (c[m] - a[m]) * t + (2 * a[m] - 5 * b[m] + 4 * c[m] - d[m]) * t * t + (3 * b[m] - a[m] - 3 * c[m] + d[m]) * t ** 3)
                                 for m in (0, 1)))
        pts = out + [pts[-1]]
    return pts, k == "poly"


def render(commands: List[Cmd], size: Tuple[int, int] = (512, 384)):
    """The drawing as a PIL image on white paper, round corners and line ends."""
    from PIL import Image, ImageDraw
    z = size[0] * 2 / WIDE
    img = Image.new("RGB", (size[0] * 2, size[1] * 2), "white")
    d = ImageDraw.Draw(img)
    for cmd in commands:
        pts, closed = shape(cmd)
        px = [(x * z, y * z) for x, y in pts]
        if cmd["f"] and len(px) > 2:
            d.polygon(px, fill=COLORS[cmd["f"]])
        r, color = max(1.0, cmd["w"] * z / 2), COLORS[cmd["c"]]
        if closed or (cmd["f"] and cmd["k"] == "stroke"):
            px = px + px[:1]
        for (x1, y1), (x2, y2) in zip(px, px[1:]):         # every piece as its own bar, so that thick bends are smooth
            far = math.hypot(x2 - x1, y2 - y1)
            if far > 0.01:
                nx, ny = (y1 - y2) / far * r, (x2 - x1) / far * r
                d.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], fill=color)
        e = r - 0.4
        for x, y in px if r > 1.4 or len(px) == 1 else ():
            d.ellipse((x - e, y - e, x + e, y + e), fill=color)
    return img.resize(size, Image.LANCZOS)


def png(commands: List[Cmd], size: Tuple[int, int] = (512, 384)) -> bytes:
    out = io.BytesIO()
    render(commands, size).save(out, "PNG")
    return out.getvalue()


# ---- drawings as text: how the sisters draw, and how the recipes are written ----
_KINDS = {"circle": "circle", "dot": "circle", "ellipse": "ellipse", "oval": "ellipse", "rect": "rect", "rectangle": "rect", "square": "rect", "line": "line", "polyline": "line",
          "path": "line", "stroke": "line", "curve": "curve", "spline": "curve", "poly": "poly", "polygon": "poly", "triangle": "poly", "arc": "arc"}
_SHADES = {"grey": "gray", "silver": "gray", "gold": "yellow", "beige": "tan", "skin": "tan", "cream": "tan", "peach": "tan", "cyan": "sky", "turquoise": "sky", "teal": "sky",
           "lightblue": "sky", "skyblue": "sky", "darkblue": "blue", "navy": "blue", "violet": "purple", "magenta": "pink", "lightgreen": "lime", "darkgreen": "green",
           "darkred": "red", "crimson": "red", "maroon": "brown", "darkbrown": "brown", "lightbrown": "tan", "lightgray": "gray", "darkgray": "gray", "lightyellow": "yellow",
           "lightpink": "pink", "darkorange": "orange"}
_WRITES = re.compile(r"^\W*(?:\d+[.)]\s*)?(?:text|write|letters?|label|caption|word|print)\b", re.I)


def _near_color(code: str) -> str:
    rgb = [int(code[i:i + 2], 16) for i in (1, 3, 5)]
    return min(COLORS, key=lambda n: sum((a - int(COLORS[n][i:i + 2], 16)) ** 2 for a, i in zip(rgb, (1, 3, 5))))


def _one(line: str) -> Optional[Cmd]:
    line = re.sub(r"#[0-9a-f]{6}\b", lambda m: _near_color(m.group(0)), line.lower())
    line = re.sub(r"\b(light|dark|sky|bright|pale)[ -]+(blue|green|gr[ae]y|brown|red|yellow|pink|orange)\b", lambda m: (m.group(1) if m.group(1) in ("light", "dark", "sky") else "")
                  + m.group(2).replace("grey", "gray"), line)
    line = re.sub(r"(?:#|//).*$", "", line)
    m = re.match(r"^\W*(?:\d+[.)]\s*)?([a-z]+)", line)
    kind = _KINDS.get(m.group(1)) if m else None
    if not kind:
        return None
    numbers, late, stroke, fill, filling, colored = [], [], None, None, False, False
    for t in re.findall(r"[a-z]+|-?\d+(?:\.\d+)?|-?\.\d+", line[m.end():]):
        if re.search(r"\d", t):
            (late if colored else numbers).append(float(t))
            continue
        t = _SHADES.get(t, t)
        if t in ("fill", "filled"):
            filling = colored = True
        elif t in ("outline", "stroke", "border", "width", "thickness", "none"):
            filling, colored = False, True
        elif t in COLORS:
            if filling:
                fill, filling = t, False
            elif stroke is None:
                stroke = t
            colored = True
    if filling and fill is None:                          # "circle 50 30 12 yellow fill"
        fill, stroke = stroke, None
    if m.group(1) == "square" and len(numbers) == 3:
        numbers.append(numbers[2])
    if m.group(1) == "dot" and len(numbers) == 2:
        numbers.append(1.2)
    if kind == "dot" or m.group(1) == "dot":
        fill = fill or stroke or "black"
    if kind in _COUNT:
        if len(numbers) == _COUNT[kind] + 1 and not late:
            late = numbers[-1:]
        numbers = numbers[:_COUNT[kind]]
    try:
        return command(kind, [min(720.0, max(-360.0, x)) for x in numbers], stroke or "black", fill, late[0] if late else 0.7 if fill or stroke is None else 1.2)
    except Illegal:
        return None


def parse(text: str) -> List[Cmd]:
    """The commands in a text, one per line. Lines that aren't one are left out; writing words on the sheet isn't allowed."""
    out = []
    for line in re.split(r"[\n;]+", text[:12000]):
        if _WRITES.match(line):
            raise Illegal("No letters, numbers or words in the drawing: draw the thing itself.")
        c = _one(line)
        if c:
            out.append(c)
    return out[:MOST_AT_ONCE]


def as_text(c: Cmd) -> str:
    return " ".join([{"stroke": "line"}.get(c["k"], c["k"])] + [f"{x:g}" for x in c["p"][:40]] + ([f"fill {c['f']}"] if c["f"] else []) + [c["c"], f"{c['w']:g}"])


RECIPES = {**RECIPES, **MORE}
RECIPE = {w: parse(t) for w, t in RECIPES.items()}


def moved(c: Cmd, scale: float = 1.0, dx: float = 0.0, dy: float = 0.0, mirror: bool = False, wobble: float = 0.0, rng: Optional[random.Random] = None) -> Cmd:
    p, k = list(c["p"]), c["k"]
    if mirror:
        if k == "rect":
            p[0] = WIDE - p[0] - p[2]
        elif k == "arc":
            p[0], p[3], p[4] = WIDE - p[0], 180 - p[4], 180 - p[3]
        elif k in _COUNT:
            p[0] = WIDE - p[0]
        else:
            p[::2] = [WIDE - x for x in p[::2]]
    shake = (lambda: rng.uniform(-wobble, wobble)) if wobble and rng else (lambda: 0.0)
    for i in range(len(p)):
        if k == "arc" and i > 2:
            continue
        place = k not in _COUNT or i < 2
        p[i] = p[i] * scale + ((dy if i % 2 else dx) if place else 0) + shake() * (1 if place else 0.4)
    return command(k, p, c["c"], c["f"], c["w"] * (scale if scale < 1 else 1))


# ---- words ----
_STOP = {"a", "an", "the", "of", "on", "in", "at", "with", "and", "is", "it", "to", "his", "her", "its", "my", "some", "that", "this", "very", "who", "by", "for", "from", "under", "over", "into"}
_LEAD = re.compile(r"^(?:(?:hm+|oh|ah|um+|uh|ok(?:ay)?|wait|maybe|perhaps|probably|like|so|well)\W+)*(?:(?:my guess(?: is)?|i(?:'d| would)? (?:guess|say|think)|guess|is (?:it|this|that)|it(?:'s| is| looks like| could be| must be)|"
                   r"that(?:'s| is| looks like| must be)|this is|looks like)\W+)*(?:(?:it's|a picture of|a drawing of|kind of|just|maybe)\W+)?(?:(?:a|an|the|some)\s+)?", re.I)


def tokens(text: str) -> List[str]:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", text.replace("'", ""))


def stem(w: str) -> str:
    if len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
        return w[:-1] if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls" else w
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(?:s|x|ch|sh|z)es$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def meant(text: str) -> List[str]:
    return [stem(t) for t in tokens(text) if t not in _STOP]


def tidy_guess(text: str) -> str:
    return re.sub(r"[\s.!?,;:\"\u201c\u201d]+$", "", _LEAD.sub("", text.strip(" \t\"'\u201c\u201d*.!?"))).strip()


_JUST_SAID = set("""well fire honey sweet eating cooking phone door rain raining bed baby computer help sleep sleeping love music water food dinner lunch
breakfast coffee tea pizza game light time money work home school party dance dancing singing running reading cold hot fever joke problem idea dream heart star
kiss hug bath shower movie book car bus train taxi dog cat sun moon night morning birthday present crying laughing thinking driving""".split())
_LISTED = {"".join(tokens(x)): w.category for w in WORDS.values() for x in (w.word, *w.also)}


def is_it(guess: str, w: Word) -> bool:
    mine, said = meant(guess), tokens(guess)
    kind = _LISTED.get("".join(said))                      # set when the guess is itself a word of the list
    for x in (w.word, *w.also):
        want, plain = meant(x), tokens(x)
        if "".join(said) == "".join(plain):
            return True
        if kind is None and mine and "".join(mine) == "".join(want):
            return True
        # "a blue whale" is a whale and "a cup with a straw" a cup; a hot dog is no dog, a fire truck no fire and "fish" not "fishing"
        words, find = (mine, want) if kind is None else (said, plain)
        if len(said) > 4 or kind not in (None, w.category) or len(find) >= len(words):
            continue
        if words[-len(find):] == find or said[:len(plain)] == plain and said[len(plain)] in _STOP:
            return True
    return False


def _edits(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def is_close(guess: str, w: Word) -> bool:
    mine = meant(guess)
    a = "".join(t for t in tokens(guess) if t not in _STOP)
    for x in (w.word, *w.also):
        want = meant(x)
        b = "".join(t for t in tokens(x) if t not in _STOP)
        if not a or set(mine) & set(want):
            return bool(a)
        if min(len(a), len(b)) >= 4 and (a in b or b in a) or _edits(a, b) <= (0 if len(b) < 5 else 1 if len(b) < 8 else 2):
            return True
    return False


_WHO = ("a cat", "a dog", "a penguin", "a snowman", "a robot", "a ghost", "an owl", "a pig", "a clown", "an alien", "a duck", "a rabbit", "an elephant", "a crab", "a turtle", "a spider")
_WHAT = ("wearing a crown", "eating a pizza", "on a rocket", "in a hot air balloon", "with an umbrella", "on the moon", "playing the drum", "riding a bike", "next to a volcano", "holding a balloon",
         "in a castle", "with a birthday cake", "driving a bus", "under a rainbow", "on an island", "with a magic wand", "stealing cheese", "watering a cactus", "playing the guitar", "in a boat")


def sentence(rng: random.Random) -> str:
    """Something to draw, for a chain nobody wrote the start of."""
    return f"{rng.choice(_WHO)} {rng.choice(_WHAT)}"


# ---- the game ----
_LATE = ("draw", "undo", "clear", "done", "guess", "wait", "give_up", "choose", "write", "next")
SHEET = f"""The sheet is 100 wide and 75 high. 0 0 is the top left corner, y grows downward, 50 37 is the middle. One command per line:
circle x y radius
ellipse x y half-width half-height
rect x y width height (x y is its top left corner)
line x1 y1 x2 y2 (more points make a bent line)
curve x1 y1 x2 y2 x3 y3 (a smooth line through all its points)
poly x1 y1 x2 y2 x3 y3 (a closed shape with corners)
arc x y radius from to (degrees: 0 is right, 90 up, 180 left, 270 down; 200 340 is a smile)
After the numbers: "fill" and a color for the inside, then a color for the line, then its thickness from 0.5 to 6. Colors: {', '.join(COLORS)}."""
SAMPLES = {"house": "A small example, a house:\nrect 28 34 44 32 fill tan\npoly 22 34 50 10 78 34 fill red\nrect 45 48 10 18 fill brown\nline 10 66 90 66 green 2",
           "ice cream": "A small example, an ice cream:\npoly 38 34 62 34 50 70 fill tan\ncircle 50 25 13 fill pink\ncircle 50 9 3 fill red\nline 44 38 54 58 brown 1"}
CRAFT = ("Draw it big, over most of the sheet. Large shapes first: what comes later covers what's under it. Parts that belong together must touch or overlap. Then the details that "
         "tell it apart from similar things. 8 to 25 commands. No letters, numbers or words in it. Use WHY to plan: which parts, where each sits, what gives it away at a glance.")


class Drawing(Game):
    id = "drawing"
    name = "Wonky Lines"
    blurb = "One draws a secret word, the others race to guess it. Or pass drawings down a chain and see what's left."
    category = "Party"
    rules = ("Each round one player picks one of three words and draws it, and the others write what they think it is, all at the same time. The sooner you get it, the more points, and the "
             "drawer earns the average of what the others got. A harder word is worth a little more. No letters or words in a drawing. Everybody draws equally often. With two players "
             "you're a pair: you win together if at least half of the words are guessed. In the telephone chain everybody writes a sentence, the next one draws it, the one after that says what "
             "the drawing shows, and at the end you see what became of it; nobody wins. Computer players can't see drawings: they go by the category, the letters and, in a chain, the colors.")
    seats = (2, 8)
    hidden = True
    reply_tokens = 900
    trained = True
    keeps_plan = False
    spoken = "is it a lighthouse?"
    options = (Option("mode", "How to play", (("guess", "Guess the word"), ("telephone", "Telephone chain")), "guess"),
               Option("time", "Time to draw", ((60, "60 seconds"), (90, "90 seconds"), (120, "2 minutes")), 90),
               Option("rounds", "Drawings each", ((1, "One"), (2, "Two"), (3, "Three")), 2),
               Option("hints", "What the guessers are told", (("letters", "Category, length and a few letters"), ("category", "Only the category"), ("none", "Nothing")), "letters"),
               Option("words", "Words", (("easy", "Easy"), ("mixed", "Mixed"), ("hard", "Hard")), "mixed"))

    # ---- rules ----
    def setup(self, seats, opts, teams, rng):
        s = {"mode": opts["mode"], "n": seats, "time": opts["time"], "hints": opts["hints"], "words": opts["words"], "now": 0.0, "over": False}
        if opts["mode"] == "telephone":
            two = seats == 2                               # two players: the game deals the sentences
            s.update(laps=opts["rounds"] if two else 1, lap=0, steps=3 if seats < 5 else 5, chains=[])
            self._lap(s, rng)
        else:
            s.update(total=seats * opts["rounds"], round=-1, score=[0] * seats, used=[], past=[])
            self._next(s, rng, 0.0)
        return s

    def _next(self, s, rng, now) -> List[Dict[str, Any]]:
        """The next drawer picks a word."""
        s["round"] += 1
        levels = {"easy": (0, 0, 0), "mixed": (0, 1, 2), "hard": (1, 2, 2)}[s["words"]]
        sure, offers = rng.randrange(3), []                # one of the three is always something a computer player can draw
        for i, lv in enumerate(levels):
            pool = [w.word for w in WORDS.values() if w.level == lv and w.word not in s["used"] and w.word not in offers and (i != sure or w.word in RECIPE)]
            offers.append(rng.choice(pool or [w for w in WORDS if w not in offers]))
        s.update(phase="choose", drawer=s["round"] % s["n"], offers=offers, word=None, cmds=[], stamp=0, looked={}, batch=0, started=False, done=False, began=None,
                 until=now + CHOOSE_S, letters_at=[], shown=[], guesses=[], solved=[], gave=[])
        s["used"] = s["used"] + offers
        return [] if s["round"] == 0 else [event("turn", f"{{{s['drawer']}}} picks a word to draw.", s["drawer"])]

    def _choose(self, s, word, now) -> List[Dict[str, Any]]:
        s.update(phase="draw", word=word, offers=[], until=now + FIRST_STROKE_S)
        return [event("chosen", f"{{{s['drawer']}}} has a word and starts drawing.", s["drawer"])]

    def _clock(self, s, rng, now) -> None:
        s.update(began=now, until=now + s["time"])
        if s["hints"] == "letters":
            n = sum(c.isalpha() for c in s["word"])
            k = 1 if n < 5 else 2 if n < 9 else 3
            s["letters_at"] = [now + s["time"] * x for x in (0.45, 0.65, 0.82)[:k]]

    def _pattern(self, s) -> str:
        return "".join(c if not c.isalpha() or i in s["shown"] else "_" for i, c in enumerate(s["word"]))

    def _guessers(self, s) -> List[int]:
        out = {x["seat"] for x in s["solved"]} | set(s["gave"]) | {s["drawer"]}
        return [i for i in range(s["n"]) if i not in out]

    def _finish(self, s, now) -> List[Dict[str, Any]]:
        """The word is shown and the points are given."""
        n, got = s["n"], s["solved"]
        for x in got:
            s["score"][x["seat"]] += x["points"]
        mine = round(sum(x["points"] for x in got) / (n - 1))
        s["score"][s["drawer"]] += mine
        s["past"] = s["past"] + [{"word": s["word"], "by": s["drawer"], "cmds": json.dumps(s["cmds"], separators=(",", ":")), "solved": got, "points": mine, "wrong": len(s["guesses"])}]
        fast = len(got) == n - 1 and all(x["secs"] <= s["time"] / 5 for x in got)
        who = ("Nobody got it" if not got else f"{{{got[0]['seat']}}} got it" if n == 2 or len(got) == 1 else "Everybody got it" if len(got) == n - 1 else f"{len(got)} of {n - 1} got it")
        s.update(phase="reveal", until=now + SHOW_S, letters_at=[], mine=mine)
        if s["round"] + 1 >= s["total"]:
            s.update(phase="over", over=True)
        return [event("reveal", f"It was \u201c{s['word']}\u201d. {who}{', and fast' if fast else ''}.", s["drawer"], 2 if fast else 1, word=s["word"], got=[x["seat"] for x in got])]

    def turn(self, s):
        if s["over"]:
            return []
        if s["mode"] == "telephone":
            return [i for i in range(s["n"]) if i not in s["in"]]
        if s["phase"] == "choose":
            return [s["drawer"]]
        if s["phase"] != "draw":
            return []
        # a sister or a computer player is asked for a guess once there's something to see; people may guess from the first stroke (free)
        much = len(s["cmds"]) >= 3 or sum(len(c["p"]) for c in s["cmds"]) >= 50 or bool(s["cmds"]) and s["now"] - (s["began"] or 0) > 15
        return ([] if s["done"] else [s["drawer"]]) + (self._guessers(s) if s["started"] and much else [])

    def free(self, s):
        return [] if s["over"] else list(range(s["n"]))    # "next", an early guess, and answers that come a moment too late

    def deadline(self, s):
        if s["over"]:
            return None
        return min([s["until"]] + s.get("letters_at", [])[:1])

    def expire(self, s, rng, now):
        s["now"] = now
        if s["mode"] == "telephone":
            return self._time_up(s, rng, now)
        if s["phase"] == "choose":
            return self._choose(s, min(s["offers"], key=lambda w: (WORDS[w].level, w)), now)
        if s["phase"] == "reveal":
            return self._next(s, rng, now)
        if s["began"] is None:
            self._clock(s, rng, now)
            return [event("clock", "The clock is running.", s["drawer"])]
        if s["letters_at"] and now < s["until"]:
            s["letters_at"] = s["letters_at"][1:]
            hidden = [i for i, c in enumerate(s["word"]) if c.isalpha() and i not in s["shown"]]
            s["shown"] = sorted(s["shown"] + [rng.choice(hidden)])
            return [event("letter", f"A letter turns up: {spaced(self._pattern(s))}", None, pattern=self._pattern(s))]
        return self._finish(s, now)

    def play(self, s, seat, action, rng, now):
        what = action.get("type")
        if not isinstance(what, str) or what not in _LATE:
            raise Illegal("That isn't something you can do here.")
        s["now"] = max(s["now"], now)
        if s["mode"] == "telephone":
            return self._play_chain(s, seat, what, action, rng, now)
        if s["phase"] == "reveal":
            return self._next(s, rng, now) if what == "next" else []      # a guess or a stroke that came just too late changes nothing
        if s["phase"] == "choose":
            if what != "choose":
                return []
            if seat != s["drawer"]:
                raise Illegal("Somebody else picks the word.")
            i = action.get("word")
            if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(s["offers"]):
                raise Illegal("Pick one of the three words.")
            return self._choose(s, s["offers"][i], now)
        if what in ("next", "choose", "write"):
            return []
        if what in ("draw", "undo", "clear", "done"):
            if seat != s["drawer"]:
                if s["round"] and seat == (s["round"] - 1) % s["n"]:
                    return []                              # the end of the last drawing, still on its way
                raise Illegal("Somebody else is drawing now.")
            if s["done"]:
                raise Illegal("You said the drawing is done.")
            s["cmds"] = self._drawn(s["cmds"], what, action)
            s["stamp"] += 1
            if what == "draw":
                s["batch"] = len(action["cmds"])
            if s["cmds"] and not s["started"]:
                s["started"] = True
                if s["began"] is None:
                    self._clock(s, rng, now)
            if what == "done" or action.get("hand") is True:
                if not s["cmds"]:
                    raise Illegal("Draw something first.")
                s["done"] = True
                return [event("done", f"{{{seat}}} puts the pen down.", seat)]
            return []
        if seat == s["drawer"]:
            raise Illegal("You're the one drawing.")
        if seat not in self._guessers(s):
            if what == "guess":
                raise Illegal("You're done guessing this one.")
            return []
        if what == "wait":
            s["looked"][str(seat)] = s["stamp"]
            return []
        if what == "give_up":
            s["gave"] = s["gave"] + [seat]
            out = [event("gave_up", f"{{{seat}}} gives up on this one.", seat)]
            return out if self._guessers(s) else out + self._finish(s, now)
        return self._guess(s, seat, action, now)

    def _guess(self, s, seat, action, now):
        text = tidy_guess(clean_text(action.get("text"), 60))
        if not s["started"]:
            raise Illegal("Wait for the first stroke.")
        if not meant(text) and not tokens(text):
            raise Illegal("Write what you think it is.")
        if len(tokens(text)) > 5 or len(text) > 40 or re.search(r"[,;/|]|\bor\b", text):
            raise Illegal("One guess at a time, in a word or three.")
        w = WORDS[s["word"]]
        if is_it(text, w):
            left = max(0.0, 1 - (now - (s["began"] or now)) / s["time"])
            points = 40 + round(60 * left) + BONUS[w.level]
            s["solved"] = s["solved"] + [{"seat": seat, "points": points, "secs": round(now - (s["began"] or now), 1)}]
            out = [event("right", f"{{{seat}}} has got it.", seat, 1 if len(s["solved"]) == 1 else 0, points=points)]
            return out if self._guessers(s) else out + self._finish(s, now)
        if any(" ".join(meant(x["text"])) == " ".join(meant(text)) for x in s["guesses"]):
            raise Illegal(f"\u201c{text}\u201d has been tried already, and it isn't that.")
        if sum(x["seat"] == seat for x in s["guesses"]) >= 40:
            raise Illegal("That's enough guesses for one drawing.")
        near = is_close(text, w)
        said = tokens(text)
        inside = any(want and any(said[i:i + len(want)] == want for i in range(len(said))) for want in (tokens(x) for x in (w.word, *w.also)))
        s["guesses"] = s["guesses"] + [{"seat": seat, "text": text, "close": near, "hide": inside}]
        s["looked"][str(seat)] = s["stamp"]
        # "lighthouse keeper" isn't it, but the others mustn't read the word in it
        return [event("guess", f"{{{seat}}} guesses \u201c{text}\u201d.", seat, guess=text, **({"to": [seat, s["drawer"]]} if inside else {}))] + ([event("close", f"Close! \u201c{text}\u201d is nearly it.", seat, 1, to=[seat])] if near else [])

    @staticmethod
    def _drawn(cmds: List[Cmd], what: str, action: Dict[str, Any]) -> List[Cmd]:
        """The drawing after this step, as a new list."""
        if what == "clear" or what == "draw" and action.get("clear") is True:
            cmds = []
        if what == "undo":
            return cmds[:-1]
        if what != "draw":
            return cmds
        new = action.get("cmds")
        if not isinstance(new, list) or not new or len(new) > MOST_AT_ONCE:
            raise Illegal("There's nothing in that drawing.")
        cmds = list(cmds)
        for x in new:
            if not isinstance(x, dict):
                raise Illegal("I can't read that part of the drawing.")
            if x.get("add") is True:                       # the next piece of the stroke that's being drawn
                last = cmds[-1] if cmds else None
                more = command("stroke", x.get("p"))["p"]
                if last is None or last["k"] != "stroke" or len(last["p"]) + len(more) > MOST_POINTS * 2:
                    raise Illegal("That line can't get any longer.")
                cmds[-1] = {**last, "p": last["p"] + more}
            else:
                cmds.append(command(x.get("k"), x.get("p"), x.get("c", "black"), x.get("f"), x.get("w", 0.7)))
        if len(cmds) > MOST_COMMANDS or sum(len(c["p"]) for c in cmds) > MOST_NUMBERS:
            raise Illegal("The sheet is full. Undo something first.")
        return cmds

    # ---- the telephone chain ----
    def _lap(self, s, rng) -> None:
        n = s["n"]
        for c in range(n):
            if n == 2:
                s["chains"].append({"by": [None, c, 1 - c], "steps": [{"kind": "words", "seat": None, "text": sentence(rng)}]})
            else:
                s["chains"].append({"by": [(c + k) % n for k in range(s["steps"])], "steps": []})
        s.update(k=1 if n == 2 else 0)
        s.update({"in": [], "drafts": {}, "until": s["now"] + self._step_time(s)})

    def _kind(self, s) -> str:
        return "picture" if s["k"] % 2 else "words"

    def _step_time(self, s) -> float:
        return s["time"] + 30.0 if self._kind(s) == "picture" else WRITE_S

    def _mine(self, s, seat) -> Dict[str, Any]:
        return next(c for c in s["chains"][-s["n"]:] if c["by"][s["k"]] == seat)

    def _hand_in(self, s, seat, step, rng, now) -> List[Dict[str, Any]]:
        self._mine(s, seat)["steps"].append(step)
        s["in"] = s["in"] + [seat]
        if len(s["in"]) < s["n"]:
            return []
        s["k"] += 1
        s["in"], s["drafts"] = [], {}
        if s["k"] < s["steps"]:
            s["until"] = now + self._step_time(s)
            return [event("step", "Everything moves on one place: now it's drawn." if self._kind(s) == "picture" else "Everything moves on one place: now say what you see.")]
        if s["lap"] + 1 < s["laps"]:
            s["lap"] += 1
            self._lap(s, rng)
            return [event("step", "Two new sentences.")]
        s["over"] = True
        kept = sum(self._kept(c) for c in s["chains"])
        return [event("chain_end", "The chains are complete. Here's what became of the sentences.", None, 2, kept=kept)]

    @staticmethod
    def _kept(chain) -> bool:
        """Did anything of the first sentence reach the end?"""
        words = [x["text"] for x in chain["steps"] if x["kind"] == "words"]
        return len(words) > 1 and bool(set(meant(words[0])) & set(meant(words[-1])))

    def _play_chain(self, s, seat, what, action, rng, now):
        kind = self._kind(s)
        drawing = what in ("draw", "undo", "clear", "done")
        if seat in s["in"] or what not in ("draw", "undo", "clear", "done", "write") or drawing != (kind == "picture"):
            if s["k"] == 0 and not s["in"] and seat not in s["in"]:
                raise Illegal("Write a sentence to start with.")
            return []                                      # late from the step before
        if what == "write":
            text = clean_text(action.get("text"), 90)
            if len(tokens(text)) < 1 or len(text) < 3:
                raise Illegal("Write a few words.")
            out = [event("in", f"{{{seat}}} is done.", seat)]
            return out + self._hand_in(s, seat, {"kind": "words", "seat": seat, "text": text}, rng, now)
        cmds = self._drawn(s["drafts"].get(str(seat), []), what, action)
        s["drafts"][str(seat)] = cmds
        if what == "done" or action.get("hand") is True:
            if not cmds:
                raise Illegal("Draw something first.")
            out = [event("in", f"{{{seat}}} is done.", seat)]
            return out + self._hand_in(s, seat, {"kind": "picture", "seat": seat, "cmds": json.dumps(cmds, separators=(",", ":"))}, rng, now)
        return []

    def _time_up(self, s, rng, now):
        out, kind, k, lap = [event("time", "Time's up.")], self._kind(s), s["k"], s["lap"]
        for seat in [i for i in range(s["n"]) if i not in s["in"]]:
            step = ({"kind": "picture", "seat": seat, "cmds": json.dumps(s["drafts"].get(str(seat), []), separators=(",", ":"))} if kind == "picture"
                    else {"kind": "words", "seat": None if k == 0 else seat, "text": sentence(rng) if k == 0 else "no idea", "late": True})
            out += self._hand_in(s, seat, step, rng, now)
            if (s["k"], s["lap"]) != (k, lap) or s["over"]:
                break
        return out

    def over(self, s):
        if not s["over"]:
            return None
        if s["mode"] == "telephone":
            kept, n = sum(self._kept(c) for c in s["chains"]), len(s["chains"])
            return {"winners": [], "nobody": True, "why": (f"{kept} of the {n} sentences left a trace at the end" if kept else f"nothing was left of any of the {n} sentences"), "scores": {}}
        scores = {str(i): x for i, x in enumerate(s["score"])}
        if s["n"] == 2:
            got = sum(bool(x["solved"]) for x in s["past"])
            if 2 * got >= s["total"]:
                return {"winners": [0, 1], "why": f"{got} of {s['total']} drawings guessed as a pair", "scores": scores, "coop": True}
            return {"winners": [], "why": f"{'only ' + str(got) if got else 'none'} of the {s['total']} drawings guessed as a pair", "scores": scores, "coop": True}
        best = max(s["score"])
        return {"winners": [i for i, x in enumerate(s["score"]) if x == best and best], "why": f"{best} points" if best else "nobody guessed anything", "scores": scores}

    # ---- what a seat knows ----
    def view(self, s, seat):
        if s["mode"] == "telephone":
            return self._chain_view(s, seat)
        draws, over = seat is not None and seat == s["drawer"], s["over"]
        solved = seat is not None and any(x["seat"] == seat for x in s["solved"])
        known = s["word"] is not None and (over or s["phase"] == "reveal" or draws or solved)
        v = {"mode": "guess", "phase": s["phase"], "round": s["round"] + 1, "total": s["total"], "drawer": s["drawer"], "drawing": s["cmds"], "started": s["started"], "done": s["done"],
             "running": s["began"] is not None, "guesses": [{"seat": x["seat"], "text": x["text"]} for x in s["guesses"] if not x.get("hide") or seat in (x["seat"], s["drawer"]) or s["over"]], "close": [x["text"] for x in s["guesses"] if x["seat"] == seat and x["close"]],
             "solved": [{"seat": x["seat"], "points": x["points"]} for x in s["solved"]], "gave": s["gave"], "score": s["score"], "time": s["time"], "hints": s["hints"], "batch": s["batch"],
             "secs": max(0, round(s["until"] - s["now"])), "more": round(s["until"] - self.deadline(s), 3) if not over else 0,
             "new": seat is None or s["looked"].get(str(seat), -1) != s["stamp"], "category": None, "pattern": None, "word": s["word"] if known else None}
        if s["phase"] == "draw":
            if s["hints"] != "none" or draws:
                v["category"] = WORDS[s["word"]].category
            if s["hints"] == "letters":
                v["pattern"] = self._pattern(s)
        if s["phase"] == "choose" and draws:
            v["offers"] = [{"word": w, "category": WORDS[w].category, "level": WORDS[w].level, "bonus": BONUS[WORDS[w].level]} for w in s["offers"]]
        if s["phase"] == "reveal":
            v["drawer_points"] = s["mine"]
        if over:
            v["past"] = [{**x, "cmds": json.loads(x["cmds"])} for x in s["past"]]
        return v

    def _chain_view(self, s, seat):
        v = {"mode": "telephone", "phase": "over" if s["over"] else "step", "step": s["k"] + 1 - (s["n"] == 2), "steps": s["steps"] - (s["n"] == 2), "lap": s["lap"] + 1, "laps": s["laps"],
             "kind": self._kind(s), "in": s["in"], "time": s["time"], "secs": max(0, round(s["until"] - s["now"])), "more": 0, "task": None, "drawing": []}
        if s["over"]:
            v["chains"] = [{"kept": self._kept(c), "steps": [{**x, "cmds": json.loads(x["cmds"])} if x["kind"] == "picture" else x for x in c["steps"]]} for c in s["chains"]]
        elif seat is not None and seat not in s["in"]:
            before = self._mine(s, seat)["steps"][-1:]
            v["task"] = {"given": before[0]["text"] if before and before[0]["kind"] == "words" else None,
                         "picture": json.loads(before[0]["cmds"]) if before and before[0]["kind"] == "picture" else None}
            v["drawing"] = s["drafts"].get(str(seat), [])
        return v

    def secrets(self, s, seat):
        if s["over"]:
            return []
        if s["mode"] == "telephone":
            texts = [x["text"] for c in s["chains"] for x in c["steps"] if x["kind"] == "words" and x["seat"] == seat]
            if seat not in s["in"]:
                texts += [x["text"] for x in self._mine(s, seat)["steps"][-1:] if x["kind"] == "words"]
            return sorted({t for x in texts for t in tokens(x) if len(t) > 2 and t not in _STOP})
        if s["phase"] == "choose":
            return list(s["offers"]) if seat == s["drawer"] else []
        if s["phase"] != "draw":
            return []
        # also for somebody still guessing: her remark comes with her guess, and if that's right the others mustn't hear it
        w = WORDS[s["word"]]
        parts = [t for x in (w.word, *w.also) for t in tokens(x) if len(t) > 2 and t not in _STOP] if seat == s["drawer"] else []
        return list(dict.fromkeys([w.word, *w.also, *parts]))

    # ---- a sister's turn ----
    def brief(self, view, seat):
        if view["mode"] == "telephone":
            return self._chain_brief(view)
        left = f"About {view['secs']} of {view['time']} seconds left." if view["running"] else ""
        head = f"Drawing {view['round']} of {view['total']}. Your points: {view['score'][seat]}."
        wrong = ", ".join(dict.fromkeys(x["text"] for x in view["guesses"][-14:]))
        if view["phase"] == "choose":
            if "offers" not in view:
                return head + " Somebody else is picking a word."
            return head + " You draw next. Pick the word you can draw best with simple shapes:\n" + "\n".join(
                f"{i + 1}. {x['word']} ({LEVEL[x['level']]}{', ' + str(x['bonus']) + ' extra points' if x['bonus'] else ''})" for i, x in enumerate(view["offers"]))
        if view["phase"] != "draw":
            return head + (f" The word was {view['word']}." if view["word"] else "")
        if seat == view["drawer"]:
            sample = SAMPLES["ice cream" if view["word"] == "house" else "house"]
            out = [head, f"You're drawing: {view['word']} ({view['category']}). Only you know the word. {left}".strip(), SHEET, sample]
            if view["drawing"]:
                out.append("Your drawing so far (the picture shows it):\n" + "\n".join(as_text(c) for c in view["drawing"][-30:]))
                out.append(f"Wrong guesses, so that's what it looks like to them: {wrong}." if wrong else "Nobody has guessed anything wrong yet.")
                out.append("What you add is painted over what's there: at most five small, thin things that are really missing, and don't cover the drawing. Write done if it's recognizable, which it usually is by now. Only if it looks like nothing at all, write clear on the first line and draw it again, simpler.")
            else:
                out.append(CRAFT)
            return "\n".join(out)
        out = [head, "The picture is somebody's drawing of a secret word, drawn with simple shapes; it may not be finished. Look at the picture itself first, its shapes and colors, and forget what you thought before. Say what the whole thing is, not a part of it. " + left]
        if view["category"]:
            out.append(f"Category: {view['category']}.")
        if view["pattern"]:
            out.append(f"Letters: {spaced(view['pattern'])} ({' and '.join(str(sum(c != '-' for c in w)) for w in view['pattern'].split())} letters)."
                       + (" Your guess must fit the letters that are shown." if re.search("[a-z]", view["pattern"]) else ""))
        if wrong:
            out.append(f"Wrong guesses so far, it's none of these: {wrong}.")
        if view["close"]:
            out.append(f"Very close, only you know this: {', '.join(view['close'])}.")
        if not view["new"]:
            out.append("Nothing has been drawn since you last looked.")
        return "\n".join(out)

    def _chain_brief(self, view):
        t = view["task"]
        head = f"Telephone chain, step {view['step']} of {view['steps']}."
        if not t:
            return head + " You're done with this step; the others are still busy."
        if t["given"] is not None:
            return "\n".join([head, f"Draw this so that the next player can tell what it is: {t['given']}", "They see only your drawing, never the sentence.", SHEET,
                              SAMPLES["ice cream" if "house" in t["given"] else "house"], CRAFT])
        if t["picture"] is not None:
            return head + " The picture is another player's drawing of a sentence you don't know, made with simple shapes. Say in one short sentence what it shows. The next player gets only your words."
        return head + " Write a short sentence for the next player to draw: somebody doing something somewhere, odd but drawable with simple shapes, six to ten words. Nobody else sees it until the end."

    def how(self, view, seat):
        if view["mode"] == "telephone":
            return ("the drawing, one command per line, 8 to 25 lines" if view["kind"] == "picture" else "one short sentence, like: two bakers chasing a runaway loaf")
        if view["phase"] == "choose":
            return "the word you take, or its number"
        if seat == view["drawer"]:
            return "the drawing, one command per line, nothing else on a line" + ("; or done" if view["drawing"] else "")
        return "your one guess, one to three words, like: garden gnome. Or wait, if you can't tell yet"

    def read(self, text, view, seat):
        text = text.strip().strip("`").strip()
        bare = text.lower().strip(" .!\"'<>")
        if view["mode"] == "telephone" and view["kind"] == "words":
            line = next((x.strip(" \"'\u201c\u201d<>-") for x in text.splitlines() if tokens(x)), "")
            if not line:
                raise Illegal("Write one short sentence.")
            return {"type": "write", "text": " ".join(line.split())[:90]}
        if view["phase"] == "choose":
            offers = view.get("offers") or []
            for i, x in enumerate(offers):
                if re.search(rf"\b{re.escape(x['word'])}\b", bare):
                    return {"type": "choose", "word": i}
            m = re.search(r"\b([1-3])\b", bare)
            if not m or int(m.group(1)) > len(offers):
                raise Illegal(f"Pick one of these: {', '.join(x['word'] for x in offers)}.")
            return {"type": "choose", "word": int(m.group(1)) - 1}
        if view["mode"] == "telephone" or seat == view["drawer"]:
            cmds = parse(text)
            if cmds:
                a = {"type": "draw", "cmds": cmds}
                if view["drawing"] and re.match(r"\W*clear\b", bare):
                    a["clear"] = True
                if view["mode"] == "telephone" or re.search(r"(?:^|\n)\W*done\W*$", bare):
                    a["hand"] = True
                return a
            if view["drawing"] and re.match(r"\W*(done|undo|clear)\b", bare):
                return {"type": re.match(r"\W*(done|undo|clear)\b", bare).group(1)}
            raise Illegal("There's no drawing command in that. Write lines like: circle 50 30 12 fill yellow")
        if re.match(r"(?:wait|pass|not yet|no idea|-+$|\?+$)", bare):
            return {"type": "wait"}
        line = next((x for x in text.splitlines() if tokens(x)), "")
        quoted = re.search(r"[\"\u201c]([^\"\u201d]{2,40})[\"\u201d]", line)
        guess = tidy_guess(quoted.group(1) if quoted else re.split(r"[,;(]|\s-\s|\bor\b", line)[0])
        if not tokens(guess) or len(tokens(guess)) > 5 or len(guess) > 40:
            raise Illegal("Write only the thing itself, in one to three words.")
        return {"type": "guess", "text": guess}

    def pace(self, view, seat):
        if view["mode"] == "telephone":
            return 1.0
        if view["phase"] == "choose":
            return 0.0
        if seat == view["drawer"]:
            return 4.0 if not view["drawing"] else 12.0 if view["batch"] > 5 else 1.6      # a whole drawing at once is looked at before it's touched again
        return 7.0 if view["new"] else 9.0

    def picture(self, view, seat):
        if view["mode"] == "telephone":
            t = view["task"] or {}
            return png(t["picture"]) if t.get("picture") is not None else None
        return png(view["drawing"]) if view["phase"] == "draw" and view["drawing"] else None

    # ---- computer players: no eyes, only the view ----
    def _steps(self, word: str, level: str, turn: int) -> List[Cmd]:
        """The little drawing a computer player makes of this word, always the same in one round."""
        rng = random.Random(f"{word}:{turn}")
        cmds = RECIPE.get(word) or RECIPE[STAND_INS[WORDS[word].category]]
        return [moved(c, mirror=turn % 2 == 1, wobble={"easy": 1.0, "medium": 0.4}.get(level, 0.0), rng=rng) for c in cmds]

    def bot(self, view, seat, level, rng):
        if view["mode"] == "telephone":
            return self._chain_bot(view, level, rng)
        if view["phase"] == "choose":
            can = [i for i, x in enumerate(view["offers"]) if x["word"] in RECIPE] or [0]
            return {"type": "choose", "word": max(can, key=lambda i: view["offers"][i]["bonus"]) if level == "hard" else rng.choice(can)}
        if seat == view["drawer"]:
            steps = self._steps(view["word"], level, view["round"])
            left = [c for c in steps if c not in view["drawing"]]
            if view["drawing"] and (not left or not any(c in view["drawing"] for c in steps)):
                return {"type": "done"}                    # finished, or it took over somebody else's drawing
            k = {"easy": 1, "medium": 2}.get(level, 3)
            return {"type": "draw", "cmds": left[:k]}
        gone = 1 - view["secs"] / view["time"]
        fits = self.fitting(view, level)
        ready, eager = {"easy": (0.35, 0.45), "medium": (0.22, 0.6)}.get(level, (0.12, 0.85))
        if gone < ready or not fits or rng.random() > eager:
            return {"type": "wait"}
        return {"type": "guess", "text": rng.choice(fits)}

    # ---- a sister's game brain: drawings she has practised, and her eyes on what the word can still be ----
    def glance(self, view, seat):
        if view["mode"] != "guess" or view["phase"] != "draw" or seat == view["drawer"] or not view["drawing"]:
            return None
        can = self.fitting(view)
        if len(can) < 2:
            return None                                    # the letters say it all
        return png(view["drawing"]), ("The picture is somebody's drawing of one of these things, made with a few lines and shapes; it may not be finished:\n" + ", ".join(sorted(can))
                                      + "\nWhich ones does it look like most? Look at the whole shape first, then the details. Write the three best from the list, best first, separated by "
                                        "commas, and nothing else. If there's too little to see yet, write only: wait")

    def pro(self, view, seat, rng, seen=""):
        if view["mode"] == "telephone":
            given = (view["task"] or {}).get("given")
            said = meant(given or "")
            known = any(m and any(said[i:i + len(m)] == m for i in range(len(said))) for m in map(meant, RECIPE))
            return self._chain_bot(view, "hard", rng) if known else None      # the words are her own
        if view["phase"] == "choose":
            can = [i for i, x in enumerate(view["offers"]) if x["word"] in RECIPE]
            return {"type": "choose", "word": max(can, key=lambda i: view["offers"][i]["bonus"])} if can else None
        if seat == view["drawer"]:
            return self.bot(view, seat, "hard", rng) if view["word"] in RECIPE else None
        can = self.fitting(view)
        if len(can) == 1:
            return {"type": "guess", "text": can[0]}
        for x in re.split(r"[,\n;]+", seen.lower()):
            x = " ".join(tokens(x))
            for w in can:
                if x and x == " ".join(tokens(w)):
                    return {"type": "guess", "text": w}
        return {"type": "wait"}

    def fitting(self, view, level: str = "hard") -> List[str]:
        """The words a player without eyes could still think of. Easy has only a rough idea of the length, medium nearly knows it."""
        tried = {" ".join(meant(x["text"])) for x in view["guesses"]}
        out = []
        for w in WORDS.values():
            if view["category"] and w.category != view["category"] or " ".join(meant(w.word)) in tried:
                continue
            p = view["pattern"]
            if p and level == "hard" and not (len(p) == len(w.word) and all(b == a or b == "_" and a.isalpha() for a, b in zip(w.word, p))):
                continue
            if p and level != "hard" and not (abs(len(p) - len(w.word)) <= (1 if level == "medium" else 3) and all(c in w.word for c in p if c.isalpha())):
                continue
            out.append(w.word)
        return out

    def _chain_bot(self, view, level, rng):
        t = view["task"] or {}
        if t.get("given") is not None:
            said = meant(t["given"])
            found = [w for w in WORDS if (m := meant(w)) and any(said[i:i + len(m)] == m for i in range(len(said)))]
            found = sorted({RECIPE_FOR(w) for w in found}, key=lambda w: said.index(meant(w)[0]) if meant(w)[0] in said else 99)[:2] or [rng.choice(["clown", "ghost", "alien"])]
            wobble = {"easy": 1.0, "medium": 0.4}.get(level, 0.0)
            if len(found) == 1:
                cmds = [moved(c, wobble=wobble, rng=rng) for c in RECIPE[found[0]]]
            else:
                cmds = [moved(c, 0.56, 45 * i - 1, 16, wobble=wobble / 2, rng=rng) for i, w in enumerate(found) for c in RECIPE[w]]
            return {"type": "draw", "cmds": cmds[:MOST_AT_ONCE], "hand": True}
        if t.get("picture") is not None:
            return {"type": "write", "text": self._by_color(t["picture"], level, rng)}
        return {"type": "write", "text": sentence(rng)}

    @staticmethod
    def _by_color(cmds: List[Cmd], level: str, rng: random.Random) -> str:
        """What a drawing with these colors and shapes might be, for a player who can't look at it."""
        def tally(row):
            n: Dict[str, float] = {}
            for c in row:
                for key in (c["f"] or c["c"], {"stroke": "line"}.get(c["k"], c["k"])):
                    n[key] = n.get(key, 0) + 1 / max(1, len(row))
            return n
        seen = tally(cmds)
        far = {w: sum(abs(seen.get(k, 0) - v.get(k, 0)) for k in set(seen) | set(v)) for w, v in ((w, tally(r)) for w, r in RECIPE.items())}
        word = rng.choice(sorted(far, key=lambda w: (far[w], w))[:{"easy": 14, "medium": 5}.get(level, 1)])
        return ("an " if word[0] in "aeiou" else "a ") + word

    # ---- the rest ----
    def chance(self, view, seat, rng):
        if view["mode"] == "guess" and view["phase"] == "choose":
            return {"type": "choose", "word": rng.randrange(3)}
        return {"type": "wait"} if view["mode"] == "guess" and seat != view["drawer"] else None      # there's no blind drawing

    def heard(self, text, view, seat):
        said = " ".join(text.lower().split()).strip(" .!?")
        if view["mode"] == "telephone":
            return None
        if view["phase"] == "choose" and "offers" in view:
            m = re.fullmatch(r"(?:i(?:'ll| will) (?:take|draw|pick) |i'm taking |give me |take )?(?:the )?(?:(?:number|word|option) (one|two|three|1|2|3|to|too)|(first|second|third|last)(?: one| word)?)(?: please)?", said)
            if m:
                return {"type": "choose", "word": {"one": 0, "1": 0, "first": 0, "two": 1, "2": 1, "to": 1, "too": 1, "second": 1}.get(m.group(1) or m.group(2), 2)}
            return None
        if view["phase"] != "draw" or not view["started"]:
            return None
        if seat == view["drawer"]:
            m = re.fullmatch(r"(undo|clear)(?: (?:that|it|the (?:last (?:one|line|stroke)|sheet|canvas|drawing)))?(?: please)?", said)
            return {"type": m.group(1)} if m else None
        if any(x["seat"] == seat for x in view["solved"]) or seat in view["gave"]:
            return None
        if re.fullmatch(r"i give up on (?:this one|this drawing|it)", said):
            return {"type": "give_up"}
        guess = tidy_guess(said)
        known = any(is_it(guess, w) and len(meant(guess)) <= len(meant(w.word)) + 1 for w in WORDS.values())
        # people say a lot in a room: a bare word counts only when it's a thing nobody just says, the rest needs "is it a ..."
        sure = re.match(r"(?:(?:oh|um|maybe|ok|okay|wait)\W+)?(?:my guess is|i guess it's|i think it's|is it a|is it an)\b", said)
        framed = re.match(r"(?:(?:oh|um|maybe|ok|okay|wait)\W+)?(?:it's|that's|is that|is this|i guess|looks like|maybe) (?:a|an)\b", said)
        bare = guess == said and "".join(tokens(said)) in _LISTED and said not in _JUST_SAID
        if tokens(guess) and len(tokens(guess)) <= 3 and (sure and (known or said.startswith("my guess")) or known and (framed or bare)):
            return {"type": "guess", "text": guess}
        return None

    def feats(self, s, seat):
        if s["mode"] == "telephone":
            return ["Message received"] if any(c["steps"][0]["seat"] == seat and self._kept(c) for c in s["chains"]) else []
        out, mine = [], [x for x in s["past"] if x["by"] == seat]
        got = [y for x in s["past"] for y in x["solved"] if y["seat"] == seat]
        if any(y["secs"] <= 10 for y in got):
            out.append("At first glance")
        if len(got) >= 2 and len(got) == sum(x["by"] != seat for x in s["past"]):
            out.append("Eagle eye")
        if len(mine) > 1 and all(len(x["solved"]) == s["n"] - 1 for x in mine):
            out.append("Clear lines")
        if any(x["solved"] and WORDS[x["word"]].level == 2 for x in mine):
            out.append("The hard one")
        return out

    def false_claim(self, line, view, seat):
        if view["mode"] != "guess" or seat is None:
            return False
        if re.search(r"\bi(?:'ve| have)? (?:got|guessed|solved|knew) (?:it|that one)\b(?! (?:from|wrong|in|on|at|for))|^\W*got it\b(?!,? (?:thanks|thank|from))", line) and view["phase"] == "draw" and not any(x["seat"] == seat for x in view["solved"]):
            return True
        if re.search(r"\b(?:nobody|no one)(?:'s| has| have)? (?:got|guessed|gotten) (?:it|that)\b", line) and view["solved"]:
            return True
        if re.search(r"\b(?:everybody|everyone|you all|we all)(?:'s| has| have|'ve)? (?:got|guessed|gotten) (?:it|that)\b", line) and view["phase"] == "draw":
            return True                                    # the round ends with the last one
        m = re.search(r"\bi(?:'ve got| have| got| am at|'m at) (\d+) points?\b", line)
        return bool(m) and int(m.group(1)) != view["score"][seat]


def RECIPE_FOR(word: str) -> str:
    return word if word in RECIPE else STAND_INS[WORDS[word].category]


def spaced(pattern: str) -> str:
    """"_a_ ____" -> "_ a _ / _ _ _ _"."""
    return " / ".join(" ".join(w) for w in pattern.split(" "))


assert set(STAND_INS) == set(LISTS)
GAME = Drawing()
