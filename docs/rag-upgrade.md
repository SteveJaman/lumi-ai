# RAG upgrade: design

Status: proposal (nothing here is built yet). Written 2026-12-07 from a read of
`modules/memory.py`, `modules/library_indexer.py`, `modules/researcher.py`,
`modules/live_knowledge.py` and the `search_library` / `recall_memory` tools.

Constraint for everything below: it runs on this PC (RTX 2080 Ti, 11 GB shared by
Ollama, vision, STT and games), so each step has to fit a small budget, and chat
replies must not get slower.

## What Lumi has today

| Store | Collection | What goes in | Chunks | Embedder | Distance |
|---|---|---|---|---|---|
| Memories | `neuro_collection` | reflection facts, `create_memory` | one fact each | Chroma default (MiniLM, 384-d) | L2 (default) |
| Library | `library_docs` | files in `data/library/` | 800 chars, 100 overlap | Chroma default | L2 (default) |
| Web notes | `web_rag` | search snippets, Wikipedia, 4 chunks of the top 2 pages | ~800 chars, sentence-packed | `nomic-embed-text` (768-d) | cosine |

How it's used:
- **Memories** go into every prompt. The query is the last 5 turns joined. It fetches 15, scores them `0.5*sim + 0.3*importance + 0.2*recency`, keeps 5.
- **Library** passive lookup on the raw message keeps the top 3 with distance < 1.0. The tool takes top_k ≤ 10, with no threshold.
- **Web notes** run only on the RESEARCH route, in chat. The raw message is embedded, k=3. `decide()` picks memory only, hybrid or web only from distance thresholds (0.25 / 0.40).

Problems:
1. **Two embedding models, two distance types.** Memory scoring uses `1 - dist` on L2 distances, so it clips, and the thresholds (1.0 / 0.25 / 0.40) were never calibrated.
2. **Vector search only.** Names, model numbers, error codes and file names (exact words) are often missed.
3. **No query rewriting.** "what about the second one?" gets embedded as is.
4. **No reranking.** The nearest neighbours are used as they come.
5. **No budget or citations.** Blocks are capped by characters, not tokens; source links aren't passed to the model, so it can't cite them.
6. **Duplicates and stale notes.** Reflection facts aren't de-duplicated. Web notes never expire.
7. **`recall_memory` sorts by time, not relevance,** and loads every row each call.
8. **Two `search_library` paths** behave differently (`agent_tools.py` and `prompter.py`).
9. **No retrieval eval.** Tests use fake embeddings, so no change can be measured.
10. **Agent mode doesn't get the Researcher.** The harness only has the raw tools.

## Target design

One retrieval layer, `modules/rag/`. Every store plugs into it, and chat and the agent
harness both call it.

```
            query (+ recent turns)
                    │
        ┌───────────▼───────────┐
        │ 1 rewrite             │  standalone query, + 1-2 variants for research
        └───────────┬───────────┘  (resident qwen2.5:1.5b, ~150 ms)
        ┌───────────▼───────────┐
        │ 2 hybrid search       │  per store: vector (nomic) + BM25 (SQLite FTS5)
        │   memory│library│web  │  fused with Reciprocal Rank Fusion
        └───────────┬───────────┘
        ┌───────────▼───────────┐
        │ 3 rerank (optional)   │  top 20 -> top 5, cross-encoder, 300 ms budget
        └───────────┬───────────┘
        ┌───────────▼───────────┐
        │ 4 pack                │  dedup, token budget per block, [1] [2] cites
        └───────────┬───────────┘  with title + URL/file; freshness note
                    ▼
        prompt block / `retrieve` tool result
```

### Interfaces (so new sources are cheap)

```python
class Store(Protocol):
    name: str                      # "memory" | "library" | "web" | ...
    def add(self, docs: list[Doc]) -> None
    def vector_search(self, qvec, k, where) -> list[Hit]
    def text_search(self, query, k, where) -> list[Hit]     # BM25 / FTS5

@dataclass
class Doc:  id, text, title, source, url, user_id, kind, created, expires, meta
@dataclass
class Hit:  doc, score, store, why     # why: "vector" | "keyword" | "both"

def retrieve(query, *, history=(), stores=("memory","library","web"),
             k=5, budget_tokens=1200, user_id=None) -> Retrieved
```

Adding Gmail threads, calendar notes, Discord logs or a code repo later means writing
one `Store`. Nothing else changes.

## Phases

Each phase can ship by itself and must beat the eval from phase 0 before it merges.

**0. Eval first** (small)
- `data/tasks/rag_eval.jsonl`: 40 to 60 real questions, each with the doc or memory that should come back.
- `scripts/rag_eval.py` reports recall@5, MRR and the time per stage.
- Every later phase is measured with it.

**1. One embedder, cosine everywhere, hybrid search**
- Move memories and the library to `nomic-embed-text`, with its `search_query:` / `search_document:` prefixes, in cosine collections (`memory_v2`, `library_v2`).
- Migrate by re-embedding in the background; keep the old collections until the eval agrees.
- Add a SQLite FTS5 index next to each store (stdlib, no new package) and fuse with RRF (k=60).
- Recalibrate the thresholds with the eval.
- Fix `recall_memory`: rank by relevance, and query instead of reading every row.
- Make the two `search_library` paths one.

**2. Query rewriting**
- Before retrieval, the resident `qwen2.5:1.5b-instruct` (already loaded for the router) rewrites the message plus the last 2 turns into one standalone query.
- RESEARCH also gets 2 variants (multi-query, fused by RRF).
- Falls back to the raw text after 200 ms, like the router.

**3. Packing and citations**
- Token budget per block (memory 300, library 500, web 600).
- Near-duplicate removal (cosine > 0.95).
- Each chunk is shown as `[n] title (source, age)`, with URLs or file names kept so Lumi can cite them. The `LIVE LOOKUP` block passes links too.

**4. Better chunks**
- Contextual chunk headers: the doc title and section are prepended before embedding.
- Parent-document return: match a small chunk, hand back it and its neighbours.
- Notes get an `expires` date: news 1 day, general web 30 days, library never. Expired notes are re-checked, not trusted.
- Reflection facts are upserted: a new fact within 0.08 cosine of an old one updates it instead of adding a copy.

**5. Reranking**
- Cross-encoder `bge-reranker-v2-m3` (568M) on CPU, top 20 to top 5, only for RESEARCH and agent mode, with a 300 ms budget.
- If that's too slow on this PC, score with the 1.5b classifier in a single batched prompt instead.
- Kept only if the eval says it helps.

**6. Agent mode**
- A `retrieve(query, sources, k)` tool for the harness. It's shown on the Pipeline by the **Research** agent, and tool results are marked `[FROM LIBRARY]`, `[FROM WEB]` or `[FROM MEMORY]` as now.
- The `Plan` subagent role can call it to ground a task list.
- A `Verify` step can check that the final answer's claims appear in the retrieved text (citation check).

## Not in scope

- A hosted vector database or cloud embeddings. Everything stays local.
- GraphRAG or knowledge graphs: too heavy for the GPU budget now. Worth revisiting once phase 1's `Store` interface exists.
