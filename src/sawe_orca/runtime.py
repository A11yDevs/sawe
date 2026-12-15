"""Orca integration runtime for the generic SAWE CLI.

Supplies adapters and environment probes; the kernel keeps parsing, policy
evaluation and the durable journal.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from sawe.engine import Capability
from sawe.journal import Journal
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile

from .adapter import OrcaDomain, reconcile_operations, validate_config
from .github import GitHub, GitHubError
from .orca import Orca, OrcaError

AUTHORIZATION_ONLY = ("profile", "target", "parameters_digest", "capacity_limit")


def parameters_digest(parameters: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(dict(parameters), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class OrcaRuntime:
    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8):
        self.orca, self.github = orca or Orca(), github or GitHub()
        self.worker_limit = worker_limit

    def _bind(self, profile: ProjectProfile, authorization: Mapping[str, Any],
              parameters: Mapping[str, Any], capacity: int) -> int:
        target = f'{profile.config.get("repository")}#{profile.config.get("issue")}'
        if "profile" in authorization and authorization["profile"] != profile.name:
            raise ValueError(f"authorization bound to another profile: {authorization['profile']}")
        if "target" in authorization and authorization["target"] != target:
            raise ValueError(f"authorization bound to another target: {authorization['target']}")
        if "parameters_digest" in authorization and authorization["parameters_digest"] != parameters_digest(parameters):
            raise ValueError("authorization bound to other parameters")
        if "capacity_limit" in authorization:
            limit = authorization["capacity_limit"]
            if type(limit) is not int or limit <= 0:
                raise ValueError("capacity_limit must be a positive integer")
            capacity = min(capacity, limit)
        return capacity

    def capability(self, adapter: str, name: str, spec: Mapping[str, Any], *, profile: ProjectProfile,
                   authorization: Mapping[str, Any], parameters: Mapping[str, Any],
                   journal: Journal) -> Capability:
        if adapter != "orca":
            raise ValueError(f"unsupported adapter: {adapter}")
        overlap = sorted(set(profile.config) & set(authorization))
        if overlap:
            raise ValueError(f"authorization must not redefine profile configuration: {', '.join(overlap)}")
        bad = sorted(set(parameters) & set(AUTHORIZATION_ONLY) | (set(parameters) & {
            "approved", "expires_at", "single_launch_within_global_limit",
            "model_and_account_verified", "dependencies_and_exclusive_worktree_verified"}))
        if bad:
            raise ValueError(f"parameters must not carry authorization fields: {', '.join(bad)}")
        limit = profile.config.get("worker_limit", self.worker_limit)
        if type(limit) is not int or limit <= 0:
            raise ValueError("worker_limit must be a positive integer")
        capacity = self._bind(profile, authorization, parameters, limit)
        config = validate_config({**profile.config, **parameters, **authorization})
        return OrcaDomain(config, journal, self.orca, self.github,
                          worker_limit=capacity, profile=profile.name).capability(name)

    def status(self, journal: Journal) -> Mapping[str, Any]:
        result: dict[str, Any] = {"journal": journal.summary()}
        try:
            workers = self.orca.workers()
            active = [w for w in workers if w.get("state") not in ("succeeded", "failed", "stopped", "cancelled")
                      and w.get("liveness") != "exited"]
            result["workers"] = {"total": len(workers), "active": len(active),
                                 "items": [{k: w.get(k) for k in ("dispatchId", "taskId", "state", "liveness")}
                                           for w in active[:20]]}
        except OrcaError as exc:
            result["workers"] = {"error": str(exc)}
        return result

    def reconcile(self, journal: Journal) -> list[Mapping[str, Any]]:
        return reconcile_operations(journal, self.orca)

    def doctor(self, layout: ConfigLayout) -> list[Mapping[str, Any]]:
        checks: list[dict[str, Any]] = []
        try:
            status = self.orca.status()
            checks.append({"check": "orca", "ok": True,
                           "app_running": (status.get("app") or {}).get("running")})
        except OrcaError as exc:
            checks.append({"check": "orca", "ok": False, "detail": str(exc)})
        try:
            self.github.auth_status()
            checks.append({"check": "gh-auth", "ok": True})
        except GitHubError as exc:
            checks.append({"check": "gh-auth", "ok": False, "detail": str(exc)})
        try:
            workers = self.orca.workers()
            checks.append({"check": "orca-workers", "ok": True, "count": len(workers)})
        except OrcaError as exc:
            checks.append({"check": "orca-workers", "ok": False, "detail": str(exc)})
        return checks
