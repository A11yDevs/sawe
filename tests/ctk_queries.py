"""Three queries of SAWE as capabilities of the CTK, through the handlers of its CLI (SEP-0005, C1, 7), and a composition of them
(C2, 8). Only tests use it.

The profile and the folders are of the context that the host resolved, and never of the payload.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from ctk import QUERY, Binding, Outcome, Provider, compose, step
from sawe import cli
from sawe.composition import Composition
from sawe.journal import JournalReading
from sawe.planning import PlanningError

STATES = ["intended", "submitted", "worker_completed", "uncertain", "committed", "failed", "not_committed", "abandoned"]
PLANS = {"plan_found": "ok", "goal_satisfied": "ok", "unsolvable_in_model": "blocked", "search_limit": "unknown", "abstain": "unknown",
         "invalid_model": "error"}  # the outcome of each status of ``plan``: the table of the inventory, 3.1
WORD, OR_NULL = {"type": "string"}, {"type": ["string", "null"]}


def _of(required: str, open: bool = False, **properties) -> dict:
    return {"type": "object", "properties": properties, "required": required.split(), "additionalProperties": open}


def _plan(*statuses: str) -> dict:
    step = _of("action human_only", True, action=WORD, stage=OR_NULL, human_only={"type": "boolean"})
    reason = _of("code", True, code=WORD)
    return _of("status shadow domain steps reasons", True, status={"enum": list(statuses)}, shadow={"const": True}, domain=WORD,
               steps={"type": "array", "items": step}, reasons={"type": "array", "items": reason})


TYPES = {
    "sawe.nothing@1": _of(""),
    "sawe.domains@1": _of("domains", domains={"type": "array", "items": WORD}),
    "sawe.operation-name@1": _of("operation", operation={**WORD, "description": "Its id, or the one of its dispatch"}),
    "sawe.operation@1": _of(
        "operation_id state capability target profile domain unit_id dispatch_id events", True, operation_id=WORD, state={"enum": STATES},
        capability=WORD, target=WORD, profile=OR_NULL, domain=WORD, unit_id=WORD, dispatch_id=OR_NULL,
        events={"type": "array", "items": _of("at kind", True, at={"type": "number"}, kind=WORD)}),
    "sawe.plan-request@1": _of("target", target=WORD, goal={**WORD, "description": "By default, the one of the catalog"},
                               max_depth={"type": "integer", "minimum": 1}, max_states={"type": "integer", "minimum": 1}),
    "sawe.plan@1": _plan(*(s for s, outcome in PLANS.items() if outcome == "ok")),
    "sawe.no-plan@1": _plan(*(s for s, outcome in PLANS.items() if outcome != "ok")),
}


# From an operation to what the plan of its work unit is now. The step in the middle is there because a step takes the whole
# result of the one before: nothing in a composition chooses a field (C2-02).
REPLAN = compose(step("operation", "workflow.operation@1"), step("unit", "workflow.unit-of@1"), step("plan", "workflow.plan@1"),
                 input_type="sawe.operation-name@1", output_type="sawe.plan@1", limits={"maxCalls": 3, "timeoutMs": 10_000})


@dataclass(frozen=True)
class Host:
    """What the host resolved for this call."""
    config_dir: Path
    state_dir: Path
    profile: str


class _Reading(cli.Context):
    @cached_property
    def journal(self):  # a copy: a query creates no journal (inventory, 4.2)
        copy = JournalReading(self.journal_path)
        if not copy.available:
            copy.close()
            raise ValueError("the journal could not be read")
        return copy


def queries(runtimes) -> Provider:
    composition = Composition(runtimes, (), cli.COMMANDS)

    def context(call, **asked) -> _Reading:
        host = call.context
        return _Reading(argparse.Namespace(config_dir=host.config_dir, state_dir=host.state_dir, profile=host.profile,
                                           authorization=None, config=None, **asked), composition)

    def domains(value, call):
        return cli._domain(context(call, cmd="domain", domain_cmd="list"))

    def operation(value, call):
        ctx = context(call, cmd="operation", operation=value["operation"])
        with closing(ctx.journal):
            if (ctx.journal.get(value["operation"]) or ctx.journal.by_dispatch(value["operation"])) is None:
                return Outcome("error", reasons=({"code": "UNKNOWN_OPERATION"},))
            return cli._show(ctx)

    def plan(value, call):
        asked = {"goal": None, "max_depth": 8, "max_states": 1000, **value}
        try:
            answer = cli._plan(context(call, cmd="plan", pddl=False, ir=False, bindings=False, **asked))
        except PlanningError:
            return Outcome("error", reasons=({"code": "PLANNING_NOT_ENABLED"},))
        status = PLANS[answer["status"]]
        if status == "ok":
            return answer
        # A reason of the envelope has a code and a message; what else SAWE says of it is in the details.
        reasons = ({"code": "INVALID_MODEL"},) if status == "error" else tuple(
            {k: v for k, v in one.items() if k in ("code", "message")} for one in answer["reasons"])
        return Outcome(status, reasons=reasons, details=answer)

    def unit_of(value, call):  # the plan is of the profile of the host: a unit of another one can have the same name
        if value["profile"] != call.context.profile:
            return Outcome("blocked", reasons=({"code": "OF_ANOTHER_PROFILE"},))
        return {"target": value["unit_id"]}

    def one(name, takes, gives, run, description, definition=None, **more):
        return Binding({"id": name, "descriptorVersion": 1, "description": description, "inputType": takes, "outputType": gives,
                        "effects": {"class": QUERY}, **more}, QUERY, run, definition=definition)
    return Provider("sawe", TYPES, (
        one("domain.list@1", "sawe.nothing@1", "sawe.domains@1", domains, "The installed domains."),
        one("workflow.operation@1", "sawe.operation-name@1", "sawe.operation@1", operation, "One recorded operation, with its events."),
        one("workflow.plan@1", "sawe.plan-request@1", "sawe.plan@1", plan, "A plan in shadow mode. It authorizes nothing.",
            detailsType="sawe.no-plan@1"),
        one("workflow.unit-of@1", "sawe.operation@1", "sawe.plan-request@1", unit_of, "The work unit of an operation, to be planned."),
        one("workflow.replan@1", "sawe.operation-name@1", "sawe.plan@1", None, "The plan, now, of the work unit of an operation.",
            definition=REPLAN.to_definition())))
