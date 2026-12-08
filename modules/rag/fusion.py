"""Reciprocal Rank Fusion: merge ranked lists without comparing their scores."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

RRF_K = 60


def rrf(lists: Sequence[Sequence[str]], k: int = RRF_K,
        weights: Optional[Sequence[float]] = None) -> List[tuple]:
    """[(id, score)] best first. Each list is ids best first; score = sum w/(k + rank + 1)."""
    score: Dict[str, float] = {}
    first: Dict[str, int] = {}
    for li, ids in enumerate(lists):
        w = 1.0 if weights is None else float(weights[li])
        for rank, i in enumerate(ids):
            score[i] = score.get(i, 0.0) + w / (k + rank + 1)
            first.setdefault(i, li * 10_000 + rank)
    return sorted(score.items(), key=lambda kv: (-kv[1], first[kv[0]]))


def rank_relevance(rank: int) -> float:
    """0..1 relevance from a fused rank (0 = best): 1, 0.8, 0.67, 0.57, 0.5 ..."""
    return 1.0 / (1.0 + 0.25 * max(0, rank))


# Vector distance under which a match counts as close. Cosine for nomic-embed-text;
# Chroma's default space is squared L2 on unit vectors, i.e. 2 x cosine distance.
CLOSE = {"cosine": 0.5, "legacy": 1.0}


def vector_first(vec: Sequence[tuple], kw: Sequence[str], space: str = "cosine") -> List[str]:
    """Close vector matches in vector order, then keyword matches, then the rest.

    Measured with scripts/rag_eval.py: on a small store (Lumi's memories) the vector list
    holds nearly everything, so RRF lifts any keyword hit over the right answer. Here
    keywords only come in when no vector is close: a code, a file name, a rare name.
    """
    tau = CLOSE.get(space, CLOSE["cosine"])
    close = [i for i, d in vec if d is not None and d < tau]
    out = list(close)
    seen = set(out)
    for i in list(kw) + [i for i, _ in vec]:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out
