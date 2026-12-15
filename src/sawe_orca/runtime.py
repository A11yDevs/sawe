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
import time
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence

from sawe.engine import Capability
from sawe.journal import ASSOCIATIONS, SLOT_STATES, Journal, JournalError
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile

from sawe.evidence import collect_reports
from sawe.findings import Snapshot, derive_facts, validate_transitions
from sawe.managed import (ALLOWED, ASKS, DENIED, OPEN_STATES, PROVEN, UNKNOWN, assess, compatibility, comply,
                          next_state, unaccepted)
from sawe.observation import reconstruct, required_states
from sawe.variants import select
from sawe.work_unit import unit_id

from .adapter import OrcaDomain, reconcile_operations, validate_config
from . import acp, managed
from .github import GitHub, GitHubError
from .opencode import OpenCode
from .orca import Orca, OrcaError
from .pi import Pi
from .transcript import RuntimeEvidenceError, Session, evaluate

CAPABILITIES = frozenset({"dispatch_developer"})
# Not a capability SAWE executes: what a human authorizes to give an operation up.
ABANDON = "abandon_operation"
# Capabilities whose worker may be writing a correction.
_CORRECTING = frozenset({"dispatch_developer"})
_OPERATIONAL = ("repository", "issue", "pr", "task_id", "worktree", "agent", "model", "worker_limit")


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
    return f'{config.get("repository")}#{config.get("issue", config.get("pr"))}'


def _target_matches(pattern: str, target: str) -> bool:
    return pattern == target or fnmatch.fnmatchcase(target, pattern)


def _same_repository(reference: Mapping[str, Any], repository: str) -> bool:
    """Closing references may point to another repository; absent means this one."""
    other = reference.get("repository")
    if not isinstance(other, Mapping):
        return True
    return f'{(other.get("owner") or {}).get("login")}/{other.get("name")}' == repository


# PRs read to trace findings a delivery attributes to another one.
_MENTIONS_READ = 5


def _run_id(check: Mapping[str, Any]) -> int | None:
    """Check run id of a GitHub Actions job, the last part of its address."""
    match = re.search(r"/(?:job|runs)/(\d+)(?:\?.*)?$", str(check.get("detailsUrl") or ""))
    return int(match[1]) if match else None


_TITLE = re.compile(r"([a-z]+)(?:\([^)]*\))?(!)?: ")


def _declared_impact(body: Any, declaration: str) -> bool | None:
    """``<declaration>: none`` or ``: present`` on a line of the PR description.

    Template comments are not statements, and contradicting lines state nothing.
    """
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", str(body or ""), flags=re.S)
    pattern = rf"^[ \t>*_-]*{re.escape(declaration)}[ \t*_]*:[ \t*_]*(none|present)\b[ \t.*_]*$"
    stated = {value.lower() for value in re.findall(pattern, text, flags=re.I | re.M)}
    return stated == {"present"} if len(stated) == 1 else None


def _work_class(config: Mapping[str, Any], pull: Mapping[str, Any], paths: Sequence[str] | None) -> dict[str, Any]:
    """Variant of this PR: class from its title, scope from its files, impact from its description."""
    title = _TITLE.match(str(pull.get("title") or ""))
    variants = config.get("variants")
    impact = variants.get("impact") if isinstance(variants, Mapping) else None
    stated = (_declared_impact(pull.get("body"), str(impact.get("declaration")))
              if isinstance(impact, Mapping) else None)
    return select(config.get("lifecycle") or (), variants, name=title[1] if title else None, paths=paths,
                  flags=("breaking_change",) if title and title[2] else (), impact=stated)


def _configured_checks(config: Mapping[str, Any], branch: str) -> list[str]:
    """Checks the profile adds to those GitHub requires, for all or some target branches."""
    value = config.get("required_checks") or []
    if isinstance(value, Mapping):
        value = [name for pattern, names in value.items() if fnmatch.fnmatchcase(branch, pattern)
                 for name in (names if isinstance(names, list) else [None])]
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) and name for name in value):
        raise ValueError("required_checks must be a list of names, or map branch patterns to such lists")
    return list(value)


def _delivered(accepted: Sequence[Mapping[str, Any]], head: Any) -> bool:
    """The Developer's deliveries lead from an implementation-report to the current HEAD.

    Each correction-report continues the delivery of its ``previous_head_sha``. The
    base is not part of it: when only the base moves, nothing new was delivered.
    """
    deliveries = [r["content"] for r in accepted if not r.get("unverified") and r["role"] == "developer"
                  and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED"]
    seen, reached = set(), {head}
    while reached - seen:
        seen |= reached
        here = [d for d in deliveries if d["head_sha"] in reached]
        if any(d["report_type"] == "implementation-report" for d in here):
            return True
        reached = {d.get("previous_head_sha") for d in here} - {None}
    return False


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

    A followed operation has one assessment, the recorded one. For the others the
    journal knows only the target and when they were recorded, and ACP does not
    name operations: the association excludes older Developer reports, and what
    remains is ``consistent``, never proof of causality.
    """
    finished = record["state"] not in SLOT_STATES
    if record.get("origin") == "external":
        expectation, seen = json.loads(record["expectation"]), json.loads(record["observation"] or "{}")
        worker = (seen.get("worker") or {}).get("status")
        ended = worker == "ended" or (worker is None and finished)
        objective = (seen.get("objective") or {}).get("status", "unproven" if ended else "pending")
        delivery = seen.get("delivery") or {}
        deliveries = sorted(r for strength in ("confirmed", "associated", "consistent")
                            for r in delivery.get(strength, ()))
        answering = set(delivery.get("confirmed", ()))
        followed = {"purpose": expectation["purpose"], "role": expectation["role"],
                    "compliance": (seen.get("compliance") or {}).get("status", "unknown"),
                    "checks": (seen.get("compliance") or {}).get("checks") or dict.fromkeys(managed.CHECKS, UNKNOWN),
                    "delivery": delivery.get("status", "none"),
                    # Once its slot is free, only a worker known to have ended and a proven
                    # objective let the next transition go; compliance is judged for each one.
                    "unresolved": finished and not (ended and objective == PROVEN)}
    else:
        correcting, followed, ended = record["capability"] in _CORRECTING, {}, finished
        deliveries = sorted(
            r["report_id"] for r in reports
            if correcting and not r.get("unverified") and r["role"] == "developer"
            and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED"
            and any(_published_since(a, record["created_at"]) for a in r["artifacts"]))
        objective = ("not_assessed" if not correcting or not finished else
                     "delivery_consistent" if deliveries else "unproven")
        answering = set(deliveries)
    answered = {key for c in normalized.corrections if c.report_id in answering for key in c.answers}
    return {"operation_id": record["operation_id"], "capability": record["capability"],
            "state": record["state"], "worker": "finished" if ended else "may_be_running",
            "objective": objective, "consistent_deliveries": deliveries, "findings": sorted(answered), **followed}


class OrcaRuntime:
    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8, validator: Callable[[Mapping[str, Any]], bool] | None = None,
                 runtimes: Mapping[str, Any] | None = None):
        # ``validator`` stands in for the one configured in the profile (tests, embedding).
        self.validator = validator
        self.orca, self.github = orca or Orca(), github or GitHub()
        # Agent runtimes whose own records say what a dispatch did, by Orca agent id.
        self.runtimes = {"opencode": OpenCode(), "pi": Pi()} if runtimes is None else dict(runtimes)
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
            relevant = {k: effective[k] for k in ("repository", "issue", "pr", "task_id", "worktree", "agent", "model")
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

    def _paths(self, config: Mapping[str, Any], repository: str, pr: int,
               pull: Mapping[str, Any]) -> list[str] | None:
        if config.get("variants") is None:
            return None
        try:
            return self.github.pull_request_paths(repository, pr, pull.get("changedFiles"))
        except GitHubError:
            return None  # the class cannot be verified

    def _locator(self, config: Mapping[str, Any], repository: str, pr: int, validation: NormativeValidation,
                 versions: frozenset[str]) -> Callable[..., Mapping[str, Any] | None]:
        """Looks for a finding in the PRs that a delivery mentions, only when one needs it."""
        statements: dict[tuple[str, int], tuple[set, dict[str, list[str]]]] = {}

        def read(target: tuple[str, int]) -> tuple[set, dict[str, list[str]]]:
            if target not in statements:
                statements[target] = (set(), {})
                if len(statements) > _MENTIONS_READ:
                    return statements[target]
                try:
                    artifacts = self.github.pull_artifacts(self.github.pull_request_state(*target))
                except GitHubError:
                    return statements[target]  # an issue, or not readable: nothing is verified
                reports, _ = collect_reports(
                    artifacts, repository=target[0], pr=target[1], validator=validation, versions=versions,
                    role_types=config.get("acp_role_types") or acp.ROLE_TYPES)
                found: dict[str, list[str]] = {}
                for report in reports:
                    if not report.get("unverified") and report["report_type"] in acp.ASSESSMENT_TYPES:
                        for item in report["content"].get("findings") or ():
                            found.setdefault(item.get("id"), []).append(report["report_id"])
                statements[target] = ({acp.publication(a) for a in artifacts}, found)
            return statements[target]

        def locate(local_id: str, mentions: Sequence[str], answered: set) -> Mapping[str, Any] | None:
            sources = []
            for mention in mentions:
                name, _, number = mention.rpartition("#")
                target = (name or repository, int(number))
                if target == (repository, pr) or (name and "/" not in name):
                    continue
                publications, found = read(target)
                if local_id in found and answered <= publications:
                    sources.append({"repository": target[0], "pr": target[1], "reports": found[local_id]})
            return sources[0] if len(sources) == 1 else None
        return locate

    def _checks(self, config: Mapping[str, Any], repository: str, pull: Mapping[str, Any],
                ) -> tuple[Mapping[str, Any], list[Any] | None, list[str], str | None]:
        """(pull, required checks or None, suites awaiting approval, why something is unknown)."""
        branch, head = str(pull.get("baseRefName") or ""), str(pull.get("headRefOid"))
        configured = [{"name": name, "app": None} for name in _configured_checks(config, branch)]
        if pull.get("state") != "OPEN":
            return pull, configured, [], None  # nothing left to require
        try:
            required = self.github.required_checks(repository, branch)
        except GitHubError as exc:
            return pull, None, [], str(exc)
        names = {item["name"].lower() for item in required}
        required += [item for item in configured if item["name"].lower() not in names]
        rollup, detail = pull.get("statusCheckRollup") or [], None
        if rollup and any(item["app"] is not None for item in required):
            try:
                applications = self.github.check_applications(repository, head)
                rollup = [{**check, "app": applications.get(_run_id(check))} for check in rollup]
                pull = {**pull, "statusCheckRollup": rollup}
            except GitHubError as exc:
                detail = str(exc)  # without the application, a pinned check stays unknown
        awaiting: list[str] = []
        if "missing" in required_states(rollup, required).values():
            try:
                awaiting = self.github.runs_awaiting_approval(repository, head)
            except GitHubError as exc:
                detail = str(exc)
        return pull, required, awaiting, detail

    def _read(self, profile: ProjectProfile, pr: int, repository: str | None) -> tuple:
        """One PR with its published reports, validated."""
        profile_repository = profile.config.get("repository")
        if not isinstance(profile_repository, str) or not profile_repository:
            raise ValueError("profile config requires repository")
        if repository is not None and repository != profile_repository:
            raise ValueError(f"target repository {repository} does not match profile {profile_repository}")
        repository = profile_repository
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
        return repository, pull, artifacts, versions, validation, accepted, rejected

    def register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, *,
                 findings: Sequence[str] = (), snapshot: Mapping[str, Any] | None = None,
                 authorization: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
        """Record a dispatch that already happened, with what it is expected to achieve.

        ``target`` is a PR, or the issue of a Work Unit that has none yet.
        """
        spec = managed.purpose(profile.config, purpose)
        findings, authorization = sorted(set(findings)), authorization or {}
        repository, _, number = target.partition("#")
        if repository != profile.config.get("repository"):
            raise ValueError(f"target repository {repository} does not match profile {profile.config.get('repository')}")
        asked = {"profile": profile.name, "target": target, "purpose": purpose, "findings": findings,
                 "snapshot": dict(snapshot) if snapshot else None, "authority": authorization.get("authority_id")}
        known = journal.by_dispatch(dispatch)
        if known is not None:
            return self._registered(known, asked)
        if "findings_answered" in spec["effects"] and not findings:
            raise ValueError(f"purpose {purpose} needs the finding keys it has to address")
        worker = self.orca.worker(dispatch)
        started_at, running = managed.moment(worker["started_at"]), worker["liveness"] != "exited"
        if started_at is None:
            raise OrcaError(f"invalid dispatch date for {dispatch}")
        issue = pr = result = None
        if self.github.is_pull_request(repository, int(number)):
            pr = int(number)
        else:
            issue = int(number)
            identifier = unit_id(repository, issue=issue)
            pr = (journal.get_work_unit(identifier) or {}).get("pr")
        if pr is not None:
            result = self.next(journal, profile, pr, repository=repository)
            identifier = result["work_unit"]
            issue = issue or (journal.get_work_unit(identifier) or {}).get("issue")
        unknown = sorted(set(findings) - {i["key"] for i in result["findings"]["items"]} if result else findings)
        if unknown:
            raise ValueError(f"findings not stated in {target}: {', '.join(unknown)}")
        if snapshot is not None:
            start = {**snapshot, "source": "declared"}
        elif result is None:  # nothing was published yet
            start = {"head": None, "base": None, "source": "no_pull_request"}
        elif not running:  # what it found is no longer observable
            start = {"head": None, "base": None, "source": "unknown"}
        else:
            start = {"head": result["snapshot"]["head"], "base": result["snapshot"]["base"], "source": "observed"}
        execution = {key: worker[key] for key in ("run", "task", "dispatch", "worktree", "runtime", "model")}
        expectation = {
            **spec, "work_unit": identifier, "issue": issue, "pr": pr, "snapshot": start, "findings": findings,
            "started_at": started_at, "execution": execution,
            "configuration": {"at": time.time(), "running": running,
                              "permissions": self._permissions(execution, spec["profiles"], spec["requires"], [])},
            "authority": self._authority(profile, spec["capability"], repository, issue, pr, execution,
                                         authorization, at=started_at, own="issue" if result is None else
                                         "pr" if pr == int(number) else "issue",
                                         association=(result or {}).get("issue_association"))}
        if result is None:
            journal.upsert_work_unit(identifier, repository, issue=issue, profile=profile.name)
        record, created = journal.adopt(
            operation_key=f"external:{dispatch}", capability=spec["capability"], target=target,
            dispatch_id=dispatch, run_id=worker["run"], task=worker["task"], profile=profile.name,
            worktree=f'id:{worker["worktree"]}' if spec["writes"] else None,
            authority_id=expectation["authority"].get("id"), expectation=expectation)
        return {"created": True, **self._described(record)} if created else self._registered(record, asked)

    def _registered(self, record: Mapping[str, Any], asked: Mapping[str, Any]) -> dict[str, Any]:
        """The existing record of a dispatch, if it was registered as it is being asked now."""
        before = json.loads(record["expectation"] or "{}")
        start = before.get("snapshot") or {}
        recorded = {"profile": record["profile"], "target": record["target"], "purpose": before.get("purpose"),
                    "findings": before.get("findings"), "snapshot": {k: start.get(k) for k in ("head", "base")},
                    "authority": (before.get("authority") or {}).get("id")}
        different = [k for k, v in asked.items() if v != recorded[k] and not (k in ("snapshot", "authority") and not v)]
        if different or record["origin"] != "external":
            raise JournalError(f"dispatch already recorded as {record['operation_id']} with other values:"
                               f" {', '.join(different) or 'origin'}")
        return {"created": False, **self._described(record)}

    def _permissions(self, execution: Mapping[str, Any], profiles: Sequence[str],
                     requires: Sequence[Mapping[str, str]], notes: list[str]) -> dict[str, Any]:
        """What the runtime says now about the required actions, by profile; {} if it does not."""
        runtime = self.runtimes.get(execution["runtime"]["launched"])
        found = {}
        for name in profiles if runtime is not None else ():
            try:
                answer = runtime.permissions(managed.directory(execution["worktree"]), name, requires)
                if answer is not None:
                    found[name] = answer
            except RuntimeEvidenceError as exc:
                notes.append(str(exc))
        return found

    def _authority(self, profile: ProjectProfile, capability: str, repository: str, issue: int | None,
                   pr: int | None, execution: Mapping[str, Any], authorization: Mapping[str, Any],
                   *, at: float, own: str, association: str | None) -> dict[str, Any]:
        """Whether an existing authorization covers this. It is recorded; it allows nothing by itself.

        It names the issue or the PR of the Work Unit, and each under its own name:
        the number of a PR is never taken for an issue. When it names the one that
        was not the target (``own``), it is worth what associates the two.
        """
        if authorization.get("approved") is not True:
            return {"status": "not_provided"}
        known = {"id": authorization.get("authority_id"), "expires_at": authorization.get("expires_at")}
        expires = managed.moment(known["expires_at"])
        reasons = [] if expires is not None and at < expires else ["authorization expired"]
        for kind, number in (("issue", issue), ("pr", pr)):
            if number is None or expires is None or at >= expires:
                continue
            effective = {"repository": repository, kind: number, "task_id": execution["task"],
                         "worktree": f'id:{execution["worktree"]}', "agent": execution["runtime"]["launched"],
                         "model": execution["model"]["launched"]}
            try:
                self._authorize(capability, profile, authorization, effective, effective)
                return {**known, "status": "covered", "bound_to": kind,
                        **({} if kind == own else {"association": association})}
            except ValueError as exc:
                reasons.append(f"{kind}: {exc}")
        return {**known, "status": "not_covered", "reason": "; ".join(reasons)}

    @staticmethod
    def _described(record: Mapping[str, Any]) -> dict[str, Any]:
        return {"operation_id": record["operation_id"], "state": record["state"], "target": record["target"],
                "expectation": json.loads(record["expectation"] or "null"),
                "observation": json.loads(record["observation"] or "null")}

    @staticmethod
    def _followed(profile: ProjectProfile, operation: Mapping[str, Any]) -> dict[str, Any]:
        if operation["origin"] != "external":
            raise ValueError(f"{operation['operation_id']} was not registered from an external dispatch")
        if operation["profile"] != profile.name:
            raise ValueError(f"{operation['operation_id']} belongs to profile {operation['profile']}")
        return json.loads(operation["expectation"])

    def associate(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  pr: int) -> Mapping[str, Any]:
        """Tell which PR came out of an operation that started from an issue."""
        expectation = self._followed(profile, operation)
        if expectation["issue"] is None:
            raise ValueError(f"{operation['operation_id']} already started from a PR")
        repository = operation["target"].partition("#")[0]
        pull = self.github.pull_request_state(repository, pr)
        closes = any(ref.get("number") == expectation["issue"] and _same_repository(ref, repository)
                     for ref in pull.get("closingIssuesReferences") or ())
        return journal.associate(operation["operation_id"], expectation["work_unit"], pr,
                                 "closes_issue" if closes else "declared")

    def _created(self, repository: str, session: Session, notes: list[str]) -> int | None:
        """The PR this dispatch created: GitHub dates it while the command that names it ran."""
        created = []
        for number, spans in sorted(session.pulls(repository).items())[:_MENTIONS_READ]:
            try:
                at = managed.moment(self.github.pull_created_at(repository, number))
            except GitHubError as exc:
                notes.append(str(exc))
                continue
            if at is not None and any(began <= at <= ended for began, ended in spans):
                created.append(number)
        return created[0] if len(created) == 1 else None

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]:
        """Observe a followed operation: its worker, what it delivered and whether that is its objective."""
        expectation = self._followed(profile, operation)
        before = json.loads(operation["observation"] or "{}")
        repository = operation["target"].partition("#")[0]
        if operation["state"] not in OPEN_STATES:
            return self._described(operation)  # settled: what was proven then is not judged again
        execution, notes = expectation["execution"], []
        try:
            worker = self.orca.worker(operation["dispatch_id"])
            ended = None if worker["liveness"] == "unverifiable" else worker["liveness"] == "exited"
            claimed = worker["state"]
        except OrcaError as exc:
            notes.append(str(exc))
            ended, claimed = (True, None) if operation["state"] == "worker_completed" else (None, None)

        session, seen = None, before.get("session")
        runtime = self.runtimes.get(execution["runtime"]["launched"])
        if runtime is None:
            notes.append(f"no evidence is read from the runtime {execution['runtime']['launched']}")
        else:
            try:
                session = runtime.session(managed.directory(execution["worktree"]), operation["dispatch_id"],
                                          expectation["started_at"])
            except RuntimeEvidenceError as exc:
                notes.append(str(exc))
            else:
                if session is None:
                    notes.append("no single session of the runtime has this dispatch in its brief")
        if session is not None:
            rules = {k: v for k, v in evaluate(session.rules, expectation["requires"]).items() if v != UNKNOWN}
            seen = {**session.summary(), "rules": rules}
        compatibility, configuration = self._compatibility(expectation, before, seen, notes)

        unit = journal.get_work_unit(expectation["work_unit"]) or {}
        pr = expectation["pr"] or unit.get("pr")
        if session is not None and expectation["pr"] is None and unit.get("pr_basis") != "created_by_operation":
            created = self._created(repository, session, notes)
            if created is not None:
                try:
                    unit = journal.associate(operation["operation_id"], expectation["work_unit"], created,
                                             "created_by_operation")
                    pr = created
                except JournalError as exc:
                    notes.append(str(exc))
        if pr is None:
            notes.append("the Work Unit has no PR yet")
        produced = self._produced(profile, repository, pr, expectation, before, session)
        assessment = assess(ended=ended, claimed=claimed, effects=produced["effects"],
                            confirmed=produced["confirmed"], associated=produced["associated"],
                            consistent=produced["consistent"])
        assessment["delivery"]["evidence"] = produced["evidence"]
        divergences = managed.divergences(execution, seen, compatibility)
        compliance = comply(managed.checks(expectation, seen, compatibility, divergences))
        rules = managed.compliance_rules(profile.config, self._names(profile))
        observation = {
            **assessment, "compliance": compliance, "pr": pr,
            "association": None if expectation["issue"] is None or pr is None else unit.get("pr_basis") or "declared",
            "snapshots": produced["snapshots"], "compatibility": compatibility, "configuration": configuration,
            "session": seen, "notes": notes, "divergences": divergences}
        state = next_state(operation["state"], assessment, accepted=not any(
            unaccepted(rules, compliance["checks"], name) for name in ("*", *rules)))
        path = ("worker_completed", state) if ended else ()
        return self._described(journal.record_observation(operation["operation_id"], observation, states=path))

    @staticmethod
    def _names(profile: ProjectProfile) -> list[str]:
        """Transitions and stages a compliance rule may name."""
        config = profile.config
        transitions = config.get("transitions")
        if transitions is None:
            transitions = acp.default_transitions(config.get("report_stages") or {}, config.get("decision_map") or {})
        return [t["name"] for t in validate_transitions(transitions)] + list(config.get("lifecycle") or ())

    def _compatibility(self, expectation: Mapping[str, Any], before: Mapping[str, Any],
                       seen: Mapping[str, Any] | None, notes: list[str]) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """Profile that acted against its role, and the configuration as it is now.

        Only the configuration read at registration, while the worker ran, speaks
        for the operation. The current one is kept apart, with its date.
        """
        profiles = (seen or {}).get("profiles") or []
        registered = expectation["configuration"]
        now = self._permissions(expectation["execution"], profiles, expectation["requires"], notes)
        latest = before.get("configuration")
        if now and (latest is None or latest["permissions"] != now):
            then = {name: registered["permissions"].get(name) for name in now}
            latest = {"at": time.time(), "permissions": now,
                      "changed": None if None in then.values() else then != now}
        timely = registered["running"] and bool(profiles) and set(profiles) <= set(registered["permissions"])
        source = registered["permissions"] if timely else (latest or {}).get("permissions") or {}
        permissions = None
        if profiles and set(profiles) <= set(source):
            # Of several profiles the worst answer counts; the rules of the session come last.
            rank = (ALLOWED, ASKS, UNKNOWN, DENIED)
            permissions = {action: max((source[name][action] for name in profiles), key=rank.index)
                           for action in source[profiles[0]]}
            permissions.update(seen.get("rules") or {})
        return compatibility(expectation["profiles"], profiles, permissions, timely=timely), latest

    def _produced(self, profile: ProjectProfile, repository: str, pr: int | None, expectation: Mapping[str, Any],
                  before: Mapping[str, Any], session: Session | None) -> dict[str, Any]:
        """Deliveries and effects on the PR, each with how surely it comes from this operation."""
        start = expectation["snapshot"]
        if pr is None:
            return {"confirmed": (), "associated": (), "consistent": (), "evidence": {},
                    "effects": dict.fromkeys(expectation["effects"]),
                    "snapshots": {"initial": start, "delivered": None, "current": None, "applies_to_current": None}}
        _, pull, artifacts, _, _, accepted, rejected = self._read(profile, pr, repository)
        normalized = acp.normalize(accepted, rejected, report_links=profile.config.get("report_links"),
                                   finding_links=profile.config.get("finding_links"),
                                   located=[acp.publication(a) for a in artifacts])
        published = managed.deliveries(expectation, accepted)
        current = {"head": pull.get("headRefOid"), "base": pull.get("baseRefOid")}
        earlier, snapshots = before.get("delivery") or {}, before.get("snapshots") or {}
        confirmed = {r for r in earlier.get("confirmed", ()) if r in published}
        associated = {r for r in earlier.get("associated", ()) if r in published}
        delivered = snapshots.get("delivered")
        head = (delivered or {}).get("head") if (delivered or {}).get("source") == "git" else None
        evidence = {r: e for r, e in (earlier.get("evidence") or {}).items() if r in published}
        if session is not None:
            evidence.update({r: e for r, p in published.items()
                             if (e := managed.evidence(p, session, repository, pr)) is not None})
            # Anything unknown or contrary leaves it an association.
            found = {r for r, e in evidence.items() if all(value is True for value in e.values())}
            associated |= set(evidence) - found
            if expectation["writes"]:
                branch, commits = self.github.pull_commits(repository, pr)
                heads = [p["head"] for p in published.values() if p["head"] not in commits] + [*commits]
                mine = [h for h in dict.fromkeys(heads)
                        if session.pushed(h, branch) or (h in commits and session.committed(h, managed.moment(commits[h])))]
                head = mine[-1] if mine else head
                if "head_advanced" in expectation["effects"]:
                    # A report on a HEAD this operation did not deliver is not its delivery.
                    associated |= {r for r in found if published[r]["head"] not in mine}
                    found = {r for r in found if published[r]["head"] in mine}
            confirmed |= found
            associated |= {r for r, p in published.items() if session.mentions(r, p["at"])}
        last = published[max(confirmed, key=lambda r: published[r]["at"])] if confirmed else None
        if head or last:
            same = last is not None and (head is None or last["head"] == head)
            # Who says it is the HEAD: git, for this operation; GitHub, for a review; else the report.
            source = "git" if head else "github" if last["artifact"].get("channel") == "review" else "report"
            delivered = {"head": head or last["head"], "base": last["base"] if same else None, "source": source}
        # A report nobody could judge may be the delivery.
        doubtful = any(r.get("unverified") for r in accepted) or any(
            _published_since(r["artifact"], expectation["started_at"]) for r in rejected)
        return {
            "confirmed": confirmed, "associated": associated, "consistent": published, "evidence": evidence,
            "effects": managed.effects(expectation, current=current["head"], delivered=head, published=published,
                                       proven=confirmed, doubtful=doubtful, normalized=normalized),
            "snapshots": {"initial": start, "delivered": delivered, "current": current,
                          "applies_to_current": None if delivered is None else
                          False if delivered["head"] != current["head"] else
                          None if delivered["base"] is None else delivered["base"] == current["base"]}}

    def close(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
              authorization: Mapping[str, Any]) -> Mapping[str, Any]:
        """Give up an operation that evidence cannot settle, on a human's explicit authorization.

        It is observed once more first: one that may still act is never given up,
        and one that is proven and accepted is committed instead.
        """
        expectation = self._followed(profile, operation)
        if operation["state"] not in OPEN_STATES:
            raise JournalError(f"operation {operation['operation_id']} is already {operation['state']}")
        result = self.track(journal, profile, operation)
        worker = result["observation"]["worker"]["status"]
        if result["state"] != "worker_completed" or worker != "ended":
            raise JournalError(f"operation not abandoned: it is {result['state']} and its worker is {worker}")
        authority = self._authority(profile, ABANDON, operation["target"].partition("#")[0], expectation["issue"],
                                    result["observation"]["pr"], expectation["execution"], authorization,
                                    at=time.time(), own="pr" if operation["target"].endswith(f'#{expectation["pr"]}')
                                    else "issue", association=result["observation"]["association"])
        if (authority["status"] != "covered" or not authority.get("id")
                or authority.get("association") == "declared"):
            raise ValueError(f"abandoning needs an authorization with an authority_id for {ABANDON}:"
                             f" {authority.get('reason', authority['status'])}")
        return self._described(journal.abandon(operation["operation_id"], reason, authority=authority))

    def next(self, journal: Journal, profile: ProjectProfile, pr: int,
             repository: str | None = None) -> Mapping[str, Any]:
        """Read-only reconstruction of one PR's logical state and next transition."""
        repository, pull, artifacts, versions, validation, accepted, rejected = self._read(profile, pr, repository)
        issue = profile.config.get("issue")
        issue = issue if type(issue) is int and issue > 0 else None
        # The issue is linked only when the PR verifiably closes it; never presumed.
        closing = [ref.get("number") for ref in (pull.get("closingIssuesReferences") or [])
                   if isinstance(ref, dict) and _same_repository(ref, repository)]
        linked = issue if issue in closing else None
        unit = journal.work_unit_of(repository, pr)
        if unit is not None:  # it started from that issue: the PR does not rename it
            linked = unit["issue"]
        observed = "closes_issue" if linked in closing else None
        basis = max(filter(None, (observed, (unit["pr_basis"] or "declared") if unit is not None else None)),
                    key=ASSOCIATIONS.index, default=None)
        identifier = (unit["unit_id"] if unit is not None else
                      unit_id(repository, issue=linked) if linked else unit_id(repository, pr=pr))
        journal.upsert_work_unit(identifier, repository, issue=linked, pr=pr, profile=profile.name, pr_basis=observed,
                                 references=(pull.get("url") or "",))
        # Operations target an issue; every issue this PR closes belongs to it.
        numbers = {pr} | ({linked} if linked else set()) | {ref["number"] for ref in (pull.get("closingIssuesReferences") or [])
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
        work_class = _work_class(profile.config, pull, self._paths(profile.config, repository, pr, pull))
        reviewer_concludes = report_stages.get("architectural-review") in work_class["omitted"]
        normalized = acp.normalize(accepted, rejected, report_links=profile.config.get("report_links"),
                                   finding_links=profile.config.get("finding_links"),
                                   reviewer_concludes=reviewer_concludes,
                                   located=[acp.publication(a) for a in artifacts],
                                   locate=self._locator(profile.config, repository, pr, validation, versions))
        operations = [_operation(r, accepted, normalized) for r in related]
        facts = derive_facts(
            assessments=normalized.assessments, corrections=normalized.corrections, gaps=normalized.gaps,
            snapshot=Snapshot(pull.get("headRefOid"), pull.get("baseRefOid")),
            correction_operations=correcting,
            unproven_operations=[o["operation_id"] for o in operations if o.get("unresolved", o["objective"] == "unproven")],
        )
        waived = (_waived(normalized) if reviewer_concludes
                  and report_stages.get("technical-review") in work_class["omitted"] else ())
        # A delivery reported for an earlier HEAD does not say this one was delivered.
        unproven = ([report_stages["implementation-report"]] if "implementation-report" in report_stages
                    and not _delivered(accepted, pull.get("headRefOid")) else [])
        types = {r["report_id"]: r["report_type"] for r in accepted}
        conclusions = {types[a.report_id] for a in normalized.assessments if a.decisive}
        pull, required, awaiting, checks_detail = self._checks(profile.config, repository, pull)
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
            unproven_stages=unproven, impact_stages=work_class.get("held_by_impact", ()),
            pending_operations=len(running), facts=facts, transitions=transitions, waived=waived,
            held=self._held(profile, operations, [t["name"] for t in validate_transitions(transitions)]),
        )
        result["findings"] = facts
        result["work_class"] = {**work_class, "waived": list(waived)}
        result["cited_evidence"] = [dict(item) for item in normalized.cited]
        result["required_checks"]["detail"] = checks_detail
        result["acp_validation"] = {"status": validation.status, "detail": validation.detail}
        result["operations"] = operations
        result["rejected_reports"] = [{k: v for k, v in item.items() if k != "artifact"} for item in rejected]
        result["profile"] = profile.name
        result["issue_association"] = ({"closes_issue": "verified"}.get(basis, basis) if linked else
                                       "unverified" if issue else "none")
        result["work_unit_record"] = journal.get_work_unit(identifier)
        result["pending_operations"] = tuple(r["operation_id"] for r in related)
        return result

    def _held(self, profile: ProjectProfile, operations: Sequence[Mapping[str, Any]],
              transitions: Sequence[str]) -> dict[str, list[str]]:
        """Ended operations whose compliance the project does not accept, by transition and stage."""
        followed = [o for o in operations if "purpose" in o and o["worker"] == "finished"]
        if not followed:
            return {}
        rules = managed.compliance_rules(profile.config, self._names(profile))
        return {name: [o["operation_id"] for o in followed if unaccepted(rules, o["checks"], name)]
                for name in [*transitions, *(profile.config.get("lifecycle") or ())]}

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
