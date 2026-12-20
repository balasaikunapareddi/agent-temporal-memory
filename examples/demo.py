#!/usr/bin/env python3
"""One-command demo. Live phrasing: TEMPORAL_LIVE_LLM=1 GEMINI_API_KEY=..."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent_temporal_memory.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["demo"]))
