"""Orca integration runtime for the generic SAWE CLI.

Supplies adapters and environment probes; the kernel keeps parsing, policy
evaluation and the durable journal.

Authorization is checked against the *effective* operation (profile merged with
per-operation overrides), never against a partial view that later overrides can
change. Bindings are mandatory for real operations.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from typing import Any, Callable, Mapping, Sequence

from sawe import context as contexts
from sawe.authorization import check_binding, valid_at
from sawe.contracts import bind, requirements, semantics, unsupported
from sawe.contracts import evaluate as judge
from sawe.coordination import held
from sawe.engine import Capability
from sawe.journal import ACTIVE, SLOT_STATES, Journal, JournalError, JournalReading, StaleObservation
from sawe.layout import ConfigLayout
from sawe.profile import ProjectProfile
from sawe.managed import (ALLOWED, ASKS, DENIED, OPEN_STATES, UNKNOWN, UNMET, UNPROVEN, assess, compatibility, comply,
                          next_state, unaccepted)
from sawe.transitions import validate_transitions
from sawe.snapshot import matches
from sawe_dev import DOMAIN, lifecycle, units
from sawe_dev import context as projected
from sawe_dev import effects as catalogue
from sawe_dev.findings import Snapshot, derive_facts
from sawe_dev.observation import reconstruct, required_states
from sawe_dev.operations import (CHECKS, CORRECTING, compliance_rules, deliveries, describe, effects, engaged, moment,
                                 published_since, stage_mismatch)
from sawe_dev.operations import purpose as purpose_of
from sawe_dev.projection import compact
from sawe_dev.variants import work_class

from .adapter import ATTESTATIONS, EXECUTOR, OrcaDomain, reconcile_operations, validate_config, worktree_ref
from . import acp, managed
from .evidence import collect_reports
from .github import GitHub, GitHubError, head_repository
from .opencode import OpenCode
from .orca import Orca, OrcaError, OrcaUnreachable, directory
from .pi import Pi
from .transcript import RuntimeEvidenceError, Session, evaluate, follows_in_time, timeline

# How many times an operation is judged if others are tracked at the same time.
_ATTEMPTS = 3
# Not a capability SAWE executes: what a human authorizes to give an operation up.
ABANDON = "abandon_operation"
# What an authorization is given for, and what it may not set by itself.
_MATERIAL = ("repository", "issue", "pr", "task_id", "worktree", "agent", "model")
_OPERATIONAL = (*_MATERIAL, "worker_limit")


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
        self.asked = contexts.Span()

    def __call__(self, data: Mapping[str, Any]) -> bool | None:
        if self.status != "available":
            return None
        try:
            with self.asked:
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


def _follows(head: str, other: str, order: Mapping[str, int], pushed: Mapping[str, Mapping[str, Any]],
             created: Mapping[str, float], known_at: Mapping[str, float]) -> bool:
    """Whether something shows that an operation delivered ``head`` after ``other``.

    ``pushed``: what is recorded of the last push of each that was ever seen. ``created``: when
    the operation made it, which is before it delivered it. ``known_at``: since when its delivery
    is recorded, which is all there is of ``other`` if its push is not known.

    The order of the PR is that of its history, not of the deliveries: it counts only if no
    push tells when ``other`` was delivered, or that something after it in that history was
    already out when its delivery was recorded.
    """
    mine, theirs = pushed.get(head), pushed.get(other)
    made, until = created.get(head), known_at.get(other)
    if theirs is not None:
        if made is not None and made > theirs.get("pushed_until", theirs["pushed_at"]):
            return True
        if mine is None:
            return False
        told = follows_in_time(mine, theirs)
        after, before = ((a.get("pushed_after") or {}).get(name) == b["pushed_at"] for a, name, b in (
            (mine, other, theirs), (theirs, head, mine)))
        return told if told is not None else after and not before
    began = max((at for at in (mine and mine["pushed_at"], made) if at is not None), default=None)
    if began is not None and until is not None and began > until:
        return True
    if until is not None and any(h in pushed and n > order.get(other, n) for h, n in order.items()):
        return False
    return head in order and other in order and order[head] > order[other]


class OrcaRuntime:
    """Composition of the software domain with Orca, GitHub, ACP and the agent runtimes."""

    domain = DOMAIN
    attestations = ATTESTATIONS

    @staticmethod
    def options(command: str, parser: argparse.ArgumentParser) -> None:
        """Options of this domain for a generic command."""
        if command == "operation register":
            parser.add_argument("--finding", action="append", default=[], help="finding key to address (repeatable)")
            parser.add_argument("--head", help="HEAD when it was dispatched, if it is not the current one")
            parser.add_argument("--base", help="base when it was dispatched")
        elif command == "operation associate":
            parser.add_argument("--pr", type=int, required=True)
        elif command == "context":
            parser.add_argument("--dispatch", help="a dispatch you know of, to be looked up even if nobody registered it")
        elif command in ("check", "dispatch"):
            parser.add_argument("--issue", type=int, help="override the profile issue")
            parser.add_argument("--task", help="override the profile task id")
            parser.add_argument("--worktree", help="override the profile worktree identity")
            parser.add_argument("--agent", help="override the profile agent")
            parser.add_argument("--model", help="override the profile model")

    @staticmethod
    def parameters(command: str, args: argparse.Namespace) -> dict[str, Any]:
        if command == "operation register":
            if (args.base or args.head) and not re.fullmatch(r"[0-9a-f]{40}", args.head or ""):
                raise ValueError("--head must be a full commit SHA")
            return {"findings": args.finding, "snapshot": {"head": args.head, "base": args.base} if args.head else None}
        if command == "operation associate":
            return {"pr": args.pr}
        if command == "context":
            return {"dispatch": args.dispatch}
        if command not in ("check", "dispatch"):
            return {}
        # Per-operation parameters, keeping stable project configuration in the profile.
        found: dict[str, Any] = {}
        try:
            found["repository"], found["issue"] = units.parse(args.target)
        except ValueError:
            pass  # the profile may say it; the policy and the authorization are checked against the target
        given = {"issue": args.issue, "task_id": args.task, "worktree": args.worktree, "agent": args.agent,
                 "model": args.model}
        return {**found, **{k: v for k, v in given.items() if v is not None}}

    @staticmethod
    def record(row: Mapping[str, Any]) -> dict[str, Any]:
        """A journal record as it has always been shown here."""
        execution = json.loads(row["expectation"] or "{}").get("execution") or {}
        worktree = execution.get("worktree") if row["resource"] else None
        if worktree and row["origin"] == "external":  # Orca's id, as the selector that names it
            worktree = f"id:{worktree}"
        return {**row, "worktree": worktree, "task": execution.get("task"), "run_id": execution.get("run")}

    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8, validator: Callable[[Mapping[str, Any]], bool] | None = None,
                 runtimes: Mapping[str, Any] | None = None,
                 capabilities: Mapping[tuple[str, str], Callable[..., Capability]] | None = None):
        # ``validator`` stands in for the one configured in the profile (tests, embedding).
        self.validator = validator
        self.orca, self.github = orca or Orca(), github or GitHub()
        # Agent runtimes whose own records say what a dispatch did, by Orca agent id.
        self.runtimes = {"opencode": OpenCode(), "pi": Pi()} if runtimes is None else dict(runtimes)
        # What can be executed, by adapter and name. Nothing else is, whatever a domain declares.
        self.capabilities = {(EXECUTOR, "dispatch_developer"): self._dispatcher, **(capabilities or {})}
        # Hard ceiling authorized on this host; a profile may not exceed it.
        self.worker_limit = worker_limit

    def _effective(self, profile: ProjectProfile, parameters: Mapping[str, Any]) -> dict[str, Any]:
        return {**profile.config, **parameters}

    def _authorize(self, name: str, profile: ProjectProfile, authorization: Mapping[str, Any],
                   effective: Mapping[str, Any]) -> int:
        material = {k: effective[k] for k in _MATERIAL if k in effective}
        check_binding(authorization, profile=profile.name, target=_target(effective), capability=name,
                      material=material, operational=_OPERATIONAL)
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
        if name not in {known for _, known in self.capabilities}:
            raise ValueError(f"unsupported capability: {name}")
        if (adapter, name) not in self.capabilities:
            raise ValueError(f"unsupported adapter: {adapter}")
        attested = sorted(set(self.attestations) & set(profile.config))
        if attested:
            raise ValueError(f"profile {profile.name} must not attest: {', '.join(attested)}")
        return self.capabilities[adapter, name](name, profile, authorization, parameters, journal)

    def _dispatcher(self, name: str, profile: ProjectProfile, authorization: Mapping[str, Any],
                    parameters: Mapping[str, Any], journal: Journal) -> Capability:
        effective = self._effective(profile, parameters)
        capacity = self._authorize(name, profile, authorization, effective)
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
                    other = self.github.publications(*target)
                except GitHubError:
                    return statements[target]  # an issue, or not readable: nothing is verified
                if other["unlisted"]:
                    return statements[target]  # another finding of that name may be where nobody read
                artifacts = self.github.pull_artifacts(other)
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
        configured = [{"name": name, "app": None} for name in lifecycle.configured_checks(config, branch)]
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

    def _read(self, profile: ProjectProfile, pr: int, repository: str | None, unread: dict[str, str] | None = None) -> tuple:
        """One PR with its published reports, validated.

        ``unread``: gets what could not be read and why, so that the rest still counts. Without it, that is an error.
        """
        profile_repository = profile.config.get("repository")
        if not isinstance(profile_repository, str) or not profile_repository:
            raise ValueError("profile config requires repository")
        if repository is not None and repository != profile_repository:
            raise ValueError(f"target repository {repository} does not match profile {profile_repository}")
        repository = profile_repository
        pull: dict[str, Any] = {}
        for name, read, nothing in (("pull_request", self.github.pull_request_state, {}), ("publications", self.github.publications, None)):
            try:
                pull.update(read(repository, pr))
            except GitHubError as exc:
                if unread is None:
                    raise
                unread[name] = str(exc)
                pull.update({"comments": [], "reviews": [], "unlisted": dict.fromkeys(("comments", "reviews"), str(exc))}
                            if nothing is None else nothing)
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
        findings, authorization = sorted(set(findings)), authorization or {}
        repository, number = units.parse(target)
        asked = {"profile": profile.name, "target": target, "purpose": purpose, "findings": findings,
                 "snapshot": dict(snapshot) if snapshot else None, "authority": authorization.get("authority_id")}
        known = journal.by_dispatch(dispatch, EXECUTOR)
        if known is not None:
            return self._registered(known, asked)  # with the contract it has, whatever the profile says now
        spec = purpose_of(profile.config, purpose)
        if repository != profile.config.get("repository"):
            raise ValueError(f"target repository {repository} does not match profile {profile.config.get('repository')}")
        contract = catalogue.contract(spec["contract"], role=spec["role"], reports=spec["reports"]) if "contract" in spec else None
        if "findings_answered" in spec["effects"] and not findings:
            raise ValueError(f"purpose {purpose} needs the finding keys it has to address")
        worker = self.orca.worker(dispatch)
        started_at, running = moment(worker["started_at"]), worker["liveness"] != "exited"
        if started_at is None:
            raise OrcaError(f"invalid dispatch date for {dispatch}")
        issue = pr = result = None
        if self.github.is_pull_request(repository, number):
            pr = number
        else:
            issue = number
            identifier = units.unit_id(repository, issue=issue)
            pr = (units.record(journal, identifier) or {}).get("pr")
        if pr is not None:
            result = self.next(journal, profile, pr, repository=repository)
            identifier = result["work_unit"]
            issue = issue or (units.record(journal, identifier) or {}).get("issue")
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
        execution = {key: worker[key] for key in ("run", "task", "dispatch", "host", "worktree", "runtime", "model")}
        expectation = {
            **spec, "work_unit": identifier, "issue": issue, "pr": pr, "snapshot": start, "findings": findings,
            "started_at": started_at, "execution": execution,
            "configuration": {"at": time.time(), "running": running,
                              "permissions": self._permissions(execution, spec["profiles"], spec["requires"], [])},
            "authority": self._authority(profile, spec["capability"], repository, issue, pr, execution,
                                         authorization, at=started_at, own="issue" if result is None else
                                         "pr" if pr == number else "issue",
                                         association=(result or {}).get("issue_association"))}
        if contract is not None:
            # What it has to achieve is fixed here, whole: the profile and the catalogue may change later.
            expectation["contract"] = bind(contract, catalogue.EFFECTS, {
                "domain": DOMAIN, "work_unit": identifier, "target": target, "profile": profile.name, "purpose": purpose,
                "role": spec["role"], "attempt": dispatch, "snapshot": start, "findings": findings, "since": started_at,
                "resource": directory(worker["worktree"]) if spec["writes"] else None}, rules=catalogue.VERSIONS)
            # 0.3.0 would judge it by other rules: it looks these up as names, and these are not, so it stops.
            expectation["effects"] = [{"id": leaf["id"]} for leaf in requirements(expectation["contract"]["requires"])]
        if result is None:
            units.observe(journal, repository, issue=issue, profile=profile.name)
        record, created = journal.adopt(
            operation_key=f"external:{dispatch}", capability=spec["capability"], target=target,
            dispatch_id=dispatch, profile=profile.name, executor=EXECUTOR, unit=(DOMAIN, identifier),
            resource=worktree_ref(worker["host"], directory(worker["worktree"])) if spec["writes"] else None,
            authority_id=expectation["authority"].get("id"), expectation=expectation)
        if not created:
            return self._registered(record, asked)
        others = journal.contenders(record["operation_id"])
        doubt = stage_mismatch(profile.config, spec, result) if result else None
        return {"created": True, **self._described(record), **({"resource_conflict": others} if others else {}),
                **({"purpose_mismatch": doubt} if doubt else {})}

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
                answer = runtime.permissions(directory(execution["worktree"]), name, requires)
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
        valid = valid_at(authorization, at)
        reasons = [] if valid else ["authorization expired, or without a date and timezone"]
        for kind, number in (("issue", issue), ("pr", pr)):
            if number is None or not valid:
                continue
            effective = {"repository": repository, kind: number, "task_id": execution["task"],
                         "worktree": f'id:{execution["worktree"]}', "agent": execution["runtime"]["launched"],
                         "model": execution["model"]["launched"]}
            try:
                self._authorize(capability, profile, authorization, effective)
                return {**known, "status": "covered", "bound_to": kind,
                        **({} if kind == own else {"association": association})}
            except ValueError as exc:
                reasons.append(f"{kind}: {exc}")
        return {**known, "status": "not_covered", "reason": "; ".join(reasons)}

    @staticmethod
    def _described(record: Mapping[str, Any]) -> dict[str, Any]:
        expectation = json.loads(record["expectation"] or "null")
        return {"operation_id": record["operation_id"], "state": record["state"], "target": record["target"],
                "judged_by": semantics(expectation or {}), "expectation": expectation,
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
        return units.associate(journal, operation["operation_id"], expectation["work_unit"], pr,
                               "closes_issue" if closes else "declared")

    def _created(self, repository: str, session: Session, notes: list[str]) -> int | None:
        """The PR this dispatch created: GitHub dates it while the command that names it ran."""
        created = []
        for number, spans in sorted(session.pulls(repository).items())[:_MENTIONS_READ]:
            try:
                at = moment(self.github.pull_created_at(repository, number))
            except GitHubError as exc:
                notes.append(str(exc))
                continue
            if at is not None and any(began <= at <= ended for began, ended in spans):
                created.append(number)
        return created[0] if len(created) == 1 else None

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]:
        """Observe a followed operation: its worker, what it delivered and whether that is its objective."""
        for _ in range(_ATTEMPTS - 1):
            try:
                return self._track(journal, profile, operation)
            except StaleObservation:  # somebody else tracked this work meanwhile: judge again with what it found
                operation = journal.get(operation["operation_id"])
        return self._track(journal, profile, operation)

    def _track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]:
        expectation = self._followed(profile, operation)
        before = json.loads(operation["observation"] or "{}")
        repository = operation["target"].partition("#")[0]
        if operation["state"] not in OPEN_STATES:
            return self._described(operation)  # settled: what was proven then is not judged again
        execution, notes = expectation["execution"], []
        try:
            worker = self.orca.worker(operation["dispatch_id"])
            ended = None if worker["liveness"] == "unverifiable" else worker["liveness"] == "exited"
            claimed, was_ended = worker["state"], (before.get("worker") or {}).get("status") == "ended"
            if ended is None and was_ended:  # this attempt was seen to end, and that nobody can tell now does not undo it
                ended = True
                notes.append("Orca cannot verify the worker now; it was seen to end before")
            elif ended is False and was_ended:
                notes.append("Orca says that the worker runs, and it was seen to end before")
        except OrcaError as exc:
            notes.append(str(exc))
            ended, claimed = (True, None) if operation["state"] == "worker_completed" else (None, None)

        session, seen = None, before.get("session")
        runtime = self.runtimes.get(execution["runtime"]["launched"])
        if runtime is None:
            notes.append(f"no evidence is read from the runtime {execution['runtime']['launched']}")
        else:
            try:
                session = runtime.session(directory(execution["worktree"]), operation["dispatch_id"],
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

        unit = units.record(journal, expectation["work_unit"]) or {}
        pr = expectation["pr"] or unit.get("pr")
        if session is not None and expectation["pr"] is None and unit.get("pr_basis") != "created_by_operation":
            created = self._created(repository, session, notes)
            if created is not None:
                try:
                    unit = units.associate(journal, operation["operation_id"], expectation["work_unit"], created,
                                           "created_by_operation")
                    pr = created
                except JournalError as exc:
                    notes.append(str(exc))
        if pr is None:
            notes.append("the Work Unit has no PR yet")
        # Every unit of this PR: one operation may have been registered by the PR and another by its issue.
        basis = {unit: [operation if r["operation_id"] == operation["operation_id"] else r for r in journal.of_unit(DOMAIN, unit)]
                 for unit in dict.fromkeys((expectation["work_unit"], *(units.sharing(journal, repository, pr) if pr else ())))}
        others = [r for rows in basis.values() for r in rows if r["operation_id"] != operation["operation_id"]]
        unread: dict[str, str] = {}
        produced = (self._judged_by_contract(profile, operation, others, pr, expectation, before, session, unread)
                    if "contract" in expectation else
                    self._produced(profile, repository, pr, expectation, before, session))
        assessment = assess(ended=ended, claimed=claimed, effects=produced.get("effects"),
                            confirmed=produced["confirmed"], associated=produced["associated"],
                            consistent=produced["consistent"], evaluation=produced.get("evaluation"))
        assessment["delivery"]["evidence"] = produced["evidence"]
        if unread and assessment["objective"]["status"] == UNMET:
            assessment["objective"]["status"] = UNPROVEN  # what was not read may say otherwise
        divergences = managed.divergences(execution, seen, compatibility)
        compliance = comply(managed.checks(expectation, seen, compatibility, divergences))
        rules = compliance_rules(profile.config, self._names(profile))
        observation = {
            **assessment, "compliance": compliance, "pr": pr,
            "association": None if expectation["issue"] is None or pr is None else unit.get("pr_basis") or "declared",
            "snapshots": produced["snapshots"], "compatibility": compatibility, "configuration": configuration,
            "session": seen, "notes": notes, "divergences": divergences, **({"unread": unread} if unread else {})}
        state = next_state(operation["state"], assessment, accepted=not any(
            unaccepted(rules, compliance["checks"], name) for name in ("*", *rules)))
        if unread and ended:  # that it ended is known; nothing is settled for good without having looked at everything
            state = "worker_completed"
        path = ("worker_completed", state) if ended else ()
        return self._described(journal.record_observation(operation["operation_id"], observation, states=path, basis=basis,
                                                          shared=units.reference(repository, units.PULL_REQUEST, pr) if pr else None))

    @staticmethod
    def _names(profile: ProjectProfile) -> list[str]:
        """Transitions and stages a compliance rule may name."""
        config = profile.config
        transitions = config.get("transitions")
        if transitions is None:
            transitions = lifecycle.default_transitions(config.get("report_stages") or {}, config.get("decision_map") or {})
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
        published = deliveries(expectation, accepted)
        current = {"head": pull.get("headRefOid"), "base": pull.get("baseRefOid")}
        earlier, snapshots = before.get("delivery") or {}, before.get("snapshots") or {}
        confirmed = {r for r in earlier.get("confirmed", ()) if r in published}
        associated = {r for r in earlier.get("associated", ()) if r in published}
        delivered = snapshots.get("delivered")
        head = (delivered or {}).get("head") if (delivered or {}).get("source") == "git" else None
        evidence = {r: e for r, e in (earlier.get("evidence") or {}).items() if r in published}
        if session is not None:
            evidence.update({r: e for r, p in published.items()
                             if (e := managed.evidence(p, session, repository, pr, contract=False)) is not None})
            # Anything unknown or contrary leaves it an association.
            found = {r for r, e in evidence.items() if all(value is True for value in e.values())}
            associated |= set(evidence) - found
            if expectation["writes"]:
                branch, commits = self.github.pull_commits(repository, pr)
                heads = [p["head"] for p in published.values() if p["head"] not in commits] + [*commits]
                mine = [h for h in dict.fromkeys(heads)
                        if session.pushed(h, branch) or (h in commits and session.committed(h, moment(commits[h])))]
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
            published_since(r["artifact"], expectation["started_at"]) for r in rejected)
        return {
            "confirmed": confirmed, "associated": associated, "consistent": published, "evidence": evidence,
            "effects": effects(expectation, current=current["head"], delivered=head, published=published,
                                       proven=confirmed, doubtful=doubtful, normalized=normalized),
            "snapshots": {"initial": start, "delivered": delivered, "current": current,
                          "applies_to_current": None if delivered is None else matches(
                              {k: delivered[k] for k in ("head", "base")}, current)}}

    def _judged_by_contract(self, profile: ProjectProfile, operation: Mapping[str, Any],
                            rest: Sequence[Mapping[str, Any]], pr: int | None,
                            expectation: Mapping[str, Any], before: Mapping[str, Any], session: Session | None,
                            unread: dict[str, str]) -> dict[str, Any]:
        """The same, for an operation with a versioned contract: each effect has its own witnesses and its own link.

        What linked a publication or a revision to this dispatch is recorded with the
        version it was seen in, so it holds without the session and never for an edited one.
        ``rest`` are the other operations about this PR. ``unread`` gets the sources that did not answer:
        what rests on them is not concluded, and the rest is.
        """
        contract, earlier = expectation["contract"], before.get("evaluation") or {}
        snapshots = before.get("snapshots") or {}
        nothing = {"confirmed": (), "associated": (), "consistent": (), "evidence": {},
                   "snapshots": {"initial": expectation["snapshot"], "delivered": snapshots.get("delivered"), "current": None, "applies_to_current": None}}

        def judged(examined: catalogue.Examined) -> dict[str, Any]:
            return judge(contract, catalogue.EFFECTS, examined.look, earlier, contested=examined.contested, refuted=examined.refuted,
                         rules=catalogue.VERSIONS, baseline=catalogue.BASELINE, traces=examined.traces)
        if unsupported(contract, catalogue.EFFECTS, catalogue.VERSIONS, catalogue.BASELINE) is not None or pr is None:
            return {**nothing, "evaluation": judged(catalogue.Examined(contract, catalogue.Seen(), earlier))}
        binding, start = contract["binding"], contract["binding"]["snapshot"]
        repository, at = operation["target"].partition("#")[0], time.time()
        _, pull, artifacts, _, _, accepted, rejected = self._read(profile, pr, repository, unread)
        found = catalogue.candidates(binding, accepted)
        known = {**((earlier.get("last") or {}).get("evidence") or {}), **(earlier.get("evidence") or {})}
        links = {ref: r["link"] for ref, r in known.items() if ref in found and r["kind"] == "publication"}
        revisions = {r["head"]: r["link"].get("how") == "created" for r in known.values()
                     if r["kind"] == "revision" and r["link"]["strength"] == "confirmed"}
        pushed = {r["head"]: {k: v for k, v in r.items() if k.startswith("pushed_")} for r in known.values()
                  if r["kind"] == "revision" and "pushed_at" in r}
        unidentified = {r["head"]: r["link"]["candidates"] for r in known.values()
                        if r["kind"] == "revision" and r["link"]["strength"] == "associated"}
        known_at = {r["head"]: r["seen_at"] for r in known.values()
                    if r["kind"] == "revision" and r["link"]["strength"] == "confirmed"}
        kept = snapshots.get("delivered") or {}
        if kept.get("source") == "git" and kept["head"] not in known_at:  # recorded before its evidence was
            known_at[kept["head"]] = operation["updated_at"]
            revisions[kept["head"]] = False
        # What git called each revision: one it shortened is that one only while no other may be.
        named = {r["head"]: r.get("named") for r in known.values() if r["kind"] == "revision" and r["link"]["strength"] == "confirmed"}
        branch, commits, created, whole = None, {}, {}, False
        seen_shas = {sha for sha in (*revisions, *(p["head"] for p in found.values()), pull.get("headRefOid"), start.get("head"),
                                     *(c for some in unidentified.values() for c in some)) if sha}
        if session is not None:
            for ref, publication in found.items():
                if publication["at"] is None or (links.get(ref) or {}).get("strength") == "confirmed":
                    continue
                receipt = managed.evidence(publication, session, repository, pr)
                if receipt is not None:  # anything unknown or contrary leaves it an association
                    links[ref] = {"strength": "confirmed" if all(v is True for v in receipt.values()) else "associated",
                                  "how": "receipt", "receipt": receipt}
                elif session.mentions(publication["report"]["report_id"], publication["at"]):
                    links[ref] = {"strength": "associated", "how": "mentioned"}
            if binding["resource"] is not None:
                try:
                    branch, commits = self.github.pull_commits(repository, pr)
                except GitHubError as exc:
                    unread["commits"] = str(exc)
            if branch is not None:
                pushes, whole = session.pushes(branch, head_repository(pull, repository) if "pull_request" not in unread else None)
                # What git shortened names the only one it may be, of all that were ever seen.
                seen_shas |= {*commits, *session.shas()}
                shas = seen_shas
                given: dict[str, str] = {}
                for n, push in enumerate(pushes):
                    names = sorted(sha for sha in shas if sha.startswith(push.new))
                    unidentified.pop(push.new, None)
                    if len(names) == 1:
                        pushes[n] = replace(push, new=names[0])
                        given[names[0]] = max(given.get(names[0], ""), push.new, key=len)
                    else:
                        unidentified[push.new] = names
                delivered_here = {p.new for p in pushes} - set(unidentified)
                # One that is not in the PR any more was delivered all the same.
                for head in dict.fromkeys([*(h for h in (*(p["head"] for p in found.values()), *sorted(delivered_here))
                                             if h not in commits), *commits]):
                    made = session.creation(head, moment(commits[head]), shas) if head in commits else None
                    if made is not None or head in delivered_here:
                        revisions[head] = revisions.pop(head, False) or made is not None
                        named[head] = max(named.get(head) or "", given.get(head, ""), made[1] if made else "", key=len)
                    if made is not None:
                        created[head] = made[0]
                for head, last_push in timeline(pushes).items():
                    was = pushed.get(head)
                    # Known without its push, one from before that may not be the one that delivered it.
                    since = was["pushed_at"] if was else known_at.get(head)
                    if since is None or last_push["pushed_at"] > since:
                        pushed[head] = last_push
                    elif was and last_push["pushed_at"] == since:  # the same one, of which more may be told now, or less
                        after = {**last_push.get("pushed_after", {}), **was.get("pushed_after", {})}
                        pushed[head] = {**last_push, **was, **({"pushed_after": after} if after else {})}
        # Another one that it may be takes back what only a short name had shown, and nothing else.
        ambiguous = {head: names for head in revisions if len(names := sorted(
            sha for sha in seen_shas if sha == head or any(sha.startswith(short) for short in (
                [named[head]] if named.get(head) else [short for short in unidentified if head.startswith(short)])))) > 1}
        for head, names in ambiguous.items():
            unidentified.setdefault(named.get(head) or next(short for short in unidentified if head.startswith(short)), names)
            for records in (revisions, pushed, known_at, created):
                records.pop(head, None)
            known.pop(f"revision:{head}", None)
        if ambiguous:
            earlier = catalogue.without(contract, earlier, ambiguous)
            if (kept := snapshots.get("delivered")) and kept["source"] == "git" and kept["head"] in ambiguous:
                snapshots = {**snapshots, "delivered": None}
        others: dict[str, set[str]] = {}
        for row in rest:  # by the proof each one has, not by what was concluded of it, which depends on who was first
            told = json.loads(row["observation"] or "{}")
            for report in {*(told.get("delivery") or {}).get("confirmed", ()), *catalogue.claimed_publications(told.get("evaluation"))}:
                others.setdefault(report, set()).add(row["operation_id"])
        current = {"head": pull.get("headRefOid"), "base": pull.get("baseRefOid")}
        seen = catalogue.Seen(
            target=f"{repository}#{pr}", current=current, accepted=accepted,
            unread=[r for r in rejected if not acp.foreign(r)], revisions=revisions, named=named, pushed=pushed, known_at=known_at,
            unidentified=unidentified, whole=whole, unlisted=tuple(pull["unlisted"]),
            links=links, others=others, at=at,
            normalized=acp.normalize(accepted, rejected, report_links=profile.config.get("report_links"),
                                     finding_links=profile.config.get("finding_links"),
                                     located=[acp.publication(a) for a in artifacts]))
        examined = catalogue.Examined(contract, seen, earlier)
        evaluation = judged(examined)
        catalogue.keep(evaluation, known, examined)
        catalogue.acquired(evaluation["evidence"], known)
        delivery: dict[str, list[str]] = {"confirmed": [], "associated": [], "consistent": []}
        eligible = catalogue.deliveries(contract, found)
        for ref, publication in eligible.items():
            report, strength = publication["report"]["report_id"], (links.get(ref) or {}).get("strength", "consistent")
            if report not in others:
                delivery[strength].append(report)
            elif strength in ("confirmed", "associated") and (links[ref].get("how") == "receipt"):  # both have one: it is neither's
                delivery["associated"].append(report)
        # A report may be its own and be about a revision that somebody else delivered.
        last = max((p for p in found.values() if p["report"]["report_id"] in delivery["confirmed"] and (
            binding["resource"] is None or p["head"] in (*revisions, start.get("head")))), key=lambda p: p["at"], default=None)
        delivered, head = snapshots.get("delivered"), None
        if session is not None:  # without it nothing new is known of its revisions
            order = {commit: n for n, commit in enumerate(commits)}
            own = [*(h for h in revisions if revisions[h] or h != start.get("head")), *unidentified]
            head = (delivered or {}).get("head") if (delivered or {}).get("source") == "git" else None
            # The one that was kept only gives way to one shown to be later than it, and not than another one that is.
            later = [h for h in own if head is None or _follows(h, head, order, pushed, created, known_at)]
            kept_head = head
            for n, other in enumerate(later):
                if n == 0 or _follows(other, head, order, pushed, created, known_at):
                    head = other
            # Nothing says which of two pushes was the last, or which revision it was of: none is taken for it.
            if head in unidentified or any(h != head and h in pushed and head in pushed
                                           and not _follows(head, h, order, pushed, created, known_at) for h in later):
                head = kept_head
        # The same for what only a report says, by when the one it was kept from was published: one of those that
        # may be a delivery under this contract, and not disputed, unless only a disputed one is left.
        kept_from = [(r["report"] in others, at) for ref, r in known.items() if delivered is not None
                     and r["kind"] == "publication" and r["link"]["strength"] == "confirmed" and r["validated"]
                     and r["type"] in catalogue.report_types(contract) and (ref in eligible or ref not in found)
                     and all(r[k] == delivered[k] for k in ("head", "base")) and (at := moment(r["published_at"])) is not None]
        then = max((at for disputed, at in kept_from if disputed == min(kept_from)[0]), default=None)
        newer = last is not None and then is not None and last["at"] > then
        if head is not None:
            base = delivered["base"] if delivered is not None and delivered["head"] == head else None
            if last is not None and last["head"] == head and (base is None or newer):
                base = last["base"]
            delivered = {"head": head, "base": base, "source": "git"}
        elif last is not None and (delivered is None or newer and delivered["source"] != "git"):
            delivered = {"head": last["head"], "base": last["base"],
                         "source": "github" if last["artifact"].get("channel") == "review" else "report"}
        return {**delivery, "evaluation": evaluation, "evidence": {
                    found[ref]["report"]["report_id"]: link["receipt"] for ref, link in links.items() if "receipt" in link},
                "snapshots": {"initial": start, "delivered": delivered, "current": current,
                              "applies_to_current": None if delivered is None else matches(
                                  {k: delivered[k] for k in ("head", "base")}, current)}}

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
        if unread := result["observation"].get("unread"):  # it may be proven there
            raise JournalError(f"operation not abandoned: not read: {'; '.join(f'{k}: {v}' for k, v in unread.items())}")
        authority = self._authority(profile, ABANDON, operation["target"].partition("#")[0], expectation["issue"],
                                    result["observation"]["pr"], expectation["execution"], authorization,
                                    at=time.time(), own="pr" if operation["target"].endswith(f'#{expectation["pr"]}')
                                    else "issue", association=result["observation"]["association"])
        if (authority["status"] != "covered" or not authority.get("id")
                or authority.get("association") == "declared"):
            raise ValueError(f"abandoning needs an authorization with an authority_id for {ABANDON}:"
                             f" {authority.get('reason', authority['status'])}")
        return self._described(journal.abandon(operation["operation_id"], reason, authority=authority))

    def next(self, journal: Journal, profile: ProjectProfile, pr: int | str,
             repository: str | None = None) -> Mapping[str, Any]:
        """Logical state and next transition of one PR, whose Work Unit is kept as it was seen."""
        if isinstance(pr, str):
            repository, pr = units.parse(pr)
        read = self._read(profile, pr, repository)
        repository, pull = read[:2]
        link = self._link(journal, profile, repository, pr, pull)
        units.observe(journal, repository, issue=link["issue"], pr=pr, profile=profile.name, basis=link["observed"],
                      url=pull.get("url"))
        return self._state(journal, profile, pr, read, link)[0]

    @staticmethod
    def _link(journal: Journal, profile: ProjectProfile, repository: str, pr: int,
              pull: Mapping[str, Any]) -> dict[str, Any]:
        """The Work Unit of a PR: its issue, what links them now and the strongest link known."""
        issue = profile.config.get("issue")
        issue = issue if type(issue) is int and issue > 0 else None
        # The issue is linked only when the PR verifiably closes it; never presumed.
        closing = [ref.get("number") for ref in (pull.get("closingIssuesReferences") or [])
                   if isinstance(ref, dict) and _same_repository(ref, repository)]
        linked = issue if issue in closing else None
        unit = units.of_pull(journal, repository, pr)
        if unit is not None:  # it started from that issue: the PR does not rename it
            linked = unit["issue"]
        observed = "closes_issue" if linked in closing else None
        basis = max(filter(None, (observed, unit["pr_basis"] if unit is not None else None)),
                    key=units.ASSOCIATIONS.index, default=None)
        identifier = (unit["unit_id"] if unit is not None else
                      units.unit_id(repository, issue=linked) if linked else units.unit_id(repository, pr=pr))
        return {"unit": identifier, "issue": linked, "configured": issue, "observed": observed, "basis": basis}

    def _state(self, journal: Journal, profile: ProjectProfile, pr: int, read: tuple,
               link: Mapping[str, Any]) -> tuple[dict[str, Any], acp.Normalized, dict[str, str]]:
        """The calculation itself, which writes nothing; what the reports say, and what GitHub did not tell, by what it is about."""
        repository, pull, artifacts, versions, validation, accepted, rejected = read
        identifier, linked, issue, basis = (link[k] for k in ("unit", "issue", "configured", "basis"))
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
        correcting: list[str] | None = [r["operation_id"] for r in running if r["capability"] in CORRECTING]
        if not correcting and issue and not linked and any(
                r.get("target") == f"{repository}#{issue}" and r["state"] in SLOT_STATES for r in pending):
            correcting = None  # it may belong to this PR: the association is unproven
        report_stages = profile.config.get("report_stages") or {}
        decision_map = profile.config.get("decision_map") or {}
        paths = self._paths(profile.config, repository, pr, pull)
        work = work_class(profile.config, pull, paths)
        reviewer_concludes = report_stages.get("architectural-review") in work["omitted"]
        normalized = acp.normalize(accepted, rejected, report_links=profile.config.get("report_links"),
                                   finding_links=profile.config.get("finding_links"),
                                   reviewer_concludes=reviewer_concludes,
                                   located=[acp.publication(a) for a in artifacts], unlisted=pull["unlisted"],
                                   locate=self._locator(profile.config, repository, pr, validation, versions))
        operations = [describe(r, accepted, normalized) for r in related]
        facts = derive_facts(
            assessments=normalized.assessments, corrections=normalized.corrections, gaps=normalized.gaps,
            snapshot=Snapshot(pull.get("headRefOid"), pull.get("baseRefOid")),
            correction_operations=correcting,
            unproven_operations=[o["operation_id"] for o in operations if o.get("unresolved", o["objective"] == "unproven")],
        )
        waived = (lifecycle.waived(normalized) if reviewer_concludes
                  and report_stages.get("technical-review") in work["omitted"] else ())
        # A delivery reported for an earlier HEAD does not say this one was delivered.
        unproven = ([report_stages["implementation-report"]] if "implementation-report" in report_stages
                    and not lifecycle.delivered(accepted, pull.get("headRefOid")) else [])
        types = {r["report_id"]: r["report_type"] for r in accepted}
        conclusions = {types[a.report_id] for a in normalized.assessments if a.decisive}
        pull, required, awaiting, checks_detail = self._checks(profile.config, repository, pull)
        transitions = profile.config.get("transitions")
        if transitions is None:
            transitions = lifecycle.default_transitions(
                report_stages, decision_map,
                consolidated_before=reviewer_concludes or bool(conclusions),
                reviewer_concludes=reviewer_concludes and conclusions <= {"technical-review"})
        closing = {f"{repository}#{n}" for n in numbers - ({pr} | ({linked} if linked else set()))} | (
            {f"{repository}#{linked}"} if basis in ("closes_issue", "created_by_operation") else set())
        result = reconstruct(
            repository=repository, pr=pr, pull=pull, reports=accepted,
            invalid_envelopes=len(rejected),
            lifecycle=lifecycle.evidential(profile.config, work["lifecycle"], report_stages, normalized),
            report_stages=report_stages, decision_map=decision_map,
            work_unit=identifier,
            required_checks=required, awaiting_approval=awaiting, undecided=work["undecided"],
            unproven_stages=unproven, impact_stages=work.get("held_by_impact", ()),
            pending_operations=len(running), facts=facts, transitions=transitions, waived=waived,
            held=self._held(profile, related, [t["name"] for t in validate_transitions(transitions)]),
            # A correction that may be running already holds every transition.
            engaged=engaged(profile.config, transitions, [r for r in running if r["capability"] not in CORRECTING], facts,
                            belongs=lambda r: r["target"] == f"{repository}#{pr}" or r["target"] in closing),
        )
        result["findings"] = facts
        result["work_class"] = {**work, "waived": list(waived)}
        result["cited_evidence"] = [dict(item) for item in normalized.cited]
        result["required_checks"]["detail"] = checks_detail
        result["acp_validation"] = {"status": validation.status, "detail": validation.detail}
        result["operations"] = operations
        result["resource_conflicts"] = {r["operation_id"]: others for r in running
                                        if (others := journal.contenders(r["operation_id"]))}
        # They hold nothing any more, but how they ended is not forgotten.
        result["settled_operations"] = [
            {k: o[k] for k in ("operation_id", "capability", "purpose", "state", "objective", "compliance") if k in o}
            for o in (describe(r, accepted, normalized) for r in journal.settled(targets))]
        result["rejected_reports"] = [{k: v for k, v in item.items() if k != "artifact"} for item in rejected]
        result["profile"] = profile.name
        result["issue_association"] = ({"closes_issue": "verified"}.get(basis, basis) if linked else
                                       "unverified" if issue else "none")
        result["work_unit_record"] = units.record(journal, identifier)
        result["pending_operations"] = tuple(r["operation_id"] for r in related)
        untold = {"checks": checks_detail} if checks_detail else {}
        if paths is None and profile.config.get("variants") is not None:
            untold["classification"] = "the files of the PR are not fully known"
        if pull["unlisted"]:
            untold["publications"] = "; ".join(f"not all {kind} of the PR were read: {why}" for kind, why in pull["unlisted"].items())
        return result, normalized, untold

    def context(self, journal: JournalReading, profile: ProjectProfile, target: str,
                dispatch: str | None = None) -> Mapping[str, Any]:
        """What is known of an issue or a PR, each resource asked for by what is known of it.

        ``next`` is calculated as ``sawe next`` does, over a reading of the journal:
        nothing is followed, recorded or associated here.
        """
        repository, number = units.parse(target)
        if repository != profile.config.get("repository"):
            raise ValueError(f"target repository {repository} does not match profile {profile.config.get('repository')}")
        self.github.asked = contexts.Span()
        found = self._targeted(journal, profile, repository, number)
        identifier, pr, read = found["unit"], found["pr"], found["read"]
        sources = {"github": found["github"], "acp_validator": contexts.source(contexts.NOT_CONSULTED, "no PR was read")}
        result = reports = normalized = None
        # Without a PR there is no calculation to withhold, unless GitHub did not say that there is none.
        needed, apart = ["github"] if pr is not None or found["github"]["status"] != contexts.READ else [], []
        if read is not None:
            link = self._link(journal, profile, repository, pr, read[1])
            identifier = link["unit"]
            result, normalized, untold = self._state(journal, profile, pr, read, link)
            # What the issue says is not part of the calculation; the files and the publications of the PR may be, so they always count.
            if not {"classification", "publications"} & set(untold) and ("checks" not in untold or projected.stands_without_checks(result)):
                apart.append("github")
            if untold:
                sources["github"] = contexts.source(contexts.PARTIAL, "; ".join(filter(
                    None, (sources["github"].get("why"), *untold.values()))))
            sources["acp_validator"], judged = self._judged(read[4], len(read[5]) + len(read[6]))
            needed += ["acp_validator"] if judged else []
            reports = projected.Reports(read[5], normalized, Snapshot(read[1].get("headRefOid"), read[1].get("baseRefOid")))

        rows = contexts.operations(journal, DOMAIN, (identifier, found["unit"]), also=[
            o["operation_id"] for o in (*result["operations"], *result["settled_operations"])] if result else ())
        orca = contexts.Lookup(OrcaError, silent=lambda exc: isinstance(exc, OrcaUnreachable))
        operations, gaps = [], found["gaps"]
        for row in rows:
            view = projected.operation(contexts.recorded(journal, row), row, reports)
            if row["state"] in ACTIVE and row["dispatch_id"]:
                view["observed_now"] = (self._seen(orca, row["dispatch_id"]) if row["executor"] in ("", EXECUTOR)
                                        else {"answer": contexts.NOT_SUPPORTED})
            operations.append(view)
        gaps += projected.operation_gaps(operations, self.runtimes)
        asked = self._asked(journal, orca, dispatch, {row["operation_id"] for row in rows}) if dispatch else {}
        if asked and "operation" not in asked:
            gaps.append(contexts.gap("possible_writer", "dispatch_not_registered_for_this_work", "operation register", dispatch=dispatch))
        resources = self._places(orca, rows, repository, (read[1] if read else {}), found["issue"])
        records = reports.records() if reports else []
        # With a gap, a finding may be missing: an empty list would not mean that there is none.
        findings = ({**reports.findings(result["findings"]["items"]), "complete": not result["findings"]["gaps"]} if result
                    else {"counts": None, "items": [], "complete": False})
        if result:
            gaps += [contexts.gap("published_evidence", g["reason"], "human", about=projected.reference(g["source"]))
                     for g in result["findings"]["gaps"]]
            gaps += reports.unexplained(result["findings"]["items"])
        gaps.append(contexts.gap("global_capacity", "not_consulted", "sawe status"))
        sources["orca"] = orca.source("no dispatch or worktree is known")
        sources["github"] = {**sources["github"], **contexts.source(
            sources["github"]["status"], asked=self.github.asked,
            scope=" and ".join([*(["the issue"] if found["issue"] else []), *(["the PR, its reports and checks"] if pr else [])]))}
        return contexts.assemble(
            journal, domain=DOMAIN, work_unit=identifier, profile=profile.name, goal=units.GOAL,
            snapshot=result["snapshot"] if result else {"head": None, "base": None, "known": False},
            now=projected.now(result, projected.check_addresses(read[1])) if result else
            {"next": None, "next_kind": "unknown", "why": "no PR is known to deliver this" if pr is None else "the PR was not read"},
            work=self._work(read[1] if read else None, pr, found, result),
            references=contexts.references(journal, DOMAIN, identifier),
            records=records, findings=findings, operations=operations, resources=resources,
            **({"dispatch": asked} if asked else {}),
            **({"unclassified": projected.unclassified(read[1], {
                a.get("url") for r in read[5] for a in r["artifacts"]} | {r["url"] for r in read[6]})} if read else {}),
            decisions=projected.decisions(result, records, findings["items"], operations, resources),
            needed=needed, apart=apart, concluded=projected.CONCLUDED, sources=sources, gaps=gaps)

    @staticmethod
    def _judged(validation: NormativeValidation, reports: int) -> tuple[dict[str, Any], bool]:
        """What became of the validator, and whether the calculation needed it: not if there was nothing to judge."""
        scope = f"{reports} published reports"
        if validation.status == "unavailable":
            return contexts.source(contexts.UNAVAILABLE, validation.detail, asked=validation.asked, scope=scope), True
        if validation.status != "available":
            return contexts.source(contexts.NOT_CONSULTED, validation.status, scope=scope), reports > 0
        if validation.asked.began is None:
            return contexts.source(contexts.NOT_CONSULTED, "no report to judge"), False
        return contexts.source(contexts.READ, asked=validation.asked, scope=scope), True

    def _targeted(self, journal: JournalReading, profile: ProjectProfile, repository: str, number: int) -> dict[str, Any]:
        """What a number names, and the one PR to read, if it is known which: a mention never tells."""
        found: dict[str, Any] = {"unit": units.unit_id(repository, issue=number), "pr": None, "issue": None, "read": None,
                                 "candidates": [], "gaps": [], "github": contexts.source(contexts.READ)}

        def read(pr: int) -> None:
            found["pr"] = pr
            try:
                found["read"] = self._read(profile, pr, repository)
            except GitHubError as exc:
                found["github"] = contexts.source(contexts.UNAVAILABLE, str(exc))

        kept = units.record(journal, found["unit"])
        if kept is None:
            read(number)
            if found["read"] is not None:
                return {**found, "unit": units.unit_id(repository, pr=number)}
            try:  # the two share one numbering: only GitHub tells them apart
                is_pull = self.github.is_pull_request(repository, number)
            except GitHubError:
                is_pull = None
                found["gaps"].append(contexts.gap("kind_of_target", "taken_as_a_pr_without_an_answer", "read it again"))
            if is_pull is not False:
                of = units.of_pull(journal, repository, number)
                return {**found, "unit": of["unit_id"] if of else units.unit_id(repository, pr=number)}
            found.update(pr=None, github=contexts.source(contexts.READ))
        found["issue"], linked = {"number": number}, None
        try:
            issue = self.github.issue_state(repository, number)
            found["issue"] = {"number": number, "state": issue.get("state"), "quote": contexts.quoted(issue.get("title")),
                              "milestone": (issue.get("milestone") or {}).get("title")}
            linked = [{"pr": ref["number"], "basis": "closes_issue"} for ref in issue.get("closedByPullRequestsReferences") or ()
                      if _same_repository(ref, repository)]
            if not linked and (kept is None or kept["pr"] is None):
                linked = [{**p, "basis": "mentions"} for p in self.github.pulls_mentioning(repository, number)]
        except GitHubError as exc:
            found["github"] = contexts.source(contexts.UNAVAILABLE if linked is None else contexts.PARTIAL, str(exc))
        known = {"pr": kept["pr"], "basis": kept["pr_basis"] or "declared"} if kept and kept["pr"] else None
        found["candidates"] = [*([known] if known else []),
                               *(c for c in linked or () if known is None or c["pr"] != known["pr"])]
        closing = [c for c in linked or () if c["basis"] == "closes_issue"]
        chosen = known or (closing[0] if len(closing) == 1 else None)
        if chosen is not None:
            was = found["github"]
            read(chosen["pr"])
            if found["read"] is not None and was["status"] != contexts.READ:
                found["github"] = {**was, "status": contexts.PARTIAL}  # the PR was read, the issue was not
        elif found["candidates"]:
            found["gaps"].append(contexts.gap("delivering_pr", "only_candidates_are_known", "operation associate"))
        return found

    @staticmethod
    def _work(pull: Mapping[str, Any] | None, pr: int | None, found: Mapping[str, Any],
              result: Mapping[str, Any] | None) -> dict[str, Any]:
        """The issue and the PR as GitHub has them. A milestone is planning, never a permission."""
        view: dict[str, Any] = {"issue": found["issue"], "pr": None if pr is None else {"number": pr}}
        if pull is not None:
            view["pr"] = {"number": pr, "state": pull.get("state"), "draft": bool(pull.get("isDraft")),
                          "branch": pull.get("headRefName"), "milestone": (pull.get("milestone") or {}).get("title"),
                          "issue_association": result["issue_association"], "quote": contexts.quoted(pull.get("title")),
                          "detail": {"url": pull.get("url")}}
        if found["candidates"]:
            view["candidates"] = found["candidates"]
        return view

    def _seen(self, orca: contexts.Lookup, dispatch: str) -> dict[str, Any]:
        def ask() -> dict[str, Any] | None:
            worker = self.orca.seen(dispatch)
            return worker and {"claimed": worker["state"], "liveness": worker["liveness"]}
        return orca(("dispatch", dispatch), ask)

    def _asked(self, journal: JournalReading, orca: contexts.Lookup, dispatch: str, known: set[str]) -> dict[str, Any]:
        """A dispatch that whoever asks says is related. Nothing else says so."""
        record = journal.by_dispatch(dispatch, EXECUTOR)
        if record is not None and record["operation_id"] in known:
            return {"id": dispatch, "operation": record["operation_id"]}
        return {"id": dispatch, "relation": "declared_by_the_caller",
                "registered": "for_other_work" if record is not None else False if journal.available else None,
                **self._seen(orca, dispatch)}

    def _places(self, orca: contexts.Lookup, rows: Sequence[Mapping[str, Any]], repository: str,
                pull: Mapping[str, Any], issue: Mapping[str, Any] | None) -> list[dict[str, Any]]:
        """Worktrees: the ones of the operations or, if none is recorded, the one Orca links to the branch or the issue."""
        recorded = dict.fromkeys(w for r in rows if (
            w := (json.loads(r["expectation"] or "{}").get("execution") or {}).get("worktree")))
        asked = [(f"id:{worktree}", "operation") for worktree in recorded]
        if not asked and pull.get("headRefName"):
            asked = [(f"branch:{pull['headRefName']}", "linked_by_orca")]
        elif not asked and issue:
            asked = [(f"issue:{issue['number']}", "linked_by_orca")]
        found = []
        for selector, basis in asked:
            answer = orca(("worktree", selector), lambda selector=selector: self.orca.place(selector, repository))
            at = answer.get("head")
            found.append({"kind": "worktree", "id": selector.partition(":")[2], "basis": basis, **answer,
                          **({"at_current_head": at == pull["headRefOid"]} if at and pull.get("headRefOid") else {})})
        return found

    @staticmethod
    def compact(result: Mapping[str, Any]) -> dict[str, Any]:
        return compact(result)

    def _held(self, profile: ProjectProfile, records: Sequence[Mapping[str, Any]],
              transitions: Sequence[str]) -> dict[str, list[str]]:
        """Followed operations whose compliance the project does not accept, by transition and stage."""
        followed = [r for r in records if r["origin"] == "external"]
        if not followed:
            return {}
        return held(followed, compliance_rules(profile.config, self._names(profile)),
                    [*transitions, *(profile.config.get("lifecycle") or ())], CHECKS)

    def status(self, journal: Journal) -> Mapping[str, Any]:
        result: dict[str, Any] = {"journal": journal.summary()}
        try:
            inventory = self.orca.inventory()
            # The ones known to run come first; the others may be many, and old.
            result["workers"] = {**inventory.summary(), "items": sorted(
                inventory.active, key=lambda w: w["liveness"] == "unverifiable")[:20]}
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
            summary = self.orca.inventory().summary()
            checks.append({"check": "orca-workers", "ok": summary["complete"], "count": summary["total"],
                           **{k: summary[k] for k in ("pages", "unverifiable", "detail") if k in summary}})
        except OrcaError as exc:
            checks.append({"check": "orca-workers", "ok": False, "detail": str(exc)})
        return checks
