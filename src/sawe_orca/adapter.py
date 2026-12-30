"""Orca capability adapter.

Observes facts through the Orca and GitHub CLI adapters, then executes at most
one durable dispatch per semantic unit. No application-specific rules: the
authorization policy lives in the external domain definition.
"""
from __future__ import annotations

import copy
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

from sawe import coordination
from sawe.authorization import AuthorizationError, check_binding, check_scoped_binding, valid_at
from sawe.coordination import Problem, kept
from sawe.effective import check_configuration
from sawe.engine import Action, Capability
from sawe.journal import Journal, JournalError
from sawe.work_unit import ResourceRef
from sawe_dev import DOMAIN, effects as contracted_effects, units
from sawe_dev.operations import moment
from sawe_dev.operations import purpose as purpose_of

from . import permissions, preflight
from .github import GitHub, GitHubError
from .orca import Orca, OrcaError, OrcaScope, shown_text
from .reconciliation import reconcile_operations as reconciled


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


def precall_of(inventory: Any) -> dict[str, Any]:
    """Every dispatch of a complete inventory, active or not, as an attempt records it before its call (S-1b3)."""
    return {"executor": EXECUTOR, "dispatch_ids": sorted({w["dispatchId"] for w in inventory.workers}), "complete": True}


def _unread(what: str, exc: Exception) -> Problem:
    """What could not be read right before the start: what it says is shown, and only its kind is recorded (R124-14)."""
    return Problem(f"{what}: {shown_text(str(exc))}", f"{what}: {kept(exc)}")


class OrcaDomain:
    def __init__(self, config, journal: Journal, orca: Orca | None = None,
                 github: GitHub | None = None, worker_limit: int = 8, profile: str | None = None,
                 model_readers: Mapping[str, Any] | None = None, still: Any = None):
        self.cfg, self.journal = config, journal
        self._still = still or (lambda: None)  # why the grant is no longer good, besides its time
        self.model_readers, self.notes = model_readers or {}, []
        self.orca, self.github = orca or Orca(), github or GitHub()
        self.worker_limit, self.profile = worker_limit, profile
        self.target = f'{config["repository"]}#{config["issue"]}'

    SUPPORTED = {"dispatch_developer"}

    def capability(self, name: str) -> Capability:
        if name not in self.SUPPORTED:
            raise ValueError(f"unsupported capability: {name}")
        return Capability(self.observe, self.execute, lambda: self.notes)

    def _model(self) -> preflight.Checked:
        directory = None
        if self.cfg["agent"] in self.model_readers:
            try:
                directory = self.orca.worktree(self.cfg["worktree"])["directory"]
            except OrcaError:
                pass  # nothing is started in a worktree that is not identified
        return preflight.model(self.model_readers, self.cfg["agent"], self.cfg["model"], directory)

    def observe(self, action: Action) -> dict:
        cfg, self.notes = self.cfg, []
        facts = {"authorized": False, "issue_open": False, "orca_available": False,
                 "unused": False, "capacity_available": False, "no_duplicate": False,
                 "budget_attested": False, "profile_attested": False, "prerequisites_attested": False,
                 # False only of what was seen, and then they say why. Not asked yet, or not known, is no reason.
                 "inventory_of_all_runs": True, "terminal_of_run": True, "model_listed": True}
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
        except OrcaError as exc:
            facts["inventory_of_all_runs"] = not isinstance(exc, OrcaScope)
            return facts
        terminal, model = preflight.terminal(self.orca, cfg["task_id"]), self._model()
        facts["terminal_of_run"], facts["model_listed"] = terminal.refusal is None, model.refusal is None
        self.notes = preflight.told("observation", terminal, model)
        if changed := self._still():
            self.notes.append({"stage": "observation", "text": changed})
        expires = datetime.fromisoformat(cfg["expires_at"])
        facts["authorized"] = (cfg.get("approved") is True and action.target == self.target
                               and datetime.now(timezone.utc) < expires and changed is None)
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
        # Also for a policy that does not know these facts (B-02, B-07). They come first, because they may take a minute:
        # everything else is read after them, and whether the authorization expired once more in ``start`` (R124-03).
        terminal, model = preflight.terminal(self.orca, self.cfg["task_id"]), self._model()
        self.notes = preflight.told("start", terminal, model)
        problems = [why for why in (terminal.refusal, model.refusal) if why is not None]
        if self.cfg.get("approved") is not True:
            problems.append("not approved")
        if action.target != self.target:
            problems.append(f"target mismatch: {action.target} != {self.target}")
        if action.name not in self.SUPPORTED:
            problems.append(f"unsupported capability: {action.name}")
        try:
            if self.github.issue(self.cfg["repository"], self.cfg["issue"]).get("state") != "OPEN":
                problems.append("issue not open")
        except GitHubError as exc:
            problems.append(_unread("github unavailable", exc))
        try:
            inventory = self.orca.inventory()
            active = len(inventory.active)
            if active >= self.worker_limit:
                problems.append(f"capacity exhausted ({active}/{self.worker_limit})")
            elif inventory.incomplete:
                problems.append(Problem(f"capacity not proven: {shown_text(inventory.incomplete)}", "capacity not proven"))
        except OrcaError as exc:
            problems.append(_unread("orca unavailable", exc))
        try:
            if self._worktree() != resource:
                problems.append(f"{self.cfg['worktree']} is no longer the reserved worktree")
        except OrcaError as exc:
            problems.append(_unread("worktree not identified", exc))
        if datetime.now(timezone.utc) >= datetime.fromisoformat(self.cfg["expires_at"]):
            problems.append("authorization expired")
        if why := self._still():
            problems.append(why)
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
        precall = precall_of(inventory)
        try:  # without knowing which one it is, nobody can say that it is free
            resource = self._worktree()
        except OrcaError as exc:
            raise JournalError(f"worktree not identified: {exc}") from None
        unit = units.observe(self.journal, cfg["repository"], issue=cfg["issue"], profile=self.profile)
        with preflight.explained(self.orca, self.journal, precall["dispatch_ids"], cfg["task_id"]):
            return coordination.submit(
                self.journal, key=operation_key(cfg, action.name, action.parameters),
                capability=action.name, target=action.target, parameters=action.parameters,
                recheck=lambda: self._recheck(action, resource),
                start=lambda _: preflight.start(
                    self.orca, lambda: datetime.now(timezone.utc) < datetime.fromisoformat(cfg["expires_at"]),
                    unchanged=lambda: not self._still(), task=cfg["task_id"], worktree=cfg["worktree"], agent=cfg["agent"], model=cfg["model"]),
                identify=lambda receipt: receipt.get("dispatchId"),
                profile=self.profile, resource=resource, executor=EXECUTOR,
                expectation={"execution": {"task": cfg["task_id"], "worktree": cfg["worktree"]},
                             **({"authority": {"configuration": cfg["configuration"]}} if "configuration" in cfg else {})},
                unit=(DOMAIN, unit["unit_id"]), authority_id=cfg.get("authority_id"),
                capacity_limit=self.worker_limit, observed_dispatch_ids=observed, precall=precall)

    def reconcile(self) -> list[dict]:
        return reconcile_operations(self.journal, self.orca)



# A dispatch that says what it is for (TD1): the purposes each capability may be dispatched for.
PURPOSES = {"dispatch_developer": frozenset({"implementation", "correction"}),
            "dispatch_reviewer": frozenset({"technical_review"}),
            "dispatch_architect": frozenset({"architectural_review", "reassessment"})}
# What an authorization of one is given for, and what it may not set by itself.
PURPOSED_MATERIAL = ("repository", "issue", "pr", "purpose", "task_id", "worktree", "agent", "model", "head", "base",
                     "findings", "supersedes")
PURPOSED_OPERATIONAL = (*PURPOSED_MATERIAL, "worker_limit")
# The facts each one is decided on. A developer's are the ones it always had: the policy of a dispatch is the same.
# A reviewer and an architect are dispatched on the same facts: each of a PR at frozen revisions, with its contract.
# They may also be authorized by one grant scoped to the PR at its revisions (V08-R1, #68): ``authorized_scoped``, a
# fact of its own, which a developer never has. ``inventory_of_all_runs`` only says why Orca could not be used: it is
# false when it listed the workers of one Run alone, and ``orca_available`` is then false too. ``permissions_applied`` is
# false when the purpose has a permission set and the worktree was seen without it (C-06, #107). ``terminal_of_run`` and
# ``model_listed`` are false when Orca, or the agent, was seen to say so before anything was started (#116).
_REVIEW_FACTS = ("authorized", "pr_open", "snapshot_current", "contract_supported", "orca_available", "unused",
                 "capacity_available", "no_duplicate", "budget_attested", "profile_attested", "prerequisites_attested",
                 "authorized_scoped", "inventory_of_all_runs", "permissions_applied", "terminal_of_run", "model_listed")
# Who may be authorized by a scoped grant, and in what states a dispatch may be superseded by another (V08-R2, #68).
SCOPED = ("dispatch_reviewer", "dispatch_architect")
_SUPERSEDABLE = ("failed", "not_committed", "abandoned")
_OPERATION = re.compile(r"op_[A-Za-z0-9_-]+")
FACTS = {"dispatch_developer": ("authorized", "issue_open", "orca_available", "unused", "capacity_available",
                                "no_duplicate", "budget_attested", "profile_attested", "prerequisites_attested",
                                "inventory_of_all_runs", "permissions_applied", "terminal_of_run", "model_listed"),
         "dispatch_reviewer": _REVIEW_FACTS,
         "dispatch_architect": _REVIEW_FACTS}
_SHA = re.compile(r"[0-9a-f]{40}")
_ON = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]{0,18})")


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def purposes_refusal(authorization: Mapping[str, Any], purpose: Any) -> str | None:
    """Why a scoped grant is not for ``purpose`` (B-01, #106); None if it is, or if it names no purposes at all.

    ``purposes`` that are there and are no list of names, or name nothing, are for no purpose: never for every one.
    """
    if "purposes" not in authorization:
        return None
    purposes = authorization["purposes"]
    if not (isinstance(purposes, list) and purposes and all(_text(p) for p in purposes)):
        return "purposes must be a list of one or more purposes"
    return None if purpose in purposes else f"{purpose} is not in purposes"


def permissions_refusal(authorization: Mapping[str, Any], ref: Mapping[str, Any]) -> str | None:
    """Why a scoped grant is not for the permission set of its dispatch (C-02, #107); None if it is."""
    named = authorization.get("permissions")
    if not isinstance(named, list) or dict(ref) not in named:
        return f"the permission set {ref['name']}, as the profile has it, is not in permissions"
    return None


def _part(found: Any, name: str) -> Mapping[str, Any]:
    part = found.get(name) if isinstance(found, Mapping) else None
    return part if isinstance(part, Mapping) else {}


def launched(receipt: Mapping[str, Any]) -> tuple[str | None, str | None, str | None, Any]:
    """(run, agent, model, when) as the receipt of a start tells them, and nothing more.

    Two runs that disagree, or none, are no run. What was launched is only what Orca says it launched: what was asked
    is never taken for it. It may say it in the options of the start or, as ``worker-start --full`` does, at the root;
    where both say it and disagree, nothing is said of it.
    """
    runs = [receipt.get("runId"), _part(receipt, "dispatch").get("runId")]
    told = [r for r in runs if r is not None]
    run = told[0] if told and all(_text(r) and r == told[0] for r in told) else None
    options = receipt.get("startOptions") if isinstance(receipt.get("startOptions"), Mapping) else _part(
        _part(receipt, "worker"), "startOptions")
    said = [e for e in (_part(_part(options, "launch"), "effective"), _part(_part(receipt, "launch"), "effective")) if e]

    def one(key: str) -> str | None:
        values = [e.get(key) for e in said if e.get(key) is not None]  # as of the runs: two that disagree are none
        return values[0] if values and all(_text(v) and v == values[0] for v in values) else None
    when = receipt.get("dispatchedAt") if receipt.get("dispatchedAt") is not None else _part(receipt, "dispatch").get("dispatchedAt")
    return run, one("agent"), one("model"), when


def bound_expectation(preliminary: Mapping[str, Any], *, run: Any, agent: Any, model: Any, started_at: float,
                      dispatch: str, contract: Mapping[str, Any] | None) -> dict[str, Any]:
    """The expectation of one execution: the one recorded at the reservation, bound to what Orca said it launched.

    Pure, and the one place it is made (D-S1b3-5): from the receipt of a start, and from the record of a dispatch
    whose receipt is recovered (S-1b3). Nothing read of the PR now enters it.
    """
    expectation = copy.deepcopy(dict(preliminary))
    expectation["started_at"] = started_at
    expectation["execution"].update(run=run, dispatch=dispatch)
    expectation["execution"]["runtime"]["launched"] = agent
    expectation["execution"]["model"]["launched"] = model
    if contract is not None:
        expectation["contract"] = contract
    return expectation


class PurposedDispatch:
    """One dispatch of a developer, a reviewer or an architect with the purpose it is for, on one repository.

    A reviewer and an architect write nothing: they hold no worktree, and are dispatched only on an open PR at the
    revisions they were authorized for, with the contract of their purpose.

    What it has to achieve is recorded when it is reserved, and bound to its execution with its receipt, in the same
    transaction: it is followed as one registered from outside is. Looking at it writes nothing; only ``execute``
    records the Work Unit and the reservation.
    """

    def __init__(self, name: str, profile: Any, authorization: Mapping[str, Any], parameters: Mapping[str, Any],
                 journal: Journal, *, runtime: Any, repository: str, worker_limit: int):
        if name not in PURPOSES:
            raise ValueError(f"unsupported capability: {name}")
        given = dict(parameters)
        if "issue" in given and "pr" in given:
            raise ValueError("ambiguous target: both an issue and a pr")
        purpose = given.get("purpose")
        if not isinstance(purpose, str) or purpose not in PURPOSES[name]:
            raise ValueError(f"{name} is not dispatched for purpose {purpose!r}")
        spec = purpose_of(profile.config, purpose)
        if spec["capability"] != name:
            raise ValueError(f"purpose {purpose} is of {spec['capability']}, not of {name}")
        if spec["writes"] != (name == "dispatch_developer"):
            raise ValueError(f"purpose {purpose}: a developer writes, and a reviewer or an architect does not")
        configured = profile.config.get("repository")
        if not isinstance(configured, str) or configured.casefold() != str(repository).casefold():
            raise ValueError(f"profile {profile.name} is not of {repository}")
        for key in ("task_id", "worktree", "agent", "model"):
            if not isinstance(given.get(key), str) or not given[key] or given[key].startswith("-"):
                raise ValueError(f"invalid {key}")
        if not given["task_id"].startswith("task_") or not given["worktree"].startswith(("id:", "identity:")):
            raise ValueError("require an existing task and an exact worktree")
        findings = given.get("findings", [])
        if not isinstance(findings, list) or not all(isinstance(f, str) and f for f in findings):
            raise ValueError("findings must be finding keys")
        if (purpose == "correction") != bool(findings):
            raise ValueError("a correction needs the findings it has to address, and nothing else names any")
        head, base = given.get("head"), given.get("base")
        if (head is None) != (base is None) or not all(v is None or (isinstance(v, str) and _SHA.fullmatch(v))
                                                       for v in (head, base)):
            raise ValueError("--head and --base go together, as full commit SHAs")
        self.name, self.profile, self.authorization, self.journal = name, profile, dict(authorization), journal
        self.runtime, self.orca, self.github, self.worker_limit = runtime, runtime.orca, runtime.github, worker_limit
        self.spec, self.repository, self.given, self.findings = spec, configured, given, sorted(set(findings))
        self.frozen = {"head": head, "base": base} if head else None
        supersedes = given.get("supersedes")
        if supersedes is not None and not (isinstance(supersedes, str) and _OPERATION.fullmatch(supersedes)):
            raise ValueError("invalid supersedes")
        self.supersedes = supersedes
        # The set of this purpose, if the agent has an adapter for it; if it has none, what has to be said of it (C-04).
        self.permissions, self.uncovered = permissions.of(profile.config, purpose, given["agent"])
        self.model_readers, self.notes = runtime.model_readers, []

    def capability(self) -> Capability:
        return Capability(self.observe, self.execute, lambda: self.notes)

    # --- what it is about -----------------------------------------------------------------

    def _number(self, target: str) -> int | None:
        found = _ON.fullmatch(str(target))
        return int(found[2]) if found and found[1].casefold() == self.repository.casefold() else None

    def _seen(self, number: int) -> tuple[str, bool, dict[str, Any] | None, Any]:
        """(issue or pr, whether it is open, its revisions, the reading of the PR), as GitHub says now."""
        if self.github.is_pull_request(self.repository, number):
            read = self.runtime.read(self.profile, number, self.repository)
            return ("pr", read.pull.get("state") == "OPEN",
                    {"head": read.pull.get("headRefOid"), "base": read.pull.get("baseRefOid")}, read)
        return "issue", self.github.issue(self.repository, number).get("state") == "OPEN", None, None

    def _admissible(self, kind: str) -> bool:
        """A review and a correction are of a PR at revisions frozen for them; an implementation may start from an issue."""
        if kind == "pr":
            return self.frozen is not None
        return self.spec["purpose"] == "implementation" and self.frozen is None

    def _base_asked(self, kind: str) -> dict[str, Any]:
        return {"purpose": self.spec["purpose"], **({**self.frozen, "findings": self.findings} if kind == "pr" else {})}

    def _key(self, kind: str, target: str) -> str:
        """The same work has the same key (TD4): who executes it, and with what, is no other work; another HEAD is.

        A dispatch that explicitly supersedes another (V08-R2) is a new attempt of that work, with a key of its own.
        """
        asked = {**self._base_asked(kind), **({"supersedes": self.supersedes} if self.supersedes is not None else {})}
        return coordination.operation_key(self.name, target, asked)

    def _material(self, kind: str, number: int) -> dict[str, Any]:
        return {"repository": self.repository, kind: number, "purpose": self.spec["purpose"],
                **{k: self.given[k] for k in ("task_id", "worktree", "agent", "model")},
                **(self.frozen if kind == "pr" else {}),
                **({"findings": self.findings} if self.spec["purpose"] == "correction" else {}),
                **({"supersedes": self.supersedes} if self.supersedes is not None else {}),
                **({"permissions": self.permissions["ref"]} if self.permissions is not None else {})}

    def _valid(self) -> tuple[bool, str | None]:
        if not valid_at(self.authorization, time.time()):
            return False, "authorization not approved, expired, or without a date and timezone"
        if not _text(self.authorization.get("authority_id")):
            return False, "authorization without an authority_id"
        return True, None

    def _unchanged(self) -> bool:
        """Whether the configuration is still the one of the grant, asked right before the worker is started."""
        try:
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError:
            return False
        return True

    def _authorized_exact(self, kind: str, number: int, target: str) -> tuple[bool, str | None]:
        try:
            check_binding(self.authorization, profile=self.profile.name, target=target, capability=self.name,
                          material=self._material(kind, number), operational=PURPOSED_OPERATIONAL)
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError as exc:
            return False, str(exc)
        return self._valid()

    def _authorized_scoped(self, kind: str, number: int, target: str) -> tuple[bool, str | None]:
        """One grant for a PR at its revisions (V08-R1): a reviewer or an architect, with the agents and models it names."""
        if self.name not in SCOPED or kind != "pr" or self.frozen is None:
            return False, "a scoped authorization is only of a reviewer or an architect on a PR at its revisions"
        try:
            check_scoped_binding(self.authorization, profile=self.profile.name, target=target, capability=self.name,
                                 scope={"repository": self.repository, "pr": number, "head": self.frozen["head"],
                                        "base": self.frozen["base"]},
                                 operational=PURPOSED_OPERATIONAL)
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError as exc:
            return False, str(exc)
        valid, why = self._valid()
        if not valid:
            return False, why
        for field, given in (("allowed_agents", self.given["agent"]), ("allowed_models", self.given["model"])):
            allowed = self.authorization.get(field)
            if not (isinstance(allowed, list) and allowed and all(_text(a) for a in allowed)):
                return False, f"a scoped authorization names its {field}"
            if given not in allowed:
                return False, f"{given} is not in {field}"
        why = purposes_refusal(self.authorization, self.spec["purpose"])
        if why is None and self.permissions is not None:
            why = permissions_refusal(self.authorization, self.permissions["ref"])
        return why is None, why

    def _authorized(self, kind: str, number: int, target: str) -> tuple[bool, str | None, str | None]:
        """(authorized, why not, how): an exact grant, or for a reviewer or an architect one scoped to the PR."""
        exact, why = self._authorized_exact(kind, number, target)
        if exact:
            return True, None, "exact"
        if self.name in SCOPED:
            scoped, why_scoped = self._authorized_scoped(kind, number, target)
            if scoped:
                return True, None, "scoped"
            return False, f"{why}; scoped: {why_scoped}", None
        return False, why, None

    def _same_base_work(self, row: Mapping[str, Any], kind: str, number: int, target: str) -> bool:
        """The same work as this dispatch, whatever superseded what: capability, target, profile, purpose, revisions."""
        if (row.get("capability"), row.get("target"), row.get("profile")) != (self.name, target, self.profile.name):
            return False
        try:
            exp = json.loads(row.get("expectation") or "{}")
        except ValueError:
            return False
        if not isinstance(exp, Mapping) or exp.get("purpose") != self.spec["purpose"]:
            return False
        if kind == "pr":
            snapshot = exp.get("snapshot") if isinstance(exp.get("snapshot"), Mapping) else {}
            return (exp.get("pr") == number and snapshot.get("head") == self.frozen["head"]
                    and snapshot.get("base") == self.frozen["base"]
                    and sorted(set(exp.get("findings") or ())) == self.findings)
        return exp.get("pr") is None and exp.get("issue") == number

    def _supersedes_state(self, kind: str, number: int, target: str) -> tuple[bool, str | None]:
        """Whether this dispatch may supersede the one it names: the same work, which failed, was not committed or
        was given up, and no other attempt of that work may still act or already did."""
        prev = self.journal.get(self.supersedes)
        if prev is None or not self._same_base_work(prev, kind, number, target):
            return False, f"{self.supersedes} is not an operation of the same work"
        if prev["state"] not in _SUPERSEDABLE:
            return False, f"{self.supersedes} is {prev['state']}: only one that failed, was not committed or was abandoned is superseded"
        own = self._key(kind, target)  # this very dispatch, once reserved, is no other attempt
        others = [r for r in [*self.journal.pending(), *self.journal.settled([target])]
                  if r.get("operation_key") != own and self._same_base_work(r, kind, number, target)
                  and r["state"] not in _SUPERSEDABLE]
        if others:
            return False, f"another attempt of the same work is {others[0]['state']}: {others[0]['operation_id']}"
        return True, None

    def _findings(self, number: int, read: Any) -> set[str]:
        """The findings stated on the PR, as ``next`` lists them; computed, never recorded."""
        link = self.runtime._link(self.journal, self.profile, self.repository, number, read.pull)
        return {item["key"] for item in self.runtime._state(self.journal, self.profile, number, read, link)[0]["findings"]["items"]}

    def _contract(self, kind: str, number: int | None, target: str, *, key: str, unit: str, execution: str) -> dict[str, Any] | None:
        """The contract the profile asks of this purpose, if any; ``ValueError`` if it asks for one that cannot be made."""
        if not contracted_effects.contracted(self.profile.config, self.spec):
            return None
        made = contracted_effects.contract(
            self.spec["purpose"], work_unit=unit, target=target, profile=self.profile.name, repository=self.repository,
            pr=number if kind == "pr" else None, snapshot=self.frozen or {}, operation=key, execution=execution)
        problem = contracted_effects.unsupported(made)
        if problem:
            raise ValueError(f"the contract of {self.spec['purpose']} is not supported: {problem}")
        return made

    # --- the capability ---------------------------------------------------------------------

    def observe(self, action: Action) -> dict:
        """Facts for the policy. It reads, and writes nothing: not the journal, not a Work Unit."""
        facts, self.notes = dict.fromkeys(FACTS[self.name], False), []
        # False only of what was seen: an answer of one Run, a worktree without its set. Not asked yet, it is no reason.
        facts.update(dict.fromkeys(("inventory_of_all_runs", "permissions_applied", "terminal_of_run", "model_listed"), True))
        number = self._number(action.target)
        if number is None:
            return facts
        try:
            kind, open_, current, read = self._seen(number)
            admissible = self._admissible(kind)
            if admissible and self.spec["purpose"] == "correction":
                admissible = set(self.findings) <= self._findings(number, read)
        except GitHubError:
            return facts
        at_frozen = kind == "issue" or current == self.frozen
        facts["authorized"] = admissible and self._authorized_exact(kind, number, action.target)[0]
        if self.name in SCOPED:
            facts["authorized_scoped"] = admissible and self._authorized_scoped(kind, number, action.target)[0]
        try:
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError as exc:
            self.notes.append({"stage": "observation", "text": str(exc)})
        if self.name == "dispatch_developer":
            facts["issue_open"] = open_ and at_frozen
        else:
            facts["pr_open"], facts["snapshot_current"] = kind == "pr" and open_, kind == "pr" and at_frozen
            try:
                if not contracted_effects.contracted(self.profile.config, self.spec):
                    self.notes.append({"stage": "observation", "text":
                                       f"the profile does not ask for the contract of {self.spec['purpose']}: add it to operations.contracts"})
                facts["contract_supported"] = kind == "pr" and admissible and self._contract(
                    kind, number, action.target, key=self._key(kind, action.target), unit="unit",
                    execution=f"{EXECUTOR}:dispatch") is not None
            except ValueError:
                facts["contract_supported"] = False
        if kind == "issue" or self.frozen is not None:  # a PR without its revisions has no key: it is no dispatch
            if self.supersedes is None:
                existing = self.journal.by_key(self._key(kind, action.target))
                facts["unused"] = existing is None
                facts["no_duplicate"] = existing is None or existing["state"] in _SUPERSEDABLE
            elif self._supersedes_state(kind, number, action.target)[0]:
                existing = self.journal.by_key(self._key(kind, action.target))
                facts["unused"] = facts["no_duplicate"] = existing is None
        facts["budget_attested"] = self.authorization.get("single_launch_within_global_limit") is True
        facts["profile_attested"] = self.authorization.get("model_and_account_verified") is True
        facts["prerequisites_attested"] = self.authorization.get("dependencies_and_exclusive_worktree_verified") is True
        try:
            inventory = self.orca.inventory()
            facts["orca_available"] = True
            observed = tuple(w["dispatchId"] for w in inventory.active)
            facts["capacity_available"] = (inventory.incomplete is None and
                                           self.journal.occupied_slots(observed, EXECUTOR) < self.worker_limit)
        except OrcaError as exc:
            facts["inventory_of_all_runs"] = not isinstance(exc, OrcaScope)
        if facts["orca_available"]:
            terminal = preflight.terminal(self.orca, self.given["task_id"])
            facts["terminal_of_run"] = terminal.refusal is None
            self.notes += preflight.told("observation", terminal)
        directory = None
        if self.permissions is not None or self.given["agent"] in self.model_readers:
            try:
                worktree = self.orca.worktree_info(self.given["worktree"])
                facts["permissions_applied"], directory = self._not_applied(worktree) is None, worktree["directory"]
            except OrcaError:
                pass  # not seen: ``execute`` starts nothing in a worktree that is not identified
        model = self._model(directory)
        facts["model_listed"] = model.refusal is None
        self.notes += preflight.told("observation", model)
        return facts

    def _model(self, directory: str | None) -> preflight.Checked:
        return preflight.model(self.model_readers, self.given["agent"], self.given["model"], directory)

    def _not_applied(self, worktree: Mapping[str, str]) -> str | None:
        """Why the agent would not find its permission set in this worktree; None if it would, or if it has none."""
        if self.permissions is None:
            return None
        return permissions.difference(self.permissions, worktree["directory"], self.given["agent"], Path(self.journal.path).parent)

    def _recheck(self, action: Action, kind: str, number: int, worktree: Mapping[str, str]) -> list[str]:
        """Critical preconditions, again, immediately before the worker is started."""
        # First what may take a minute, also for a policy that does not know these facts (B-02, B-07). Everything else is
        # read after it, and whether the authorization expired once more in ``start`` (R124-03).
        terminal, model = preflight.terminal(self.orca, self.given["task_id"]), self._model(worktree["directory"])
        self.notes = preflight.told("start", terminal, model)
        problems = [why for why in (terminal.refusal, model.refusal) if why is not None]
        if action.name != self.name or action.name not in PURPOSES:
            problems.append(f"unsupported capability: {action.name}")
        if self._number(action.target) != number:
            problems.append(f"target mismatch: {action.target}")
        if self.supersedes is not None:
            superseding, why = self._supersedes_state(kind, number, action.target)
            if not superseding:
                problems.append(f"not superseding: {why}")
        try:
            now_kind, open_, current, _ = self._seen(number)
            if now_kind != kind or not open_:
                problems.append(f"{kind} not open")
            elif kind == "pr" and current != self.frozen:
                problems.append("the PR is no longer at the revisions it was authorized for")
        except GitHubError as exc:
            problems.append(_unread("github unavailable", exc))
        try:
            inventory = self.orca.inventory()
            active = len(inventory.active)
            if active >= self.worker_limit:
                problems.append(f"capacity exhausted ({active}/{self.worker_limit})")
            elif inventory.incomplete:
                problems.append(Problem(f"capacity not proven: {shown_text(inventory.incomplete)}", "capacity not proven"))
        except OrcaError as exc:
            problems.append(_unread("orca unavailable", exc))
        try:
            if self.orca.worktree_info(self.given["worktree"]) != dict(worktree):
                problems.append(f"{self.given['worktree']} is no longer the worktree it was reserved with")
        except OrcaError as exc:
            problems.append(_unread("worktree not identified", exc))
        if why := self._not_applied(worktree):  # also for a policy that does not know the fact (C-07)
            problems.append(Problem(f"permissions not applied: {shown_text(why)}", "permissions not applied"))
        authorized, why, _ = self._authorized(kind, number, action.target)
        if not authorized:
            problems.append(f"not authorized: {why}")
        return problems

    def execute(self, action: Action) -> dict:
        number = self._number(action.target)
        if number is None:
            raise JournalError(f"{action.target} is not of {self.repository}")
        try:
            kind = self._seen(number)[0]
        except GitHubError as exc:
            raise JournalError(f"github unavailable: {exc}") from None
        if not self._admissible(kind):
            raise JournalError(f"{self.spec['purpose']} is not dispatched on this {kind}")
        if self.supersedes is not None:
            superseding, why = self._supersedes_state(kind, number, action.target)
            if not superseding:
                raise JournalError(f"not superseding: {why}")
        mode = self._authorized(kind, number, action.target)[2]
        try:
            inventory = self.orca.inventory()
        except OrcaError as exc:
            raise JournalError(f"orca inventory unavailable: {exc}") from None
        if inventory.incomplete:
            raise JournalError(f"orca inventory incomplete: {inventory.incomplete}")
        observed = tuple(w["dispatchId"] for w in inventory.active)
        precall = precall_of(inventory)
        try:  # a reviewer holds no worktree, and still has to be launched in the one that was verified
            worktree = self.orca.worktree_info(self.given["worktree"])
        except OrcaError as exc:
            raise JournalError(f"worktree not identified: {exc}") from None
        key = self._key(kind, action.target)
        try:  # before anything is recorded: a contract asked for and not supported is no dispatch
            contracted = self._contract(kind, number, action.target, key=key, unit="unit",
                                        execution=f"{EXECUTOR}:dispatch") is not None
        except ValueError as exc:
            raise JournalError(str(exc)) from None
        if kind == "pr":
            result = self.runtime.next(self.journal, self.profile, number, repository=self.repository)
            unit_id, pr = result["work_unit"], number
            issue = (units.record(self.journal, unit_id) or {}).get("issue")
            unknown = sorted(set(self.findings) - {i["key"] for i in result["findings"]["items"]})
            if unknown:
                raise JournalError(f"findings not stated in {action.target}: {', '.join(unknown)}")
            snapshot = {**self.frozen, "source": "observed"}
        else:
            unit_id = units.observe(self.journal, self.repository, issue=number, profile=self.profile.name)["unit_id"]
            issue, pr, snapshot = number, None, {"head": None, "base": None, "source": "no_pull_request"}
        given, reserved = self.given, time.time()
        preliminary = {
            **self.spec, "work_unit": unit_id, "issue": issue, "pr": pr, "snapshot": snapshot, "findings": self.findings,
            "started_at": None,
            "execution": {"run": None, "task": given["task_id"], "dispatch": None, "host": worktree["host"],
                          "worktree": worktree["id"], "runtime": {"requested": given["agent"], "launched": None},
                          "model": {"requested": given["model"], "launched": None}},
            "configuration": {"at": reserved, "running": False, "permissions": {}},
            "authority": {"status": "covered", "id": self.authorization.get("authority_id"),
                          "expires_at": self.authorization.get("expires_at"), "bound_to": kind,
                          **({"grant_mode": "scoped"} if mode == "scoped" else {}),
                          **({"configuration": self.authorization["configuration"]} if "configuration" in self.authorization else {})}}
        if self.supersedes is not None:
            preliminary["supersedes"] = self.supersedes
        if self.permissions is not None or self.uncovered is not None:
            # As it was authorized: the hook answers from here, whatever the profile says later (C-03).
            preliminary["permissions"] = self.permissions or self.uncovered

        def bind(receipt: Mapping[str, Any], dispatch: str) -> dict[str, Any]:
            """The expectation of this very execution, from its receipt alone: nothing is asked of anybody."""
            run, agent, model, when = launched(receipt)
            return bound_expectation(
                preliminary, run=run, agent=agent, model=model, dispatch=dispatch,
                started_at=moment(when) if when is not None and moment(when) is not None else time.time(),
                contract=self._contract(kind, number, action.target, key=key, unit=unit_id,
                                        execution=f"{EXECUTOR}:{dispatch}") if contracted else None)

        with preflight.explained(self.orca, self.journal, precall["dispatch_ids"], given["task_id"]):
            return coordination.submit(
                self.journal, key=key, capability=self.name, target=action.target, parameters=action.parameters,
                recheck=lambda: self._recheck(action, kind, number, worktree),
                start=lambda _: preflight.start(self.orca, lambda: self._valid()[0], unchanged=self._unchanged, task=given["task_id"],
                                                worktree=given["worktree"], agent=given["agent"], model=given["model"]),
                identify=lambda receipt: receipt.get("dispatchId"), bind_expectation=bind,
                profile=self.profile.name, executor=EXECUTOR, expectation=preliminary, unit=(DOMAIN, unit_id),
                resource=worktree_ref(worktree["host"], worktree["directory"]) if self.spec["writes"] else None,
                authority_id=self.authorization.get("authority_id"), capacity_limit=self.worker_limit,
                observed_dispatch_ids=observed, precall=precall, basis=action.basis)

def reconcile_operations(journal: Journal, orca: Orca, *, dry_run: bool = False, operation: str | None = None,
                         revision: int | None = None) -> list[dict]:
    """``sawe reconcile`` of Orca: see ``sawe_orca.reconciliation``."""
    return reconciled(journal, orca, dry_run=dry_run, operation=operation, revision=revision)
