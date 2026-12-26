"""The eight decision tables that are versioned, each as a ``Table`` read from its own JSON (Q1-07)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from reconciliation_tables import H, O, S
from sawe.qualification import Table

BINDING, RECOVERY, MODEL, GUIDED = (
    json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))
    for name in ("binding/tables.json", "recovery/tables.json", "planning/model_verification.json", "guided/table_g.json"))

# Table G does not declare its dimensions. They are written here by hand, from G1-01 and from the guards (D-G1-3) and not
# from its rows: a value that were missing in all of them would not be missed.
G_DIMS = {
    # what the planner answered: only the first is a plan to take a step of, and the second needs none
    "status": ["plan_found", "goal_satisfied", "abstain", "invalid_model", "search_limit", "unsolvable_in_model"],
    "reasons": [False, True],  # whether it gave a reason to abstain
    "bindings_status": ["complete", "broken", None],  # of the actions to what is installed; null: it was not said
    "comparison": ["agree", "diverge", "abstain"],  # of the plan with what ``propose`` recommends
    "human_only": [False, True],  # whether only a human may take the first step
    "predicted_only": [False, True],  # whether the first step rests on an effect that was predicted and not observed
    "confirm": [None, "equal", "different"],  # the digest a human confirmed, next to the one of the proposal; null: none
}


def by_case(dims: Mapping[str, Sequence[Any]], cases: Sequence[Mapping[str, Any]]) -> Table:
    """A table whose combinations are written one by one: each case is a row of its own, that says what the case says."""
    return Table(dims, [{"id": str(n), "when": {k: [case[k]] for k in dims}, "says": case} for n, case in enumerate(cases)])


C, K = by_case(RECOVERY["c_dims"], RECOVERY["c_cases"]), by_case(RECOVERY["k_dims"], RECOVERY["k_cases"])
VQ, G = by_case(BINDING["dims"], BINDING["cases"]), by_case(G_DIMS, GUIDED["rows"])
M = Table(MODEL["dims"], MODEL["rows"], first=True)
TABLES = {"S": S, "O": O, "H": H, "V/Q": VQ, "C": C, "K": K, "M": M, "G": G}
