"""What the table of §3 of the specification of ``workflow.plan.check@1`` says of a proposal, written from the table alone (VP-01).

It takes the declarations of a domain and what was read as data, and imports nothing of SAWE: if it did, that the two agree
would prove nothing. An unknown is ``None`` in the facts, and is never taken for ``False``.
"""
from __future__ import annotations

LONGEST = 64  # steps
GUARDS = {"conflicting_operation_pending": False, "operation_outcome_unproven": False}
ENVELOPE = {"invalid_proposal": "refused", "limit": "refused", "stale": "unknown", "unknown": "unknown", "inadmissible": "blocked", "valid": "ok"}


def malformed(proposal, catalog, declared):
    if proposal.get("catalog") not in (None, f"{catalog['id']}@{catalog['version']}"):
        return {("another_catalog",)}
    found = set()
    if proposal.get("goal") is not None and proposal["goal"] not in catalog["goals"]:
        found.add(("unknown_goal",))
    offered = {a["transition"] for a in catalog["actions"]}
    for i, step in enumerate(proposal["steps"]):
        if step["action"] not in offered:
            found.add(("unknown_action", i))
        else:
            found |= {("another_binding", i, k) for k in ("capability", "purpose")
                      if k in step and step[k] != declared[step["action"]].get(k)}
    return found


def expected(proposal, *, catalog, transitions, human, facts, base, held=(), unsupported=()):
    """(status, reasons as tuples, steps as (action, admitted, what of it is predicted)). ``unsupported``: the codes of the reading."""
    declared = {t["name"]: t for t in transitions}
    if wrong := malformed(proposal, catalog, declared):  # 1
        return "invalid_proposal", wrong, []
    if len(proposal["steps"]) > LONGEST:  # 2
        return "limit", {("too_many_steps",)}, []
    if proposal.get("based_on") is not None and proposal["based_on"] != base:  # 3
        return "stale", {("base_changed",)}, []
    reasons = {(code,) for code in unsupported} | {("guard_unproven", f) for f, v in GUARDS.items() if facts[f] is not v}
    if reasons:  # 4
        return "unknown", reasons, []
    now, moved, steps = dict(facts), set(), []
    effects = {a["transition"]: a["effects"] for a in catalog["actions"]}
    for i, step in enumerate(proposal["steps"]):
        name = step["action"]
        needs = {**GUARDS, **declared[name]["requires"], **(human if declared[name].get("human_only") else {})}
        predicted = sorted(f for f in needs if f in moved)
        contrary = {("requirement_unmet", i, f) for f, v in needs.items() if now[f] is not None and now[f] != v}
        if name in held:
            contrary.add(("not_allowed_at_snapshot", i))
        missing = {("requirement_unknown", i, f) for f in needs if now[f] is None}
        if contrary:  # 5
            return "inadmissible", contrary, [*steps, (name, False, predicted)]
        if missing:  # 6
            return "unknown", missing, [*steps, (name, None, predicted)]
        steps.append((name, True, predicted))
        for f, v in effects[name].items():
            now[f] = v
            moved.add(f)
    wanted = catalog["goals"][proposal.get("goal") or catalog["default_goal"]]
    contrary = {("goal_not_reached", f) for f, v in wanted.items() if now[f] is not None and now[f] != v}
    if contrary:  # 7
        return "inadmissible", contrary, steps
    if missing := {("goal_unknown", f) for f in wanted if now[f] is None}:  # 8
        return "unknown", missing, steps
    return "valid", set(), steps  # 9
