"""
Card facts and pictures from the YGOPRODeck API v7, one card at a time and only when a card is shown.

Kept in data/master_duel/cards/ (never committed): the card's facts and the pictures that were looked at. Pictures
are served from that folder, never hotlinked. Requests are spaced well under the API's limit of 20 a second.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .guides import _clean, _write, name_key

API = "https://db.ygoprodeck.com/api/v7/cardinfo.php"
IMAGE_HOST = "images.ygoprodeck.com"
SOURCE = "ygoprodeck.com"
AGENT = "card-importer/1.0"
DIR = Path(__file__).resolve().parents[2] / "data" / "master_duel" / "cards"
SIZES = {"small": "image_url_small", "full": "image_url", "art": "image_url_cropped"}
TIMEOUT_S = 12
MAX_REPLY = 3 * 1024 * 1024
MAX_CARDS = 1500
MAX_IMAGES = 800
GAP_S = 0.1                 # at most 10 requests a second
MISSING_S = 7 * 86400       # an unknown name is asked about again after this
RETRY_S = 60                # and a failed request after this

_pace = threading.Lock()
_last = 0.0
_locks = [threading.Lock() for _ in range(16)]     # one download for the same card at a time
_failed: dict = {}


def _download(url: str) -> bytes:
    """One paced request, tried twice when the network fails. A refusal is not repeated."""
    global _last
    for attempt in (1, 2):
        with _pace:
            time.sleep(max(0.0, _last + GAP_S - time.monotonic()))
            _last = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as reply:
                if urllib.parse.urlparse(reply.geturl()).hostname not in (IMAGE_HOST, "db.ygoprodeck.com"):
                    raise ValueError("The card site sent us somewhere else.")
                body = reply.read(MAX_REPLY + 1)
            if len(body) > MAX_REPLY:
                raise ValueError("The reply is too large.")
            return body
        except urllib.error.HTTPError:
            raise
        except OSError:
            if attempt == 2:
                raise


def _ask(params: dict) -> list:
    """The cards the API has for this query; [] when it knows none (it says so with HTTP 400)."""
    try:
        body = _download(f"{API}?{urllib.parse.urlencode(params)}")
    except urllib.error.HTTPError as error:
        if error.code in (400, 404):
            return []
        raise
    rows = json.loads(body).get("data")
    return rows if isinstance(rows, list) else []


def _find(name: str):
    """The one card with this name, by its exact name or else the same letters and digits. Never a near guess."""
    rows = _ask({"name": name}) or _ask({"fname": name})
    same = [r for r in rows if isinstance(r, dict) and name_key(r.get("name")) == name_key(name)]
    return same[0] if same else None


def _number(value):
    return value if isinstance(value, int) else None


def _record(name: str, row: dict) -> dict:
    kind = _clean(row.get("type"), 60)
    images = (row.get("card_images") or [{}])[0]            # the first artwork; alternates are not listed
    level = _number(row.get("level"))
    text = str(row.get("desc") or "").replace("\r", "")
    return {
        "found": True, "name": _clean(row.get("name")) or name, "passcode": _number(row.get("id")),
        "type": kind, "race": _clean(row.get("race"), 40), "attribute": _clean(row.get("attribute"), 10),
        "level": None if "XYZ" in kind else level, "rank": level if "XYZ" in kind else None,
        "link": _number(row.get("linkval")), "scale": _number(row.get("scale")),
        "atk": _number(row.get("atk")), "def": _number(row.get("def")),
        "text": "".join(c for c in text if c.isprintable() or c == "\n")[:2000],
        "page": _clean(row.get("ygoprodeck_url"), 200),
        "images": {size: str(images.get(key) or "") for size, key in SIZES.items()},
    }


def _path(card_id: str) -> Path:
    return Path(DIR) / f"{card_id[:100]}.json"


def cached(card_id: str):
    """The saved facts of a card, or None. No network."""
    if not card_id or name_key(card_id) != card_id:
        return None
    try:
        record = json.loads(_path(card_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    if not record.get("found") and time.time() - record.get("asked", 0) > MISSING_S:
        return None
    return record


def _prune(folder: Path, pattern: str, limit: int) -> None:
    files = list(folder.glob(pattern))
    if len(files) > limit:
        for path in sorted(files, key=lambda p: p.stat().st_mtime)[:len(files) - limit]:
            path.unlink(missing_ok=True)


def _held_back(key: str) -> None:
    if time.time() - _failed.get(key, 0) < RETRY_S:
        raise ValueError("The card site could not be reached just now.")


def _failure(key: str, error: Exception):
    if len(_failed) > 500:
        _failed.clear()
    _failed[key] = time.time()
    return ValueError(f"The card site could not be reached ({type(error).__name__}).")


def lookup(name: str) -> dict:
    """The facts of the card with this name, saved or fetched now. {found: False} for a name the site doesn't
    know; ValueError when it can't be asked."""
    card_id = name_key(name)
    if not card_id:
        return {"found": False, "name": name}
    with _locks[hash(card_id) % len(_locks)]:
        if record := cached(card_id):
            return record
        _held_back(card_id)
        try:
            row = _find(name)
            record = _record(name, row) if row else {"found": False, "name": name, "asked": time.time()}
        except Exception as error:          # the network, or a reply in a shape we don't know
            raise _failure(card_id, error) from error
        _write(_path(card_id), record)
        _prune(Path(DIR), "*.json", MAX_CARDS)
        return record


def _image_kind(body: bytes) -> str:
    if body.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return "image/png" if body.startswith(b"\x89PNG\r\n") else ""


def image(name: str, size: str = "small"):
    """(bytes, content type) of a card's picture, from the folder or fetched now; None when there is none."""
    if size not in SIZES:
        raise ValueError("Choose small, full or art.")
    record = lookup(name)
    url = record.get("images", {}).get(size, "") if record.get("found") else ""
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname != IMAGE_HOST or not record.get("passcode"):
        return None
    path = Path(DIR) / "img" / f"{int(record['passcode'])}-{size}.jpg"
    with _locks[hash(path.name) % len(_locks)]:
        try:
            body = path.read_bytes()
        except OSError:
            _held_back(path.name)
            try:
                body = _download(url)
            except Exception as error:
                raise _failure(path.name, error) from error
            if not _image_kind(body):
                return None
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
            tmp.write_bytes(body)
            os.replace(tmp, path)
            _prune(path.parent, "*.jpg", MAX_IMAGES)
        kind = _image_kind(body)
        return (body, kind) if kind else None
