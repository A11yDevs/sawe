"""``sawe operation close --unanswered``: giving up a review whose call to publish was never answered (1.2.0rc4).

A call that failed after it was sent may have published, and nobody repeats it. Without an answer nothing links it to a
review, so evidence never settles its operation, which holds its Work Unit forever. A human may give it up with an exact
``abandon_operation`` for that call (``grants settle``), and only once the worker ended, the call is old enough to have had
its effect, and the reviews of the PR, all read, have none that could be of it. That is no proof that it published nothing:
the call stays unanswered and the event says that risk. Nothing is sent again, and nothing is told as published.
"""
from __future__ import annotations

import json
import time
from typing import Any, Mapping

from sawe.journal import Journal
from sawe.profile import ProjectProfile
from sawe_dev.operations import moment
from sawe_dev.published import REVIEW, Publication

from .github import GitHubError
from .orca import OrcaError
from .orca import ended as is_over
from .orca import same_execution
from .recovery import CLOCK

RISK = "publication_not_disproven"
WAIT = 600.0  # what a call sent and not answered is given to have its effect, and GitHub to list it


def material(operation_id: str, call_id: str) -> dict[str, Any]:
    """What an authorization to give it up is for: this call of this operation."""
    return {"operation": operation_id, "call": call_id}


def may_be(item: Publication, call: Mapping[str, Any]) -> bool:
    """Whether a review could be the one that the call made. What is not known of it leaves it so."""
    at = moment(item.at)
    if at is not None and at < call["at"] - CLOCK:
        return False
    if item.version is None or item.edited is not False or item.conflicting or item.ambiguous:
        return True  # which text it came with is not known
    return item.version == call["intent"].get("version")


def judged(source: Journal, runtime: Any, profile: ProjectProfile, operation_id: str, now: float) -> dict[str, Any]:
    """Whether a human may give up the one call without an answer of an operation; ``code`` says why not. It writes nothing."""
    row, revision = source.current(operation_id)
    expectation = json.loads(row["expectation"] or "{}")
    said: dict[str, Any] = {"revision": revision}
    if row["state"] != "worker_completed":
        return {**said, "code": "not_worker_completed"}
    if "contract" not in expectation or runtime.unsupported(expectation["contract"]):
        return {**said, "code": "no_contract"}
    calls = [c for c in source.calls(operation_id) if c["unsent"] is None and not c["answer"]]
    if len(calls) != 1:
        return {**said, "code": "several_unanswered" if calls else "nothing_unanswered"}
    call, = calls
    said.update(call=call["call_id"], doubts=call["doubts"])
    if (left := call["at"] + WAIT - now) > 0:
        return {**said, "code": "too_early", "seconds": int(left) + 1}
    try:
        worker = runtime.worker(row["dispatch_id"])
    except OrcaError:
        return {**said, "code": "orca_unavailable"}
    if not same_execution(worker, expectation["execution"]):
        return {**said, "code": "another_execution"}
    if is_over(worker["liveness"]) is not True:
        return {**said, "code": "worker_not_ended"}
    try:
        published = runtime.read(profile, expectation["pr"], row["target"].partition("#")[0]).published
    except GitHubError:
        return {**said, "code": "pr_not_read"}
    if published.missing or published.integrity:
        return {**said, "code": "pr_not_read"}
    reviews = [item for item in published.items if item.kind == REVIEW]
    said["read"] = {"reviews": len(reviews)}
    if found := [item.number for item in reviews if may_be(item, call)]:
        return {**said, "code": "may_be_published", "reviews": found}
    return {**said, "code": None}


def shown(said: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in said.items() if k in ("call", "seconds", "read", "reviews")}


def evidence(said: Mapping[str, Any]) -> dict[str, Any]:
    """What the event keeps of it, with the risk that the human took."""
    return {"source": "github", **shown(said), "at": time.time(), "risk": RISK}
