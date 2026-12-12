"""Chat stickers: the Lumi sticker set shared by the web chat and the server.

A sticker rides along with a message, the way Discord and iMessage do it: it waits
in the composer and goes out with your words when you press Send. It is stored as an
ordinary user message whose text ends with a line saying which sticker it was (so the
model, the Island and logs read it as plain words), plus a ``sticker`` field the web
chat draws as the picture. The images live in
``web/stickers/<name>.webp``; ``web/app.js`` keeps the same list.
"""

from __future__ import annotations

# name -> words used in the message text. Keep in step with STICKERS in web/app.js.
STICKERS: dict[str, str] = {
    "happy": "happy",
    "laughing": "laughing",
    "smug": "smug",
    "curious": "curious",
    "thinking": "thinking",
    "annoyed": "annoyed",
    "sleepy": "sleepy",
    "flustered": "flustered",
    "wave": "waving",
    "lost": "confused",
    "brb": "be-right-back",
    "yes-or-no": "yes-or-no",
}


def clean_sticker(value) -> str | None:
    """The sticker name if ``value`` is one of the set, else None."""
    if not isinstance(value, str):
        return None
    name = value.strip().lower()
    return name if name in STICKERS else None


def sticker_text(name: str) -> str:
    """The message text stored for a sticker, e.g. ``*sends a happy Lumi sticker*``."""
    return f"*sends a {STICKERS[name]} Lumi sticker*"


def message_with_sticker(text: str, name: str) -> str:
    """A message's words with its sticker after them, the way it's stored and read."""
    text = (text or "").strip()
    return f"{text}\n{sticker_text(name)}" if text else sticker_text(name)
