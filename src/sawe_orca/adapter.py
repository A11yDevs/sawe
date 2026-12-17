"""Orca capability adapter.

Observes facts through the Orca and GitHub CLI adapters, then executes at most
one durable dispatch per semantic unit. No application-specific rules: the
authorization policy lives in the external domain definition.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from sawe import coordination
from sawe.engine import Action, Capability
from sawe.journal import Journal, JournalError
from sawe.work_unit import ResourceRef
from sawe_dev import DOMAIN, units

from .github import GitHub, GitHubError
from .orca import Orca, OrcaError, identified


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


# What a human attests in the authorization, because SAWE cannot observe it.
ATTESTATIONS = ("single_launch_within_global_limit", "model_and_account_verified",
                "dependencies_and_exclusive_worktree_verified")
# Whose dispatch identities these are.
EXECUTOR = "orca"

_EXECUTION_ATTRIBUTES = frozenset({"agent", "model", "task_id", "worktree", "effort", "attempt_id"})


def operation_key(config, capability: str, parameters) -> str:
    """Semantic identity of the activity.

    Execution attributes (model, agent, task, worktree, attempt) are attempts of
    the same work, never a second activity. Materially different work (another
    HEAD, target or parameters) keeps a distinct identity.
    """
    # Renewing authority_id must not create a new semantic identity.
    return coordination.operation_key(capability, f'{config["repository"]}#{config["issue"]}',
                                      {k: v for k, v in dict(parameters).items() if k not in _EXECUTION_ATTRIBUTES})


def worktree_ref(host: str | None, path: str | None) -> ResourceRef:
    """The worktree as a resource: a directory of a host, however a selector named it.

    Two workspaces in one directory are the same resource, because their files are.
    """
    return ResourceRef(EXECUTOR, "worktree", f"{quote(host, safe='')}:{path}" if host and path else None)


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
            inventory = self.orca.inventory()
            facts["orca_available"] = True
            observed = tuple(w["dispatchId"] for w in inventory.active)
            facts["capacity_available"] = (inventory.incomplete is None and
                                           self.journal.occupied_slots(observed, EXECUTOR) < self.worker_limit)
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

    def _worktree(self) -> ResourceRef:
        found = self.orca.worktree(self.cfg["worktree"])
        return worktree_ref(found["host"], found["directory"])

    def _recheck(self, action: Action, resource: ResourceRef) -> list[str]:
        """Critical preconditions, again, immediately before the side effect."""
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
            inventory = self.orca.inventory()
            active = len(inventory.active)
            if active >= self.worker_limit:
                problems.append(f"capacity exhausted ({active}/{self.worker_limit})")
            elif inventory.incomplete:
                problems.append(f"capacity not proven: {inventory.incomplete}")
        except OrcaError as exc:
            problems.append(f"orca unavailable: {exc}")
        try:
            if self._worktree() != resource:
                problems.append(f"{self.cfg['worktree']} is no longer the reserved worktree")
        except OrcaError as exc:
            problems.append(f"worktree not identified: {exc}")
        return problems

    def execute(self, action: Action) -> dict:
        cfg = self.cfg
        try:
            inventory = self.orca.inventory()
        except OrcaError as exc:
            raise JournalError(f"orca inventory unavailable: {exc}") from None
        if inventory.incomplete:
            raise JournalError(f"orca inventory incomplete: {inventory.incomplete}")
        observed = tuple(w["dispatchId"] for w in inventory.active)
        try:  # without knowing which one it is, nobody can say that it is free
            resource = self._worktree()
        except OrcaError as exc:
            raise JournalError(f"worktree not identified: {exc}") from None
        unit = units.observe(self.journal, cfg["repository"], issue=cfg["issue"], profile=self.profile)
        return coordination.submit(
            self.journal, key=operation_key(cfg, action.name, action.parameters),
            capability=action.name, target=action.target, parameters=action.parameters,
            recheck=lambda: self._recheck(action, resource),
            start=lambda _: self.orca.worker_start(
                task=cfg["task_id"], worktree=cfg["worktree"], agent=cfg["agent"], model=cfg["model"]),
            identify=lambda receipt: receipt.get("dispatchId"),
            profile=self.profile, resource=resource, executor=EXECUTOR,
            expectation={"execution": {"task": cfg["task_id"], "worktree": cfg["worktree"]}},
            unit=(DOMAIN, unit["unit_id"]), authority_id=cfg.get("authority_id"),
            capacity_limit=self.worker_limit, observed_dispatch_ids=observed)

    def reconcile(self) -> list[dict]:
        return reconcile_operations(self.journal, self.orca)


def reconcile_operations(journal: Journal, orca: Orca) -> list[dict]:
    """Compare pending records with Orca, asking for each dispatch by its id.

    A worker completing is not proof of the task result: success becomes
    ``worker_completed``, never ``committed``. What Orca does not know, or could not
    answer, is reported and left untouched.
    """
    observations = []
    for record in journal.pending():
        if record["executor"] not in ("", EXECUTOR):
            continue  # somebody else's: Orca knows nothing about it
        dispatch = record["dispatch_id"]
        observation = {"operation_id": record["operation_id"], "state": record["state"],
                       "dispatch_id": dispatch or None, "orca": "not_found"}
        if dispatch:
            try:
                worker = orca.seen(dispatch)
                worker = worker and identified(worker, dispatch, "dispatchId")
            except OrcaError as exc:
                worker, observation["orca"], observation["detail"] = None, "unavailable", str(exc)
            if worker:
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
