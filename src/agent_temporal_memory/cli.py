"""CLI: demo | benchmark | ui | ask --as-of YYYY-MM-DD"""
from __future__ import annotations
import argparse
import json

from .agent import TemporalMemoryAgent
from .benchmark import run_benchmark
from .seed import PREDICATE, SUBJECT, seed_memory


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agent-temporal-memory")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("demo")
    sub.add_parser("benchmark")
    ui = sub.add_parser("ui"); ui.add_argument("--port", type=int, default=8766)
    ask = sub.add_parser("ask")
    ask.add_argument("--as-of", default="2025-07-01")
    ask.add_argument("--known-at", default=None)
    args = parser.parse_args(argv)

    if args.cmd == "benchmark":
        print(json.dumps(run_benchmark(), indent=2))
        return 0
    if args.cmd == "ui":
        from .ui import main as ui_main
        return ui_main(args.port)
    agent = TemporalMemoryAgent(seed_memory(include_old_email_duplicate=True))
    if args.cmd == "ask":
        ans = agent.ask(f"What is {SUBJECT} {PREDICATE}?", SUBJECT, PREDICATE,
                        args.as_of, known_at=args.known_at)
        print(ans.text)
        print(f"[{ans.mode}] status={ans.status} provenance={ans.provenance}")
        return 0
    # demo (default)
    print("My AI remembered everything. Including things no longer true.\n")
    for label, as_of in [("Historical (Feb 2025)", "2025-02-01"),
                         ("Current (Jul 2025, old email re-ingested)", "2025-07-01"),
                         ("After the move (Oct 2025)", "2025-10-01")]:
        ans = agent.ask(f"What is {SUBJECT} {PREDICATE}?", SUBJECT, PREDICATE, as_of)
        print(f"{label}: {ans.value}  [{ans.mode}]")
        print(f"  {ans.explanation}\n")
    bench = run_benchmark()["strategies"]
    print("Benchmark, 50 sequences (current / historical / stale-abstain / provenance):")
    for name, s in bench.items():
        print(f"  {name:18s} {s['current']:>6}  {s['historical']:>6}  "
              f"{s['stale_abstention']:>6}  {s['provenance']:>7}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
