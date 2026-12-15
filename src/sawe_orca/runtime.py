"""Orca integration runtime for the generic SAWE CLI.

Supplies adapters and environment probes; the kernel keeps parsing, policy
evaluation and the durable journal.

Authorization is checked against the *effective* operation (profile merged with
per-operation overrides), never against a partial view that later overrides can
change. Bindings are mandatory for real operations.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from typing import Any, Mapping

from sawe.engine import Capability
from sawe.journal import Journal
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile

from sawe.evidence import acp_reports, invalid_envelopes
from sawe.findings import Snapshot, derive_facts
from sawe.observation import reconstruct
from sawe.work_unit import unit_id

from .adapter import OrcaDomain, reconcile_operations, validate_config
from . import acp
from .github import GitHub, GitHubError
from .orca import Orca, OrcaError

CAPABILITIES = frozenset({"dispatch_developer"})
_OPERATIONAL = ("repository", "issue", "task_id", "worktree", "agent", "model", "worker_limit")


def parameters_digest(parameters: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(dict(parameters), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def external_validator(path: str):
    """Run the installed ACP validator on one envelope. Stays in the integration."""
    def validate(data: Mapping[str, Any]) -> bool:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(dict(data), handle, ensure_ascii=False)
            name = handle.name
        try:
            proc = subprocess.run([sys.executable, path, name], capture_output=True, text=True, timeout=60)
            return proc.returncode == 0
        finally:
            os.unlink(name)
    return validate


def _target(config: Mapping[str, Any]) -> str:
    return f'{config.get("repository")}#{config.get("issue")}'


def _target_matches(pattern: str, target: str) -> bool:
    return pattern == target or fnmatch.fnmatchcase(target, pattern)


class OrcaRuntime:
    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8):
        self.orca, self.github = orca or Orca(), github or GitHub()
        # Hard ceiling authorized on this host; a profile may not exceed it.
        self.worker_limit = worker_limit

    def _effective(self, profile: ProjectProfile, parameters: Mapping[str, Any]) -> dict[str, Any]:
        return {**profile.config, **parameters}

    def _authorize(self, name: str, profile: ProjectProfile, authorization: Mapping[str, Any],
                   parameters: Mapping[str, Any], effective: Mapping[str, Any]) -> int:
        for field in _OPERATIONAL:
            if field in authorization:
                raise ValueError(f"authorization must not set operational field: {field}")
        if authorization.get("profile") != profile.name:
            raise ValueError(f"authorization not bound to profile {profile.name}")
        target = _target(effective)
        pattern = authorization.get("target")
        if not isinstance(pattern, str) or not _target_matches(pattern, target):
            raise ValueError(f"authorization not bound to target {target}")
        capabilities = authorization.get("capabilities")
        if not isinstance(capabilities, list) or name not in capabilities:
            raise ValueError(f"authorization does not cover capability {name}")
        digest = authorization.get("parameters_digest")
        if digest is None:
            raise ValueError("authorization requires parameters_digest over the effective operation")
        if digest is not None:
            relevant = {k: effective[k] for k in ("repository", "issue", "task_id", "worktree", "agent", "model")
                        if k in effective}
            if digest != parameters_digest(relevant):
                raise ValueError("authorization bound to other effective parameters")
        limit = profile.config.get("worker_limit", self.worker_limit)
        if type(limit) is not int or limit <= 0:
            raise ValueError("worker_limit must be a positive integer")
        capacity = min(limit, self.worker_limit)
        if "capacity_limit" in authorization:
            bound = authorization["capacity_limit"]
            if type(bound) is not int or bound <= 0:
                raise ValueError("capacity_limit must be a positive integer")
            capacity = min(capacity, bound)
        return capacity

    def capability(self, adapter: str, name: str, spec: Mapping[str, Any], *, profile: ProjectProfile,
                   authorization: Mapping[str, Any], parameters: Mapping[str, Any],
                   journal: Journal) -> Capability:
        if name not in CAPABILITIES:
            raise ValueError(f"unsupported capability: {name}")
        if adapter != "orca":
            raise ValueError(f"unsupported adapter: {adapter}")
        effective = self._effective(profile, parameters)
        capacity = self._authorize(name, profile, authorization, parameters, effective)
        config = validate_config({**effective, **authorization})
        return OrcaDomain(config, journal, self.orca, self.github,
                          worker_limit=capacity, profile=profile.name).capability(name)

    def next(self, journal: Journal, profile: ProjectProfile, pr: int,
             repository: str | None = None) -> Mapping[str, Any]:
        """Read-only reconstruction of one PR's logical state and next transition."""
        profile_repository = profile.config.get("repository")
        if not isinstance(profile_repository, str) or not profile_repository:
            raise ValueError("profile config requires repository")
        if repository is not None and repository != profile_repository:
            raise ValueError(f"target repository {repository} does not match profile {profile_repository}")
        repository = profile_repository
        issue = profile.config.get("issue")
        issue = issue if type(issue) is int and issue > 0 else None
        pull = self.github.pull_request_state(repository, pr)
        artifacts = self.github.pull_artifacts(pull)
        versions = frozenset(profile.config.get("acp_versions") or ["1.0"])
        validator_path = profile.config.get("acp_validator")
        validator = external_validator(validator_path) if isinstance(validator_path, str) and validator_path else None
        reports = acp_reports(artifacts, repository=repository, pr=pr, validator=validator,
                              role_types=profile.config.get("acp_role_types"), versions=versions)
        invalid = invalid_envelopes(artifacts, repository=repository, pr=pr, versions=versions)
        # The issue is linked only when the PR verifiably closes it; never presumed.
        closing = [ref.get("number") for ref in (pull.get("closingIssuesReferences") or [])
                   if isinstance(ref, dict)]
        linked = issue if issue in closing else None
        identifier = unit_id(repository, issue=linked) if linked else unit_id(repository, pr=pr)
        journal.upsert_work_unit(identifier, repository, issue=linked, pr=pr, profile=profile.name,
                                 references=(pull.get("url") or "",))
        targets = {f"{repository}#{pr}"} | ({f"{repository}#{issue}"} if linked else set())
        operations = tuple(r["operation_id"] for r in journal.pending() if r.get("target") in targets)
        result = reconstruct(
            repository=repository, pr=pr, pull=pull, reports=reports,
            invalid_envelopes=len(invalid),
            lifecycle=profile.config.get("lifecycle") or (),
            report_stages=profile.config.get("report_stages") or {},
            decision_map=profile.config.get("decision_map") or {},
            work_unit=identifier,
            required_checks=profile.config.get("required_checks") or (),
            pending_operations=len(operations),
        )
        normalized = acp.normalize_reports(artifacts, validator=validator)
        finding_links = profile.config.get("finding_links") or {}
        report_links = profile.config.get("report_links") or {}
        facts = derive_facts(
            findings=[f for report in normalized for f in report["findings"]],
            corrections=acp.corrections(normalized, report_links),
            reassessments=acp.reassessments(normalized, report_links),
            snapshot=Snapshot(pull.get("headRefOid"), pull.get("baseRefOid")),
            active_operations=len(operations),
        )
        result["findings"] = facts
        result["profile"] = profile.name
        result["issue_association"] = "verified" if linked else ("unverified" if issue else "none")
        result["work_unit_record"] = journal.get_work_unit(identifier)
        result["pending_operations"] = operations
        return result

    def status(self, journal: Journal) -> Mapping[str, Any]:
        result: dict[str, Any] = {"journal": journal.summary()}
        try:
            workers = self.orca.workers()
            active = self.orca.active_workers(workers)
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
