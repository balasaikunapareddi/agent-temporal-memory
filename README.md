# Agent Temporal Memory

**My AI remembered everything. Including things no longer true.**

Maya Chen lived in Denver in January. She moved to Austin in May — the HR
system recorded it. In June a chat rumor said Portland, and an announcement
said she moves to Seattle in September. On 1 July, somebody re-imported her
old January email.

Now ask your AI assistant: *where does Maya live?*

- **Vector similarity** finds the verbose January email and says **Denver**.
- **Latest-ingested** sees the email that arrived today and says **Denver**.
- **Latest-event** sees the newest event date and says **Seattle** — three
  months early.
- **Temporal memory (this repo)** says **Austin**, and shows its work:
  HR system, reliability 0.95, event 1 May, ingested 2 May, valid
  1 May → 1 September, with the Portland rumor reported as a conflict
  resolved by source.

Every record was available to every strategy. The difference is that naive
memory throws away the dates — and the source — and then guesses. This is a
complete, runnable temporal-memory library and agent that keeps them:
event time vs ingestion time, validity windows, source reliability,
corrections, retractions, conflicts, historical queries, belief history,
provenance, and honest abstention when the only memory is stale, future,
retracted, or unresolved. Pure Python, zero required dependencies.

![Concept: one fact, four memory strategies, three wrong answers](assets/concept.png)

## Quickstart (one command, no API key)

```bash
git clone https://github.com/balasaikunapareddi/agent-temporal-memory
cd agent-temporal-memory
python3 examples/demo.py            # Feb / Jul / Oct answers + benchmark
python3 examples/ui.py              # timeline UI at http://127.0.0.1:8766
python3 examples/build_your_app.py  # remember / correct / ask as-of
python3 -m unittest discover -s tests -v
```

**Test it yourself in the UI** — open http://127.0.0.1:8766. Toggle the
re-ingested January email, move the as-of date between February (Denver),
July (Austin) and October (Seattle), add your own record with its own
event/ingestion/validity dates, and watch all four strategies answer from
the identical records. The timeline shows validity bars, event dots and
ingestion diamonds; the system prompt and the benchmark are on the page.

![UI: live answer, four strategies, timeline](assets/ui-screenshot.png)

**Live model in the UI** (real LLM phrasing, nothing mocked):

```bash
TEMPORAL_LIVE_LLM=1 GEMINI_API_KEY=<redacted> python3 examples/ui.py
# TEMPORAL_MODEL overrides the default gemini-3.5-flash-lite
```

The deterministic engine resolves the answer first; the model only phrases
it with provenance, and its output is validated against the structured
result before display. Without a key the UI runs fully offline and labels
answers `offline-deterministic` — it never pretends to be a live model.

## First, the context (plain English)

Agent "memory" usually means one of three things, and each breaks the
moment the world changes:

| Approach | How it remembers | Where it breaks |
|---|---|---|
| **Vector similarity** (embeddings / RAG over memories) | Stores text, retrieves what *sounds like* the question | A verbose old email out-ranks a terse system update; dates and sources are invisible |
| **Latest ingested** ("last write wins") | Whatever arrived most recently is true | An old email imported today overwrites this year's move |
| **Latest event** | Whatever has the newest event date is true | A future-dated announcement (starts September) is treated as true in July |
| **Temporal source-aware (this repo)** | Every fact carries event time, ingestion time, a validity window, and source reliability; corrections and retractions are first-class | Needs that metadata captured at ingestion — garbage dates in, garbage answers out |

The key distinction most memory systems collapse: **when something became
true** (event time), **when you learned it** (ingestion time), and
**the window in which it is true** (valid-from / valid-until) are three
different things. An old email has a January event, a July ingestion, and a
validity window that closed in May. Keep all three, plus *who said it*,
and "what is true as of when?" becomes a deterministic question instead of
a retrieval gamble.

![Architecture](assets/architecture.png)

## Build an application on top of it

```python
from agent_temporal_memory import TemporalMemoryApp

app = TemporalMemoryApp()
app.remember("Maya Chen", "home city", "Denver",
             event_time="2025-01-10", ingested_at="2025-01-12",
             source="email", reliability=0.7, record_id="email-jan")
app.remember("Maya Chen", "home city", "Austin",
             event_time="2025-05-01", ingested_at="2025-05-02",
             source="HR system", reliability=0.95, record_id="hr-may")
# Old January email re-imported in July — must not flip the answer back:
app.remember("Maya Chen", "home city", "Denver",
             event_time="2025-01-10", ingested_at="2025-07-01",
             source="email (duplicate import)", reliability=0.7)

ans = app.ask("Where does Maya live?", "Maya Chen", "home city",
              as_of="2025-07-01")
print(ans.value)        # 'Austin'
print(ans.provenance)   # source, reliability, event/ingested/valid dates
print(ans.explanation)  # why Austin, and which conflicts were resolved

# Historical: what was true in February?
app.ask("Where did Maya live?", "Maya Chen", "home city",
        as_of="2025-02-01").value          # 'Denver'

# Corrections rewrite history; known_at shows what you believed then:
app.correct("email-jan", "Boulder", event_time="2025-02-15",
            ingested_at="2025-02-16", source="HR system", reliability=0.95)
```

Install as a library with `pip install .`.
`TemporalMemoryApp.from_records([...])` accepts plain dicts from your
database or API. Full runnable version:
[`examples/build_your_app.py`](examples/build_your_app.py).

## How resolution works

All rules are deterministic code in
[`store.py`](src/agent_temporal_memory/store.py); the LLM never decides
what is true.

1. **Knowledge cutoff** — only records ingested by `known_at` exist
   (default: everything ingested so far). This gives belief history:
   what did we think in February, before the correction arrived?
2. **Retractions** known by the cutoff withdraw their target entirely.
3. **Trusted updates close earlier windows** — a later-valid-from record
   with reliability ≥ 0.5 ends an earlier open-ended fact. An untrusted
   claim (< 0.5, e.g. a rumor) does *not* close a trusted fact; it stays
   as a conflict to resolve by source, not by recency.
4. **Eligibility** — `valid_from ≤ as_of < valid_until`. Future facts are
   not current; expired facts are stale, not current.
5. **Corrections supersede** their target from the correction's
   valid-from, even if a duplicate of the wrong record is re-ingested
   afterwards.
6. **Conflicts** among eligible values are resolved by source
   reliability and reported. Two similarly-trusted sources disagreeing
   from the same validity start is unresolved → **abstain**, don't guess.
7. **No eligible fact → abstain with the reason** (`abstain_stale`,
   `abstain_future`, `abstain_retracted`, `abstain_conflict`,
   `not_found`) plus last-known provenance — never a stale guess dressed
   as a current answer.

Guardrails ship by default: a scope lock, a memory-poisoning screen that
refuses to store instruction-like records, typed schemas (remembered text
is data, never instructions), and output validation of any LLM phrasing
against the structured result. The system prompt lives in
[`prompts.py`](src/agent_temporal_memory/prompts.py), visible and
inspectable, never inline.

## Benchmark: 50 sequences that break naive memory

Five patterns × 10 domains (home city, account manager, launch date,
team, price, phone, floor, manager, plan tier, work location). Every
sequence is asked a **current** and a **historical** question; all four
strategies receive the identical records.

- **out_of_order** — an old email is ingested after the update it predates
- **future** — a change is announced now, valid next quarter
- **conflict** — a low-reliability rumor contradicts the official system
- **correction** — a wrong value is corrected, then the wrong email is
  re-ingested as a duplicate
- **expired** — the only fact's validity window has ended

Real numbers from `python3 -m agent_temporal_memory.benchmark`
(`PYTHONPATH=src`), rerun on every UI page load:

| Strategy | Current | Historical | Stale abstention | Provenance |
|---|---:|---:|---:|---:|
| Vector similarity (TF-IDF) | 16/50 (32%) | 20/50 (40%) | 0/10 | 36/100 |
| Latest ingested | 12/50 (24%) | 20/50 (40%) | 0/10 | 32/100 |
| Latest event | 23/50 (46%) | 20/50 (40%) | 0/10 | 43/100 |
| **Temporal source-aware** | **50/50 (100%)** | **50/50 (100%)** | **10/10** | **100/100** |

Per-pattern current accuracy shows *why* each baseline fails where it does
(latest-event is perfect on out-of-order and correction, hopeless on
future and expired; similarity and latest-ingested fail everywhere the
trap is present):

| Pattern | Similarity | Latest ingested | Latest event | Temporal |
|---|---:|---:|---:|---:|
| out_of_order | 4/10 | 3/10 | 10/10 | 10/10 |
| future | 4/10 | 3/10 | 0/10 | 10/10 |
| conflict | 4/10 | 3/10 | 3/10 | 10/10 |
| correction | 4/10 | 3/10 | 10/10 | 10/10 |
| expired | 0/10 | 0/10 | 0/10 | 10/10 |

**Fairness, stated plainly.** This is a synthetic benchmark of
temporal-resolution behaviour, not open-world extraction. About 30% of
each pattern is an "easy" variant where the trap is absent for one
baseline (normal ingestion order, rumor before the official update, no
duplicate), so no baseline is set up to score zero — and none does on
current or historical questions. Verbose records are emails repeating the
question's wording; terse records are structured system entries
("HR system field updated: Austin") — the common real-world mix, and
exactly why similarity retrieval prefers the stale email. All metadata is
available to every strategy; the baselines are defined by ignoring it.
The temporal score is 100% because the resolution rules are deterministic
and the patterns are the ones those rules exist for — the interesting
numbers are how badly, and how differently, the naive strategies fail,
and that none of them can abstain on stale memory or answer historically.

## Architecture

```mermaid
flowchart LR
    R[Records<br/>value + event + ingested<br/>+ valid window + source] --> G[Guardrails<br/>scope lock + poisoning screen]
    G --> S[(Temporal store<br/>corrections · retractions · conflicts)]
    S --> E[Resolution engine<br/>eligible as of date?<br/>source-aware winner or abstain]
    E --> A[Answer + provenance<br/>conflicts reported]
    A --> L[LLM phrasing, live<br/>validated vs structured result]
    B[Naive baselines<br/>same records] -.-> E
```

```text
src/agent_temporal_memory/
  schemas.py     MemoryRecord / TemporalAnswer (typed, validated)
  store.py       TemporalMemory — the deterministic resolution core
  baselines.py   similarity / latest-ingested / latest-event
  benchmark.py   50 sequences, 5 patterns, fairness notes in the docstring
  agent.py       agent loop: scope → resolve → phrase → validate
  prompts.py     system prompt (separate, inspectable)
  tools.py       typed tool definitions (remember/correct/retract/query/timeline)
  guardrails.py  scope lock, poisoning screen, output validation
  llm.py         live Gemini phrasing (stdlib only, retry on 429)
  seed.py        the Maya Chen demo story
  ui.py          timeline UI (stdlib http.server)
  cli.py         demo | benchmark | ui | ask --as-of
examples/        demo.py · ui.py · build_your_app.py
tests/           19 tests: every trap, guardrails, benchmark, UI
```

## Limitations

- **Metadata is the product.** If event/validity dates or source
  reliability are wrong or missing at ingestion, resolution is only as
  good as that metadata. Extracting them from raw email/chat is upstream
  work this repo deliberately does not fake.
- Reliability is a single number per source, set by you. Real systems
  learn it per source and per predicate.
- One subject/predicate at a time; no cross-fact inference
  ("she moved, so her timezone changed").
- In-memory store; persistence is a dict away (`to_dict()` on every
  record and answer), but no database ships in v0.1.0.
- Similarity baseline is TF-IDF, a stand-in for embedding retrieval; the
  failure mode it demonstrates (lexical/semantic closeness ignoring
  validity) is the same one embeddings have.

## License

MIT — see [LICENSE](LICENSE).
