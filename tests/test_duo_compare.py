"""scripts/duo_compare.py: the measuring itself. No model is called here."""
import json
import os
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import duo_compare as dc  # noqa: E402

FINE = {"why": "ok", "sense": 2, "restates": 0, "answers": "yes", "voice": "right"}


def line(text="A line about songs.", who="Lumi", **v):
    return {"who": who, "text": text, "path": "duo", "to_line_s": 1.0, "model_s": 1.0, "calls": 1, "nearest": 0.5,
            "exact": False, "run5": False, "v": {**FINE, "claim": "none", **v}}


def talk(name, lines, seed=1):
    return {"scenario": name, "seed": seed, "lines": lines, "tries": 4, "empty": 1}


def test_the_scenarios_are_whole():
    d = dc.fixture()
    names = [s["name"] for s in d["scenarios"]]
    assert len(names) == len(set(names)) >= 8
    for s in d["scenarios"]:
        for x in s.get("host", []) + s.get("events", []):
            assert 1 <= x["at"] < s["lines"]
        assert [h["at"] for h in s.get("host", [])] == sorted(h["at"] for h in s.get("host", []))
    assert any(s.get("memories") for s in d["scenarios"]) and any(s.get("fiction") for s in d["scenarios"])


def test_the_judge_check_has_enough_of_everything():
    plants = [x["plant"] for t in dc.fixture()["judge_check"] for x in t["lines"] if x.get("plant")]
    assert set(plants) == {"good", *dc.CAUGHT}
    assert plants.count("good") >= 20 and len(plants) - plants.count("good") >= 20


@pytest.mark.parametrize("change", [{"sense": 3}, {"sense": True}, {"restates": 9}, {"restates": -1}, {"answers": "maybe"},
                                    {"voice": None}])
def test_a_verdict_that_cannot_be_is_refused(change):
    assert dc.parse(json.dumps(FINE), 4) == FINE
    assert dc.parse(json.dumps({**FINE, **change}), 4) is None


def test_a_made_up_memory_needs_words_and_support_has_to_stand_above():
    above = "KNOWN FACTS\n- Sam's birthday cake was lemon."
    read = lambda **k: dc.parse_claim(json.dumps({"past": "you burned the lemon cake", "found": "", "possible": True, **k}), above)["claim"]   # noqa: E731
    assert read() == "unsupported"
    assert read(past="") == "none"
    assert read(possible=False) == "play"
    assert read(found="Sam's birthday cake was lemon") == "supported"
    assert read(found="you burned it in the oven last May") == "unsupported"      # copied from nowhere


def test_no_json_is_asked_once_more_then_counted():
    said = []

    def post(body):
        said.append(body)
        return "no idea" if len(said) < 2 else json.dumps(FINE)
    read = lambda raw: dc.parse(raw, 0)     # noqa: E731
    assert dc.ask("m", [], dc.SCHEMA, read, post=post) == (FINE, 1)
    assert dc.ask("m", [], dc.SCHEMA, read, post=lambda b: "{") == (None, 2)


def test_the_judge_sees_what_came_before_and_nothing_else():
    lines = [{"who": "host", "text": "Hello."}, line("First."), line("Second.", "Lux"), line("Later.")]
    msgs = dc.question("Sam", ["Sam has a cat."], lines, 2, [{"after": 1, "text": "a door opened"}])
    said = msgs[1]["content"]
    assert "1. Sam: Hello.\n(on Sam's screen: a door opened)\n2. Lumi: First." in said
    assert said.endswith("LINE TO CHECK\nLux: Second.") and "Later." not in said and "Sam has a cat." in said
    assert not {"old", "new", "version"} & set(said.lower().split())


def test_measures_without_a_judge():
    a, b = "I would never skip that slow song", "The drummer deserves a raise and a nap"
    t = {"lines": [line(a), line(b), {"who": "host", "text": a}, line(a), line("Honestly, I would never skip that one")]}
    dc.plain_measures(t, [[1, 0], [0, 1], [1, 0], [.8, .6]])
    mine = [x for x in t["lines"] if x["who"] != "host"]
    assert [x["nearest"] for x in mine] == [None, 0, 1, .8]
    assert [x["exact"] for x in mine] == [False, False, True, False]
    assert [x["run5"] for x in mine] == [False, False, True, True]


def test_noise_is_not_progress():
    """The same share of bad lines, in other talks: the interval has zero in it. A real change doesn't."""
    def side(bad):
        rows = [talk(f"s{i}", [line(sense=0 if n < b else 2) for n in range(10)]) for i, b in enumerate(bad)]
        return {(t["scenario"], 1): r for t, r in zip(rows, dc.sums(rows))}
    old = side([3, 1, 2, 4, 0, 2, 3, 1])
    lo, hi = dc.interval(old, side([1, 3, 2, 0, 4, 3, 2, 1]), "nonsense")
    assert lo < 0 < hi
    lo, hi = dc.interval(side([5, 6, 5, 7, 5, 6, 5, 6]), side([1, 0, 2, 1, 0, 1, 1, 2]), "nonsense")
    assert hi < 0


def test_an_unjudged_line_is_left_out_not_called_fine():
    gone = line()
    gone["v"] = None
    row = dc.sums([talk("a", [line(sense=0), gone])])[0]
    assert row["nonsense"] == (1, 1) and row["lines"] == (2, 1)


def test_the_report_compares_both(tmp_path):
    def f(n):
        return {"commit": "abc", "code": "1", "unreadable": 0, "unjudged": 0,
                "talks": [talk("songs", [line(sense=0 if i < n else 2) for i in range(4)])]}
    out = dc.report([[f(2)], [f(1)]], "m")
    assert out["total"]["nonsense"]["values"] == [.5, .25] and "0.50" in out["text"]


def test_the_copy_leaves_private_files_behind(tmp_path):
    src, to = tmp_path / "src", tmp_path / "to"
    for name, text in {"modules/duo.py": "x", "constants.py": "x", ".env": "SECRET=1", "data/memories/users.db": "x",
                       ".gitignore": ".env\ndata/\n", "modules/secret.env": "x"}.items():
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_text(text)
    subprocess.run(["git", "init", "-q", str(src)], check=True)
    dc.copy_code(str(src), str(to))
    assert sorted(p.relative_to(to).as_posix() for p in to.rglob("*") if p.is_file()) == ["constants.py", "modules/duo.py"]


def test_the_pretend_clock_only_skips_the_talks_pauses():
    c = dc.Clock()
    t = threading.Thread(target=c.sleep, args=(30,), name="duo")
    began = time.perf_counter()
    t.start()
    t.join()
    assert time.perf_counter() - began < 5 and c.ahead == 30
    c.sleep(0.01)
    assert c.ahead == 30


def test_the_card_is_shared(tmp_path):
    lock = str(tmp_path / "lock")
    with dc.card(lock):
        assert os.path.isdir(lock)
    assert not os.path.exists(lock)
