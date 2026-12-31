"""The four decision tables that are versioned, each as a ``Table`` read from its own JSON (Q1-07)."""
from __future__ import annotations

import json
from pathlib import Path

from reconciliation_tables import H, O, S
from sawe.qualification import Table

MODEL = json.loads((Path(__file__).parent / "fixtures/planning/model_verification.json").read_text(encoding="utf-8"))
M = Table(MODEL["dims"], MODEL["rows"], first=True)
TABLES = {"S": S, "O": O, "H": H, "M": M}
