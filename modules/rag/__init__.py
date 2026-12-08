"""Lumi's retrieval layer (docs/rag-upgrade.md): hybrid vector + keyword search.

    HybridIndex   vectors (nomic-embed-text, cosine) + SQLite FTS5 beside a Chroma collection
    KeywordIndex  the FTS5 half on its own
    rrf           Reciprocal Rank Fusion
"""

from modules.rag.fusion import rank_relevance, rrf
from modules.rag.index import HybridIndex, vectors_enabled
from modules.rag.keyword import KeywordIndex, fts_query, terms

__all__ = ["HybridIndex", "KeywordIndex", "rrf", "rank_relevance", "vectors_enabled", "fts_query", "terms"]
