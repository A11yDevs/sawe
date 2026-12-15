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
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence

from sawe.engine import Capability
from sawe.journal import SLOT_STATES, Journal
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile

from sawe.evidence import collect_reports
from sawe.findings import Snapshot, derive_facts
from sawe.observation import reconstruct, required_states
from sawe.variants import select
from sawe.work_unit import unit_id

from .adapter import OrcaDomain, reconcile_operations, validate_config
from . import acp
from .github import GitHub, GitHubError
from .orca import Orca, OrcaError

CAPABILITIES = frozenset({"dispatch_developer"})
# Capabilities whose worker may be writing a correction.
_CORRECTING = frozenset({"dispatch_developer"})
_OPERATIONAL = ("repository", "issue", "task_id", "worktree", "agent", "model", "worker_limit")


def parameters_digest(parameters: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(dict(parameters), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class ValidatorUnavailable(RuntimeError):
    """The normative validator could not run: the report was not judged."""


class NormativeValidation:
    """Facts need normative validation; without it reports are only observed.

    ACP is optional for the kernel, not for this adapter. Once the validator
    fails to run, the remaining reports are not judged either.
    """

    def __init__(self, validator: Callable[[Mapping[str, Any]], bool] | None):
        self.validator = validator
        self.status = "not_configured" if validator is None else "available"
        self.detail: str | None = None

    def __call__(self, data: Mapping[str, Any]) -> bool | None:
        if self.status != "available":
            return None
        try:
            return self.validator(data)
        except ValidatorUnavailable as exc:
            self.status, self.detail = "unavailable", str(exc)
            return None


def external_validator(path: str, python: str | None = None):
    """Run the installed ACP validator on one envelope. Stays in the integration.

    ``python`` selects an interpreter that has the validator's dependencies. A
    validator that fails to run is an error, never a verdict on the report.
    """
    def validate(data: Mapping[str, Any]) -> bool:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(dict(data), handle, ensure_ascii=False)
            name = handle.name
        try:
            proc = subprocess.run([python or sys.executable, path, name],
                                  capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValidatorUnavailable(f"ACP validator did not run: {type(exc).__name__}") from None
        finally:
            os.unlink(name)
        if proc.returncode != 0 and proc.stderr.strip():
            raise ValidatorUnavailable(f"ACP validator did not run: {proc.stderr.strip()[-300:]}")
        return proc.returncode == 0
    return validate


def _target(config: Mapping[str, Any]) -> str:
    return f'{config.get("repository")}#{config.get("issue")}'


def _target_matches(pattern: str, target: str) -> bool:
    return pattern == target or fnmatch.fnmatchcase(target, pattern)


def _same_repository(reference: Mapping[str, Any], repository: str) -> bool:
    """Closing references may point to another repository; absent means this one."""
    other = reference.get("repository")
    if not isinstance(other, Mapping):
        return True
    return f'{(other.get("owner") or {}).get("login")}/{other.get("name")}' == repository


_TITLE = re.compile(r"([a-z]+)(?:\([^)]*\))?(!)?: ")


def _work_class(config: Mapping[str, Any], pull: Mapping[str, Any]) -> dict[str, Any]:
    """Variant of this PR: class from its title, scope from its changed files."""
    title = _TITLE.match(str(pull.get("title") or ""))
    files = pull.get("files")
    paths = [f["path"] for f in files if isinstance(f, Mapping) and isinstance(f.get("path"), str)
             ] if isinstance(files, list) else []
    complete = bool(paths) and len(paths) == pull.get("changedFiles")  # gh lists at most 100
    return select(config.get("lifecycle") or (), config.get("variants"), name=title[1] if title else None,
                  paths=paths if complete else None, flags=("breaking_change",) if title and title[2] else ())


def _configured_checks(config: Mapping[str, Any], branch: str) -> list[str]:
    """Checks the profile adds to those GitHub requires, for all or some target branches."""
    value = config.get("required_checks") or []
    if isinstance(value, Mapping):
        value = [name for pattern, names in value.items() if fnmatch.fnmatchcase(branch, pattern)
                 for name in (names if isinstance(names, list) else [None])]
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) and name for name in value):
        raise ValueError("required_checks must be a list of names, or map branch patterns to such lists")
    return list(value)


def _delivered(accepted: Sequence[Mapping[str, Any]], at: Snapshot) -> bool:
    """A verified Developer report says the current snapshot was delivered."""
    return any(
        not r.get("unverified") and r["role"] == "developer" and acp.snapshot(r["content"]).matches(at) is True
        and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED" for r in accepted)


def _waived(normalized: acp.Normalized) -> tuple[str, ...]:
    """Review conditions that cannot exist for a class without any review.

    They are waived, not presumed true, and only while nobody assessed the PR
    and no evidence is in doubt.
    """
    if normalized.assessments or normalized.gaps:
        return ()
    return ("all_required_findings_resolved", "correctable_blocking_findings_present",
            "required_reviews_current", "additional_review_required", "merge_recommended")


def _evidential(config: Mapping[str, Any], lifecycle: Sequence[str], report_stages: Mapping[str, str],
                normalized: acp.Normalized) -> list[str]:
    """Lifecycle stages that a published report has to prove for this PR.

    Human stages are decided, not reported; a reassessment only exists once
    there is a correction to assess. Where the class omits the architectural
    review, that reassessment is the Architect's first conclusion.
    """
    human = config.get("human_stages", ["merge"])
    skip = set(human)
    if not any(c.answers for c in normalized.corrections):
        skip.add(report_stages.get("architectural-reassessment"))
    elif report_stages.get("architectural-review") not in lifecycle:
        if any(a.decisive for a in normalized.assessments):  # under either of its report types
            skip.add(report_stages.get("architectural-reassessment"))
    elif not any(c.answers and any(a.decisive and a.report_id in c.responds_to for a in normalized.assessments)
                 for c in normalized.corrections):
        # Corrected before the first consolidation: that consolidation assesses it.
        skip.add(report_stages.get("architectural-reassessment"))
    return [stage for stage in lifecycle if stage not in skip]


def _published_since(artifact: Mapping[str, Any], moment: float) -> bool:
    try:
        published = datetime.fromisoformat(str(artifact.get("snapshot")).replace("Z", "+00:00"))
    except ValueError:
        return False
    return published.tzinfo is not None and published.timestamp() >= int(moment)  # GitHub truncates to seconds


def _operation(record: Mapping[str, Any], reports: Sequence[Mapping[str, Any]],
               normalized: acp.Normalized) -> dict[str, Any]:
    """Associate one operation of this Work Unit with the deliveries it may explain.

    The journal knows the target and when the operation was recorded; ACP does
    not name operations. So the association only excludes: a Developer report
    published before the operation cannot be its outcome. What remains is
    ``consistent``, never proof of causality, and does not change the journal.
    """
    correcting = record["capability"] in _CORRECTING
    deliveries = sorted(
        r["report_id"] for r in reports
        if correcting and not r.get("unverified") and r["role"] == "developer"
        and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED"
        and any(_published_since(a, record["created_at"]) for a in r["artifacts"]))
    finished = record["state"] not in SLOT_STATES
    objective = ("not_assessed" if not correcting or not finished else
                 "delivery_consistent" if deliveries else "unproven")
    answered = {key for c in normalized.corrections if c.report_id in deliveries for key in c.answers}
    return {"operation_id": record["operation_id"], "capability": record["capability"],
            "state": record["state"], "worker": "finished" if finished else "may_be_running",
            "objective": objective, "consistent_deliveries": deliveries, "findings": sorted(answered)}


class OrcaRuntime:
    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8, validator: Callable[[Mapping[str, Any]], bool] | None = None):
        # ``validator`` stands in for the one configured in the profile (tests, embedding).
        self.validator = validator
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

    def _checks(self, config: Mapping[str, Any], repository: str,
                pull: Mapping[str, Any]) -> tuple[list[str] | None, list[str], str | None]:
        """(required checks or None, suites awaiting approval, why something is unknown)."""
        branch = str(pull.get("baseRefName") or "")
        configured = _configured_checks(config, branch)
        if pull.get("state") != "OPEN":
            return configured, [], None  # nothing left to require
        try:
            required = list(dict.fromkeys([*self.github.required_checks(repository, branch), *configured]))
        except GitHubError as exc:
            return None, [], str(exc)
        rollup = pull.get("statusCheckRollup") or []
        if rollup and "missing" not in required_states(rollup, required).values():
            return required, [], None
        try:  # a held workflow publishes no check at all
            return required, self.github.runs_awaiting_approval(repository, str(pull.get("headRefOid"))), None
        except GitHubError as exc:
            return required, [], str(exc)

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
        validation = NormativeValidation(self.validator or (
            external_validator(validator_path, profile.config.get("acp_validator_python"))
            if isinstance(validator_path, str) and validator_path else None))
        accepted, rejected = collect_reports(
            artifacts, repository=repository, pr=pr, validator=validation, versions=versions,
            role_types=profile.config.get("acp_role_types") or acp.ROLE_TYPES)
        # The issue is linked only when the PR verifiably closes it; never presumed.
        closing = [ref.get("number") for ref in (pull.get("closingIssuesReferences") or [])
                   if isinstance(ref, dict)]
        linked = issue if issue in closing else None
        identifier = unit_id(repository, issue=linked) if linked else unit_id(repository, pr=pr)
        journal.upsert_work_unit(identifier, repository, issue=linked, pr=pr, profile=profile.name,
                                 references=(pull.get("url") or "",))
        # Operations target an issue; every issue this PR closes belongs to it.
        numbers = {pr} | {ref["number"] for ref in (pull.get("closingIssuesReferences") or [])
                          if isinstance(ref, dict) and type(ref.get("number")) is int
                          and _same_repository(ref, repository)}
        targets = {f"{repository}#{number}" for number in numbers}
        pending = journal.pending()
        related = [r for r in pending if r.get("target") in targets]
        # ``worker_completed`` says the worker ended, not that its objective was met:
        # it frees the writer, and the outcome is judged only by the reports.
        running = [r for r in related if r["state"] in SLOT_STATES]
        correcting: list[str] | None = [r["operation_id"] for r in running if r["capability"] in _CORRECTING]
        if not correcting and issue and not linked and any(
                r.get("target") == f"{repository}#{issue}" and r["state"] in SLOT_STATES for r in pending):
            correcting = None  # it may belong to this PR: the association is unproven
        report_stages = profile.config.get("report_stages") or {}
        decision_map = profile.config.get("decision_map") or {}
        work_class = _work_class(profile.config, pull)
        reviewer_concludes = report_stages.get("architectural-review") in work_class["omitted"]
        normalized = acp.normalize(accepted, rejected, report_links=profile.config.get("report_links"),
                                   finding_links=profile.config.get("finding_links"),
                                   reviewer_concludes=reviewer_concludes,
                                   located=[acp.publication(a) for a in artifacts])
        operations = [_operation(r, accepted, normalized) for r in related]
        facts = derive_facts(
            assessments=normalized.assessments, corrections=normalized.corrections, gaps=normalized.gaps,
            snapshot=Snapshot(pull.get("headRefOid"), pull.get("baseRefOid")),
            correction_operations=correcting,
            unproven_operations=[o["operation_id"] for o in operations if o["objective"] == "unproven"],
        )
        at = Snapshot(pull.get("headRefOid"), pull.get("baseRefOid"))
        waived = (_waived(normalized) if reviewer_concludes
                  and report_stages.get("technical-review") in work_class["omitted"] else ())
        # With no review to date it, the delivery itself has to be the current one.
        unproven = ([report_stages["implementation-report"]] if waived and "implementation-report" in report_stages
                    and not _delivered(accepted, at) else [])
        types = {r["report_id"]: r["report_type"] for r in accepted}
        conclusions = {types[a.report_id] for a in normalized.assessments if a.decisive}
        required, awaiting, checks_detail = self._checks(profile.config, repository, pull)
        transitions = profile.config.get("transitions")
        if transitions is None:
            transitions = acp.default_transitions(
                report_stages, decision_map,
                consolidated_before=reviewer_concludes or bool(conclusions),
                reviewer_concludes=reviewer_concludes and conclusions <= {"technical-review"})
        result = reconstruct(
            repository=repository, pr=pr, pull=pull, reports=accepted,
            invalid_envelopes=len(rejected),
            lifecycle=_evidential(profile.config, work_class["lifecycle"], report_stages, normalized),
            report_stages=report_stages, decision_map=decision_map,
            work_unit=identifier,
            required_checks=required, awaiting_approval=awaiting, undecided=work_class["undecided"],
            unproven_stages=unproven,
            pending_operations=len(running), facts=facts, transitions=transitions, waived=waived,
        )
        result["findings"] = facts
        result["work_class"] = {**work_class, "waived": list(waived)}
        result["external_references"] = [dict(item) for item in normalized.external]
        result["required_checks"]["detail"] = checks_detail
        result["acp_validation"] = {"status": validation.status, "detail": validation.detail}
        result["operations"] = operations
        result["rejected_reports"] = [{k: v for k, v in item.items() if k != "artifact"} for item in rejected]
        result["profile"] = profile.name
        result["issue_association"] = "verified" if linked else ("unverified" if issue else "none")
        result["work_unit_record"] = journal.get_work_unit(identifier)
        result["pending_operations"] = tuple(r["operation_id"] for r in related)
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
