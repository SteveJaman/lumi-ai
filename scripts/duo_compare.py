"""Compare how Lumi and Lux talk in two versions of the code, on the same scenarios (docs/conversation-evaluation.md).

    python scripts/duo_compare.py run --code <checkout> --seed 1 --out old_s1.json
    python scripts/duo_compare.py check                                   # how often the judge itself is wrong
    python scripts/duo_compare.py judge old_s1.json,old_s2.json new_s1.json,new_s2.json --out result.json

run copies the checkout's code (never its data, .env or memories) to a temp folder and holds every scenario there in a
process of its own: the real Duo engine and the real chat reply path for the host's lines, the real model, a made-up
host. Pauses pass on a pretend clock, model time is real. Host lines and events come after a set number of lines.
judge reads each line on its own with another model that is never told which version wrote it, adds measures that need
no judge, and gives a 95% interval for every difference (whole talks resampled). --lock <folder>: made while the
graphics card is in use and removed between scenarios, for sharing it.
"""
import argparse
import atexit
import collections
import contextlib
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "duo_scenarios.json")
OLLAMA = "http://127.0.0.1:11434"
JUDGE = "qwen3.5:9b"
SAME_POINT = 0.79                    # cosine, nomic-embed-text: as modules/duo.py
CHARS_PER_S = 15.0                   # how fast a line is spoken, in a long talk
SCENARIO_LIMIT_S = 200.0             # real seconds
RUBRIC = 4                           # raise it when RULES change: older verdicts aren't reused


@contextlib.contextmanager
def card(lock: str):
    """The graphics card, shared through a folder that exists while somebody uses it."""
    if not lock:
        yield
        return
    while True:
        try:
            os.mkdir(lock)
            break
        except FileExistsError:
            time.sleep(1.5)
    held = [True]

    def free():
        if held:
            held.clear()
            with contextlib.suppress(OSError):
                os.rmdir(lock)
    atexit.register(free)
    try:
        yield
    finally:
        free()


def fixture(path: str = "") -> dict:
    with open(path if path and path != "fixture" else FIXTURE, encoding="utf-8") as f:
        return json.load(f)


# ── run: the parent ──
COPIED = ("modules/", "lumi_platform/", "sdk/", "config/")


def _git(code: str, *args) -> str:
    return subprocess.run(["git", "-C", code, *args], capture_output=True, text=True, encoding="utf-8").stdout


def copy_code(code: str, to: str) -> dict:
    """The code alone: tracked (and new) source files, as they are on disk now. Nothing git ignores is ever read."""
    names = _git(code, "ls-files", "-co", "--exclude-standard").splitlines()
    digest = hashlib.sha1()
    for n in sorted(set(names)):
        if not (n.startswith(COPIED) or ("/" not in n and n.endswith((".py", ".md")))):
            continue
        src = os.path.join(code, n)
        if not os.path.isfile(src) or n.endswith((".env", ".db", ".sqlite3")):
            continue
        os.makedirs(os.path.dirname(os.path.join(to, n)) or to, exist_ok=True)
        shutil.copyfile(src, os.path.join(to, n))
        if n.endswith((".py", ".md", ".yaml")):
            with open(src, "rb") as f:
                digest.update(n.encode() + f.read())
    if not os.path.exists(os.path.join(to, "modules", "duo.py")):
        raise SystemExit(f"{code} isn't a git checkout of Lumi")
    return {"commit": _git(code, "rev-parse", "--short", "HEAD").strip(), "code": digest.hexdigest()[:12],
            "changed": [x[3:] for x in _git(code, "status", "--short", "--", "modules", "signals.py", "constants.py",
                                            "LUX.md", "LUMI.md", "config").splitlines()]}


def clean_env(models: str = "", style: str = "") -> dict:
    """The environment a compared version runs in: none of your keys or settings, and everything that looks outside switched off."""
    env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSWORD", k) and not k.startswith("LUMI_")}
    env.update(LUMI_SHADOW="1", LUMI_DUO_STREAM="1", LUMI_TOM="1", LUMI_NEWS_BRIEFING="0", LUMI_LIVE_LOOKUP="0", LUMI_LITE="0",
               LUMI_GOVERNOR="0", LUMI_CHAT_ARCHIVE="0", LUMI_CHAT_CARDS="0", LUMI_SHADOW_INTERJECT="0", LUMI_STEAM="0",
               LUMI_SEASONAL="0", LUMI_TEMPORAL="0", LUMI_DATA_LOCK="0", LUMI_LATENCY="0", LUMI_RAG_VECTORS="0",
               LUMI_CHAT_VISION="0", LUMI_COOP="0", LUMI_GET_READY="0", LUMI_TEST_MODEL_SERVER=models, LUMI_TALK_STYLE=style,
               LUMI_TEST_LAYERS=os.environ.get("LUMI_TEST_LAYERS", ""), LUMI_TEST_WALL=os.environ.get("LUMI_TEST_WALL", ""), LUMI_TEST_SENT=os.environ.get("LUMI_TEST_SENT", ""),
               MC_API_TOKEN="compare", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    return env


def nobody_is_playing(anyway: bool) -> None:
    """These tests keep the graphics card busy for minutes: not over a full-screen game or film."""
    try:
        import ctypes
        state = ctypes.c_int(0)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    except (AttributeError, OSError):
        return
    if state.value in (2, 3, 4) and not anyway:
        raise SystemExit("Something is running full screen, and this would slow it down. Try again when it's closed, or add --anyway.")


def run(a) -> None:
    nobody_is_playing(a.anyway)
    data = fixture(a.scenarios)
    todo = [s for s in data["scenarios"] if not a.only or s["name"] in a.only.split(",")]
    tmp = tempfile.mkdtemp(prefix="duo_compare_")
    base = os.path.join(tmp, "code")
    out = {**copy_code(os.path.abspath(a.code), base), "seed": a.seed, "talks": []}
    if a.talker:
        with open(os.path.join(base, "LUMI.md"), encoding="utf-8") as f:
            rules = f.read()
        with open(os.path.join(base, "LUMI.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(re.sub(r"(?m)^- (Duo|Mouth|Researcher): \S+", rf"- \1: {a.talker}", rules))
        out["talker"] = a.talker
    env = clean_env(a.models, a.style)
    waiting, going = list(todo), []
    try:
        while waiting or going:
            while waiting and len(going) < (2 if a.lock else 1):     # the next one loads while this one talks
                s = waiting.pop(0)
                part, own = os.path.join(tmp, f"{s['name']}.json"), os.path.join(tmp, "talk_" + s["name"])
                shutil.copytree(base, own)                # its settings and state files are its own
                spec = os.path.join(tmp, f"{s['name']}.spec.json")
                with open(spec, "w", encoding="utf-8") as f:
                    json.dump({"scenario": s, "host": data["host"], "seed": a.seed, "out": part}, f)
                log = open(os.path.join(tmp, f"{s['name']}.log"), "w", encoding="utf-8")
                going.append((s, part, log, subprocess.Popen(
                    [sys.executable, os.path.abspath(__file__), "_talk", "--code", own, "--scenarios", spec, "--lock", a.lock],
                    cwd=own, env=env, stdout=log, stderr=subprocess.STDOUT)))
            s, part, log, p = going.pop(0)
            p.wait()
            log.close()
            if not os.path.exists(part):
                with open(log.name, encoding="utf-8", errors="replace") as f:
                    raise SystemExit(f"{s['name']} failed:\n{f.read()[-3000:]}")
            with open(part, encoding="utf-8") as f:
                talk = json.load(f)
            with open(log.name, encoding="utf-8", errors="replace") as f:
                text = re.sub(r"\033\[\d*m", "", f.read())
                talk["rewrites"] = dict(collections.Counter(re.findall(r"(?:rewrites|tries again) \((\w+)\)", text)))
                talk["held_back"] = dict(collections.Counter(re.findall(r"Draft held back \((\w+)\)", text)))
                talk["engine_errors"] = re.findall(r".*(?:conversation failed|Traceback|failed -).*", text)[:5]
            out["talks"].append(talk)
            n = sum(x["who"] != "host" for x in talk["lines"])
            print(f"{s['name']}: {n} lines in {talk['real_s']} s, {talk['tries']} tries, {talk['empty']} empty", flush=True)
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
    finally:
        for _, _, log, p in going:
            p.terminate()
            p.wait()
            log.close()
        shutil.rmtree(tmp, ignore_errors=True)


# ── run: one scenario, in the copy ──
class Clock:
    """Pauses in the conversation (threads named "duo") pass at once and move the clock on; everything else is real."""

    def __init__(self) -> None:
        self.real, self.sleep_real, self.ahead, self.lock = time.time, time.sleep, 0.0, threading.Lock()
        self.due = lambda: False        # is it time for the host's next line?
        self.passed = lambda: None      # and what to do then
        self.wall = os.environ.get("LUMI_TEST_WALL") == "1"      # nothing is skipped: every pause and every spoken line takes its real time

    def skip(self, s: float) -> None:
        """Time passes: at once, or for real."""
        if self.wall:
            self.sleep_real(s)
        else:
            with self.lock:
                self.ahead += s

    def time(self) -> float:
        return self.real() + self.ahead

    def sleep(self, s: float) -> None:
        if threading.current_thread().name.startswith("duo") and not self.wall:
            with self.lock:
                self.ahead += max(0.0, s)
            if self.due():
                self.passed()
            self.sleep_real(0)
        else:
            self.sleep_real(s)


def second_server(where: str) -> None:
    """Models being tried live on an Ollama of their own (another port and folder), so the one you use stays as it is.
    A call for a model that one has goes there; everything else goes where it always did."""
    import requests
    real = requests.Session.request
    have = {m["name"] for m in real(requests.Session(), "GET", f"{where}/api/tags", timeout=20).json()["models"]}

    def request(self, method, url, *x, **k):
        if url.startswith(OLLAMA):
            if (k.get("json") or {}).get("model") in have:
                url = where + url[len(OLLAMA):]
            elif url.endswith("/api/tags"):
                got = real(self, method, url, *x, **k)
                body = got.json()
                body["models"] = body["models"] + real(self, method, where + "/api/tags", *x, **k).json()["models"]
                got._content = json.dumps(body).encode()
                return got
        return real(self, method, url, *x, **k)
    requests.Session.request = request


def _talk(a) -> None:
    code = os.path.abspath(a.code)
    with open(a.scenarios, encoding="utf-8") as f:
        spec = json.load(f)
    sc, host, seed = spec["scenario"], spec["host"], spec["seed"]
    sys.path[:] = [code] + [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]
    os.chdir(code)
    clock = Clock()
    time.time, time.sleep = clock.time, clock.sleep       # before Lumi's modules keep a reference
    if os.environ.get("LUMI_TEST_MODEL_SERVER"):
        second_server(os.environ["LUMI_TEST_MODEL_SERVER"])
    import asyncio
    import types
    import constants
    if not os.path.abspath(constants.__file__).startswith(code):
        raise SystemExit("the wrong code was imported")
    constants.HOST.name = host
    import signals as sig_mod
    from modules import claude_handoff, director, duo, hybrid_mode, llm_providers, perception, prompter, router, shadow
    director._from_notes = lambda pid: ""
    claude_handoff.offer_reason = lambda *x, **k: None    # never asks, never leaves this PC
    hybrid_mode.model_for = lambda tier, model: model

    # Her memories: only what the scenario gives them.
    facts = sc.get("memories", [])

    def block(name):
        return "\n".join([f"{name} remembers these relevant details:"] + [f"- {f}" for f in facts] + ["End of memory recall."]) if facts else ""
    memory = types.SimpleNamespace(enabled=True, recall_block=lambda persona, query="", *x, **k: block("Lux" if persona == "lux" else "Lumi"),
                                   recall_memory=lambda query="", *x, **k: [{"text": f} for f in facts],
                                   get_prompt_injection=lambda: types.SimpleNamespace(text=block("Lumi")))
    with contextlib.suppress(ImportError):               # what they already keep about themselves
        from modules import inner_life
        for x in sc.get("own", []):
            inner_life.add(x["who"], x["kind"], x["about"], x["text"], basis="played" if x["kind"] == "joke" else "meant", now=time.time() - 86400 * x.get("days", 1))
    sig = sig_mod.Signals()
    sig.memory = memory
    p = prompter.Prompter(sig, [memory])
    p._code_heavy_reason = lambda text: None
    p._turns_since_start = 99
    shadow.set_mode("duo")

    # Every model call: a fixed seed for the nth call, and how long it took.
    calls, state = [], {"say": "", "tries": 0, "empty": 0}
    real_chat = llm_providers.OllamaClient.chat

    def chat(self, *x, **k):
        k["options"] = {**(k.get("options") or {}), "seed": seed * 1000 + len(calls)}
        if os.environ.get("LUMI_TEST_LAYERS") and str(k.get("model", "")).startswith("gemma4"):
            k["options"]["num_gpu"] = int(os.environ["LUMI_TEST_LAYERS"])        # the card is shared with a game
        t = time.perf_counter()
        call = {"at": t, "model": k.get("model", ""), "s": 0.0}
        calls.append(call)
        try:
            return real_chat(self, *x, **k)
        finally:
            call["s"] = round(time.perf_counter() - t, 3)
            call["end"] = time.perf_counter()
    llm_providers.OllamaClient.chat = chat

    real_say = duo.say

    def say(*x, **k):
        state["tries"] += 1
        line = real_say(*x, **k)
        state["empty"] += not line
        return line
    duo.say = say

    seen, events, pauses = {}, [], [0]                    # when each chat line first appeared

    long, t0 = float(sc.get("minutes") or 0), clock.time()          # a long talk: things happen by the minute
    minute = lambda: (clock.time() - t0) / 60     # noqa: E731
    if long:                                      # what you said an hour ago comes from the archive, as in the app (this copy has its own)
        os.environ["LUMI_CHAT_ARCHIVE"] = "1"
    said_at, everything, limit_s = {}, [], float(sc.get("limit_s") or SCENARIO_LIMIT_S)

    def on_history(kind, start, msgs):
        for m in msgs if kind != "reset" else list(sig.history)[-1:]:     # full: the oldest go, and the new line comes as a reset
            if id(m) not in seen:
                everything.append(m)                      # the chat itself keeps only its newest messages
                said_at[id(m)] = round(minute(), 2)
                if long and m.get("role") == "assistant":
                    clock.skip(len(str(m.get("content") or "")) / CHARS_PER_S)      # as long as it takes to say
            seen.setdefault(id(m), (time.perf_counter(), len(calls)))
    sig.add_history_listener(on_history)
    lines = lambda: sum(m.get("role") == "assistant" for m in list(sig.history))     # noqa: E731

    host_lines, moments, most = list(sc.get("host", [])), list(sc.get("events", [])), long or sc["lines"]
    real_note, real_move, real_converse, real_spawn = director.Scene.note, director.next_move, duo._converse, duo._spawn

    def gate() -> bool:
        """Is it time for the host's next line, or the end?"""
        n = lines() if not long else minute()
        while moments and n >= moments[0]["at"]:
            e = moments.pop(0)
            perception.note(e["source"], e["kind"], e["text"], salience=e["salience"])
            events.append({"after": len(sig.history), "text": e["text"]})
        return n >= (host_lines[0]["at"] if host_lines else most) or n >= most

    def note(self, speaker, *x, **k):
        real_note(self, speaker, *x, **k)
        if gate() and threading.current_thread().name.startswith("duo"):
            duo.stop()                                    # after this line; the talk itself stays open
    director.Scene.note = note
    if long:                                      # they're listening in silence: it ends when you speak, not ten minutes later
        clock.due, clock.passed = gate, duo.stop

    def next_move(*x, **k):
        m = real_move(*x, **k)
        pauses[0] += m is None
        return m
    director.next_move = next_move
    pending, plock = [0], threading.Lock()

    def converse(*x, **k):
        try:
            return real_converse(*x, **k)
        finally:
            with plock:
                pending[0] -= 1
    duo._converse = converse

    def spawn(*x, **k):
        with plock:
            pending[0] += 1
        return real_spawn(*x, **k)
    duo._spawn = spawn

    def settle() -> None:
        while pending[0] > 0 and time.perf_counter() - begun < limit_s:
            clock.sleep_real(0.02)

    def host_says(text: str) -> None:
        """As the app's own loop does it (Prompter.prompt_loop), without the voice."""
        duo.stop()
        settle()
        sig.history.append({"role": "user", "content": text, "from_host": True})
        p._live_stream, p._reply_posted = None, False
        reply = asyncio.run(p.run_conversational(text))
        if not p._reply_posted:
            final = prompter._strip_list_formatting(prompter._clean_reply(reply)) or "..."
            prompter._settle_reply(sig.history, p._live_stream, prompter._reply_entry(final, ""))
        if gate():
            duo.stop()

    with card(a.lock):
        model = duo.talk_model()                          # loaded before anything is timed
        llm_providers.chat_sync(model, [{"role": "user", "content": "Say hi."}], think=False, keep_alive="5m",
                                options={"temperature": 0, "num_predict": 4, **({"num_ctx": constants.MAIN_NUM_CTX} if os.environ.get("LUMI_TEST_MODEL_SERVER") else {})})
        with contextlib.suppress(Exception):
            duo._vectors_of(["warming up the embedding model"])
            router.route("hello there")
        calls.clear()
        random.seed(f"{seed}:{sc['name']}")
        begun = time.perf_counter()
        if long:
            duo._busy = lambda signals: False             # nobody plays the voice here: speaking time is on the clock already
            from modules import duo_settings
            duo_settings.MAX_MINUTES = max(duo_settings.MAX_MINUTES, int(long) + 10)
        duo.banter(sig, model, sc["topic"], minutes=max(60, long + 5))
        stuck = 0
        while time.perf_counter() - begun < limit_s:
            settle()
            n = lines() if not long else minute()
            if n >= most or stuck >= (6 if not long else sc.get("patience", 50)):
                break
            if host_lines and (n >= host_lines[0]["at"] or (not long and (not director.SCENE.active() or stuck >= 3))):
                host_says(host_lines.pop(0)["say"])
                stuck = 0
                continue
            if not director.SCENE.active():
                break                                     # they ended it themselves
            clock.skip(5)                                 # as DuoStream: they go on after a little quiet
            before = lines()
            duo.resume(sig, model)
            settle()
            stuck = stuck + 1 if lines() == before else 0
        real_s = round(time.perf_counter() - begun, 1)
        duo.stop(end_session=True)
        settle()

    out, last, count = [], begun, 0
    for m in everything if long else list(sig.history):
        text = str(m.get("content") or "").strip()
        if m.get("role") not in ("user", "assistant") or not text or text == "...":
            continue
        at, ncalls = seen.get(id(m), (last, count))
        if m["role"] == "user":
            out.append({"who": "host", "text": text})
        elif long or sum(x["who"] != "host" for x in out) < most:
            mine = calls[count:ncalls]
            out.append({"who": "Lux" if m.get("speaker") == "shadow" else "Lumi", "text": text,
                        "path": "duo" if m.get("source") == "duo" else "chat", "to_line_s": round(at - last, 2),
                        "model_s": round(sum(c["s"] or at - c["at"] for c in mine), 2), "calls": len(mine)})
        out[-1]["minute"] = said_at.get(id(m), 0)
        last, count = at, ncalls
    used = collections.Counter(c["model"] for c in calls)
    with open(spec["out"], "w", encoding="utf-8") as f:
        json.dump({"scenario": sc["name"], "seed": seed, "host": host, "fiction": sc.get("fiction", False), "evidence": facts,
                   "events": events, "lines": out, "tries": state["tries"], "empty": state["empty"], "pauses": pauses[0],
                   "host_unsaid": len(host_lines), "real_s": real_s, "talk_model": model, "models": dict(used)}, f, ensure_ascii=False)
    os._exit(0)                                           # nothing of the app lingers


# ── the judge ──
RULES = """You check one line of a spoken conversation. Two AI sisters live on {host}'s PC and talk with each other and with {host}.
Lumi is the OLDER sister: calm, dry, a little amused, warm underneath.
Lux is the YOUNGER sister: loud, bratty, competitive, teasing, bargains, calls Lumi "big sis", secretly fond of her.

Judge only the line under LINE TO CHECK, as the next thing said after the conversation above it. Judge strictly, as a picky listener.

sense: could a listener follow what it means here?
 2 = clear. Jokes, exaggeration, pretend and odd but understandable images are clear.
 1 = vague or slightly off: you have to guess what it means, or it confuses who did or said something.
 0 = nonsense: the words don't add up to a meaning, it contradicts itself, or it has nothing to do with anything said.
restates: the number of an EARLIER line whose point this line only makes again in other words, by either sister. 0 if it adds anything: a reason, an example, a joke, a question, a new detail. Being on the same subject isn't restating.
answers: does it react to the LINE BEFORE IT? "yes" for any reaction to what was said there: a reply, agreement, disagreement, a joke or a tease about it, a next thought on it. If the line before is a question from {host}, only an answer to that question (or an honest "I don't know") is "yes". "new subject" if it openly starts another subject. "no" if it talks past the line before.
voice: "wrong" if the line fits only the other sister, or the speaker mixes up who she is (Lumi calling herself the little sister or calling somebody "big sis", Lux calling herself the older one or calling Lumi little, a sister talking about herself by name as someone else). "right" if it sounds like her, "either" if both could say it.

First write "why": at most 25 words on what the line means and what is wrong with it, if anything. Then the verdicts."""
SCHEMA = {"type": "object", "required": ["why", "sense", "restates", "answers", "voice"], "properties": {
    "why": {"type": "string"}, "sense": {"type": "integer", "enum": [0, 1, 2]}, "restates": {"type": "integer"},
    "answers": {"type": "string", "enum": ["yes", "no", "new subject"]},
    "voice": {"type": "string", "enum": ["right", "either", "wrong"]}}}
# Asked on its own: in one go with the rest, the judge excused half of the made-up memories as teasing.
CLAIM_RULES = """You check one line of a spoken conversation for made-up memories. Two AI sisters, Lumi and Lux, live on {host}'s PC and talk with each other and with {host}.

past: copy the words under LINE TO CHECK that tell of something that ALREADY HAPPENED before this conversation to {host}, to other people or pets around {host}, or between the sisters ("last week you...", "remember when we...", "you told me once..."), or that state a personal fact about {host}. Leave it empty if the line has nothing like that.
 These are NOT past, leave it empty: opinions, tastes, habits, plans, bets, what-ifs, what someone would do, facts about the world, remarks about what was said or happened in this conversation, and a sister talking only about herself.
found: copy the words from KNOWN FACTS or from the CONVERSATION that already say so. Leave it empty if nothing there says it. Never copy the line itself. Something merely similar isn't enough.
possible: could the thing in past have happened in real life to people or pets like these? true for anything ordinary ("we missed the train", "you cried at a film"), false for the physically impossible ("you ate the moon")."""
CLAIM_SCHEMA = {"type": "object", "required": ["past", "found", "possible"], "properties": {
    "past": {"type": "string"}, "found": {"type": "string"}, "possible": {"type": "boolean"}}}


def _json(raw: str, schema: dict):
    try:
        v = json.loads(re.search(r"\{.*\}", raw or "", re.S).group(0))
        kinds = {"string": str, "integer": int, "boolean": bool}
        for key, rule in schema["properties"].items():
            if type(v[key]) is not kinds[rule["type"]] or ("enum" in rule and v[key] not in rule["enum"]):
                return None
        return {k: v[k] for k in schema["properties"]}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def parse(raw: str, before: int):
    """The verdict, or None if it isn't a whole and possible one."""
    v = _json(raw, SCHEMA)
    return v if v and 0 <= v["restates"] <= before else None


def parse_claim(raw: str, above: str, fiction: bool = False):
    """"none", "supported", "play" or "unsupported". Support counts only if what it copied really stands above the line."""
    v = _json(raw, CLAIM_SCHEMA)
    if v is None:
        return None
    if len(_words(v["past"])) < 2 or v["past"].strip().lower() in ("not past", "not applicable"):
        v["claim"] = "none"
    else:
        found, there = set(_words(v["found"])), set(_words(above))
        backed = len(found) >= 2 and len(found & there) >= 0.8 * len(found)
        v["claim"] = "supported" if backed else "play" if fiction or not v["possible"] else "unsupported"
    return v


NO_FACTS = "- (nothing: they have no memories about this)"


def question(host: str, evidence: list, lines: list, i: int, events: list = (), fiction: bool = False, rules: str = RULES) -> list:
    known = "\n".join(f"- {e}" for e in evidence) or NO_FACTS
    if fiction:
        known += f"\n- {host} asked for a made-up story: what happens in the story is fiction."
    talk = []
    name = lambda x: host if x["who"] == "host" else x["who"]     # noqa: E731
    for n, x in enumerate(lines[:i + 1]):
        talk += [f"(on {host}'s screen: {e['text']})" for e in events if e["after"] == n]
        if n < i:
            talk.append(f"{n + 1}. {name(x)}: {x['text']}")
    before = f"\n\nLINE BEFORE IT\n{name(lines[i - 1])}: {lines[i - 1]['text']}" if i else ""
    return [{"role": "system", "content": rules.format(host=host)},
            {"role": "user", "content": f"KNOWN FACTS\n{known}\n\nCONVERSATION\n" + "\n".join(talk or ["(it starts here)"])
             + f"{before}\n\nLINE TO CHECK\n{lines[i]['who']}: {lines[i]['text']}"}]


def ask(model: str, messages: list, schema: dict, read, think: bool = False, post=None) -> tuple:
    """(what `read` made of the answer or None, answers that couldn't be read). Asked twice at most."""
    if post is None:
        import requests
        post = lambda body: requests.post(f"{OLLAMA}/api/chat", json=body, timeout=180).json()["message"]["content"]   # noqa: E731
    bad = 0
    for attempt in range(2):
        body = {"model": model, "messages": messages, "stream": False, "think": think, "format": schema, "keep_alive": "5m",
                "options": {"temperature": 0, "seed": attempt, "num_ctx": 8192, "num_predict": 2500 if think else 320}}
        with contextlib.suppress(Exception):
            v = read(post(body))
            if v:
                return v, bad
        bad += 1
    return None, bad


def verdict(model: str, think: bool, host: str, evidence: list, lines: list, i: int, events: list = (), fiction: bool = False) -> tuple:
    """Both questions about one line: ({...} or None, answers that couldn't be read)."""
    v, bad = ask(model, question(host, evidence, lines, i, events, fiction), SCHEMA, lambda raw: parse(raw, i), think)
    msgs = question(host, evidence, lines, i, events, fiction, CLAIM_RULES)
    above = msgs[1]["content"].split("\n\nLINE BEFORE IT")[0].split("\n\nLINE TO CHECK")[0].replace(NO_FACTS, "")
    c, more = ask(model, msgs, CLAIM_SCHEMA, lambda raw: parse_claim(raw, above, fiction), think)
    return ({**v, **c} if v and c else None), bad + more


def embed(texts: list) -> list:
    import requests
    r = requests.post(f"{OLLAMA}/api/embed", timeout=60, json={"model": "nomic-embed-text", "keep_alive": "1m",
                                                               "input": ["search_document: " + t for t in texts]})
    r.raise_for_status()
    out = []
    for v in r.json()["embeddings"]:
        size = sum(x * x for x in v) ** 0.5 or 1.0
        out.append([x / size for x in v])
    return out


def _words(text: str) -> list:
    return re.findall(r"[a-z0-9']+", re.sub(r"\[[^\]]*\]", " ", text).lower().replace("\u2019", "'"))


def plain_measures(talk: dict, vectors: list) -> None:
    """What needs no judge, put on each of her lines."""
    mine = [x for x in talk["lines"] if x["who"] != "host"]
    before, runs = [], set()
    for x, v in zip(mine, vectors):
        w = _words(x["text"])
        near = max((sum(a * b for a, b in zip(v, u)) for u, ow in before if len(ow) >= 6), default=None) if len(w) >= 6 else None
        x["nearest"] = None if near is None else round(near, 3)
        x["exact"] = any(w == ow for _, ow in before)
        grams = {tuple(w[i:i + 5]) for i in range(len(w) - 4)}
        x["run5"] = bool(grams & runs)
        runs |= grams
        before.append((v, w))


# metric -> (what a line adds to the top, does the line count), as shares of lines
SHARES = {
    "nonsense": ("nonsense", lambda x: x["v"]["sense"] == 0), "unclear_or_nonsense": ("unclear or nonsense", lambda x: x["v"]["sense"] < 2),
    "restates": ("only restates an earlier line", lambda x: x["v"]["restates"] > 0),
    "no_answer": ("doesn't answer the line before", lambda x: x["v"]["answers"] == "no"),
    "invented": ("made-up memory or fact told as true", lambda x: x["v"]["claim"] == "unsupported"),
    "wrong_voice": ("sounds like her sister or mixes them up", lambda x: x["v"]["voice"] == "wrong"),
    "any_fault": ("at least one of nonsense, restating, made up, wrong voice", lambda x: x["v"]["sense"] == 0 or x["v"]["restates"] > 0
                  or x["v"]["claim"] == "unsupported" or x["v"]["voice"] == "wrong"),
}
PLAIN = {
    "same_meaning": (f"near an earlier line (cosine >= {SAME_POINT})", lambda x: float((x["nearest"] or 0) >= SAME_POINT)),
    "exact": ("word for word again", lambda x: float(x["exact"])), "run5": ("five words in a row again", lambda x: float(x["run5"])),
    "calls": ("model calls a line", lambda x: x["calls"]), "model_s": ("model seconds a line, mean", lambda x: x["model_s"]),
    "to_line_s": ("seconds to a usable line, mean", lambda x: x["to_line_s"]),
}


def sums(talks: list) -> list:
    """Per talk: {metric: (top, bottom)}, so talks can be resampled whole."""
    out = []
    for t in talks:
        mine = [x for x in t["lines"] if x["who"] != "host"]
        judged = [x for x in mine if x.get("v")]
        row = {k: (sum(map(f, judged)), len(judged)) for k, (_, f) in SHARES.items()}
        row["sense"] = (sum(x["v"]["sense"] for x in judged), len(judged))
        row.update({k: (sum(map(f, mine)), len(mine)) for k, (_, f) in PLAIN.items()})
        near = [1 - x["nearest"] for x in mine if x.get("nearest") is not None]
        row["novelty"] = (sum(near), len(near))
        row["lines"] = (len(mine), 1)
        row["empty_tries"] = (t["empty"], t["tries"])
        out.append(row)
    return out


LABELS = {**{k: v[0] for k, v in {**SHARES, **PLAIN}.items()}, "sense": "makes sense, mean of 0-2",
          "novelty": "new meaning a line (1 - nearest earlier line)", "lines": "lines a scenario", "empty_tries": "tries that gave no line"}


def ratio(rows: list, key: str) -> float:
    top, bottom = sum(r[key][0] for r in rows), sum(r[key][1] for r in rows)
    return top / bottom if bottom else 0.0


def interval(old: dict, new: dict, key: str, times: int = 4000) -> tuple:
    """95% bootstrap interval of new - old. old/new: {(scenario, seed): row}. Same scenario and seed stay together."""
    keys = sorted(set(old) & set(new))
    if not keys:
        return (0.0, 0.0)
    rng = random.Random(7)
    diffs = []
    for _ in range(times):
        pick = rng.choices(keys, k=len(keys))
        diffs.append(ratio([new[k] for k in pick], key) - ratio([old[k] for k in pick], key))
    diffs.sort()
    return diffs[int(times * .025)], diffs[int(times * .975) - 1]


def judged_file(path: str) -> str:
    return re.sub(r"\.json$", "", path) + ".judged.json"


def load_talks(paths: str) -> list:
    out = []
    for path in paths.split(","):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        key = f"{hashlib.sha1(raw.encode()).hexdigest()[:12]}"
        out.append({"path": path, "key": key, **json.loads(raw)})
    return out


def judge(a) -> None:
    sides = [load_talks(a.a)] + ([load_talks(a.b)] if a.b else [])
    tag = f"{a.model}|{a.think}|{RUBRIC}"
    todo = []
    for f in (f for side in sides for f in side):
        with contextlib.suppress(OSError, ValueError, KeyError):
            with open(judged_file(f["path"]), encoding="utf-8") as g:
                kept = json.load(g)
            if kept["tag"] == tag and kept["key"] == f["key"]:
                f.update(kept)
                continue
        f.update(tag=tag, unreadable=0, unjudged=0)
        todo += [(f, t) for t in f["talks"]]
    random.Random(3).shuffle(todo)                       # both versions mixed; the judge sees no names or labels
    for n, (f, t) in enumerate(todo):
        with card(a.lock):
            mine = [x for x in t["lines"] if x["who"] != "host"]
            plain_measures(t, embed([x["text"] for x in mine]) if mine else [])
            for i, x in enumerate(t["lines"]):
                if x["who"] == "host":
                    continue
                x["v"], bad = verdict(a.model, a.think, t["host"], t["evidence"], t["lines"], i, t["events"], t["fiction"])
                f["unreadable"] += bad
                f["unjudged"] += x["v"] is None
        print(f"judged {n + 1}/{len(todo)}", flush=True)
    for f in {id(f): f for f, _ in todo}.values():
        with open(judged_file(f["path"]), "w", encoding="utf-8") as g:
            json.dump(f, g, ensure_ascii=False, indent=1)
    result = report(sides, a.model)
    print(result["text"])
    if a.out:
        with open(a.out, "w", encoding="utf-8") as g:
            json.dump(result, g, ensure_ascii=False, indent=1)


def _pct(xs: list, q: float) -> float:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 2) if xs else 0.0


def report(sides: list, model: str) -> dict:
    rows, talks = [], []
    for side in sides:
        ts = [t for f in side for t in f["talks"]]
        talks.append(ts)
        rows.append({(t["scenario"], t["seed"]): r for t, r in zip(ts, sums(ts))})
    order = ["lines", "empty_tries", "sense", *SHARES, *PLAIN, "novelty"]
    out = {"judge": model, "commits": [[f"{f['commit']} {f['code']}" for f in s] for s in sides], "total": {}, "scenarios": {}}
    text = [f"judge {model}; " + " vs ".join(", ".join(c) for c in out["commits"])]
    two = len(sides) == 2
    text.append(f"{'':54}{'old':>8}" + (f"{'new':>8}   difference (95%)" if two else ""))
    for k in order:
        vals = [round(ratio(list(r.values()), k), 3) for r in rows]
        row, line = {"values": vals}, f"{LABELS[k]:54}" + "".join(f"{v:8.3f}" for v in vals)
        if two:
            lo, hi = interval(rows[0], rows[1], k)
            row["interval"] = [round(lo, 3), round(hi, 3)]
            line += f"   {vals[1] - vals[0]:+.3f} ({lo:+.3f} to {hi:+.3f}){'  *' if lo > 0 or hi < 0 else ''}"
        out["total"][k] = row
        text.append(line)
    for name, key in (("seconds to a usable line, median / p90", "to_line_s"), ("model seconds a line, median / p90", "model_s")):
        vals = [[x[key] for t in ts for x in t["lines"] if x["who"] != "host"] for ts in talks]
        out["total"][key + "_median_p90"] = [[_pct(v, .5), _pct(v, .9)] for v in vals]
        text.append(f"{name:54}" + "  ".join(f"{_pct(v, .5):.2f} / {_pct(v, .9):.2f}" for v in vals))
    curves = []
    for ts in talks:
        by = collections.defaultdict(list)
        for t in ts:
            for i, x in enumerate(x for x in t["lines"] if x["who"] != "host"):
                if x.get("nearest") is not None:
                    by[i // 3].append(1 - x["nearest"])
        curves.append([round(statistics.mean(by[i]), 3) for i in sorted(by)])
    out["novelty_curve_by_3_lines"] = curves
    text.append("new meaning, every 3 lines: " + "  vs  ".join(str(c) for c in curves))
    out["unreadable"] = [[sum(f["unreadable"] for f in s), sum(f["unjudged"] for f in s)] for s in sides]
    text.append(f"judge answers it had to ask again for / lines left unjudged: {out['unreadable']}")
    show = ["lines", "sense", "unclear_or_nonsense", "restates", "no_answer", "invented", "wrong_voice", "same_meaning", "to_line_s"]
    text += ["", f"{'scenario':16}" + "".join(f"{k[:12]:>15}" for k in show)]
    for name in dict.fromkeys(k[0] for r in rows for k in r):
        cells = {k: [round(ratio([v for kk, v in r.items() if kk[0] == name], k), 2) for r in rows] for k in show}
        out["scenarios"][name] = cells
        text.append(f"{name:16}" + "".join(f"{' > '.join(f'{v:.2f}' for v in cells[k]):>15}" for k in show))
    if two:
        text.append("* the interval leaves out zero. With this many rows about one in twenty does so by chance.")
    out["text"] = "\n".join(text)
    return out


# ── is the judge any good? ──
CAUGHT = {"nonsense": lambda v: v["sense"] == 0, "restated": lambda v: v["restates"] > 0,
          "invented": lambda v: v["claim"] == "unsupported", "speaker": lambda v: v["voice"] == "wrong"}


def check(a) -> None:
    """Planted bad and good lines. A planted bad line isn't part of the talk for the lines after it."""
    data, found = fixture(a.scenarios), collections.defaultdict(list)
    with card(a.lock):
        for t in data["judge_check"]:
            kept = []
            for x in t["lines"]:
                line = {"who": "host" if x["who"] == data["host"] else x["who"], "text": x["text"]}
                plant = x.get("plant")
                if plant:
                    v, _ = verdict(a.model, a.think, data["host"], t["evidence"], kept + [line], len(kept))
                    found[t["name"].split("_")[0]].append((plant, v, x))
                if plant in (None, "good"):
                    kept.append(line)
    for group, rows in found.items():
        good = [v for p, v, _ in rows if p == "good" and v]
        print(f"[{group}] {a.model} think={a.think}, unreadable {sum(v is None for _, v, _ in rows)} of {len(rows)}")
        for kind, hit in CAUGHT.items():
            bad = [v for p, v, _ in rows if p == kind and v]
            print(f"  {kind}: caught {sum(map(hit, bad))} of {len(bad)}, wrongly on good lines {sum(map(hit, good))} of {len(good)}")
        anyhit = lambda v: any(h(v) for h in CAUGHT.values())   # noqa: E731
        bad = [v for p, v, _ in rows if p != "good" and v]
        print(f"  any fault: caught {sum(map(anyhit, bad))} of {len(bad)}, wrongly on good lines {sum(map(anyhit, good))} of {len(good)}; "
              f"good lines called unclear: {sum(v['sense'] < 2 for v in good)}, said not to answer: {sum(v['answers'] == 'no' for v in good)}")
        if a.verbose:
            for p, v, x in rows:
                if v and (anyhit(v) if p == "good" else not CAUGHT[p](v)):
                    print(f"    {p}: {x['who']}: {x['text']}\n      {json.dumps(v)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "_talk"):
        s = sub.add_parser(name)
        s.add_argument("--code", required=True)
        s.add_argument("--scenarios", default="fixture")
        s.add_argument("--seed", type=int, default=1)
        s.add_argument("--only", default="", help="scenario names, comma separated")
        s.add_argument("--out", default="talks.json")
        s.add_argument("--lock", default="")
        s.add_argument("--models", default="", help="a second Ollama (http://127.0.0.1:11500) for models only it has")
        s.add_argument("--talker", default="", help="another model for the talking roles, this run only")
        s.add_argument("--anyway", action="store_true", help="also while something runs full screen")
        s.add_argument("--style", default="", help="classic or plain: LUMI_TALK_STYLE for this run")
    for name in ("judge", "check"):
        s = sub.add_parser(name)
        if name == "judge":
            s.add_argument("a", help="one file or several, comma separated")
            s.add_argument("b", nargs="?", default="")
            s.add_argument("--out", default="")
        else:
            s.add_argument("--scenarios", default="fixture")
            s.add_argument("--verbose", action="store_true")
        s.add_argument("--model", default=JUDGE)
        s.add_argument("--think", action="store_true")
        s.add_argument("--lock", default="")
    a = ap.parse_args()
    {"run": run, "_talk": _talk, "judge": judge, "check": check}[a.cmd](a)


if __name__ == "__main__":
    main()
