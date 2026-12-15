"""Orca capability adapter.

Observes facts through the Orca and GitHub CLI adapters, then executes at most
one durable dispatch per semantic unit. No application-specific rules: the
authorization policy lives in the external domain definition.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sawe.engine import Action, Capability
from sawe.journal import Journal, JournalError

from .github import GitHub, GitHubError
from .orca import Orca, OrcaError


def validate_config(cfg):
    for key in ("repository", "task_id", "worktree", "agent", "model", "expires_at"):
        if not isinstance(cfg.get(key), str) or not cfg[key] or cfg[key].startswith("-"):
            raise ValueError(f"invalid {key}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", cfg["repository"]):
        raise ValueError("invalid repository")
    if type(cfg.get("issue")) is not int or cfg["issue"] <= 0:
        raise ValueError("invalid issue")
    if not cfg["task_id"].startswith("task_") or not cfg["worktree"].startswith("identity:"):
        raise ValueError("require existing task and exact worktree identity")
    expires = datetime.fromisoformat(cfg["expires_at"])
    if expires.tzinfo is None:
        raise ValueError("expiry must contain timezone")
    return cfg


def load_config(path: Path):
    return validate_config(json.loads(path.read_text()))


# Whose dispatch identities these are.
EXECUTOR = "orca"

_EXECUTION_ATTRIBUTES = frozenset({"agent", "model", "task_id", "worktree", "effort", "attempt_id"})


def operation_key(config, capability: str, parameters) -> str:
    """Semantic identity of the activity.

    Execution attributes (model, agent, task, worktree, attempt) are attempts of
    the same work, never a second activity. Materially different work (another
    HEAD, target or parameters) keeps a distinct identity.
    """
    unit = {
        # Renewing authority_id must not create a new semantic identity.
        "capability": capability,
        "target": f'{config["repository"]}#{config["issue"]}',
        "parameters": {k: v for k, v in dict(parameters).items() if k not in _EXECUTION_ATTRIBUTES},
    }
    return hashlib.sha256(
        json.dumps(unit, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def legacy_operation_key(config, capability: str, parameters) -> str:
    """Identity used before v0.1.x removed authority_id from the key."""
    unit = {
        "authority": config.get("authority_id") or f'{config["repository"]}#{config["issue"]}',
        "capability": capability,
        "target": f'{config["repository"]}#{config["issue"]}',
        "parameters": {k: v for k, v in dict(parameters).items() if k not in _EXECUTION_ATTRIBUTES},
    }
    return hashlib.sha256(
        json.dumps(unit, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class OrcaDomain:
    def __init__(self, config, journal: Journal, orca: Orca | None = None,
                 github: GitHub | None = None, worker_limit: int = 8, profile: str | None = None):
        self.cfg, self.journal = config, journal
        self.orca, self.github = orca or Orca(), github or GitHub()
        self.worker_limit, self.profile = worker_limit, profile
        self.target = f'{config["repository"]}#{config["issue"]}'

    SUPPORTED = {"dispatch_developer"}

    def capability(self, name: str) -> Capability:
        if name not in self.SUPPORTED:
            raise ValueError(f"unsupported capability: {name}")
        return Capability(self.observe, self.execute)

    def _active(self, workers) -> int:
        return len(self.orca.active_workers(workers))

    def observe(self, action: Action) -> dict:
        cfg = self.cfg
        facts = {"authorized": False, "issue_open": False, "orca_available": False,
                 "unused": False, "capacity_available": False, "no_duplicate": False,
                 "budget_attested": False, "profile_attested": False, "prerequisites_attested": False}
        try:
            facts["issue_open"] = self.github.issue(cfg["repository"], cfg["issue"]).get("state") == "OPEN"
        except GitHubError:
            return facts
        try:
            workers = self.orca.workers()
            facts["orca_available"] = True
            observed = tuple(w["dispatchId"] for w in self.orca.active_workers(workers) if w.get("dispatchId"))
            facts["capacity_available"] = self.journal.occupied_slots(observed, EXECUTOR) < self.worker_limit
        except OrcaError:
            return facts
        expires = datetime.fromisoformat(cfg["expires_at"])
        facts["authorized"] = (cfg.get("approved") is True and action.target == self.target
                               and datetime.now(timezone.utc) < expires)
        existing = self.journal.by_key(operation_key(cfg, action.name, action.parameters))
        facts["unused"] = existing is None
        facts["no_duplicate"] = existing is None or existing["state"] in ("failed", "not_committed", "abandoned")
        facts["budget_attested"] = cfg.get("single_launch_within_global_limit") is True
        facts["profile_attested"] = cfg.get("model_and_account_verified") is True
        facts["prerequisites_attested"] = cfg.get("dependencies_and_exclusive_worktree_verified") is True
        return facts

    def _revalidate(self, action: Action, record: dict) -> None:
        """Recheck critical preconditions immediately before the side effect."""
        problems = []
        if self.cfg.get("approved") is not True:
            problems.append("not approved")
        if action.target != self.target:
            problems.append(f"target mismatch: {action.target} != {self.target}")
        if action.name not in self.SUPPORTED:
            problems.append(f"unsupported capability: {action.name}")
        if datetime.now(timezone.utc) >= datetime.fromisoformat(self.cfg["expires_at"]):
            problems.append("authorization expired")
        try:
            if self.github.issue(self.cfg["repository"], self.cfg["issue"]).get("state") != "OPEN":
                problems.append("issue not open")
        except GitHubError as exc:
            problems.append(f"github unavailable: {exc}")
        try:
            active = self._active(self.orca.workers())
            if active >= self.worker_limit:
                problems.append(f"capacity exhausted ({active}/{self.worker_limit})")
        except OrcaError as exc:
            problems.append(f"orca unavailable: {exc}")
        if problems:
            self.journal.mark(record["operation_id"], "not_committed", detail="; ".join(problems)[:500])
            raise JournalError("preconditions failed: " + "; ".join(problems))

    def execute(self, action: Action) -> dict:
        cfg = self.cfg
        try:
            workers = self.orca.workers()
        except OrcaError as exc:
            raise JournalError(f"orca inventory unavailable: {exc}") from None
        active = self.orca.active_workers(workers)
        observed = tuple(w["dispatchId"] for w in active if w.get("dispatchId"))
        prior = self.journal.find_active(action.target, action.name, action.parameters)
        if prior is not None and prior["operation_key"] != operation_key(cfg, action.name, action.parameters):
            raise JournalError(
                f"operation already recorded under another identity: {prior['operation_id']} ({prior['state']})"
            )
        record, created = self.journal.reserve(
            operation_key=operation_key(cfg, action.name, action.parameters),
            capability=action.name, target=action.target, parameters=action.parameters,
            profile=self.profile, resource=cfg["worktree"], task=cfg["task_id"], executor=EXECUTOR,
            authority_id=cfg.get("authority_id"), capacity_limit=self.worker_limit,
            observed_dispatch_ids=observed,
        )
        operation_id = record["operation_id"]
        if not created:
            if record["state"] in ("failed", "not_committed"):
                raise JournalError(f"operation {operation_id} is {record['state']}; reopen it explicitly before retrying")
            raise JournalError(f"operation already recorded: {operation_id} ({record['state']})")
        self._revalidate(action, record)
        attempt_id = self.journal.begin_attempt(operation_id)
        try:
            receipt = self.orca.worker_start(
                task=cfg["task_id"], worktree=cfg["worktree"], agent=cfg["agent"], model=cfg["model"],
            )
        except BaseException as exc:
            self.journal.record_failure(operation_id, attempt_id, f"{type(exc).__name__}: {exc}")
            raise
        dispatch_id = receipt.get("dispatchId") if isinstance(receipt, dict) else None
        if not isinstance(dispatch_id, str) or not dispatch_id:
            detail = "invalid dispatch receipt: dispatchId missing"
            self.journal.record_failure(operation_id, attempt_id, detail)
            raise JournalError(detail)
        self.journal.record_receipt(operation_id, attempt_id, receipt, dispatch_id=dispatch_id)
        return receipt

    def reconcile(self) -> list[dict]:
        return reconcile_operations(self.journal, self.orca)


def reconcile_operations(journal: Journal, orca: Orca) -> list[dict]:
    """Compare pending records with Orca by exact dispatch identity.

    A worker completing is not proof of the task result: success becomes
    ``worker_completed``, never ``committed``. Ambiguous matches are reported
    and left untouched.
    """
    workers = orca.workers()
    observations = []
    for record in journal.pending():
        receipt = json.loads(record["receipt"]) if record.get("receipt") else {}
        dispatch = receipt.get("dispatchId") or record.get("dispatch_id")
        if not dispatch:
            for attempt in reversed(journal.attempts(record["operation_id"])):
                if attempt.get("receipt"):
                    dispatch = json.loads(attempt["receipt"]).get("dispatchId")
                    if dispatch:
                        break
        observation = {"operation_id": record["operation_id"], "state": record["state"],
                       "dispatch_id": dispatch or None, "orca": "not_found"}
        if dispatch and not record.get("dispatch_id"):
            journal.attach_dispatch(record["operation_id"], dispatch, receipt or None)
            if record["state"] == "intended":
                # The attempt receipt proves a dispatch was submitted; that is a
                # separate, explicit transition from recovering its identity.
                journal.mark(record["operation_id"], "submitted", receipt=receipt or None,
                             detail="recovered from persisted attempt")
        if dispatch:
            matches = [w for w in workers if w.get("dispatchId") == dispatch]
            if len(matches) > 1:
                observation["orca"] = "ambiguous"
                observation["matches"] = [w.get("terminal") for w in matches]
            elif matches:
                worker = matches[0]
                observation["orca"] = {"state": worker.get("state"), "liveness": worker.get("liveness")}
                if worker.get("state") == "succeeded" and worker.get("liveness") == "exited":
                    # Worker ended: release computational resources. Success of the
                    # worker is not proof of the task result or delivery.
                    journal.mark(record["operation_id"], "worker_completed",
                                 detail="worker exited; task result not proven")
                    observation["reconciled"] = "worker_completed"
                elif worker.get("state") == "succeeded":
                    observation["liveness"] = worker.get("liveness")
                elif worker.get("state") in ("failed", "cancelled") and worker.get("liveness") == "exited":
                    # A followed operation has effects to check before it is settled.
                    settled = "worker_completed" if record.get("origin") == "external" else "failed"
                    journal.mark(record["operation_id"], settled, detail=f"orca reported {worker.get('state')}")
                    observation["reconciled"] = settled
        observations.append(observation)
    return observations
