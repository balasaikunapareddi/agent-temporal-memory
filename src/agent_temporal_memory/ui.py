"""Local UI: watch an old email try to overwrite the present.

Run:  python3 examples/ui.py            # http://127.0.0.1:8766
Live model phrasing (real LLM, nothing mocked):
      TEMPORAL_LIVE_LLM=1 GEMINI_API_KEY=<redacted> python3 examples/ui.py

Insert the January email again (ingested 1 July, event in January),
move the as-of date, add your own record, and compare four memory
strategies on the identical records. The system prompt is on the page.
Without a key answers are extractive and labeled offline-deterministic.
"""
from __future__ import annotations
import html
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from . import llm
from .agent import TemporalMemoryAgent
from .baselines import by_latest_event, by_latest_ingested, by_similarity
from .benchmark import run_benchmark
from .prompts import SYSTEM_PROMPT
from .schemas import MemoryRecord
from .seed import DEMO_AS_OF, PREDICATE, SUBJECT, seed_records
from .store import TemporalMemory

_CUSTOM: list[MemoryRecord] = []
_LIVE_CACHE: dict = {}
_T0, _T1 = date(2025, 1, 1), date(2025, 11, 1)


def _pct(d: date) -> float:
    span = (_T1 - _T0).days
    return max(0.0, min(100.0, 100.0 * (d - _T0).days / span))


def _timeline(records, as_of: date) -> str:
    rows = []
    for r in sorted(records, key=lambda x: (x.valid_from, x.ingested_at)):
        end = r.valid_until or _T1
        left, width = _pct(r.valid_from), max(2.0, _pct(end) - _pct(r.valid_from))
        color = {"chat rumor": "#c98a8a"}.get(r.source, "#7fa6c9")
        if r.reliability >= 0.9:
            color = "#6fa287"
        rows.append(
            f"<div class='tl-row'><span class='tl-label'>"
            f"<b>{html.escape(r.value)}</b> · {html.escape(r.source)} "
            f"(rel {r.reliability})</span>"
            f"<span class='tl-track'>"
            f"<span class='tl-bar' style='left:{left:.1f}%;width:{width:.1f}%;"
            f"background:{color}' title='valid {r.valid_from} to "
            f"{r.valid_until or 'open'}'></span>"
            f"<span class='tl-dot' style='left:{_pct(r.event_time):.1f}%' "
            f"title='event {r.event_time}'></span>"
            f"<span class='tl-ing' style='left:{_pct(r.ingested_at):.1f}%' "
            f"title='ingested {r.ingested_at}'></span></span></div>")
    return (f"<div class='tl'><div class='tl-row'><span class='tl-label'></span>"
            f"<span class='tl-track tl-axis'><span style='left:0%'>Jan</span>"
            f"<span style='left:{_pct(date(2025,3,1)):.0f}%'>Mar</span>"
            f"<span style='left:{_pct(date(2025,5,1)):.0f}%'>May</span>"
            f"<span style='left:{_pct(date(2025,7,1)):.0f}%'>Jul</span>"
            f"<span style='left:{_pct(date(2025,9,1)):.0f}%'>Sep</span>"
            f"<span class='tl-asof' style='left:{_pct(as_of):.1f}%' "
            f"title='as of {as_of}'></span></span></div>"
            + "".join(rows)
            + "<p class='small'>Bar = validity window · ● = event time · "
              "◆ = ingestion time · red line = as-of date. The duplicate "
              "January email has a January event but a July ingestion.</p></div>")


def render(as_of: date = DEMO_AS_OF, inserted: bool = True,
           custom: list[MemoryRecord] | None = None) -> str:
    custom = list(_CUSTOM if custom is None else custom)
    records = seed_records(inserted) + custom
    memory = TemporalMemory(records)
    agent = TemporalMemoryAgent(memory)
    question = f"What is {SUBJECT} {PREDICATE}?"
    cache_key = (as_of.isoformat(), inserted, len(custom))
    if llm.live_enabled() and cache_key in _LIVE_CACHE:
        answer = _LIVE_CACHE[cache_key]
    else:
        answer = agent.ask(question, SUBJECT, PREDICATE, as_of)
        if llm.live_enabled():
            _LIVE_CACHE[cache_key] = answer

    def card(title, value, note, ok):
        cls = "ok" if ok else "bad"
        mark = "✓" if ok else "✗"
        return (f"<section class='card {cls}'><h3>{mark} {html.escape(title)}</h3>"
                f"<p class='big'>{html.escape(value or 'abstains')}</p>"
                f"<p class='small'>{html.escape(note)}</p></section>")

    sim = by_similarity(records, question)
    ing = by_latest_ingested(records)
    evt = by_latest_event(records)
    truth = answer.value
    cards = "".join([
        card("Vector similarity", sim.value if sim else None,
             f"most similar text: {sim.source if sim else '-'} — ignores all dates",
             bool(sim and truth and sim.value == truth)),
        card("Latest ingested", ing.value if ing else None,
             f"arrived last: {ing.source if ing else '-'} "
             f"({ing.ingested_at if ing else ''})",
             bool(ing and truth and ing.value == truth)),
        card("Latest event", evt.value if evt else None,
             f"newest event: {evt.source if evt else '-'} "
             f"({evt.event_time if evt else ''}) — future counts as now",
             bool(evt and truth and evt.value == truth)),
        card("Temporal source-aware (this repo)", truth,
             answer.explanation, answer.answered),
    ])

    bench = run_benchmark()["strategies"]
    bench_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{s['current']}</td>"
        f"<td>{s['historical']}</td><td>{s['stale_abstention']}</td>"
        f"<td>{s['provenance']}</td></tr>"
        for name, s in bench.items())

    table = "".join(
        f"<tr><td>{html.escape(r.record_id)}</td><td><b>{html.escape(r.value)}</b></td>"
        f"<td>{r.event_time}</td><td>{r.ingested_at}</td>"
        f"<td>{r.valid_from} → {r.valid_until or 'open'}</td>"
        f"<td>{html.escape(r.source)}</td><td>{r.reliability}</td>"
        f"<td>{html.escape(r.kind)}</td></tr>"
        for r in sorted(records, key=lambda x: x.ingested_at))

    live = llm.live_enabled()
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>Agent Temporal Memory — remembered everything, including things no longer true</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1120px;margin:2rem auto;padding:0 1rem;color:#16324a;background:#f4f8fb}}
section,.card{{background:#fff;border:1px solid #c9d9e6;border-radius:12px;padding:1rem;margin:.7rem 0}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:.7rem}}
.card.ok{{border-color:#6fa287}} .card.bad{{border-color:#c98a8a}}
.big{{font-size:1.5rem;font-weight:700;margin:.3rem 0}} .small{{font-size:.85rem;color:#47657e}}
input,select{{padding:.45rem;margin:.2rem}} button{{padding:.55rem 1.1rem;cursor:pointer}}
table{{border-collapse:collapse;width:100%;font-size:.88rem}} td,th{{border-bottom:1px solid #dbe7f0;padding:.35rem;text-align:left}}
pre{{white-space:pre-wrap;background:#eaf2f8;padding:1rem;border-radius:8px}}
.tl-row{{display:flex;align-items:center;gap:.6rem;margin:.35rem 0}}
.tl-label{{width:240px;font-size:.85rem;text-align:right}}
.tl-track{{position:relative;flex:1;height:20px;background:#eaf2f8;border-radius:6px}}
.tl-bar{{position:absolute;top:5px;height:10px;border-radius:5px;opacity:.85}}
.tl-dot{{position:absolute;top:6px;width:8px;height:8px;border-radius:50%;background:#16324a;transform:translateX(-4px)}}
.tl-ing{{position:absolute;top:5px;width:9px;height:9px;background:#e08a3c;transform:translateX(-4px) rotate(45deg)}}
.tl-axis{{background:transparent;font-size:.75rem;color:#47657e}}
.tl-axis span{{position:absolute}} .tl-asof{{top:0;width:2px;height:20px;background:#c0392b}}
</style></head><body>
<h1>My AI remembered everything. Including things no longer true.</h1>
<p>Maya Chen moved from Denver to Austin in May. A chat rumor says Portland.
Seattle is announced for September. And on 1 July, the old January email
gets imported again. Ask where Maya lives <b>as of {as_of}</b> — three naive
memory strategies give three different wrong answers.</p>
<p>Mode: <b>{'LIVE model: ' + html.escape(llm.model_name()) if live else
'offline-deterministic (set TEMPORAL_LIVE_LLM=1 + GEMINI_API_KEY for live phrasing)'}</b>
· Answer mode: <b>{html.escape(answer.mode)}</b></p>

<form method="get">
<label>As of <input type="date" name="as_of" value="{as_of}"></label>
<label><input type="checkbox" name="inserted" value="1" {'checked' if inserted else ''}>
 old January email re-ingested 1 July</label>
<button>Ask as of this date</button>
<a href="?as_of=2025-02-01&inserted=1">Historical: Feb</a> ·
<a href="?as_of=2025-07-01&inserted=1">Current: Jul</a> ·
<a href="?as_of=2025-10-01&inserted=1">Future becomes true: Oct</a>
</form>

<section><h2>Answer</h2><p class="big">{html.escape(truth or 'Abstains — no current value')}</p>
<p>{html.escape(answer.text)}</p>
<p class="small">Status: {html.escape(answer.status)} · Provenance:
{html.escape(str(answer.provenance))}</p></section>

<div class="cards">{cards}</div>

<section><h2>Timeline — event time vs ingestion time vs validity</h2>
{_timeline(records, as_of)}</section>

<section><h2>Records (identical input to all four strategies)</h2>
<table><tr><th>id</th><th>value</th><th>event</th><th>ingested</th>
<th>valid window</th><th>source</th><th>reliability</th><th>kind</th></tr>
{table}</table></section>

<section><h2>Add your own record</h2>
<form method="get">
<input type="hidden" name="as_of" value="{as_of}">
<input type="hidden" name="inserted" value="{1 if inserted else 0}">
<label>Value <input name="add_value" placeholder="e.g. Chicago" required></label>
<label>Event <input type="date" name="add_event" value="2025-06-01"></label>
<label>Ingested <input type="date" name="add_ingested" value="2025-07-01"></label>
<label>Valid from <input type="date" name="add_valid_from" value="2025-06-01"></label>
<label>Valid until <input type="date" name="add_valid_until"></label>
<label>Source <input name="add_source" value="manual entry"></label>
<label>Reliability <input name="add_reliability" value="0.8" size="4"></label>
<button>Remember it</button> <a href="?reset=1">Reset custom records</a>
</form></section>

<section><h2>Benchmark — 50 sequences, rerun on every page load</h2>
<table><tr><th>strategy</th><th>current</th><th>historical</th>
<th>stale abstention</th><th>provenance</th></tr>{bench_rows}</table>
<p class="small">Out-of-order ingestion, future facts, source conflicts,
corrections with duplicates, expired facts. Same records for everyone.</p></section>

<section><h2>System prompt (inspectable, prompts.py)</h2>
<pre>{html.escape(SYSTEM_PROMPT)}</pre></section>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        params = parse_qs(urlparse(self.path).query)
        if params.get("reset"):
            _CUSTOM.clear(); _LIVE_CACHE.clear()
        as_of_raw = params.get("as_of", [DEMO_AS_OF.isoformat()])[0]
        try:
            as_of = date.fromisoformat(as_of_raw)
        except ValueError:
            as_of = DEMO_AS_OF
        inserted = params.get("inserted", ["1"])[0] == "1"
        if params.get("add_value", [""])[0].strip():
            try:
                _CUSTOM.append(MemoryRecord(
                    record_id=f"custom-{len(_CUSTOM) + 1}",
                    subject=SUBJECT, predicate=PREDICATE,
                    value=params["add_value"][0].strip(),
                    text=f"Manual entry: {params['add_value'][0].strip()}",
                    event_time=params.get("add_event", ["2025-06-01"])[0],
                    ingested_at=params.get("add_ingested", ["2025-07-01"])[0],
                    valid_from=params.get("add_valid_from", ["2025-06-01"])[0],
                    valid_until=params.get("add_valid_until", [""])[0] or None,
                    source=params.get("add_source", ["manual entry"])[0],
                    reliability=float(params.get("add_reliability", ["0.8"])[0]),
                ))
                _LIVE_CACHE.clear()
            except (ValueError, KeyError):
                pass
        page = render(as_of, inserted).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


def main(port: int = 8766) -> int:
    print(f"Agent Temporal Memory UI: http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
