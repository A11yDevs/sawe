"""Orca integration runtime for the generic SAWE CLI.

Supplies adapters and environment probes; the kernel keeps parsing, policy
evaluation and the durable journal.
"""
from __future__ import annotations

from typing import Any, Mapping

from sawe.engine import Capability
from sawe.journal import Journal
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile

from .adapter import OrcaDomain, reconcile_operations, validate_config
from .github import GitHub, GitHubError
from .orca import Orca, OrcaError


class OrcaRuntime:
    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8):
        self.orca, self.github = orca or Orca(), github or GitHub()
        self.worker_limit = worker_limit

    def capability(self, adapter: str, name: str, spec: Mapping[str, Any], *, profile: ProjectProfile,
                   authorization: Mapping[str, Any], journal: Journal) -> Capability:
        if adapter != "orca":
            raise ValueError(f"unsupported adapter: {adapter}")
        overlap = sorted(set(profile.config) & set(authorization))
        if overlap:
            raise ValueError(f"authorization must not redefine profile configuration: {', '.join(overlap)}")
        config = validate_config({**profile.config, **authorization})
        limit = profile.config.get("worker_limit", self.worker_limit)
        if type(limit) is not int or limit <= 0:
            raise ValueError("worker_limit must be a positive integer")
        return OrcaDomain(config, journal, self.orca, self.github, worker_limit=limit).capability(name)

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
