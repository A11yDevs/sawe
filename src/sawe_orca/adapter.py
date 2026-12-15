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


def operation_key(config, capability: str, parameters) -> str:
    unit = {
        "authority": config.get("authority_id") or f'{config["repository"]}#{config["issue"]}',
        "capability": capability,
        "target": f'{config["repository"]}#{config["issue"]}',
        "agent": config["agent"],
        "model": config["model"],
        "parameters": dict(parameters),
    }
    return hashlib.sha256(
        json.dumps(unit, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class OrcaDomain:
    def __init__(self, config, journal: Journal, orca: Orca | None = None,
                 github: GitHub | None = None, worker_limit: int = 8):
        self.cfg, self.journal = config, journal
        self.orca, self.github = orca or Orca(), github or GitHub()
        self.worker_limit = worker_limit
        self.target = f'{config["repository"]}#{config["issue"]}'

    def capability(self, name: str) -> Capability:
        return Capability(self.observe, self.execute)

    def observe(self, action: Action) -> dict:
        cfg = self.cfg
        facts = {"authorized": False, "issue_open": False, "orca_available": False,
                 "unused": False, "capacity_available": False, "no_duplicate": False,
                 "budget_attested": False, "profile_attested": False, "prerequisites_attested": False}
        try:
            issue = self.github.issue(cfg["repository"], cfg["issue"])
            facts["issue_open"] = issue.get("state") == "OPEN"
        except GitHubError:
            return facts
        try:
            workers = self.orca.workers()
            facts["orca_available"] = True
            active = [w for w in workers if w.get("state") not in ("succeeded", "failed", "stopped", "cancelled")
                      and w.get("liveness") not in ("exited",)]
            facts["capacity_available"] = len(active) < self.worker_limit
        except OrcaError:
            return facts
        expires = datetime.fromisoformat(cfg["expires_at"])
        facts["authorized"] = (cfg.get("approved") is True and action.target == self.target
                               and datetime.now(timezone.utc) < expires)
        key = operation_key(cfg, action.name, action.parameters)
        existing = self.journal.by_key(key)
        facts["unused"] = existing is None
        facts["no_duplicate"] = existing is None or existing["state"] in ("failed", "not_committed", "abandoned")
        facts["budget_attested"] = cfg.get("single_launch_within_global_limit") is True
        facts["profile_attested"] = cfg.get("model_and_account_verified") is True
        facts["prerequisites_attested"] = cfg.get("dependencies_and_exclusive_worktree_verified") is True
        return facts

    def execute(self, action: Action) -> dict:
        cfg = self.cfg
        key = operation_key(cfg, action.name, action.parameters)
        record, created = self.journal.reserve(
            operation_key=key, capability=action.name, target=action.target,
            parameters=action.parameters, authority_id=cfg.get("authority_id"),
        )
        operation_id = record["operation_id"]
        if not created:
            raise JournalError(f"operation already recorded: {operation_id} ({record['state']})")
        try:
            receipt = self.orca.worker_start(
                task=cfg["task_id"], worktree=cfg["worktree"], agent=cfg["agent"], model=cfg["model"],
            )
        except BaseException as exc:
            # A failed side effect can be ambiguous: fence it, never retry blindly.
            self.journal.mark(operation_id, "uncertain", detail=f"{type(exc).__name__}: {exc}"[:500])
            raise
        self.journal.mark(operation_id, "submitted", receipt=receipt, detail="receipt_received")
        return receipt

    def reconcile(self) -> list[dict]:
        return reconcile_operations(self.journal, self.orca)


def reconcile_operations(journal: Journal, orca: Orca) -> list[dict]:
    """Compare pending records with Orca's observed state; never infer success."""
    workers = orca.workers()
    observations = []
    for record in journal.pending():
        receipt = json.loads(record["receipt"]) if record.get("receipt") else {}
        dispatch, task = receipt.get("dispatchId"), receipt.get("taskId")
        matches = [w for w in workers
                   if (dispatch and w.get("dispatchId") == dispatch) or (task and w.get("taskId") == task)]
        observation = {"operation_id": record["operation_id"], "state": record["state"],
                       "dispatch_id": dispatch or None, "orca": "not_found"}
        if matches:
            worker = matches[0]
            observation["orca"] = {"state": worker.get("state"), "liveness": worker.get("liveness")}
            if worker.get("state") == "succeeded":
                journal.mark(record["operation_id"], "committed", detail="orca reported succeeded")
                observation["reconciled"] = "committed"
            elif worker.get("state") in ("failed", "cancelled"):
                journal.mark(record["operation_id"], "failed", detail=f"orca reported {worker.get('state')}")
                observation["reconciled"] = "failed"
        observations.append(observation)
    return observations
