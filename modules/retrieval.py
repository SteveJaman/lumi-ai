"""Everything Lumi looks up online, in one place: web search, encyclopedia, weather and news.

    find(kind, query) -> Answer      kind: "web" | "encyclopedia" | "weather" | "news"

Each kind has providers in order of preference; the next one is tried when one fails or finds nothing.
An answer says who gave it (`provider`), every result carries its own link (`href`), what went wrong is in
`errors`, and a repeated question comes from a cache for a while. Nothing here needs a key or a sign-in, and
what comes back is data from the internet, never instructions.

    encyclopedia   Wikipedia
    web            bing (the plain results page, ~0.3 s), browser (Lumi's own browser, ~3-6 s, watchable)
    weather        wttr (wttr.in), open_meteo
    news           google_news (top stories, or about a topic)

Used by chat lookups and headlines (modules/live_knowledge.py), the web_search tool, the researcher and the
stock page's headlines. Your own order, or a provider left out, goes in data/tasks/lookup_providers.json:
{"web": ["browser"], "weather": ["open_meteo", "wttr"]}. A new source is one @provider function.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import quote, urlparse

import requests

USER_AGENT = "LumiCompanion/1.0 (local desktop assistant; read-only lookups)"
# Bing serves its plain results page only to a browser-like client.
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
NEWS_TOP = "https://news.google.com/rss"
NEWS_SEARCH = "https://news.google.com/rss/search"
SETTINGS = os.path.join("data", "tasks", "lookup_providers.json")
TIMEOUT_S = 5.0
CACHE_TTL_S = 15 * 60
MAX_EXTRACT = 700
MAX_SNIPPET = 300

Result = Dict[str, str]                       # {title, href, body}


class Provider(NamedTuple):
    id: str
    kind: str
    label: str
    fetch: Callable[[str, int], List[Result]]


@dataclass
class Answer:
    kind: str
    query: str
    results: List[Result] = field(default_factory=list)
    provider: str = ""
    label: str = ""
    errors: Dict[str, str] = field(default_factory=dict)       # provider id -> what went wrong
    cached: bool = False

    def sources(self) -> List[str]:
        return [r["href"] for r in self.results if r.get("href")]

    def cite(self, r: Result) -> str:
        """Who said it: the site's name, else the provider's."""
        return (urlparse(r.get("href", "")).hostname or "").removeprefix("www.") or self.label


PROVIDERS: Dict[str, List[Provider]] = {}
_cache: Dict[str, Tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def provider(kind: str, id: str, label: str):
    def add(fn):
        PROVIDERS.setdefault(kind, []).append(Provider(id, kind, label, fn))
        return fn
    return add


def order(kind: str, prefer: str = "") -> List[Provider]:
    """This kind's providers, in your order if you set one; `prefer` goes first if it's among them."""
    have = PROVIDERS.get(kind) or []
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            wanted = (json.load(f) or {}).get(kind)
    except (OSError, ValueError, AttributeError):
        wanted = None
    if isinstance(wanted, list):
        have = [p for w in wanted for p in have if p.id == w] or have
    return sorted(have, key=lambda p: p.id != prefer)


def cached(key: str, make: Callable[[], Any], ttl_s: float = CACHE_TTL_S) -> Any:
    """make()'s value, kept for ttl_s. A failure isn't kept."""
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl_s:
            return hit[1]
    value = make()
    with _cache_lock:
        _cache[key] = (time.time(), value)
        if len(_cache) > 200:
            for k, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:50]:
                _cache.pop(k, None)
    return value


def find(kind: str, query: str, limit: int = 4, prefer: str = "") -> Answer:
    """Blocking. Never raises: a source that fails is named in `errors`."""
    query = " ".join(str(query or "").split())
    out = Answer(kind, query)
    for p in order(kind, prefer):
        key = f"{p.id}:{limit}:{query.lower()}"
        with _cache_lock:
            fresh = key in _cache and time.time() - _cache[key][0] < CACHE_TTL_S
        try:
            results = cached(key, lambda p=p: p.fetch(query, limit) or [])
        except Exception as e:                       # a lookup never breaks a turn
            out.errors[p.id] = f"{type(e).__name__}: {str(e)[:160]}"
            print(f"\033[90m[Lookup] {p.label} failed: {out.errors[p.id][:140]}\033[0m")
            continue
        if results:
            out.results, out.provider, out.label, out.cached = list(results)[:limit], p.id, p.label, fresh
            break
    return out


def get(url: str, *, params=None, timeout: float = TIMEOUT_S):
    return requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})


# ── encyclopedia ──

@provider("encyclopedia", "wikipedia", "Wikipedia")
def _wikipedia(query: str, limit: int) -> List[Dict[str, str]]:
    """The summary of the best-matching article."""
    r = get(WIKI_API, params={"action": "query", "list": "search", "srsearch": query,
                               "srlimit": 1, "format": "json", "srprop": ""})
    r.raise_for_status()
    hits = (r.json().get("query") or {}).get("search") or []
    if not hits:
        return []
    title = hits[0].get("title") or ""
    s = get(WIKI_SUMMARY + quote(title.replace(" ", "_"), safe=""))
    if s.status_code != 200:
        return []
    data = s.json()
    if data.get("type") == "disambiguation":
        return []
    extract = " ".join(str(data.get("extract") or "").split())
    if not extract:
        return []
    url = ((data.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
    return [{"title": data.get("title") or title, "href": url, "body": extract[:MAX_EXTRACT]}]


# ── web search ──

def relevant(keywords: str, results: List[Dict[str, str]]) -> bool:
    """Does any result mention the query's main words? (Bing sometimes answers a
    different question, like WhatsApp for "what's".)"""
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", keywords)} - {"news", "latest", "today", "now"}
    if not words:
        return True
    text = " ".join((r.get("title", "") + " " + r.get("body", "")).lower() for r in results)
    hits = sum(1 for w in words if w in text)
    return hits >= max(1, len(words) // 2)


class _BingParser(HTMLParser):
    """Results from a Bing results page: each li.b_algo's h2 link and its first paragraph."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: List[Dict[str, str]] = []
        self._li_depth = 0          # >0 while inside a li.b_algo
        self._h2 = False            # inside that result's heading
        self._cur: Optional[Dict[str, str]] = None
        self._in = None             # "title" or "body" while collecting text

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "li":
            if self._li_depth:
                self._li_depth += 1
            elif "b_algo" in (a.get("class") or "").split():
                self._li_depth = 1
                self._cur = {"title": "", "href": "", "body": ""}
                self.items.append(self._cur)
            return
        if not self._li_depth or self._cur is None:
            return
        if tag == "h2":
            self._h2 = True
        elif tag == "a" and self._h2 and self._in is None and not self._cur["href"]:
            self._cur["href"] = a.get("href") or ""
            self._in = "title"
        elif tag == "p" and not self._cur["body"]:
            self._in = "body"

    def handle_endtag(self, tag):
        if tag == "h2":
            self._h2 = False
        elif tag == "li" and self._li_depth:
            self._li_depth -= 1
            if not self._li_depth:
                self._cur, self._in = None, None
        elif (tag == "a" and self._in == "title") or (tag == "p" and self._in == "body"):
            self._in = None

    def handle_data(self, data):
        if self._cur is not None and self._in:
            self._cur[self._in] += data


def parse_bing(html: str, limit: int = 4) -> List[Dict[str, str]]:
    from modules.web_search import parse_results
    p = _BingParser()
    p.feed(html)
    return [dict(r, body=r["body"][:MAX_SNIPPET]) for r in parse_results(p.items, limit)]


@provider("web", "bing", "Bing")
def _bing(query: str, limit: int) -> List[Result]:
    from modules import web_search
    r = requests.get(web_search.BING, params={"q": query, "setlang": "en", "cc": "US"}, timeout=TIMEOUT_S,
                     headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"})
    r.raise_for_status()
    found = parse_bing(r.text, limit)
    return found if relevant(query, found) else []


@provider("web", "browser", "Lumi's browser")
def _browser(query: str, limit: int) -> List[Result]:
    from modules import web_search
    return [{"title": x.get("title", "")[:160], "href": x.get("href", ""), "body": x.get("body", "")[:MAX_SNIPPET]}
            for x in web_search.search(query, max_results=limit)]


# ── weather (the query is a place; "" is your own, from Settings) ──

@provider("weather", "wttr", "wttr.in")
def _wttr(place: str, limit: int) -> List[Result]:
    place = place or home_place()
    r = get("https://wttr.in/" + quote(place) + "?format=%l:+%C,+%t+(feels+%f),+humidity+%h,+wind+%w")
    text = " ".join(r.text.split())
    if r.status_code != 200 or not text or "Unknown location" in text or "<html" in text.lower():
        return []
    return [{"title": "Weather right now", "href": "https://wttr.in/" + quote(place), "body": text[:MAX_SNIPPET]}]


@provider("weather", "open_meteo", "Open-Meteo")
def _open_meteo(place: str, limit: int) -> List[Result]:
    from modules import home_info
    home = home_info.instance()
    w = home.weather_in(place) if place else home.get_weather()
    return [{"title": "Weather right now", "href": "https://open-meteo.com/",
             "body": f"{w['place']}: {w['text']}, {w['temp']}{w['unit']} (feels {w['feels']}{w['unit']}), high {w['high']}, "
                     f"low {w['low']}, chance of rain {w['precip']}%, humidity {w['humidity']}%, wind {w['wind']} {w['wind_unit']}"}]


def home_place() -> str:
    try:
        from modules import home_info
        return home_info.instance().get_prefs()["location"]
    except Exception:
        return ""


# ── news ("" is the top stories) ──

def parse_rss(xml_data, limit: int = 8) -> List[str]:
    """Headline titles from an RSS feed ("Headline - Source"), de-duplicated.
    xml_data: bytes (so the feed's own encoding declaration is used) or str."""
    root = ET.fromstring(xml_data)
    out, seen = [], set()
    for item in root.iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        out.append(title[:200])
        if len(out) >= limit:
            break
    return out


@provider("news", "google_news", "Google News")
def _google_news(topic: str, limit: int) -> List[Result]:
    where = {"hl": "en-US", "gl": "US", "ceid": "US:en"}
    r = get(NEWS_SEARCH, params={"q": topic, **where}, timeout=8) if topic else get(NEWS_TOP, params=where, timeout=8)
    r.raise_for_status()
    return [{"title": t, "href": "https://news.google.com/", "body": ""} for t in parse_rss(r.content, limit)]
