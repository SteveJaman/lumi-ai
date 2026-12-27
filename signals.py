import os
import json
import queue
import time
import requests
from constants import LLM_ENDPOINT, MODEL_NAME, DATA_ROOT
from modules.log_hub import emit as hub_emit


# Flags whose changes are pushed to listeners (the HITL server forwards
# them to the Island as lumi_status, so it never has to poll). AI_tool is the
# name of the tool running right now ("" when none).
_WATCHED_FLAGS = ("AI_thinking", "AI_speaking", "AI_tool", "duo_thinking")


# A safety net: the turn paths keep history at SUMMARIZE_AT entries, but some writers (Duo
# lines, uploads, events) append without trimming. Past this many, the oldest are dropped.
HISTORY_HARD_CAP = 200

# v1.0.1: the model sees the last HISTORY_WINDOW messages (was 10), at most WINDOW_CHARS of
# them (the oldest left out first, so long pastes can't push the system prompt out of an
# 8K context). Past SUMMARIZE_AT messages (was 25, and the reply paths trimmed at 20 so it
# rarely ran) the older ones become one summary entry and the last HISTORY_WINDOW stay.
HISTORY_WINDOW = 30
WINDOW_CHARS = 14000
WINDOW_SLACK, WINDOW_SLACK_CHARS = 12, 2000     # chat_window: how far it may grow before it is cut again
SUMMARIZE_AT = 50
# v1.10.3: a model that can hold a conversation (modules/conversation.py) keeps more of it. On the card this costs almost
# nothing: gemma4 12b remembers most of its text in a fixed-size window, and a start that stays put is read only once
# (docs/living-personalities.md has the measurements).
TALK_WINDOW, TALK_SLACK, TALK_KEEP = 80, 40, 150
SUMMARY_PREFIX = "[Quantized History Summary]:"


def _is_summary(msg) -> bool:
    return isinstance(msg, dict) and str(msg.get("content", "")).startswith(SUMMARY_PREFIX)


def turn_starts(history) -> list:
    """Indices where a whole turn begins (v1.2). A turn is one of your messages plus everything
    after it until your next one: her reply, Duo lines, game or tool lines. Lines before your
    first message are a turn of their own (index 0)."""
    starts = [0] if history else []
    for i, msg in enumerate(history):
        if i and isinstance(msg, dict) and msg.get("role") == "user":
            starts.append(i)
    return starts


def split_turns(history) -> list:
    """The history as a list of whole turns (each a list of messages, in order)."""
    h = list(history)
    starts = turn_starts(h)
    return [h[a:b] for a, b in zip(starts, starts[1:] + [len(h)])]


def _size(msg) -> int:
    return len(str(msg.get("content") or "")) if isinstance(msg, dict) else 0


def _turn_cut(history, n, max_chars=None) -> int:
    """Index of the first message kept when keeping at most n messages (and max_chars) of whole
    turns from the end. The newest message is always kept; when the newest turn alone is too big,
    its own newest messages that fit are kept (message by message, the old way)."""
    h = list(history)
    if not h:
        return 0
    starts = turn_starts(h)
    budget = float("inf") if max_chars is None else max_chars
    cut, count, used = len(h), 0, 0
    for a in reversed(starts):
        size = sum(_size(m) for m in h[a:cut])
        if count + (cut - a) > n or used + size > budget:
            break
        count += cut - a
        used += size
        cut = a
    if cut == len(h):                       # the newest turn doesn't fit whole
        cut = len(h) - 1
        used = _size(h[cut])
        while cut > 0 and len(h) - cut < n and used + _size(h[cut - 1]) <= budget \
                and not (isinstance(h[cut], dict) and h[cut].get("role") == "user"):
            cut -= 1
            used += _size(h[cut])
    return cut


def recent_window(history, n=None, max_chars=None):
    """The last whole turns that fit in `n` messages and `max_chars` of content (the newest
    message always included). v1.2: never starts halfway through a turn, so her reply is never
    shown without your message or the other way round."""
    n = HISTORY_WINDOW if n is None else n
    max_chars = WINDOW_CHARS if max_chars is None else max_chars
    h = list(history)
    return h[_turn_cut(h, n, max_chars):]


_window_start = {"msg": None}
_talker = {"at": 0.0, "long": False, "ever": True, "known": False}       # ever: it may be a long talk (Ollama hasn't said yet), so nothing is thrown away


def long_talk() -> bool:
    """Is she talking on a model that uses a long conversation well? Asked at most every 30 s."""
    now = time.time()
    if not 0 <= now - _talker["at"] < 30:
        _talker["at"] = now
        try:
            from modules import conversation, router
            m = router.mouth()
            if m is not None:                             # Ollama didn't answer in time: as it was
                _talker["long"] = conversation.plain(m.model)
                _talker["ever"] = _talker["long"] or (_talker["ever"] and _talker["known"])
                _talker["known"] = True
        except Exception:
            pass
    return _talker["long"]


def limits() -> tuple:
    """(messages the model sees, how far that may grow, messages kept before the oldest are summed up)."""
    return (TALK_WINDOW, TALK_SLACK, TALK_KEEP) if long_talk() else (HISTORY_WINDOW, WINDOW_SLACK, SUMMARIZE_AT)


def chat_window(history):
    """recent_window for chat turns, but its start stays put while there is room. The model keeps what it has
    already read only up to the first change, so a window that drops its oldest message every turn is read again
    from the top every turn (docs/performance.md). Never shorter than recent_window."""
    h = list(history)
    window, slack, _ = limits()
    low = _turn_cut(h, window, WINDOW_CHARS)
    start = _window_start["msg"]
    at = next((i for i in range(low + 1) if i < len(h) and h[i] is start), None) if start is not None else None
    if at is not None and len(h) - at <= window + slack \
            and sum(_size(m) for m in h[at:]) <= WINDOW_CHARS + WINDOW_SLACK_CHARS:
        return h[at:]
    _window_start["msg"] = h[low] if low < len(h) else None
    return h[low:]


def cap_history(signals):
    """What the reply paths call after appending: keep at most SUMMARIZE_AT messages of whole
    turns (a leading summary entry stays). No model call; add_message summarizes."""
    h, most = signals.history, TALK_KEEP if long_talk() or _talker["ever"] else SUMMARIZE_AT      # shrinking a long talk is add_message's job: it sums up first
    if len(h) <= most:
        return
    head = [h[0]] if _is_summary(h[0]) else []
    rest = list(h[len(head):])
    signals.history = head + rest[_turn_cut(rest, most - len(head)):]


class _History(list):
    """The chat history. A list, but it tells `signals.on_history_change`
    when messages are added, so the Island can show a reply the moment it
    lands instead of polling. Messages are appended from many modules and
    threads; this is the one place that sees all of them.

    Listener: fn("append", index_of_first_new, [new messages]), fn("edit", index, [message]) or
    fn("reset", 0, []). `signals.on_history_change` is the Island's; anything else adds itself
    with `signals.add_history_listener` (the web chat's socket push, modules/socketIO.py).
    "edit" is told by `touched(entry)`: a reply streams into its entry sentence by sentence."""

    def __init__(self, items=(), owner=None):
        super().__init__(items)
        self._owner = owner

    def _tell(self, kind, start, msgs):
        owner = self._owner
        if owner is None:
            return
        listeners = [owner.__dict__.get("on_history_change")]
        listeners += list(owner.__dict__.get("history_listeners") or ())
        for listener in listeners:
            if listener is None:
                continue
            try:
                listener(kind, start, msgs)
            except Exception:
                pass
        if self:
            self._told_last = (id(self[-1]), self[-1].get("content") if isinstance(self[-1], dict) else None)

    def touched(self, item):
        """`item` (an entry of this history) was changed in place: tell the listeners."""
        for i in range(len(self) - 1, -1, -1):
            if self[i] is item:
                self._tell("edit", i, [item])
                return

    def touched_last_if_changed(self):
        """Tell an in-place edit of the newest entry nobody announced (save_history calls this)."""
        if not self or not isinstance(self[-1], dict):
            return
        told = getattr(self, "_told_last", None)
        if told is not None and told[0] == id(self[-1]) and told[1] != self[-1].get("content"):
            self._tell("edit", len(self) - 1, [self[-1]])

    def _archive(self, msgs):
        """Keep new messages in the chat archive (modules/chat_archive.py) before the cap or the
        summary can drop them. Only the live history (owned by Signals) is archived."""
        if self._owner is None:
            return
        try:
            from modules import chat_archive
            chat_archive.record(msgs)
        except Exception:
            pass

    def _over_cap(self) -> bool:
        """Drop the oldest entries past HISTORY_HARD_CAP; True if any went (indices moved)."""
        extra = len(self) - HISTORY_HARD_CAP
        if extra > 0:
            cut = _turn_cut(list(self), HISTORY_HARD_CAP)     # whole turns only (v1.2)
            super().__delitem__(slice(0, max(extra, cut)))
            return True
        return False

    def append(self, item):
        if self._owner is not None:
            try:
                from modules import company        # what's said while others listen belongs to that place
                company.tag(self._owner, item)
            except Exception:
                pass
        super().append(item)
        self._archive([item])
        if self._over_cap():
            self._tell("reset", 0, [])
        else:
            self._tell("append", len(self) - 1, [item])

    def extend(self, items):
        items = list(items)
        start = len(self)
        super().extend(items)
        self._archive(items)
        if self._over_cap():
            self._tell("reset", 0, [])
        elif items:
            self._tell("append", start, items)

    def insert(self, index, item):
        super().insert(index, item)
        self._tell("reset", 0, [])

    def pop(self, *args):
        out = super().pop(*args)
        self._tell("reset", 0, [])
        return out

    def clear(self):
        super().clear()
        self._tell("reset", 0, [])

    def __delitem__(self, key):
        super().__delitem__(key)
        self._tell("reset", 0, [])

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self._tell("reset", 0, [])


class Signals:
    VOICE_FRAME_S = 0.7                 # Discord stops sending when somebody lets go of the key: that's how old a frame may be

    @property
    def human_speaking(self):
        """Somebody is talking right now: into this PC's mic (modules/mic_input.py sets it) or in her voice channel."""
        d = self.__dict__
        return bool(d.get("_mic_speaking")) or time.time() - d.get("discord_voice_at", 0.0) < self.VOICE_FRAME_S

    @human_speaking.setter
    def human_speaking(self, value):
        self.__dict__["_mic_speaking"] = bool(value)

    def add_history_listener(self, fn):
        """fn(kind, start, msgs) on every history change (see _History). Called from any thread."""
        listeners = self.__dict__.setdefault("history_listeners", [])
        if fn not in listeners:
            listeners.append(fn)

    def __setattr__(self, name, value):
        if name == "history":
            if isinstance(value, _History):
                value._owner = self
            else:
                value = _History(value, self)
        object.__setattr__(self, name, value)
        if name in _WATCHED_FLAGS:
            listener = self.__dict__.get("on_state_change")
            if listener is not None:
                try:
                    listener(self)
                except Exception:
                    pass
        elif name == "history":
            value._tell("reset", 0, [])

    def __init__(self):
        # Engine State Flags
        self.terminate = False
        self.new_message = False
        self.AI_thinking = False
        self.AI_speaking = False
        self.AI_tool = ""
        self.duo_thinking = ""        # Duo: "lumi" or "shadow" while she writes a line (modules/duo.py)
        self.system_ready = False

        self.last_message_time = 0
        self.latest_image_base64 = None

        # Queues
        self.sio_queue = queue.Queue()
        self.vtube_queue = queue.Queue()
        self.tts_queue = queue.Queue()

        # Directory & File Setup — resolved under data/logs/
        self.log_dir = os.path.join(DATA_ROOT, "logs")
        self.log_file = os.path.join(self.log_dir, "chat_history.json")
        os.makedirs(self.log_dir, exist_ok=True)

        # Load history and force-initialize file on disk
        self.history = self.load_history()
        self.save_history()

        # Phase 7.3-7.5 — voice-channel context.
        self.voice_context = None
        self.last_voice_speaker = None

    def load_history(self, limit=0):
        """Loads previous conversation turns from disk on startup."""
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    # Older builds stored full image base64 on each
                    # attachment; nothing reads it, so drop it on load.
                    for msg in data:
                        for att in msg.get("attachments") or []:
                            if isinstance(att, dict):
                                att.pop("image_b64", None)
                    hub_emit(self, "system",
                             f"history loaded ({len(data)} messages)")
                    return data[_turn_cut(data, limit or (TALK_WINDOW if long_talk() or _talker["ever"] else HISTORY_WINDOW)):]        # whole turns (v1.2)
            except Exception as e:
                print(f"\033[90mHISTORY: Failed to load log file: {e}\033[0m")
        return []

    def quantize_history(self):
        """Compresses older messages into a summary block when history exceeds limits."""
        window, _, most = limits()
        if len(self.history) <= most - 5:
            return

        # v1.2: the boundary falls between turns; the newest turns (up to HISTORY_WINDOW
        # messages) stay word for word, so the last reply is never summarized away.
        cut = _turn_cut(self.history, window)
        older_messages = self.history[:cut]
        recent_messages = self.history[cut:]
        if not older_messages:
            return

        transcript_text = "\n".join(
            [f"{msg['role'].upper()}: {msg['content']}" for msg in older_messages]
        )

        prompt = (
            "Summarize the following conversation history concisely into a 2-3 sentence paragraph "
            "highlighting key topics discussed, inside jokes, or decisions made:\n\n"
            f"{transcript_text}"
        )

        try:
            from modules import router as roster_router
            model, _keep = roster_router.for_background("RESEARCH", MODEL_NAME)
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3
            }
            response = requests.post(f"{LLM_ENDPOINT}/v1/chat/completions",
                                     json=payload, timeout=20)
            if response.status_code == 200:
                summary_text = response.json()['choices'][0]['message']['content'].strip()
                quantized_entry = {
                    "role": "system",
                    "content": f"{SUMMARY_PREFIX} {summary_text}"
                }
                self.history = [quantized_entry] + recent_messages
                print("\033[90mHISTORY: Quantized older chat logs into a compact summary block.\033[0m")
        except Exception as e:
            print(f"\033[90mHISTORY: Quantization skipped due to connection error: {e}\033[0m")

    def add_message(self, role, content, speaker=None, source=None, from_host=False,
                    attachments=None, voice=False, extra=None):
        msg = {"role": role, "content": content, **(extra or {})}
        if attachments:
            msg["attachments"] = list(attachments)    # same shape as web uploads (socketIO.py)
        if speaker:
            msg["speaker"] = speaker
        if source:
            msg["source"] = source
        if from_host:
            msg["from_host"] = True     # may give Minecraft orders (game_orders.py)
        if voice:
            msg["voice"] = True         # said into the mic (modules/instant_control.py: bare commands)
        self.history.append(msg)

        if len(self.history) > limits()[2]:
            self.quantize_history()

        self.save_history()

    def save_history(self):
        """Saves current active history to JSON on disk."""
        try:
            # Replies stream into their entry after it was added: bring the archive up to date.
            from modules import chat_archive
            chat_archive.sync(self.history)
        except Exception:
            pass
        try:
            self.history.touched_last_if_changed()      # e.g. "[Interrupted by user]" (modules/heard.py)
        except Exception:
            pass
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            with open(self.log_file, "w", encoding="utf-8") as f:
                json.dump(self.history, f, indent=2, ensure_ascii=False)
            hub_emit(self, "system",
                     f"history saved ({len(self.history)} messages)")
        except Exception as e:
            print(f"\033[90mHISTORY: Failed to save log file: {e}\033[0m")