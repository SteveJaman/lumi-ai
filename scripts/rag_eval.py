"""Measure retrieval: recall@5, MRR and time per query for each way of searching.

    python scripts/rag_eval.py                 the synthetic set (tests/fixtures/rag_eval_synthetic.json)
    python scripts/rag_eval.py --live          your own questions against a copy of your memories
                                               and library (data/tasks/rag_eval.jsonl)

Ways compared:
    legacy           Chroma's default MiniLM vectors (what Lumi used before modules/rag)
    keyword          SQLite FTS5 / BM25 only
    nomic            nomic-embed-text vectors only (needs Ollama)
    hybrid-legacy    legacy, close matches first, then keyword (what Lumi does until the
                     nomic vectors are built, or with LUMI_RAG_VECTORS=0)
    hybrid           nomic, close matches first, then keyword (the default)
    rrf, rrf-legacy  the same lists fused with Reciprocal Rank Fusion, for comparison

data/tasks/rag_eval.jsonl (gitignored: it's about you), one question per line:
    {"q": "what's my cat's name", "store": "memory", "expect": ["Mochi"]}
    {"q": "late fee on the rent", "store": "library", "expect": ["$75"], "user": "anthony"}
`expect` holds bits of text; a hit counts if it contains any of them. Your data is copied
to a temp folder first, so Lumi can keep running and nothing of yours is changed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from typing import Callable, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modules.rag import HybridIndex, rrf  # noqa: E402
from modules.rag.fusion import vector_first  # noqa: E402
from modules.rag.index import _default_embed  # noqa: E402

SYNTHETIC = os.path.join(ROOT, "tests", "fixtures", "rag_eval_synthetic.json")
LIVE = os.path.join(ROOT, "data", "tasks", "rag_eval.jsonl")
CHROMA = os.path.join(ROOT, "data", "memories", "chroma.db")
K = 5
FETCH = 15


def _client(path):
    import chromadb
    from chromadb.config import Settings
    return chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))


def _ollama_ok() -> bool:
    try:
        _default_embed(["ping"], kind="query", timeout=20)
        return True
    except Exception as e:
        print(f"(nomic-embed-text unavailable: {e}; skipping nomic and hybrid)")
        return False


def _lists(idx: HybridIndex, q: str, user, nomic: bool) -> Dict[str, List[str]]:
    where = {"user_id": user} if user is not None else None
    out = {}
    t = time.perf_counter()
    src = idx.source
    for attempt in range(3):     # a just-built temp collection can be a moment from readable
        try:
            res = src.query(query_texts=q, n_results=min(FETCH, src.count()), where=where,
                            include=["distances"])
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(0.5)
    legacy =list(zip(res["ids"][0], res["distances"][0]))
    out["legacy"] = ([i for i, _ in legacy], time.perf_counter() - t)
    t = time.perf_counter()
    out["keyword"] = ([i for i, _ in idx.kw.search(q, FETCH, user)], time.perf_counter() - t)
    if nomic:
        t = time.perf_counter()
        qv = _default_embed([q], kind="query", timeout=10)[0]
        res = idx.vec.query(query_embeddings=[qv], n_results=min(FETCH, idx.vec.count()), where=where,
                            include=["distances"])
        nomic_hits = list(zip(res["ids"][0], res["distances"][0]))
        out["nomic"] = ([i for i, _ in nomic_hits], time.perf_counter() - t)
    ranked = {name: ids for name, (ids, _) in out.items()}
    secs = {name: s for name, (_, s) in out.items()}
    ranked["rrf-legacy"] = [i for i, _ in rrf([ranked["legacy"], ranked["keyword"]])]
    ranked["hybrid-legacy"] = vector_first(legacy, ranked["keyword"], "legacy")
    secs["rrf-legacy"] = secs["hybrid-legacy"] = secs["legacy"] + secs["keyword"]
    if nomic:
        ranked["rrf"] = [i for i, _ in rrf([ranked["nomic"], ranked["keyword"]])]
        ranked["hybrid"] = vector_first(nomic_hits, ranked["keyword"], "cosine")
        secs["rrf"] = secs["hybrid"] = secs["nomic"] + secs["keyword"]
    return {name: (ranked[name], secs[name]) for name in ranked}


def _score(questions, run: Callable, is_hit: Callable) -> Dict[str, dict]:
    totals: Dict[str, dict] = {}
    misses: Dict[str, List[str]] = {}
    for qd in questions:
        for name, (ids, secs) in run(qd).items():
            t = totals.setdefault(name, {"recall": 0, "rr": 0.0, "secs": 0.0, "n": 0})
            rank = next((r for r, i in enumerate(ids[:K]) if is_hit(qd, i)), None)
            t["n"] += 1
            t["secs"] += secs
            if rank is not None:
                t["recall"] += 1
                t["rr"] += 1.0 / (rank + 1)
            else:
                misses.setdefault(name, []).append(qd["q"])
    for name, t in totals.items():
        t["misses"] = misses.get(name, [])
    return totals


def _report(title, totals, by_kind=None):
    print(f"\n{title}")
    print(f"{'way':<15}{'recall@5':>10}{'MRR':>8}{'ms/query':>10}")
    order = ["legacy", "keyword", "nomic", "rrf-legacy", "hybrid-legacy", "rrf", "hybrid"]
    for name in [n for n in order if n in totals]:
        t = totals[name]
        print(f"{name:<15}{t['recall'] / t['n']:>10.2f}{t['rr'] / t['n']:>8.2f}{1000 * t['secs'] / t['n']:>10.1f}")
    if by_kind:
        for kind, kt in by_kind.items():
            print(f"  {kind}: " + ", ".join(f"{n} {kt[n]['recall']}/{kt[n]['n']}" for n in order if n in kt))
    best = totals.get("hybrid") or totals.get("hybrid-legacy")
    if best and best["misses"]:
        print("  missed by the default way: " + "; ".join(best["misses"][:8]))


def synthetic(args):
    data = json.load(open(SYNTHETIC, encoding="utf-8"))
    nomic = not args.no_nomic and _ollama_ok()
    tmp = tempfile.mkdtemp(prefix="rag_eval_")
    try:
        client = _client(os.path.join(tmp, "chroma"))
        src = client.get_or_create_collection("eval_docs")            # Chroma's default embedder
        src.upsert(ids=[d["id"] for d in data["docs"]], documents=[d["text"] for d in data["docs"]],
                   metadatas=[{"user_id": "u"} for _ in data["docs"]])
        idx = HybridIndex(client, lambda: src, "evaldocs", fts_path=os.path.join(tmp, "kw.sqlite3"))
        idx.sync(embed=False)
        if nomic:
            t = time.perf_counter()
            n = idx.embed_pending()
            print(f"embedded {n} docs with nomic-embed-text in {time.perf_counter() - t:.1f}s")
        qs = data["questions"]
        totals = _score(qs, lambda qd: _lists(idx, qd["q"], "u", nomic), lambda qd, i: i in qd["expect"])
        kinds = {}
        for kind in sorted({q.get("kind", "") for q in qs}):
            sub = [q for q in qs if q.get("kind", "") == kind]
            kinds[kind] = _score(sub, lambda qd: _lists(idx, qd["q"], "u", nomic), lambda qd, i: i in qd["expect"])
        _report(f"synthetic set: {len(data['docs'])} docs, {len(qs)} questions", totals, kinds)
        return totals
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def live(args):
    if not os.path.exists(LIVE):
        sys.exit(f"No {os.path.relpath(LIVE, ROOT)} yet. One question per line, e.g.\n"
                 '{"q": "what\'s my cat\'s name", "store": "memory", "expect": ["Mochi"]}')
    qs = [json.loads(line) for line in open(LIVE, encoding="utf-8") if line.strip()]
    nomic = not args.no_nomic and _ollama_ok()
    tmp = tempfile.mkdtemp(prefix="rag_eval_live_")
    try:
        shutil.copytree(CHROMA, os.path.join(tmp, "chroma"))
        client = _client(os.path.join(tmp, "chroma"))
        stores = {"memory": "neuro_collection", "library": "library_docs"}
        for store, coll in stores.items():
            sub = [q for q in qs if q.get("store", "memory") == store]
            if not sub:
                continue
            src = client.get_or_create_collection(coll)
            idx = HybridIndex(client, lambda src=src: src, f"eval_{store}",
                              fts_path=os.path.join(tmp, "kw.sqlite3"),
                              doc_text=(lambda t, m: f"{(m or {}).get('source', '')}\n{t or ''}")
                              if store == "library" else None)
            idx.sync(embed=False)
            if nomic:
                t = time.perf_counter()
                n = idx.embed_pending()
                print(f"{store}: embedded {n} rows in {time.perf_counter() - t:.1f}s")
            texts = {}

            def is_hit(qd, i, texts=texts, src=src):
                if i not in texts:
                    got = src.get(ids=[i], include=["documents"])
                    texts[i] = ((got.get("documents") or [""])[0] or "").lower()
                return any(str(e).lower() in texts[i] for e in qd.get("expect") or [])
            totals = _score(sub, lambda qd: _lists(idx, qd["q"], qd.get("user"), nomic), is_hit)
            _report(f"{store}: {src.count()} rows, {len(sub)} questions", totals)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="use data/tasks/rag_eval.jsonl and your own data")
    ap.add_argument("--no-nomic", action="store_true", help="skip the Ollama embedder")
    args = ap.parse_args()
    os.environ["LUMI_RAG_VECTORS"] = "1"
    (live if args.live else synthetic)(args)


if __name__ == "__main__":
    main()
