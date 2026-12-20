#!/usr/bin/env python3
"""Build an app on your own facts: remember, correct, retract, ask as-of."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent_temporal_memory import TemporalMemoryApp

app = TemporalMemoryApp()
app.remember("Maya Chen", "home city", "Denver",
             event_time="2025-01-10", ingested_at="2025-01-12",
             source="email", reliability=0.7, record_id="email-jan")
app.remember("Maya Chen", "home city", "Austin",
             event_time="2025-05-01", ingested_at="2025-05-02",
             source="HR system", reliability=0.95, record_id="hr-may")
# The old January email gets imported again in July. Naive memory flips
# back to Denver; temporal memory knows its event time is January.
app.remember("Maya Chen", "home city", "Denver",
             event_time="2025-01-10", ingested_at="2025-07-01",
             source="email (duplicate import)", reliability=0.7,
             record_id="email-jan-duplicate")
# A wrong phone number, corrected, and a rumor retracted:
app.remember("Maya Chen", "phone number", "555-0101",
             event_time="2025-01-10", ingested_at="2025-01-11",
             source="email", reliability=0.7, record_id="phone-wrong")
app.correct("phone-wrong", "555-0142", event_time="2025-02-15",
            ingested_at="2025-02-16", source="directory service",
            reliability=0.95)

for as_of in ("2025-02-01", "2025-07-01"):
    ans = app.ask("Where does Maya live?", "Maya Chen", "home city", as_of)
    print(f"as of {as_of}: {ans.value}  ({ans.explanation})")
ans = app.ask("Maya's phone?", "Maya Chen", "phone number", "2025-07-01")
print(f"phone (corrected): {ans.value}  ({ans.explanation})")
# What did we believe in January, before the correction arrived?
ans = app.ask("Maya's phone?", "Maya Chen", "phone number", "2025-01-20",
              known_at="2025-01-20")
print(f"phone as believed on 2025-01-20: {ans.value}")
