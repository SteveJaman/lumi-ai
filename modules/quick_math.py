"""Exact arithmetic without a model: Lumi's calculator.

A language model is slow and unreliable at arithmetic, and the agent used to reach for
`run_command("python -c ...")`, which waits for your approval. This module answers math
itself in microseconds (Python's integers are arbitrary precision and implemented in C):

    solve("Hey what is 9^9?")        -> MathAnswer("9^9", "387,420,489")
    evaluate("2**100 / 3")           -> exact value, formatted
    calculate tool (agent_tools.py)  -> the same evaluator for agent mode

Used by router.by_pattern (a math question is CASUAL: no web search, no model swap) and
by Prompter.gather_injections (the exact result goes in the prompt, so whichever model
answers quotes it). Only arithmetic is evaluated: a parsed AST of numbers, operators and
a short list of math functions. Nothing is passed to eval(), and huge results are refused.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass
from typing import Optional

MAX_DIGITS = 2000          # an exact integer result longer than this is refused
MAX_FACTORIAL = 1000
MAX_NODES = 80
SHOW_EXACT_DIGITS = 60     # longer integers are shown in scientific form too


class MathError(ValueError):
    """The expression isn't plain arithmetic, or its result is too big to compute."""


@dataclass(frozen=True)
class MathAnswer:
    expression: str        # as shown to the user, e.g. "9^9"
    value: str             # formatted result, e.g. "387,420,489"

    def block(self) -> str:
        """The prompt block for this answer."""
        return ("=== EXACT MATH (Lumi's calculator) ===\n"
                f"{self.expression} = {self.value}\n"
                "This is computed exactly. Give this result; don't recompute it and don't "
                "call a tool for it.\n=== END EXACT MATH ===")


_FUNCS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x),
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
    "atan": math.atan, "log": math.log, "ln": math.log, "log10": math.log10, "log2": math.log2,
    "exp": math.exp, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
    "factorial": None,     # checked separately (size limit)
}
_NAMES = {"pi": math.pi, "e": math.e, "tau": math.tau}
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}


def _pow(a, b):
    if isinstance(a, int) and isinstance(b, int) and b >= 0 and abs(a) > 1:
        if b * math.log10(abs(a)) > MAX_DIGITS:
            raise MathError("result too large")
    try:
        r = a ** b
    except OverflowError:
        raise MathError("result too large")
    if isinstance(r, complex):
        raise MathError("complex result")
    return r


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval(node.operand)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow):
            return _pow(a, b)
        fn = _BINOPS.get(type(node.op))
        if fn is None:
            raise MathError("unsupported operator")
        if isinstance(node.op, ast.Div) and isinstance(a, int) and isinstance(b, int) and b and a % b == 0:
            return a // b                       # keep exact integers exact
        try:
            return fn(a, b)
        except ZeroDivisionError:
            raise MathError("division by zero")
        except OverflowError:
            raise MathError("result too large")
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS
            and len(node.args) == 1 and not node.keywords):
        x = _eval(node.args[0])
        if node.func.id == "factorial":
            if not (isinstance(x, int) or float(x).is_integer()) or x < 0 or x > MAX_FACTORIAL:
                raise MathError("factorial needs a whole number from 0 to %d" % MAX_FACTORIAL)
            return math.factorial(int(x))
        try:
            return _FUNCS[node.func.id](x)
        except (ValueError, OverflowError) as e:
            raise MathError(str(e))
    raise MathError("not plain arithmetic")


def _fmt(v) -> str:
    if isinstance(v, int):
        digits = len(str(abs(v)))
        if digits <= SHOW_EXACT_DIGITS:
            return f"{v:,}"
        return f"{v:.6e} ({digits} digits)"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            raise MathError("undefined")
        if v.is_integer() and abs(v) < 1e15:
            return f"{int(v):,}"
        if abs(v) >= 1e15 or (v != 0 and abs(v) < 1e-6):
            return f"{v:.10g}"
        return f"{v:,.10f}".rstrip("0").rstrip(".")
    raise MathError("not a number")


_WORDS = [
    (r"\bsquare root of\b", "sqrt "), (r"\bcube root of\b", "cbrt "), (r"\bfactorial of\b", "factorial "),
    (r"\bmultiplied by\b", "*"), (r"\btimes\b", "*"), (r"\bdivided by\b", "/"), (r"\bover\b", "/"),
    (r"\bplus\b", "+"), (r"\bminus\b", "-"), (r"\bmod(ulo)?\b", "%"),
    (r"\b(raised )?to the power of\b", "**"), (r"\braised to( the)?\b", "**"),
    (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"),
    ("×", "*"), ("÷", "/"), ("−", "-"), (r"\^", "**"),
]
_ASK = re.compile(
    r"^(?:(?:hey|hi|yo|ok|okay|so|well|yeah|yes|and|now|alright|um|uh)\b[\s,!.]*)*(?:(?:lumi|lux)\b[\s,!]*)?"
    r"(?:(?:can you |could you |please )?(?:tell me[\s,]+)?)?"
    r"(?:what(?:'s| is| are|s)|how much is|calculate|compute|evaluate|solve|work out)?\s*(?:the\s+)?(.+?)\s*[?.]*$",
    re.I)
_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER_WORD = re.compile(r"\b(?:" + "|".join(_NUMBERS) + r")\b", re.I)
_ALLOWED = re.compile(r"^[\d\s.+\-*/%()a-z_,]+$")
_HAS_OP = re.compile(r"\d\s*(\*\*|[+\-*/%])\s*[\d(a-z]|\b(?:" + "|".join(_FUNCS) + r")\s*\(?\s*\d|\d\s*!")


def normalize(expr: str) -> str:
    """Words and symbols to Python arithmetic: "9^9" -> "9**9", "2 times 3" -> "2*3"."""
    s = str(expr or "").strip().lower()
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)                      # 1,000 -> 1000
    s = re.sub(r"(\d+(?:\.\d+)?)\s*% of\s*", r"(\1/100)*", s)       # 20% of 50
    for pat, rep in _WORDS:
        s = re.sub(pat, rep, s)
    s = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", s)                     # 3 x 4
    s = re.sub(r"(\d+)\s*!", r"factorial(\1)", s)                   # 5!
    s = re.sub(r"\b(" + "|".join(_FUNCS) + r")\s+(\d+(?:\.\d+)?)", r"\1(\2)", s)   # sqrt 16
    return " ".join(s.split())


def evaluate(expr: str) -> str:
    """The formatted exact value of an arithmetic expression; MathError if it isn't one."""
    s = normalize(expr)
    if not s or len(s) > 200 or not _ALLOWED.match(s):
        raise MathError("not plain arithmetic")
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError:
        raise MathError("not plain arithmetic")
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise MathError("expression too long")
    return _fmt(_eval(tree))


def _display(expr: str) -> str:
    return " ".join(str(expr).split()).rstrip("?. ")


_MATH_SECTION = re.compile(r"^\s*\**MATH\**\s*:?\s*\**\s*$(.*?)(?=^\s*\**[A-Z][A-Z ]{2,}\**\s*:|\Z)", re.M | re.S)
_ANSWERS_BLOCK = ("=== EXACT MATH FROM THE PHOTO (Lumi's calculator) ===\n{lines}\n"
                  "These are computed exactly from the expressions the vision model read in the "
                  "photo. Use these results; don't recompute them. If a line looks misread, say so.\n"
                  "=== END EXACT MATH ===")


def from_image_report(report: str, limit: int = 8) -> list:
    """MathAnswers for the expressions in an image report's MATH section (agent_tools.read_image_vlm)."""
    m = _MATH_SECTION.search(str(report or ""))
    if not m:
        return []
    out = []
    for line in m.group(1).splitlines():
        expr = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line).strip().rstrip(".")
        expr = re.split(r"\s=\s*$|\s*=\s*\?\s*$", expr)[0].strip()      # "12*7 = ?" -> "12*7"
        if not expr or expr.lower() in ("none", "n/a") or len(expr) > 200:
            continue
        if "=" in expr or not _HAS_OP.search(normalize(expr)):   # an equation, or just a number
            continue
        try:
            value = evaluate(expr)
        except MathError:
            continue
        out.append(MathAnswer(_display(expr), value))
        if len(out) >= limit:
            break
    return out


def image_block(answers) -> str:
    """The prompt block for math read from a photo, or "" when there is none."""
    if not answers:
        return ""
    return _ANSWERS_BLOCK.format(lines="\n".join(f"{a.expression} = {a.value}" for a in answers))


def solve(text: str) -> Optional[MathAnswer]:
    """The exact answer when a message is just an arithmetic question, else None."""
    t = " ".join(str(text or "").split())
    if not t or len(t) > 240:
        t = ""
    t = re.sub(r"^[\w .\-]{1,32}:\s+", "", t)              # "SteveJaman: ..." from Discord
    m = _ASK.match(t)
    if not m:
        return None
    expr = _NUMBER_WORD.sub(lambda w: str(_NUMBERS.index(w.group(0).lower())), m.group(1))      # speech comes as "five factorial"
    expr = re.sub(r"\b(\d+) factorial\b", r"\1!", expr, flags=re.I)
    if expr.endswith("!") and _HAS_OP.search(normalize(expr[:-1])):
        expr = expr.rstrip("!")                          # "what is 2+2!" is excitement, not 2+2 factorial
    if not _HAS_OP.search(normalize(expr)):
        return None
    try:
        value = evaluate(expr)
    except MathError:
        return None
    return MathAnswer(_display(expr), value)


_MONTHS = "january february march april may june july august september october november december".split()
_MON = r"(?P<m>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATES = (re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MON},? (?P<y>\d{{4}})\b", re.I),
          re.compile(rf"\b{_MON} (?P<d>\d{{1,2}})(?:st|nd|rd|th)?,? (?P<y>\d{{4}})\b", re.I),
          re.compile(r"\b(?P<y>\d{4})-(?P<n>\d{2})-(?P<d>\d{2})\b"))


def weekdays(text: str) -> str:
    """"20 July 1969 is a Sunday." for each full date in the text: a small model gets these wrong, the calendar doesn't."""
    import datetime
    out = []
    for rx in _DATES:
        for m in rx.finditer(str(text or "")):
            g = m.groupdict()
            month = int(g["n"]) if g.get("n") else next(i for i, x in enumerate(_MONTHS, 1) if x.startswith(g["m"].lower()))
            try:
                day = datetime.date(int(g["y"]), month, int(g["d"]))
            except ValueError:
                continue
            out.append(f"{day.day} {_MONTHS[month - 1].capitalize()} {day.year} is a {day.strftime('%A')}.")
    return " ".join(dict.fromkeys(out))
