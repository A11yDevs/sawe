"""Orca integration runtime for the generic SAWE CLI.

Supplies adapters and environment probes; the kernel keeps parsing, policy
evaluation and the durable journal.

Authorization is checked against the *effective* operation (profile merged with
per-operation overrides), never against a partial view that later overrides can
change. Bindings are mandatory for real operations.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

from sawe import context as contexts
from sawe import planning, planning_basis, planning_binding, stateful_observation, supersession
from sawe.authorization import AuthorizationError, check_binding, valid_at
from sawe.effective import check_configuration
from sawe.coordination import OUTCOME, Problem, held, holding, released
from sawe.engine import Capability
from sawe.journal import ACTIVE, SLOT_STATES, Journal, JournalError, JournalReading, RecordedOtherwise, StaleError
from sawe.layout import ConfigLayout
from sawe.machine import Machine
from sawe.profile import ProjectProfile
from sawe.managed import (ALLOWED, ASKS, DENIED, OPEN_STATES, UNKNOWN, UNPROVEN, admitted, assess, compatibility,
                          comply, next_state, unaccepted)
from sawe.mediation import Prepared
from sawe.transitions import validate_transitions
from sawe.snapshot import matches
import sawe_dev
from sawe_dev import DOMAIN, effects as contracted_effects, lifecycle, units
from sawe_dev import context as projected
from sawe_dev import planning as planned
from sawe_dev.findings import Normalized, Snapshot, derive_facts
from sawe_dev.observation import reconstruct, required_states
from sawe_dev.operations import (CHECKS, CORRECTING, bound, compliance_rules, deliveries, describe, effects, engaged,
                                 is_followed, moment, recorded_proofs, resolved_by_substitute, since, stage_mismatch, stands, undated,
                                 witness)
from sawe_dev.operations import purpose as purpose_of
from sawe_dev.projection import compact
from sawe_dev.published import REVIEW, Published, describe_pull
from sawe_dev.variants import work_class

from . import permissions, preflight, publishing, review_transport
from . import recovery as recovery_module
from . import unanswered as unanswered_module
from .adapter import ATTESTATIONS, EXECUTOR, OrcaDomain, PurposedDispatch, reconcile_operations, validate_config, worktree_ref
from . import acp, managed
from .evidence import collect_reports
from .github import GitHub, GitHubError, GitHubMismatch, head_repository
from .github import identified as of_pull
from .opencode import OpenCode
from .orca import Orca, OrcaError, OrcaMismatch, OrcaUnreachable, directory
from .orca import ended as is_over
from .orca import noted, observed, same_execution, summarized
from .claude import ClaudeCode
from .pi import Pi
from .reasons import REASONS
from .reconciliation import ENDED
from .transcript import RuntimeEvidenceError, Session, evaluate

# What may follow an operation: what ``step`` offers for it, and what may be recorded of it by name.
FOLLOW = Machine.load(Path(__file__).parent / "machines" / "follow.jsonc")
# Not a capability SAWE executes: what a human authorizes to give an operation up.
ABANDON = recovery_module.ABANDON
# By how many seconds what GitHub dates may differ from what Orca dates: a delivery within it is not told to be later (D-SE-3).
CLOCKS = 60
# What an authorization is given for, and what it may not set by itself.
_MATERIAL = ("repository", "issue", "pr", "task_id", "worktree", "agent", "model")
_OPERATIONAL = (*_MATERIAL, "worker_limit")


@dataclass(frozen=True)
class Reading:
    """One PR as it was read once: which one, what was published on it, how much of that, and the reports admitted from it."""
    repository: str
    number: int
    pull: Mapping[str, Any]
    published: Published
    versions: frozenset[str]
    validation: NormativeValidation
    accepted: Sequence[Mapping[str, Any]]
    rejected: Sequence[Mapping[str, Any]]

    def normalized(self, config: Mapping[str, Any], **how: Any) -> Normalized:
        """What the reports say, and what nobody could read: the same for whoever asks."""
        return acp.normalize(self.accepted, self.rejected, report_links=config.get("report_links"),
                             finding_links=config.get("finding_links"), unread=self.published.gaps,
                             located=[acp.publication(a) for a in self.published.artifacts], **how)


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


def _integration_branches(config: Mapping[str, Any]) -> frozenset[str]:
    """The branches the profile integrates into before the default one (V08-R3): none unless it names them."""
    value = config.get("integration_branches")
    if value is None:
        return frozenset()
    if not isinstance(value, list) or not all(isinstance(b, str) and b for b in value):
        raise ValueError("integration_branches must be a list of branch names")
    return frozenset(value)


# PRs read to trace findings a delivery attributes to another one.
_MENTIONS_READ = 5


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _fingerprints(read: Reading, result: Mapping[str, Any]) -> dict[str, str | None]:
    """What one reading of a PR says, by source, as revisions to compare with another reading."""
    pull = read.pull
    head, base = pull.get("headRefOid"), pull.get("baseRefOid")
    return {planned.REVISION: f"{head}:{base}" if head and base else None,
            planned.PULL: _digest({k: v for k, v in pull.items() if k != "statusCheckRollup"}),
            planned.PUBLICATIONS: _digest({"artifacts": read.published.artifacts, "coverage": read.published.describe()}),
            planned.CHECKS: _digest({"rollup": pull.get("statusCheckRollup"), "required": result.get("required_checks")})}


def _journal_source(journal: Journal, scope: Mapping[str, Any]) -> tuple[str, bool | None]:
    """(what the copy says of the work, whether the journal there says the same once everything was read)."""
    revision = planning_basis.journal_revision(journal, **scope)
    path = getattr(journal, "path", None)
    if path is None or not getattr(journal, "available", False):
        return revision, None
    with closing(JournalReading(path)) as live:  # the file itself, read again, and only read
        return revision, (planning_basis.journal_revision(live, **scope) == revision) if live.available else None


def _run_id(check: Mapping[str, Any]) -> int | None:
    """Check run id of a GitHub Actions job, the last part of its address."""
    match = re.search(r"/(?:job|runs)/(\d+)(?:\?.*)?$", str(check.get("detailsUrl") or ""))
    return int(match[1]) if match else None


# The version of the implementation of each pair this runtime can install (S-2b): a fixed table, of which only what
# is installed counts. The observer of its executions says its own (``binding``).
IMPLEMENTATIONS = {(EXECUTOR, "dispatch_developer"): "sawe_orca.dispatch_developer@1",
                   (publishing.ADAPTER, publishing.CAPABILITY): "sawe_orca.publish_review@1"}


def recovery_material(operation: Mapping[str, Any], record: Mapping[str, Any]) -> dict[str, Any]:
    """What an authorization ``recover_receipt`` is given for: the operation's target, and what Orca says the named
    dispatch launched (task, workspace, agent and model)."""
    repository, _, number = operation["target"].partition("#")
    preliminary = json.loads(operation["expectation"] or "{}")
    kind = "pr" if preliminary.get("pr") is not None and str(preliminary.get("pr")) == number else "issue"
    return {"repository": repository, kind: int(number), "task_id": record["task"], "worktree": f'id:{record["worktree"]}',
            "agent": record["runtime"]["launched"], "model": record["model"]["launched"]}


# What of a profile cannot change what a grant lets be done, and why. Anything else is material, known here or not (C3g).
IMMATERIAL = {
    "planning": "it only tells what is planned: a guided step is confirmed by its proposal, and the grant is of its parameters",
    "transitions": "they only recommend the next step", "lifecycle": "it only recommends the next step",
    "variants": "they only recommend the next step", "human_stages": "they only recommend the next step",
    "required_checks": "they are facts of the PR, and no guard of a dispatch or of a publication asks them"}


def _changed(authorization: Mapping[str, Any], profile: ProjectProfile) -> str | None:
    try:
        check_configuration(authorization, profile.configuration)
    except AuthorizationError as exc:
        return str(exc)
    return None


class OrcaRuntime:
    """Composition of the software domain with Orca, GitHub, ACP and the agent runtimes."""

    domain = DOMAIN
    attestations = ATTESTATIONS
    code = {"sawe_dev": Path(sawe_dev.__file__).parent, "sawe_orca": Path(__file__).parent}  # with ``sawe``, what does it (C3g)

    @staticmethod
    def material(config: Mapping[str, Any]) -> dict[str, Any]:
        """What of a profile a grant is given under. Its consumers are left out: they ask and record, and no grant is of theirs."""
        found = {k: v for k, v in config.items() if k not in IMMATERIAL}
        operations = found.get("operations")
        if isinstance(operations, Mapping):
            found["operations"] = {k: v for k, v in operations.items() if k != "consumers"}
        return found

    # ``plan`` takes the capabilities the domain declares, and checks the bindings of its actions (S-2a).
    supports_bindings = True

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
        if worktree and (row["origin"] == "external" or "::" in worktree):  # Orca's id, as the selector that names it
            worktree = f"id:{worktree}"
        return {**row, "worktree": worktree, "task": execution.get("task"), "run_id": execution.get("run")}

    def __init__(self, orca: Orca | None = None, github: GitHub | None = None,
                 worker_limit: int = 8, validator: Callable[[Mapping[str, Any]], bool] | None = None,
                 runtimes: Mapping[str, Any] | None = None,
                 capabilities: Mapping[tuple[str, str], Callable[..., Capability]] | None = None,
                 publisher: Any = None, allow_dispatch: bool = True,
                 execution_observer: stateful_observation.Observer | None = None,
                 reach: Callable[[], Any] | None = None, model_readers: Mapping[str, Any] | None = None):
        # ``validator`` stands in for the one configured in the profile (tests, embedding).
        self.validator = validator
        self.orca, self.github = orca or Orca(), github or GitHub()
        # Agent runtimes whose own records say what a dispatch did, by Orca agent id.
        self.runtimes = ({"opencode": OpenCode(), "pi": Pi(), "claude": ClaudeCode()} if runtimes is None
                         else dict(runtimes))
        # Who says the models of an agent, by the same id: the default ones, or those of the runtimes that were given.
        self.model_readers = (dict(model_readers) if model_readers is not None else preflight.model_readers() if runtimes is None else
                         {agent: reader for agent, reader in self.runtimes.items() if hasattr(reader, "models")})
        # What can be executed, by adapter and name. Nothing else is, whatever a domain declares.
        # ``allow_dispatch=False``: a host that composes this runtime for something else, such as publishing, only.
        self.capabilities = {**({(EXECUTOR, "dispatch_developer"): self._dispatcher} if allow_dispatch else {}),
                             **(capabilities or {})}
        if publisher is not None:  # without one nothing is ever written to GitHub
            self.capabilities[publishing.ADAPTER, publishing.CAPABILITY] = (
                lambda name, profile, authorization, parameters, journal:
                publishing.Publishing(self, publisher, profile, authorization, journal).capability())
        # Hard ceiling authorized on this host; a profile may not exceed it.
        self.worker_limit = worker_limit
        # What reads, and only reads, the state of a recorded execution for ``plan``; installed in code, or none.
        self.execution_observer = execution_observer
        # Opens, and nothing else, the connection a publication would use: ``doctor`` asks it.
        self.reach = reach or review_transport.connect

    def binding_registries(self) -> dict[str, Any]:
        """What this runtime declares of its pairs to ``plan --bindings`` (S-2b, D-S2b-3), in one place: the version
        of each implementation, and the observer of the executions it reads, by the version the observer itself says
        (``binding``); one that says none observes nothing that can be told. Its catalog names no contract."""
        observer = getattr(self.execution_observer, "binding", None)
        return {"implementations": dict(IMPLEMENTATIONS), "verifiers": {},
                "observers": {} if observer is None else {(EXECUTOR, "dispatch_developer"): observer}}

    def _effective(self, profile: ProjectProfile, parameters: Mapping[str, Any]) -> dict[str, Any]:
        return {**profile.config, **parameters}

    def _authorize(self, name: str, profile: ProjectProfile, authorization: Mapping[str, Any],
                   effective: Mapping[str, Any]) -> int:
        material = {k: effective[k] for k in _MATERIAL if k in effective}
        check_binding(authorization, profile=profile.name, target=_target(effective), capability=name,
                      material=material, operational=_OPERATIONAL)
        check_configuration(authorization, profile.configuration)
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
                          worker_limit=capacity, profile=profile.name, model_readers=self.model_readers,
                          still=functools.partial(_changed, authorization, profile)).capability(name)

    def purposed(self, name: str, profile: ProjectProfile, authorization: Mapping[str, Any],
                 parameters: Mapping[str, Any], journal: Journal, *, repository: str) -> Capability:
        """A dispatch with the purpose it is for, only on ``repository``: what it has to achieve is recorded with it.

        Composed only by a host that asks for it (``sawe_orca.dispatch_pilot``); the default one has none.
        """
        limit = profile.config.get("worker_limit", self.worker_limit)
        if type(limit) is not int or limit <= 0:
            raise ValueError("worker_limit must be a positive integer")
        capacity = min(limit, self.worker_limit)
        if "capacity_limit" in authorization:
            bounded = authorization["capacity_limit"]
            if type(bounded) is not int or bounded <= 0:
                raise ValueError("capacity_limit must be a positive integer")
            capacity = min(capacity, bounded)
        return PurposedDispatch(name, profile, authorization, parameters, journal, runtime=self,
                                repository=repository, worker_limit=capacity).capability()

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
                there = self.github.publications(*target).of(*target)
                if there.gaps:  # an issue, or not read whole: another finding of that name may be where nobody read
                    return statements[target]
                artifacts = there.artifacts
                reports, _ = collect_reports(
                    artifacts, repository=target[0], pr=target[1], validator=validation, versions=versions,
                    role_types=config.get("acp_role_types") or acp.ROLE_TYPES)
                found: dict[str, list[str]] = {}
                for report in map(acp.classified, reports):
                    if not report.get("unverified") and not report.get("unsustained") and report["report_type"] in acp.ASSESSMENT_TYPES:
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

    # Whatever an adapter answers is verified here to be of what was asked, and to come as it should.
    def _pull(self, repository: str, pr: int) -> dict[str, Any]:
        return of_pull(self.github.pull_request_state(repository, pr), repository, pr)

    def worker(self, dispatch: str) -> dict[str, Any]:
        return observed(self.orca.worker(dispatch), dispatch)

    def read(self, profile: ProjectProfile, pr: int, repository: str | None) -> Reading:
        """One PR with its published reports, validated. Everything that looks at a PR starts here."""
        profile_repository = profile.config.get("repository")
        if not isinstance(profile_repository, str) or not profile_repository:
            raise ValueError("profile config requires repository")
        if repository is not None and repository != profile_repository:
            raise ValueError(f"target repository {repository} does not match profile {profile_repository}")
        repository = profile_repository
        pull = self._pull(repository, pr)
        published = self.github.publications(repository, pr).of(repository, pr).at(pull.get("headRefOid"), pull.get("baseRefOid"))
        versions = frozenset(profile.config.get("acp_versions") or ["1.0"])
        validator_path = profile.config.get("acp_validator")
        validation = NormativeValidation(self.validator or (
            external_validator(validator_path, profile.config.get("acp_validator_python"))
            if isinstance(validator_path, str) and validator_path else None))
        accepted, rejected = collect_reports(
            published.artifacts, repository=repository, pr=pr, validator=validation, versions=versions,
            role_types=profile.config.get("acp_role_types") or acp.ROLE_TYPES)
        accepted = [acp.classified(r) for r in accepted]
        return Reading(repository, pr, pull, published, versions, validation, accepted, rejected)

    def register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, *,
                 findings: Sequence[str] = (), snapshot: Mapping[str, Any] | None = None,
                 authorization: Mapping[str, Any] | None = None, mediated: bool = False) -> Mapping[str, Any]:
        """Record a dispatch that already happened, with what it is expected to achieve.

        ``target`` is a PR, or the issue of a Work Unit that has none yet. Nothing is written before all that can refuse it was looked at.
        ``mediated``: if its Work Unit has to be recorded first, that is all that is done, and is told with ``Prepared``.
        If what it was looked at on is not so when it is written, nothing is, and it is all looked at once more.
        """
        for last in (False, True):
            try:
                return self._register(journal, profile, target, dispatch, purpose, findings, snapshot, authorization, mediated)
            except StaleError:
                if last:
                    raise
        raise AssertionError("unreachable")

    def _register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, findings: Sequence[str],
                  snapshot: Mapping[str, Any] | None, authorization: Mapping[str, Any] | None, mediated: bool) -> Mapping[str, Any]:
        spec = purpose_of(profile.config, purpose)
        findings, authorization = sorted(set(findings)), authorization or {}
        repository, number = self.own_target(profile, target)
        asked = {"profile": profile.name, "target": target, "purpose": purpose, "findings": findings,
                 "snapshot": dict(snapshot) if snapshot else None, "authority": authorization.get("authority_id")}
        known = journal.by_dispatch(dispatch, EXECUTOR)
        if known is not None:
            return self._registered(known, asked)
        if "findings_answered" in spec["effects"] and not findings:
            raise ValueError(f"purpose {purpose} needs the finding keys it has to address")
        worker = self.worker(dispatch)
        started_at, running = moment(worker["started_at"]), {False: True, True: False}.get(is_over(worker["liveness"]))
        if started_at is None:
            raise OrcaError(f"invalid dispatch date for {dispatch}")
        issue = pr = result = read = link = None
        if self.github.is_pull_request(repository, number):
            pr = number
        else:
            issue = number
            identifier = units.unit_id(repository, issue=issue)
            pr = (units.record(journal, identifier) or {}).get("pr")
        if pr is not None:
            read = self.read(profile, pr, repository)
            link = self._link(journal, profile, repository, pr, read.pull)
            result = self._state(journal, profile, pr, read, link)[0]
            identifier = result["work_unit"]
            issue = issue or link["issue"]
        unknown = sorted(set(findings) - {i["key"] for i in result["findings"]["items"]} if result else findings)
        if unknown:
            raise ValueError(f"findings not stated in {target}: {', '.join(unknown)}")
        if snapshot is not None:
            start = {**snapshot, "source": "declared"}
        elif result is None:  # nothing was published yet
            start = {"head": None, "base": None, "source": "no_pull_request"}
        elif running is not True:  # what it found is no longer observable, or nothing tells that it is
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
        key = f"external:{dispatch}"
        if contracted_effects.contracted(profile.config, spec):
            expectation["contract"] = contracted_effects.contract(
                purpose, work_unit=identifier, target=target, profile=profile.name, repository=repository,
                pr=pr if pr == number else None, snapshot=start, operation=key, execution=f"{EXECUTOR}:{dispatch}")
        if not mediated or not units.seen(journal, identifier, profile.name, pr):
            if link is None:
                units.observe(journal, repository, issue=issue, profile=profile.name, unless=(dispatch, EXECUTOR))
            else:
                units.observe(journal, repository, issue=link["issue"], pr=pr, profile=profile.name, basis=link["observed"],
                              url=read.pull.get("url"), unless=(dispatch, EXECUTOR))
            if mediated:
                raise Prepared
        record, created = journal.adopt(
            operation_key=key, capability=spec["capability"], target=target,
            dispatch_id=dispatch, profile=profile.name, executor=EXECUTOR, unit=(DOMAIN, identifier), kept=True,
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
            raise RecordedOtherwise(f"dispatch already recorded as {record['operation_id']} with other values:"
                                    f" {', '.join(different) or 'origin'}", operation_id=record["operation_id"])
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
                notes.append(noted(exc))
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
        return {"operation_id": record["operation_id"], "state": record["state"], "target": record["target"],
                "expectation": json.loads(record["expectation"] or "null"),
                "observation": json.loads(record["observation"] or "null")}

    @staticmethod
    def followed(profile: ProjectProfile, operation: Mapping[str, Any]) -> dict[str, Any]:
        if not is_followed(operation):
            raise ValueError(f"{operation['operation_id']} is not followed: registered from no dispatch, or dispatched without a purpose")
        if not operation.get("dispatch_id"):
            raise ValueError(f"{operation['operation_id']} has no dispatch_id: nothing is known to have been started")
        if operation["profile"] != profile.name:
            raise ValueError(f"{operation['operation_id']} belongs to profile {operation['profile']}")
        return json.loads(operation["expectation"])

    def associate(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  pr: int, *, revision: int | None = None) -> Mapping[str, Any]:
        """Tell which PR came out of an operation that started from an issue. ``revision``: the one of it that was judged;
        on any other nothing is recorded (``StaleError``)."""
        expectation = self.followed(profile, operation)
        if expectation["issue"] is None:
            raise ValueError(f"{operation['operation_id']} already started from a PR")
        repository = operation["target"].partition("#")[0]
        pull = self._pull(repository, pr)
        closes = any(ref.get("number") == expectation["issue"] and _same_repository(ref, repository)
                     for ref in pull.get("closingIssuesReferences") or ())
        # GitHub links a PR to the issues it closes only on its default branch: into an integration branch the
        # profile names, what its body says is what there is (V08-R3), and it is kept under its own name.
        body = (not closes and pull.get("baseRefName") in _integration_branches(profile.config)
                and expectation["issue"] in units.closing_issues_from_body(pull.get("body"), repository))
        return units.associate(journal, operation["operation_id"], expectation["work_unit"], pr,
                               "closes_issue" if closes else "closes_issue_body" if body else "declared", revision=revision)

    def _created(self, repository: str, session: Session, notes: list[str]) -> int | None:
        """The PR this dispatch created: GitHub dates it while the command that names it ran."""
        created = []
        for number, spans in sorted(session.pulls(repository).items())[:_MENTIONS_READ]:
            try:
                at = moment(self.github.pull_created_at(repository, number))
            except GitHubError as exc:
                notes.append(noted(exc))
                continue
            if at is not None and any(began <= at <= ended for began, ended in spans):
                created.append(number)
        return created[0] if len(created) == 1 else None

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], *,
              revision: int | None = None) -> Mapping[str, Any]:
        """Observe a followed operation: its worker, what it delivered and whether that is its objective.

        What a source said of a failure is in the answer, and never in the journal, which has its code (``recordable``).
        It is judged on what is recorded of it now, and recorded only if that is still it. If it changed while it was
        judged, it is observed once more; then it is left to whoever asks again (``StaleError``).

        ``revision``: the one of it that somebody judged (``sawe.mediation``). Then it is recorded on that one or not at all, and
        if the PR it created had to be recorded first, that is all that is done, and is told with ``Prepared``.
        """
        if revision is not None:
            return self._track(journal, profile, operation, judged=revision)
        try:
            return self._track(journal, profile, operation)
        except StaleError:
            return self._track(journal, profile, operation)

    def _worker_end(self, operation: Mapping[str, Any], execution: Mapping[str, Any], before: Mapping[str, Any],
                    contracted: bool, notes: list[str]) -> tuple[str | None, bool | None, str | None, str | None, dict[str, Any]]:
        """(identity, ended, claimed, effort, dated) of the worker of the identified execution, as Orca tells it. ``dated``:
        when it ended, if Orca dates it (D-SE-4); None if what it says is no date."""
        identity = effort = None
        dated = {k: v for k, v in (before.get("worker") or {}).items() if k == "ended_at"}  # of the end it was last seen with
        try:
            worker = self.worker(operation["dispatch_id"])
            ended = is_over(worker["liveness"])
            claimed, effort = worker["state"], worker.get("effort")
            dated = {"ended_at": moment(worker["ended_at"])} if "ended_at" in worker else {}
        except OrcaMismatch as exc:
            notes.append(noted(exc))
            if contracted:  # of another dispatch, or in no form: no end it told before is of now either
                identity, ended, claimed = "another_execution", None, None
            else:
                ended, claimed = (before.get("worker") or {}).get("status") == "ended" or None, None
        except OrcaError as exc:
            notes.append(noted(exc))
            identity = "unavailable" if contracted else None
            # It ended, as far as it was last seen. If it was seen otherwise since, it may have resumed: only a new end tells.
            ended, claimed = (before.get("worker") or {}).get("status") == "ended" or None, None
        else:
            if contracted and not same_execution(worker, execution):
                # Orca told of another run or task under this dispatch: nothing of it is of this execution.
                asked = f"not of {execution['run']} and {execution['task']}"
                notes.append(Problem(
                    f"{operation['dispatch_id']} is told of run {worker.get('run')} and task {worker.get('task')}, {asked}",
                    f"{operation['dispatch_id']} is told of another run or task, {asked}"))
                identity, ended, claimed, effort = "another_execution", None, None, None
        return identity, ended, claimed, effort, dated if ended else {}

    def _track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
               prepared: bool = False, judged: int | None = None) -> Mapping[str, Any]:
        expectation = self.followed(profile, operation)
        # Which semantics judges it is told by its contract; that it is recorded only if unchanged is for every one.
        contracted = "contract" in expectation
        operation, revision = journal.current(operation["operation_id"])
        if judged is not None and revision != judged:
            raise StaleError(f"{operation['operation_id']} changed since it was judged ({judged} -> {revision})")
        before = json.loads(operation["observation"] or "{}")
        repository = operation["target"].partition("#")[0]
        if operation["state"] not in OPEN_STATES:
            return self._described(operation)  # settled: what was proven then is not judged again
        execution, notes, identity = expectation["execution"], [], None
        # Only the execution the journal identified is asked of: the dispatch an earlier attempt kept says nothing of
        # the current one until it has a receipt of its own (S-1b2, the gate of ``sawe reconcile``).
        _, missing = stateful_observation.identity(operation, journal.attempts(operation["operation_id"]))
        if missing:
            notes.append(f"the execution of attempt {operation['attempt']} is not identified ({', '.join(missing)}):"
                         " no end of a worker is of it")
            identity, ended, claimed, effort, dated = "unknown", None, None, None, {}
        else:
            identity, ended, claimed, effort, dated = self._worker_end(operation, execution, before, contracted, notes)

        session, seen = None, before.get("session")
        runtime = self.runtimes.get(execution["runtime"]["launched"])
        if runtime is None:
            notes.append(f"no evidence is read from the runtime {execution['runtime']['launched']}")
        else:
            try:
                session = runtime.session(directory(execution["worktree"]), operation["dispatch_id"],
                                          expectation["started_at"])
            except RuntimeEvidenceError as exc:
                notes.append(noted(exc))
            else:
                if session is None:
                    notes.append("no single session of the runtime has this dispatch in its brief")
        if session is not None:
            rules = {k: v for k, v in evaluate(session.rules, expectation["requires"]).items() if v != UNKNOWN}
            seen = {**session.summary(), "rules": rules}
        compatibility, configuration = self._compatibility(expectation, before, seen, notes)
        ruled = permissions.ruled(expectation)  # told, and nothing is judged by it: ``compatibility`` is (C-02 of 1.2.0)
        in_force, doubt = permissions.in_force(expectation["permissions"], None if missing else session) if ruled else (None, None)
        notes += [doubt] if doubt else []

        unit = units.record(journal, expectation["work_unit"]) or {}
        pr = expectation["pr"] or unit.get("pr")
        if (session is not None and expectation["pr"] is None and unit.get("pr_basis") != "created_by_operation"
                and not prepared):
            created = self._created(repository, session, notes)
            if created is not None:
                known = (unit.get("pr"), unit.get("pr_basis"))
                try:
                    unit = units.associate(journal, operation["operation_id"], expectation["work_unit"], created,
                                           "created_by_operation", revision=revision)
                    pr = created
                except StaleError:
                    raise
                except JournalError as exc:
                    notes.append(str(exc))
                else:
                    if judged is not None:
                        if (unit["pr"], unit["pr_basis"]) != known:
                            raise Prepared
                    elif journal.current(operation["operation_id"])[1] != revision:
                        # What it recorded changed what it was judged on: it is judged again, on what there is now.
                        return self._track(journal, profile, operation, prepared=True)
        if pr is None:
            notes.append("the Work Unit has no PR yet")
        # An operation with a contract is judged by it alone, even if it cannot be: no other semantics stands in for it.
        produced = (self._by_contract(journal, profile, repository, operation, expectation, before) if "contract" in expectation else
                    self._produced(profile, repository, pr, expectation, before, session))
        assessment = assess(ended=ended, claimed=claimed, effects=produced["effects"], evaluation=produced.get("evaluation"),
                            confirmed=produced["confirmed"], associated=produced["associated"],
                            consistent=produced["consistent"])
        assessment["delivery"].update({k: produced[k] for k in ("evidence", "proofs", "lapsed") if produced[k] or k == "evidence"})
        assessment["worker"].update(dated)
        if identity:
            assessment["worker"]["identity"] = identity
        if missing:  # what was proven of an execution the journal did not identify is not proven of this one (R80-04)
            assessment["objective"].update(status=UNPROVEN, attribution="execution_unidentified")
        if produced.get("integrity"):
            notes.append(produced["integrity"])
        divergences = managed.divergences(execution, seen, compatibility, effort=effort)
        compliance = comply(managed.checks(expectation, seen, compatibility, divergences))
        rules = compliance_rules(profile.config, self._names(profile))
        observation = {
            **assessment, "compliance": compliance, "pr": pr,
            "association": None if expectation["issue"] is None or pr is None else unit.get("pr_basis") or "declared",
            "snapshots": produced["snapshots"], "compatibility": compatibility, "configuration": configuration,
            "session": seen, "notes": notes, "divergences": divergences,
            **({"permissions_in_force": in_force} if ruled else {}),
            **({"calls": produced["calls"]} if produced.get("calls") else {}),
            **({"integrity": produced["integrity"]} if produced.get("integrity") else {}),
            **({"unread": produced["unread"]} if produced["unread"] else {})}
        accepted = not any(unaccepted(rules, compliance["checks"], name) for name in ("*", *rules))
        # By a contract, what is recorded passes the decision ``close`` passes too; an answer of something else settles
        # nothing, and does not say that the worker did not end.
        state = (admitted("observe", operation["state"], observation, accepted=accepted)[0] if contracted else
                 next_state(operation["state"], assessment, accepted=accepted))
        path = ("worker_completed", state) if ended else ()
        record = journal.record_observation(operation["operation_id"], managed.recordable(observation), states=path,
                                            revision=revision)
        return {**self._described(record), "observation": managed.answered(observation)}

    @staticmethod
    def _default_transitions(profile: ProjectProfile, **reading: Any) -> list[dict[str, Any]]:
        """The transitions of the profile, validated: those it declares, or the default ones of the lifecycle.

        ``reading``: what the reading of a PR tells of the default ones (``consolidated_before``,
        ``reviewer_concludes``), which may name their stages otherwise; their names, capabilities and requirements
        do not change with it. The one place they are made (R79-10).
        """
        config = profile.config
        transitions = config.get("transitions")
        if transitions is None:
            transitions = lifecycle.default_transitions(config.get("report_stages") or {}, config.get("decision_map") or {},
                                                        bound=config.get("planning") in planned.BOUND, **reading)
        return [dict(t) for t in validate_transitions(transitions)]

    @classmethod
    def _declared_transitions(cls, profile: ProjectProfile) -> list[dict[str, Any]]:
        """The transitions as the profile declares them, before anything is read: the stages of the default ones
        may be named by the reading, their names, capabilities and requirements are not."""
        return cls._default_transitions(profile)

    @classmethod
    def _names(cls, profile: ProjectProfile) -> list[str]:
        """Transitions and stages a compliance rule may name."""
        return [t["name"] for t in cls._default_transitions(profile)] + list(profile.config.get("lifecycle") or ())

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
        timely = registered["running"] is True and bool(profiles) and set(profiles) <= set(registered["permissions"])
        source = registered["permissions"] if timely else (latest or {}).get("permissions") or {}
        permissions = None
        if profiles and set(profiles) <= set(source):
            # Of several profiles the worst answer counts; the rules of the session come last.
            rank = (ALLOWED, ASKS, UNKNOWN, DENIED)
            permissions = {action: max((source[name][action] for name in profiles), key=rank.index)
                           for action in source[profiles[0]]}
            permissions.update(seen.get("rules") or {})
        return compatibility(expectation["profiles"], profiles, permissions, timely=timely), latest

    @staticmethod
    def unsupported(contract: Any) -> str | None:
        return contracted_effects.unsupported(contract)

    def _by_contract(self, journal: Journal, profile: ProjectProfile, repository: str, operation: Mapping[str, Any],
                expectation: Mapping[str, Any], before: Mapping[str, Any]) -> dict[str, Any]:
        """The same as ``_produced``, by the contract of the operation: its calls and the PR, read by itself. No session is asked."""
        every, read = journal.calls(operation["operation_id"]), None
        calls = [c for c in every if c["unsent"] is None]  # one that was not sent published nothing (R124-13)
        try:
            read = self.read(profile, expectation["pr"], repository)
        except GitHubError as exc:  # what is known of the calls stays, and nothing is concluded of what was not read
            told = noted(exc)
            why = Problem(f"the PR was not read: {told}", f"the PR was not read: {managed.recordable(told)}")
            integrity = told if isinstance(exc, GitHubMismatch) else None
            look = {"accepted": [], "rejected": [], "unread": {"comments": why, "reviews": why}, "gaps": [],
                    "now": {"head": None, "base": None}, "observed": []}
        else:
            integrity = None
            look = {"accepted": read.accepted, "rejected": read.rejected, "unread": read.published.missing,
                    "gaps": read.published.gaps, "now": {"head": read.pull.get("headRefOid"), "base": read.pull.get("baseRefOid")},
                    "observed": [{"number": p.number, "node": p.node, "version": p.version, "state": p.state, "at": p.at,
                                  "edited": p.edited, "conflicting": p.conflicting, "ambiguous": p.ambiguous}
                                 for p in read.published.items if p.kind == REVIEW]}
        current, problem = look["now"], self.unsupported(expectation["contract"])
        integrity = integrity or (None if read is None else read.published.integrity)
        # What a contract that cannot be judged binds is not known: every call it has may have published anything.
        pending = ({c["call_id"]: problem for c in calls} if problem else
                   contracted_effects.unresolved(calls, expectation["contract"]["binding"], look["observed"], expectation["started_at"]))
        evaluation = contracted_effects.evaluated(expectation["contract"], {
            **look, "calls": calls, "started": expectation["started_at"]}, before.get("evaluation"))
        strengths, delivered = contracted_effects.delivered(evaluation)
        return {**strengths, "effects": {}, "evidence": {}, "proofs": [], "lapsed": [], "unread": look["unread"],
                **({"integrity": integrity} if integrity else {}), **({"unsupported": problem} if problem else {}),
                "evaluation": evaluation, "calls": [{**{k: c[k] for k in ("call_id", "effect", "answer", "doubts")},
                                                     **({"unsent": c["unsent"]} if c["unsent"] is not None else {}),
                                                     **({"unresolved": pending[c["call_id"]]} if c["call_id"] in pending else {})}
                                                    for c in every],
                "snapshots": {"initial": expectation["snapshot"], "delivered": delivered, "current": current,
                              "applies_to_current": None if delivered is None else matches(
                                  {k: delivered[k] for k in ("head", "base")}, current)}}

    def _produced(self, profile: ProjectProfile, repository: str, pr: int | None, expectation: Mapping[str, Any],
                  before: Mapping[str, Any], session: Session | None) -> dict[str, Any]:
        """Deliveries and effects on the PR, each with how surely it comes from this operation."""
        start = expectation["snapshot"]
        if pr is None:
            return {"confirmed": (), "associated": (), "consistent": (), "evidence": {},
                    "effects": dict.fromkeys(expectation["effects"]), "proofs": [], "lapsed": [], "unread": {},
                    "snapshots": {"initial": start, "delivered": None, "current": None, "applies_to_current": None}}
        read = self.read(profile, pr, repository)
        pull, accepted, rejected = read.pull, read.accepted, read.rejected
        normalized, unread = read.normalized(profile.config), read.published.missing
        published = deliveries(expectation, accepted)
        current = {"head": pull.get("headRefOid"), "base": pull.get("baseRefOid")}
        earlier, snapshots = before.get("delivery") or {}, before.get("snapshots") or {}
        proofs = recorded_proofs(earlier)
        # What was proven is history. It counts now only for the same publication, as long as it is there and admissible.
        evidence = {r: e for r, e in (earlier.get("evidence") or {}).items() if r in published and r not in {p["report"] for p in proofs}}
        associated = {r for r in earlier.get("associated", ()) if r in published}
        was = snapshots.get("delivered") or {}
        head = was.get("head") if was.get("source") == "git" else None
        if session is not None:
            found = []
            for report, p in published.items():
                for copy in p["copies"]:
                    shown = managed.evidence({**p, "artifact": copy, "at": moment(copy["snapshot"])}, session, repository, pr)
                    if shown is None:
                        continue
                    associated.add(report)
                    if sum(v is True for v in shown.values()) >= sum(v is True for v in evidence.get(report, {}).values()):
                        evidence[report] = shown
                    # Anything unknown or contrary leaves it an association.
                    if all(value is True for value in shown.values()):
                        found.append({"report": report, "publication": bound(copy, repository, pr), "evidence": shown})
            if expectation["writes"]:
                branch, commits = self.github.pull_commits(repository, pr)
                heads = [p["head"] for p in published.values() if p["head"] not in commits] + [*commits]
                mine = [h for h in dict.fromkeys(heads)
                        if session.pushed(h, branch) or (h in commits and session.committed(h, moment(commits[h])))]
                head = mine[-1] if mine else head
                if "head_advanced" in expectation["effects"]:
                    # A report on a HEAD this operation did not deliver is not its delivery.
                    found = [f for f in found if published[f["report"]]["head"] in mine]
            proofs = [p for p in proofs if p["publication"] not in [f["publication"] for f in found]] + found
            associated |= {r for r, p in published.items() if session.mentions(r, p["at"])}
        confirmed: dict[str, Mapping[str, Any]] = {}
        lapsed = []  # why each of the others, kept as history, proves nothing now
        for proof in proofs:
            there, why = witness(proof, published, repository, pr)
            if there is None:
                lapsed.append({"report": proof["report"], "publication": proof["publication"], "why": why})
            else:
                confirmed[proof["report"]] = there
                evidence[proof["report"]] = proof["evidence"]
        once = {p["report"] for p in proofs}
        associated |= once - set(confirmed)
        last = max(confirmed, key=lambda r: moment(confirmed[r]["snapshot"])) if confirmed else None
        delivered = None
        if head or last:
            same = last is not None and (head is None or published[last]["head"] == head)
            # Who says it is the HEAD: git, for this operation; GitHub, for a review; else the report.
            source = "git" if head else "github" if confirmed[last].get("channel") == "review" else "report"
            delivered = {"head": head or published[last]["head"], "base": published[last]["base"] if same else None, "source": source}
        # A report nobody could judge may be the delivery.
        doubtful = bool(read.published.gaps) or bool(once - set(confirmed)) or undated(expectation, accepted) or any(
            r.get("unverified") or r.get("unsustained") for r in accepted) or any(
            since(r["artifact"], expectation["started_at"]) is not False for r in rejected)
        return {
            "confirmed": set(confirmed), "associated": associated, "consistent": published, "evidence": evidence,
            "proofs": proofs, "lapsed": lapsed, "unread": unread,
            "effects": effects(expectation, current=current["head"], delivered=head, published=published,
                                       proven=set(confirmed), doubtful=doubtful, normalized=normalized),
            "snapshots": {"initial": start, "delivered": delivered, "current": current,
                          "applies_to_current": None if delivered is None else matches(
                              {k: delivered[k] for k in ("head", "base")}, current)}}

    def close(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
              authorization: Mapping[str, Any]) -> Mapping[str, Any]:
        """Give up an operation that evidence cannot settle, on a human's explicit authorization.

        It is observed once more first: one that may still act is never given up,
        and one that is proven and accepted is committed instead.
        """
        expectation = self.followed(profile, operation)
        result, revision = self._given_up(journal, profile, operation)
        authority = self._authority(profile, ABANDON, operation["target"].partition("#")[0], expectation["issue"],
                                    result["observation"]["pr"], expectation["execution"], authorization,
                                    at=time.time(), own="pr" if operation["target"].endswith(f'#{expectation["pr"]}')
                                    else "issue", association=result["observation"]["association"])
        if (authority["status"] != "covered" or not authority.get("id")
                or authority.get("association") == "declared"):
            raise ValueError(f"abandoning needs an authorization with an authority_id for {ABANDON}:"
                             f" {authority.get('reason', authority['status'])}")
        return self._described(journal.abandon(operation["operation_id"], reason, authority=authority, revision=revision))

    def _given_up(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  taken: Sequence[str] = ()) -> tuple[Mapping[str, Any], int]:
        """An operation observed once more, that may be given up now, and the revision that is said of."""
        if operation["state"] not in OPEN_STATES:
            raise JournalError(f"operation {operation['operation_id']} is already {operation['state']}")
        result = self.track(journal, profile, operation)
        why = admitted("abandon", result["state"], result["observation"], taken=taken)[1]
        if result["state"] != "worker_completed" or result["observation"]["worker"]["status"] != "ended":
            raise JournalError(f"operation not abandoned: {why}")
        now, revision = journal.current(operation["operation_id"])
        if (now["state"], json.loads(now["observation"] or "null")) != (result["state"], managed.recordable(result["observation"])):
            raise StaleError(f"operation not abandoned: {operation['operation_id']} was observed again meanwhile")
        if why:  # the same decision, on what is recorded now
            raise JournalError(f"operation not abandoned: {why}")
        return result, revision

    def unanswered(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], call: str, reason: str,
                   authorization: Mapping[str, Any], *, settling: str | None = None) -> Mapping[str, Any]:
        """Give up an operation held by one call to publish without an answer, on a human's authority and at their risk.

        It is observed once more first, and then judged on what is recorded, on Orca and on the whole PR."""
        self._of_orca(operation, reason)
        self.followed(profile, operation)
        op = operation["operation_id"]
        _, revision = self._given_up(journal, profile, operation, taken=(call,))
        said = unanswered_module.judged(journal, self, profile, op, time.time())
        code = said["code"]
        if said.get("call", call) != call:
            code = "another_call"
        elif said["revision"] != revision:
            code = "journal_changed"
        answer: dict[str, Any] = {"operation": op, **unanswered_module.shown(said)}
        if code is not None:
            return {**answer, "kind": "abstain", "code": code}
        authority = self._exact(profile, operation, authorization, recovery_module.ABANDON, unanswered_module.material(op, call))
        if authority is None:
            return {**answer, "kind": "abstain", "code": "authorization_required", **({"command": settling} if settling else {})}
        closed = journal.abandon(op, reason, authority=authority, revision=revision, evidence=unanswered_module.evidence(said))
        return {**answer, "kind": "abandoned", "operation_id": op, "state": closed["state"], "risk": unanswered_module.RISK}

    def recover(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], dispatch: str | None,
                reason: str | None, authorization: Mapping[str, Any], *, dry_run: bool = False,
                reading: JournalReading | None = None) -> Mapping[str, Any]:
        """The candidates for the receipt of an attempt ``uncertain`` without one, and, only for the one a human names
        with a reason and an authorization ``recover_receipt``, its recovery (S-1b3). Nothing is chosen here."""
        if (operation.get("executor") or "") not in ("", EXECUTOR):
            raise ValueError(f"{operation['operation_id']} is not of Orca")
        if dispatch is not None and not reason:
            raise ValueError("naming a dispatch needs a reason")

        def authorize(record: Mapping[str, Any]) -> dict[str, Any] | None:
            """Covered only by an exact, human authorization with an id: never by a scoped one (``check_binding``)."""
            if authorization.get("approved") is not True or not authorization.get("authority_id") \
                    or not valid_at(authorization, time.time()):
                return None
            try:
                self._authorize(recovery_module.RECOVER, profile, authorization, recovery_material(operation, record))
            except ValueError:
                return None
            return {"status": "covered", "id": authorization["authority_id"],
                    "expires_at": authorization.get("expires_at"), "capability": recovery_module.RECOVER}
        return recovery_module.recover(journal, self.orca, operation, config=profile.config, authorize=authorize,
                                       dispatch=dispatch, reason=reason, dry_run=dry_run, reading=reading)

    @staticmethod
    def settling(operation: str, profile: str, located: Sequence[str] = ()) -> str:
        """The command with which a human authorizes closing an attempt without a receipt (A-30)."""
        return shlex.join(["python", "-m", "sawe_orca.grants", "settle", operation, "--profile", profile, *located, "--output", "FILE"])

    @staticmethod
    def _exact(profile: ProjectProfile, operation: Mapping[str, Any], authorization: Mapping[str, Any], capability: str,
               material: Mapping[str, Any]) -> dict[str, Any] | None:
        """Who authorized ``material`` of this operation, or None: only an exact grant, in time and with an id (A-31)."""
        identity = authorization.get("authority_id")
        if not isinstance(identity, str) or not identity.strip() or not valid_at(authorization, time.time()):
            return None
        try:
            check_binding(authorization, profile=profile.name, target=operation["target"], capability=capability, material=material)
            check_configuration(authorization, profile.configuration)
        except ValueError:
            return None
        return {"status": "covered", "id": identity, "expires_at": authorization["expires_at"], "capability": capability}

    @classmethod
    def _settler(cls, profile: ProjectProfile, operation: Mapping[str, Any], authorization: Mapping[str, Any], capability: str):
        """Who authorized closing this very attempt, or None: only an exact grant, in time and with an id (A-31)."""
        return lambda attempt, dispatch: cls._exact(
            profile, operation, authorization, capability, recovery_module.settlement(operation["operation_id"], attempt, dispatch))

    def not_started(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
                    authorization: Mapping[str, Any], *, settling: str | None = None,
                    reading: JournalReading | None = None) -> Mapping[str, Any]:
        """Settle an attempt ``uncertain`` without a receipt that Orca proves to have started nothing (#114)."""
        self._of_orca(operation, reason)
        return recovery_module.not_started(
            journal, self.orca, operation, reason=reason, now=time.time(), settling=settling, reading=reading,
            authorize=self._settler(profile, operation, authorization, recovery_module.SETTLE))

    def undelivered(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], dispatch: str, reason: str,
                    authorization: Mapping[str, Any], *, settling: str | None = None) -> Mapping[str, Any]:
        """Give up an attempt whose brief was not delivered, on a human's authority and at their risk (D-120-5)."""
        self._of_orca(operation, reason)
        return recovery_module.undelivered(
            journal, self.orca, operation, dispatch=dispatch, reason=reason, now=time.time(), settling=settling,
            authorize=self._settler(profile, operation, authorization, recovery_module.ABANDON))

    @staticmethod
    def _of_orca(operation: Mapping[str, Any], reason: str) -> None:
        if (operation.get("executor") or "") not in ("", EXECUTOR):
            raise ValueError(f"{operation['operation_id']} is not of Orca")
        if not (reason or "").strip():
            raise ValueError("closing an uncertain attempt needs a reason")

    def next(self, journal: Journal, profile: ProjectProfile, pr: int | str,
             repository: str | None = None) -> Mapping[str, Any]:
        """Logical state and next transition of one PR, whose Work Unit is kept as it was seen."""
        if isinstance(pr, str):
            repository, pr = units.parse(pr)
        read = self.read(profile, pr, repository)
        repository, pull = read.repository, read.pull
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
        # Into an integration branch of the profile, the body says what GitHub does not link (V08-R3).
        body_closing = (units.closing_issues_from_body(pull.get("body"), repository)
                        if pull.get("baseRefName") in _integration_branches(profile.config) else [])
        if linked is None and issue in body_closing:
            linked = issue
        unit = units.of_pull(journal, repository, pr)
        if unit is not None:  # it started from that issue: the PR does not rename it
            linked = unit["issue"]
        observed = "closes_issue" if linked in closing else "closes_issue_body" if linked in body_closing else None
        basis = max(filter(None, (observed, unit["pr_basis"] if unit is not None else None)),
                    key=units.ASSOCIATIONS.index, default=None)
        identifier = (unit["unit_id"] if unit is not None else
                      units.unit_id(repository, issue=linked) if linked else units.unit_id(repository, pr=pr))
        return {"unit": identifier, "issue": linked, "configured": issue, "observed": observed, "basis": basis,
                "body_closing": body_closing}

    def _state(self, journal: Journal, profile: ProjectProfile, pr: int, read: Reading,
               link: Mapping[str, Any], evaluated_with: bool = False) -> tuple[dict[str, Any], Normalized, dict[str, str]]:
        """The calculation itself, which writes nothing; what the reports say, and what GitHub did not tell, by what it is about."""
        repository, pull, accepted, rejected = read.repository, read.pull, read.accepted, read.rejected
        identifier, linked, issue, basis = (link[k] for k in ("unit", "issue", "configured", "basis"))
        # Operations target an issue; every issue this PR closes belongs to it.
        numbers = {pr} | ({linked} if linked else set()) | {ref["number"] for ref in (pull.get("closingIssuesReferences") or [])
                          if isinstance(ref, dict) and type(ref.get("number")) is int
                          and _same_repository(ref, repository)} | set(link.get("body_closing") or ())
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
        normalized = read.normalized(profile.config, reviewer_concludes=reviewer_concludes, locate=self._locator(
            profile.config, repository, pr, read.validation, read.versions))
        waived = (lifecycle.waived(normalized) if reviewer_concludes
                  and report_stages.get("technical-review") in work["omitted"] else ())
        types = {r["report_id"]: r["report_type"] for r in accepted}
        conclusions = {types[a.report_id] for a in normalized.assessments if a.decisive}
        transitions = self._default_transitions(
            profile, consolidated_before=reviewer_concludes or bool(conclusions),
            reviewer_concludes=reviewer_concludes and conclusions <= {"technical-review"})
        told, gone, holds = self._ended(journal, profile, read, link, related, targets, [t["name"] for t in transitions])
        operations = [{**describe(r, accepted, normalized), **told.get(r["operation_id"], {})} for r in related]
        facts = derive_facts(
            assessments=normalized.assessments, corrections=normalized.corrections, gaps=normalized.gaps,
            snapshot=Snapshot(pull.get("headRefOid"), pull.get("baseRefOid")),
            correction_operations=correcting,
            unproven_operations=[o["operation_id"] for o in operations if o.get("unresolved", o["objective"] == "unproven")
                                 and OUTCOME not in gone.get(o["operation_id"], ())],
        )
        # A delivery reported for an earlier HEAD does not say this one was delivered.
        unproven = ([report_stages["implementation-report"]] if "implementation-report" in report_stages
                    and not lifecycle.delivered(accepted, pull.get("headRefOid")) else [])
        pull, required, awaiting, checks_detail = self._checks(profile.config, repository, pull)
        closing = {f"{repository}#{n}" for n in numbers - ({pr} | ({linked} if linked else set()))} | (
            {f"{repository}#{linked}"} if units.VERIFIED.get(basis) else set())
        result = reconstruct(
            repository=repository, pr=pr, pull=pull, reports=accepted,
            invalid_envelopes=len(rejected),
            lifecycle=lifecycle.evidential(profile.config, work["lifecycle"], report_stages, normalized),
            report_stages=report_stages, decision_map=decision_map,
            work_unit=identifier,
            required_checks=required, awaiting_approval=awaiting, undecided=work["undecided"],
            unproven_stages=unproven, impact_stages=work.get("held_by_impact", ()),
            pending_operations=len(running), facts=facts, transitions=transitions, waived=waived,
            held=holds,
            # A correction that may be running already holds every transition.
            engaged=engaged(profile.config, transitions, [r for r in running if r["capability"] not in CORRECTING], facts,
                            belongs=lambda r: r["target"] == f"{repository}#{pr}" or r["target"] in closing),
            basis=evaluated_with,
        )
        result["findings"] = facts
        result["work_class"] = {**work, "waived": list(waived)}
        result["cited_evidence"] = [dict(item) for item in normalized.cited]
        result["required_checks"]["detail"] = checks_detail
        result["acp_validation"] = {"status": read.validation.status, "detail": read.validation.detail}
        result["pull_request"] = describe_pull(pull, repository, pr, head_repository(pull, repository))
        result["publications"] = read.published.describe()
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
        if evaluated_with:  # what a shadow plan reads of the journal for this work, to read it again
            result["journal_scope"] = sorted(targets)
        untold = {"checks": checks_detail} if checks_detail else {}
        if paths is None and profile.config.get("variants") is not None:
            untold["classification"] = "the files of the PR are not fully known"
        if read.published.missing:
            untold["publications"] = "; ".join(f"not all {kind} of the PR were read: {why}" for kind, why in read.published.missing.items())
        return result, normalized, untold

    def plan(self, journal: JournalReading, profile: ProjectProfile, target: str, *, declared: Mapping[str, str],
             goal: str | None = None, limits: planning.Limits = planning.Limits(),
             bindings: bool = False, include_qualified: bool = False) -> Mapping[str, Any]:
        """A shadow plan for one PR, over the reading ``next`` would make, compared with its answer.

        Nothing is registered, followed, associated, dispatched or published: the Work Unit
        is not recorded, as ``next`` does, and the journal is a copy. ``declared``: the adapter the domain
        declares for each capability (``planning_binding.declared_of``); the catalog knows those, and only
        ``bindings`` (S-2a) checks what this runtime installed, before anything is read.
        """
        data = planning.enabled(profile.config, planned.OFFERED)  # before anything is read
        repository, pr = self.own_target(profile, target)
        checked = None
        if bindings:
            try:
                checked = planning_binding.check(data, self._declared_transitions(profile), capabilities=set(declared),
                                                 contracts=None, declared=declared, installed=set(self.capabilities),
                                                 **self.binding_registries())
            except planning.PlanningError as exc:
                return {"domain": DOMAIN, "work_unit": None, "profile": profile.name, "pr": f"{repository}#{pr}",
                        **planning.invalid_model(exc, data, goal=goal)}

        def acquired() -> tuple[Reading, dict[str, Any], dict[str, Any], dict[str, str]]:
            read = self.read(profile, pr, repository)
            link = self._link(journal, profile, repository, pr, read.pull)
            return (read, link, *self._state(journal, profile, pr, read, link, evaluated_with=True)[::2])

        read, link, result, untold = acquired()
        first = _fingerprints(read, result)
        scope = {"targets": result.get("journal_scope", ()), "unit": (DOMAIN, link["unit"]),
                 "refs": [units.reference(repository, units.PULL_REQUEST, pr)]}
        rows = planning_basis.journal_rows(journal, targets=scope["targets"], unit=scope["unit"])
        observer = self.execution_observer
        executions = None if observer is None else stateful_observation.observe(journal, rows, observer)
        # Everything once more, after everything was read: each source is current only if it says the same.
        try:
            again = _fingerprints(*acquired()[::2])
        except GitHubError:
            again = {}
        sources = {name: (revision, again.get(name) == revision if name in again else None)
                   for name, revision in first.items()}
        assessed = None
        if observer is not None:
            last = stateful_observation.observe(journal, rows, observer)

            def assessed():
                return stateful_observation.assess(journal, rows, executions, last, unit=link["unit"])
        sources[planned.JOURNAL] = _journal_source(journal, scope)
        shadow = planned.shadow(result, untold, profile.config, capabilities=set(declared), goal=goal, limits=limits,
                                records=rows, sources=sources, executions=assessed, checked=checked,
                                include_qualified=include_qualified)
        if include_qualified:
            shadow["blocking_open_findings"] = list(result["findings"]["blocking_open_findings"])
        return {"domain": DOMAIN, "work_unit": link["unit"], "profile": profile.name, "pr": f"{repository}#{pr}", **shadow}

    def context(self, journal: JournalReading, profile: ProjectProfile, target: str,
                dispatch: str | None = None) -> Mapping[str, Any]:
        """What is known of an issue or a PR, each resource asked for by what is known of it.

        ``next`` is calculated as ``sawe next`` does, over a reading of the journal:
        nothing is followed, recorded or associated here.
        """
        repository, number = self.own_target(profile, target)
        self.github.asked = contexts.Span()
        found = self._targeted(journal, profile, repository, number)
        identifier, pr, read = found["unit"], found["pr"], found["read"]
        sources = {"github": found["github"], "acp_validator": contexts.source(contexts.NOT_CONSULTED, "no PR was read")}
        result = reports = normalized = None
        # Without a PR there is no calculation to withhold, unless GitHub did not say that there is none.
        needed, apart = ["github"] if pr is not None or found["github"]["status"] != contexts.READ else [], []
        if read is not None:
            link = self._link(journal, profile, repository, pr, read.pull)
            identifier = link["unit"]
            result, normalized, untold = self._state(journal, profile, pr, read, link)
            # What the issue says is not part of the calculation; the files of the PR may be, so they always count.
            if "classification" not in untold and (
                    "publications" not in untold or projected.stands_without_publications(result)) and ("checks" not in untold or projected.stands_without_checks(result)):
                apart.append("github")
            if untold:
                sources["github"] = contexts.source(contexts.PARTIAL, "; ".join(filter(
                    None, (sources["github"].get("why"), *untold.values()))))
            sources["acp_validator"], judged = self._judged(read.validation, len(read.accepted) + len(read.rejected))
            needed += ["acp_validator"] if judged else []
            reports = projected.Reports(read.accepted, normalized, Snapshot(read.pull.get("headRefOid"), read.pull.get("baseRefOid")))

        rows = contexts.operations(journal, DOMAIN, (identifier, found["unit"]), also=[
            o["operation_id"] for o in (*result["operations"], *result["settled_operations"])] if result else ())
        orca = contexts.Lookup(OrcaError, silent=lambda exc: isinstance(exc, OrcaUnreachable))
        operations, gaps = [], found["gaps"]
        ended = {o["operation_id"]: {k: o[k] for k in supersession.FIELDS if k in o} for o in (result["operations"] if result else ())}
        for row in rows:
            view = {**projected.operation(contexts.recorded(journal, row), row, reports), **ended.get(row["operation_id"], {})}
            if row["state"] in ACTIVE and row["dispatch_id"]:
                view["observed_now"] = (self._seen(orca, row["dispatch_id"]) if row["executor"] in ("", EXECUTOR)
                                        else {"answer": contexts.NOT_SUPPORTED})
            operations.append(view)
        gaps += projected.operation_gaps(operations, self.runtimes)
        asked = self._asked(journal, orca, dispatch, {row["operation_id"] for row in rows}) if dispatch else {}
        if asked and "operation" not in asked:
            gaps.append(contexts.gap("possible_writer", "dispatch_not_registered_for_this_work", "operation register", dispatch=dispatch))
        resources = self._places(orca, rows, repository, (read.pull if read else {}), found["issue"])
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
            now=projected.now(result, projected.check_addresses(read.pull)) if result else
            {"next": None, "next_kind": "unknown", "why": "no PR is known to deliver this" if pr is None else "the PR was not read"},
            work=self._work(read.pull if read else None, pr, found, result),
            references=contexts.references(journal, DOMAIN, identifier),
            records=records, findings=findings, operations=operations, resources=resources,
            **({"dispatch": asked} if asked else {}),
            **({"unclassified": projected.unclassified(read.published, {
                a["id"] for r in read.accepted for a in r["artifacts"]} | {r["artifact"]["id"] for r in read.rejected})} if read else {}),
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
                found["read"] = self.read(profile, pr, repository)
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
            worker = summarized(self.orca.seen(dispatch), dispatch)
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
        # The branch of a fork, or of nobody knows where, may have the name of another one here.
        if not asked and pull.get("headRefName") and head_repository(pull, repository) == repository:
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

    def _ended(self, journal: Journal, profile: ProjectProfile, read: Reading, link: Mapping[str, Any], records: Sequence[Mapping[str, Any]],
               targets: Iterable[str], transitions: Sequence[str]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, list[str]]]:
        """What the followed operations that ended hold, decided once for each reading: (what is told of each, what each one
        no longer holds because another one superseded it, whose compliance is not accepted, by transition and stage)."""
        resolves = resolved_by_substitute(profile.config)
        followed = [r for r in records if is_followed(r)]
        if not followed:
            return {}, {}, {}
        holds = holding(followed, *self._policy(profile, transitions), CHECKS)
        found = self._superseded(journal, read, link, followed, targets, holds, resolves)
        gone = released(followed, found, holds, resolves)
        return ({r["operation_id"]: supersession.told(r["operation_id"], found, gone) for r in followed}, gone,
                self._held(profile, followed, transitions, gone))

    def _policy(self, profile: ProjectProfile, transitions: Sequence[str]) -> tuple[dict[str, dict[str, list[str]]], list[str]]:
        """What the project accepts of compliance, and the transitions and stages it is asked for."""
        return compliance_rules(profile.config, self._names(profile)), [*transitions, *(profile.config.get("lifecycle") or ())]

    def _held(self, profile: ProjectProfile, records: Sequence[Mapping[str, Any]], transitions: Sequence[str],
              gone: Mapping[str, Sequence[str]] = MappingProxyType({})) -> dict[str, list[str]]:
        """Followed operations whose compliance the project does not accept, by transition and stage, but for what is ``gone``."""
        followed = [r for r in records if is_followed(r)]
        return held(followed, *self._policy(profile, transitions), CHECKS, gone) if followed else {}

    @staticmethod
    def _superseded(journal: Journal, read: Reading, link: Mapping[str, Any], records: Sequence[Mapping[str, Any]],
                    targets: Iterable[str], holds: Mapping[str, Sequence[str]], resolves: Sequence[str]) -> dict[str, dict[str, Any]]:
        """Which of them another one superseded, by what the journal recorded and by the publications of now."""
        repository, pr = read.repository, read.number
        # The issue and the PR are the same work only if what links them is more than a statement.
        linked = {f"{repository}#{link['issue']}", f"{repository}#{pr}"} if link["issue"] and units.VERIFIED.get(link["basis"]) else set()

        def told(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
            asked, other = (json.loads(r["expectation"]) for r in (a, b))
            there, delivered = stands(b, read.accepted, read.published.artifacts, repository, pr,
                                      whole=not read.published.missing)
            worker = json.loads(a["observation"])["worker"]
            return {"same_work": asked["purpose"] == other["purpose"] and (
                        a["target"] == b["target"] or a["unit_id"] == link["unit"] and {a["target"], b["target"]} == linked),
                    "covers": set(asked.get("findings") or ()) <= set(other.get("findings") or ()),
                    "current_then": (json.loads(b["observation"]).get("snapshots") or {}).get("applies_to_current"), "stands": there,
                    "began": asked.get("started_at"), "other_began": other.get("started_at"), "other_delivered": delivered,
                    **({"ended": worker["ended_at"]} if "ended_at" in worker else {})}
        # An operation with a contract is proven only by the call that SAWE itself makes, and the two are not compared yet (D-SE-7).
        return supersession.superseded(records, lambda: journal.settled(targets), told, journal.events, margin=CLOCKS, contracts=False,
                                       holds=holds, resolves=resolves)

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

    # ``reconcile`` decides the same on a copy of the journal, and writes nothing there (S-1b2, D-R4).
    supports_dry_run = True

    def reconcile(self, journal: Journal, *, dry_run: bool = False, operation: str | None = None,
                  revision: int | None = None) -> list[Mapping[str, Any]]:
        """Of every pending operation, or only of ``operation``, at the ``revision`` that was judged (``sawe.mediation``)."""
        return reconcile_operations(journal, self.orca, dry_run=dry_run, operation=operation, revision=revision)

    @staticmethod
    def own_target(profile: ProjectProfile, target: str) -> tuple[str, int]:
        """The repository and the number of a target of this profile. Any other is a ``ValueError``, before anything is read."""
        repository, number = units.parse(target)
        if repository != profile.config.get("repository"):
            raise ValueError(f"target repository {repository} does not match profile {profile.config.get('repository')}")
        return repository, number

    # What this domain adds to what a capability takes (``sawe.capabilities``). A dispatch is not looked up by
    # ``workflow.context@1``: the answer would tell apart one of another profile from one that nobody registered.
    inputs = {
        "workflow.register@1": {"properties": {"finding": {"type": "array", "items": {"type": "string"}}, "head": {"type": "string"},
                                                "base": {"type": "string"}}},
        "workflow.associate@1": {"properties": {"pr": {"type": "integer", "minimum": 1}}, "required": ["pr"], "example": {"pr": 2}},
        "workflow.check@1": {"properties": {"issue": {"type": "integer", "minimum": 1}, **{
            name: {"type": "string"} for name in ("task", "worktree", "agent", "model")}}}}

    @staticmethod
    def hidden(row: Mapping[str, Any]) -> tuple[Any, ...]:
        """What an operation has that only its own profile may be told."""
        execution = json.loads(row["expectation"] or "{}").get("execution") or {}
        worktree = execution.get("worktree")
        return (worktree, worktree and f"id:{worktree}", execution.get("task"), execution.get("run"))  # and as ``record`` shows it

    # What a record asked for by name is judged by (``sawe.mediation.Mediated``).
    record_machine = FOLLOW
    reasons = REASONS  # the ``why`` that may be told by name

    def record_facts(self, journal: Journal, profile: ProjectProfile, record: Mapping[str, Any], event: str) -> dict[str, Any]:
        return self.followed_by(journal, record["operation_id"], record["state"], event)[0]

    def followed_by(self, journal: Journal, operation: str, state: str, event: str | None = None,
                    ) -> tuple[dict[str, Any], str | None, dict[str, Any] | None]:
        """The facts of ``dev.follow`` about an operation in ``state``, with what was read to say them: what is told of its
        worker, None if it was not asked, and of its publication. What is not known is None.

        For one ``event``, only what may change its answer is read. Without one, what ``step`` tells is read too."""
        if event == "associate":
            return {}, None, None
        record = journal.get(operation)
        expected = json.loads(record["expectation"] or "{}") if record else {}
        owes = bool(record and expected.get("writes") is False and expected.get("contract") and all(
            c["unsent"] is not None for c in journal.calls(operation)))
        facts: dict[str, Any] = {"owes_publication": owes}
        if not owes or state not in (("submitted", "worker_completed") if event is None else ("submitted",)):
            return facts, None, None
        worker = self._worker_told(record, expected)
        told_of = self._publication(expected) if worker == "succeeded" and event != "reconcile" else None
        return ({**facts, "worker": None if worker == "unknown" else worker,
                 "still_applies": None if told_of is None else told_of["possible"]}, worker, told_of)

    def _worker_told(self, record: Mapping[str, Any], expected: Mapping[str, Any]) -> str:
        """What Orca says now of the worker of this very execution, read only: running, how it ended, or unknown (D-G3-1)."""
        dispatch_id = record.get("dispatch_id")
        if not dispatch_id:
            return "unknown"
        try:
            worker = self.worker(dispatch_id)
        except OrcaError:
            return "unknown"
        if not same_execution(worker, expected.get("execution") or {}):
            return "unknown"
        if worker["liveness"] in ("live", "running"):
            return "running"
        return worker["state"] if worker["liveness"] == "exited" and worker["state"] in ENDED else "unknown"

    def _publication(self, expected: Mapping[str, Any]) -> dict[str, Any]:
        """Whether the report of a review that ended well may still be published, as far as can be told without it (A-05).

        ``possible`` is None if the PR could not be read. ``authorization`` is only what the dispatch recorded of its own:
        another, exact one may be given, so one that expired makes nothing impossible. What publishing asks for is still
        checked when it is published."""
        binding, reasons = expected["contract"]["binding"], []
        try:
            possible = publishing.of_revisions(self._pull(binding["repository"], binding["pr"]), binding["snapshot"])
        except GitHubError:
            possible = None
        if possible is not True:
            reasons.append("GITHUB_UNAVAILABLE" if possible is None else "SNAPSHOT_CHANGED")
        grant = {"approved": True, "expires_at": (expected.get("authority") or {}).get("expires_at")}
        given = "in_time" if valid_at(grant, time.time()) else "expired" if valid_at(grant, float("-inf")) else "unknown"
        if given == "expired":
            reasons.append("AUTHORIZATION_EXPIRED")
        return {"possible": possible, "reasons": reasons, "authorization": given}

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
            self.reach().close()  # as a publication would, and nothing is sent
            checks.append({"check": "github-tls", "ok": True})
        except Exception as exc:  # said by its kind alone
            checks.append({"check": "github-tls", "ok": False, "detail": review_transport.unreachable(exc)})
        try:
            summary = self.orca.inventory().summary()
            checks.append({"check": "orca-workers", "ok": summary["complete"], "count": summary["total"],
                           **{k: summary[k] for k in ("pages", "unverifiable", "non_occupying", "detail") if k in summary}})
        except OrcaError as exc:
            checks.append({"check": "orca-workers", "ok": False, "detail": str(exc)})
        return checks
