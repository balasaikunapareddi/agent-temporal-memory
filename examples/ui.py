#!/usr/bin/env python3
"""UI at http://127.0.0.1:8766 — insert the old email, move the as-of date."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent_temporal_memory.ui import main

if __name__ == "__main__":
    raise SystemExit(main())
