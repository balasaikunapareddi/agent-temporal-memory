"""Typed tool definitions for the agent loop."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict


TOOLS = [
    Tool("remember", "Store a fact with event time, ingestion time, "
         "validity window, source and reliability.",
         {"type": "object", "properties": {
             "subject": {"type": "string"}, "predicate": {"type": "string"},
             "value": {"type": "string"}, "event_time": {"type": "string"},
             "ingested_at": {"type": "string"}, "valid_from": {"type": "string"},
             "valid_until": {"type": ["string", "null"]},
             "source": {"type": "string"}, "reliability": {"type": "number"}},
          "required": ["subject", "predicate", "value", "event_time",
                       "ingested_at", "valid_from"]}),
    Tool("correct", "Store a correction that supersedes an earlier record.",
         {"type": "object", "properties": {
             "supersedes": {"type": "string"}, "value": {"type": "string"}},
          "required": ["supersedes", "value"]}),
    Tool("retract", "Withdraw an earlier record as wrong/never true.",
         {"type": "object", "properties": {"retracts": {"type": "string"}},
          "required": ["retracts"]}),
    Tool("query_as_of", "Resolve subject/predicate as of a date, optionally "
         "as known at an earlier ingestion cutoff (belief history).",
         {"type": "object", "properties": {
             "subject": {"type": "string"}, "predicate": {"type": "string"},
             "as_of": {"type": "string"}, "known_at": {"type": ["string", "null"]}},
          "required": ["subject", "predicate", "as_of"]}),
    Tool("timeline", "List every record for subject/predicate with its "
         "event/ingestion/validity times and provenance.",
         {"type": "object", "properties": {
             "subject": {"type": "string"}, "predicate": {"type": "string"}},
          "required": ["subject", "predicate"]}),
]
