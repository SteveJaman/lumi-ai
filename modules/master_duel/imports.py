"""
Deck lists you paste or load: YDK files and the usual plain-text shapes. Nothing is downloaded.
"""

from __future__ import annotations

import re

MAX_DECK_LINES = 120

_SECTION = re.compile(r"(main|extra|side)(?: ?deck)?(?: ?\(\d+[^)]*\)| ?[-:]? ?\d+(?: cards)?)?", re.I)
# Headings inside the Main Deck that some exports add. No card has such a name.
_KIND = re.compile(r"(?:monster|spell|trap)s?(?: cards?)?(?: ?\(\d+\)| ?[-:]? ?\d+)?", re.I)
_BEFORE = re.compile(r"(?:(\d) ?[x×]?|[x×] ?(\d)) +(.+)", re.I)     # "3 Name", "3x Name", "x3 Name"
_AFTER = re.compile(r"(.+?) +(?:[x×] ?(\d)|\([x×] ?(\d)\))", re.I)     # "Name x3", "Name (x3)"
_PASSWORD = re.compile(r"\d{5,10}")


def _count(line: str, find) -> tuple:
    """(copies, name, card id or None). The whole line is tried first: some names start with a number."""
    if cid := find(line):
        return 1, line, cid
    if m := _BEFORE.fullmatch(line):
        n, name = int(m[1] or m[2]), m[3]
    elif m := _AFTER.fullmatch(line):
        n, name = int(m[2] or m[3]), m[1]
    else:
        n, name = 1, line
    return n, name, find(name)


def parse(text: str, find, by_password) -> list:
    """[(copies, card id or name as written, known, listed under Extra Deck)], side deck left out.
    find(name) gives a card id or None; by_password(numbers) gives {number: card id}."""
    raw = str(text or "").lstrip("\ufeff").splitlines()
    if len(raw) > MAX_DECK_LINES:
        raise ValueError(f"That list has more than {MAX_DECK_LINES} lines.")
    lines = [" ".join(line.split())[:100] for line in raw]
    if any(re.match(r"(?:https?://|www\.)", line, re.I) for line in lines):
        raise ValueError("Links are not opened. Paste the card list itself, or load a .ydk file.")
    ydk = any(_PASSWORD.fullmatch(line) for line in lines)
    out, side, under_extra = [], False, False
    for line in lines:
        head = line.strip("#!:=-*[] ")
        if m := _SECTION.fullmatch(head):
            side, under_extra = m[1].casefold() == "side", m[1].casefold() == "extra"
            continue
        if not line or side or line.startswith(("#", "//")) or (not ydk and _KIND.fullmatch(head)):
            continue
        if ydk:
            if not _PASSWORD.fullmatch(line):
                raise ValueError("That is not a YDK list: a line is neither a card number nor a heading.")
            out.append((1, int(line), None, under_extra))
            continue
        line = re.sub(r"^[-*•] +", "", line)
        n, name, cid = _count(line, find)
        out.append((n, cid or name, cid is not None, under_extra))
    if ydk:
        found = by_password({number for _, number, _, _ in out})
        if not found:
            raise ValueError("No card number is known. YDK files need the local card database "
                             "(scripts/future_sight_import.py).")
        out = [(n, found.get(number) or f"password {number}", number in found, extra)
               for n, number, _, extra in out]
    if not any(n for n, *_ in out):
        raise ValueError("No cards found in that list.")
    return out
