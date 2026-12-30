"""``sawe NAME@VERSION``: the queries and the local records of SAWE as capabilities of the CTK (SEP-0005, C3a part 1).

Whoever asks is recognized by the host and by the profile, and never by what they say. The CTK shows what the role may ask, and
checks types and intention. Then ``sawe.mediation`` judges, and is the only one that does: that a capability is visible, or that
``decide`` has nothing against it, authorizes nothing. It mediates what comes by here, and is no sandbox.

A host imports this module only for a name with a version (``sawe.cli.named``): it is the one that needs the CTK.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import closing
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NamedTuple, Sequence

from ctk import Binding, Outcome, Provider, Service, snapshot
from ctk.cli import main as command
from ctk.schema import problem

from . import cli, context, mediation, planning, planning_ir
from .composition import Composition, Runtime
from .domain import Domain
from .journal import JournalError, JournalReading, StaleError
from .layout import ConfigLayout, default_state_root
from .mediation import ACTIONS, EXPECTED, LOCAL, QUERY, Asked, Prepared, Seen
from .profile import ProjectProfile

FAILURES = (Exception, SystemExit)
# Which action of today each name is. The class is not here: it is of ``ACTIONS``. Profiles and policies use the actions only.
NAMES: Mapping[str, str] = {
    "domain.list@1": "domain list", "domain.show@1": "domain show",
    "profile.list@1": "profile list", "profile.show@1": "profile show",
    "workflow.context@1": "context", "workflow.operation@1": "operation show",
    "workflow.status@1": "status", "host.doctor@1": "doctor",
    "workflow.reconcile.preview@1": "reconcile --dry-run", "workflow.check@1": "check",
    "workflow.plan@1": "plan", "planning.verify@1": "model verify",
    "workflow.propose@1": "step", "workflow.next@1": "next",
    "workflow.register@1": "operation register", "workflow.track@1": "operation track",
    "workflow.associate@1": "operation associate", "workflow.reconcile@1": "reconcile"}
NEUTRAL, OBSERVE = "planning.verify@1", "workflow.operation@1"
PROFILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")

# --- the types ---

S, B, O, A, NUMBER = ({"type": kind} for kind in ("string", "boolean", "object", "array", "number"))
S_OR_NULL, COUNT = {"type": ["string", "null"]}, {"type": "integer", "minimum": 1}


def _closed(required: str = "", **properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required.split(), "additionalProperties": False}


def _open(fields: Mapping[str, Any]) -> dict[str, Any]:
    """An object with these fields, each by its path, as ``events[].at``. It may have others: domains add theirs."""
    inner: dict[str, Any] = {}
    for path, schema in fields.items():
        first, _, rest = path.partition(".")
        if rest:
            inner.setdefault(first, {})[rest] = schema
        else:
            inner[first] = schema
    return {"type": "object", "required": [name.removesuffix("[]") for name in inner], "properties": {
        name.removesuffix("[]"): {"type": "array", "items": _open(found)} if name.endswith("[]") else
        found if "type" in found and not isinstance(found["type"], dict) else _open(found) for name, found in inner.items()}}


class Card(NamedTuple):
    """What a capability takes and gives, as its card says (``contratos-c3a-1.md``). ``extended``: its domain may add fields."""
    description: str
    takes: Mapping[str, Any]
    gives: Mapping[str, Any]
    example: Mapping[str, Any]
    details: Mapping[str, Any] | None = None
    extended: bool = False


TARGET, NAMED, OF, EMPTY = {"target": S}, _closed("name", name=S), _closed("operation", operation=S), _closed()
LIMITED = {"goal": S, "max_depth": COUNT, "max_states": COUNT}
PLAN = {"shadow": B, "domain": S, "work_unit": S_OR_NULL, "profile": S, "status": S, "reasons[].code": S, "comparison.result": S,
        "steps[].action": S, "steps[].capability": S_OR_NULL, "steps[].stage": S, "steps[].human_only": B, "steps[].expected_only": B,
        "steps[].predicted_only": B}
CHECKS = {"checks[].check": S, "checks[].ok": B}
WORK, OPERATION = "EXAMPLE/REPO#1", {"operation": "op_1"}
RECORDING = "sawe.recording@1"
CARDS: Mapping[str, Card] = {
    "domain.list@1": Card("The domain of the profile.", EMPTY, {"domains": A}, {}),
    "domain.show@1": Card("The domain, and what it can do.", NAMED, {"name": S, "version": S, "capabilities": O}, {"name": "demo"}),
    "profile.list@1": Card("The profile in use.", EMPTY, {"profiles": A}, {}),
    "profile.show@1": Card("The profile, without its values.", NAMED, {"name": S, "domain": S, "config_keys": A}, {"name": "demo"}),
    "workflow.context@1": Card("What is known of one work.", _closed("target", **TARGET, compact=B), {
        "domain": S, "work_unit": S, "profile": S, "now.next": S_OR_NULL, "now.next_kind": S, "snapshot": O, "sources": O, "gaps": A},
        {"target": WORK, "compact": True}, extended=True),
    OBSERVE: Card("One operation and its events.", OF, {
        "operation_id": S, "state": S, "capability": S, "target": S, "profile": S_OR_NULL, "domain": S, "unit_id": S,
        "dispatch_id": S_OR_NULL, "events[].at": NUMBER, "events[].kind": S}, OPERATION),
    "workflow.status@1": Card("What is pending.", EMPTY, {
        "journal": O, "pending[].operation_id": S, "pending[].state": S, "pending_elsewhere": {"type": "integer"}}, {}),
    "host.doctor@1": Card("Whether the installation works.", EMPTY, CHECKS, {}, CHECKS),
    "workflow.reconcile.preview@1": Card("What a reconcile would record.", OF, {"observations": A}, OPERATION),
    "workflow.check@1": Card("Whether an effect would be allowed.", _closed("target", **TARGET, capability=S), {}, {"target": WORK},
                             {"allowed": B}, True),
    "workflow.plan@1": Card("A plan in shadow mode.", _closed("target", **TARGET, **LIMITED, pddl=B, ir=B, bindings=B), PLAN,
                            {"target": WORK, "ir": True}, {"status": S}),
    "planning.verify@1": Card("Whether a plan has the model it says.", {}, {"status": S}, {
        "shadow": True, "domain": "demo", "work_unit": "report", "profile": "demo", "status": "abstain", "reasons": [], "steps": [],
        "comparison": {"result": "abstain"}}, {"status": S, "code": S}),
    "workflow.propose@1": Card("The next step, only proposed.", _closed("target", **TARGET, **LIMITED), {
        "guided": B, "status": S, "work_unit.domain": S, "work_unit.id": S, "goal": S, "reasons": A, "comparison.result": S},
        {"target": WORK}, {"status": S}, True),
    "workflow.next@1": Card("Record a work and tell what is next.", _closed("target", **TARGET, compact=B), {
        "work_unit": S, "next": S, "next_kind": S}, {"target": WORK, "compact": True}),
    "workflow.register@1": Card("Record a dispatch already made.", _closed("target dispatch purpose", **TARGET, dispatch=S, purpose=S), {
        "created": B, "operation_id": S, "state": S, "target": S},
        {"target": WORK, "dispatch": "ctx_1", "purpose": "implementation"}, extended=True),
    "workflow.track@1": Card("Record what an operation did.", OF, {
        "operation_id": S, "state": S, "observation.worker.status": S, "observation.delivery.status": S,
        "observation.objective.status": S}, OPERATION),
    "workflow.associate@1": Card("Record what came out of one.", OF, {}, OPERATION, extended=True),
    "workflow.reconcile@1": Card("Record what its executor says.", OF, {"observations": A}, OPERATION)}
TYPES = {RECORDING: _closed("", prepared={"const": True}, recorded={"enum": ["seen", "unknown"]}, state=S_OR_NULL, unmet=A, missing=A),
         "host.whoami.input@1": EMPTY, "host.whoami.output@1": _closed(
             "recognized why role profile assurance", recognized=B, why=S_OR_NULL, role=S_OR_NULL, profile=S_OR_NULL,
             assurance={"enum": ["corroborated", "unknown"]})}

# --- who asks ---

# Why nobody was recognized, in the order in which it is decided. None of them says that it is a person.
WHY = ("NO_PROFILE", "NO_SESSION", "NOT_THIS_COMMAND", "UNREADABLE", "NO_ROLE", "SEVERAL_ROLES")
# What the host says: the name of the agent whose running call is this very command, or why there is none. It is given the
# arguments of the process, and whether the value came in them.
Who = Callable[[Sequence[str], bool], tuple[str | None, str | None]]


@dataclass(frozen=True)
class Caller:
    """Who asks, once it is known. The name of the agent and its session stay where they were read."""
    role: str | None = None
    allows: Mapping[str, Any] = field(default_factory=dict)
    why: str | None = None


@dataclass(frozen=True)
class Context:
    """One call, the same for each step of a composition. Nobody is asked about before something depends on it, and then once."""
    profile: str | None
    identify: Callable[[], Caller]

    @cached_property
    def caller(self) -> Caller:
        return self.identify()


class _Outside(Exception):
    """What is named is not of the profile, or is not there: whoever asks is not told which."""


class Host:
    """What one process resolved: the profile, its domain, its policy and the folders, together, once."""

    def __init__(self, *, runtimes: Iterable[Runtime], extensions: Iterable[Any] = (), profile: str | None = None, who: Who | None = None,
                 argv: Sequence[str] = (), given: bool = True, config_dir: Path | None = None, state_dir: Path | None = None):
        self.composition, self.actions = Composition(runtimes, extensions, cli.COMMANDS), mediation.offered(extensions)
        self.layout = ConfigLayout() if config_dir is None else ConfigLayout(Path(config_dir))
        self.state_dir = default_state_root() if state_dir is None else Path(state_dir)
        self.profile, self._who, self._argv, self._given = profile, who, tuple(argv), given
        # For a process that answers one of ``NAMES``: only that one is registered, and its answer is the same. The others cost time.
        self.only: str | None = None
        self.raised: str | None = None  # the class of the last failure, and nothing else of it
        self.context = Context(profile, self._identified)

    @cached_property
    def resolved(self) -> tuple[ProjectProfile, Domain, Runtime] | None:
        if self.profile is None or not PROFILE.fullmatch(self.profile):
            return None
        try:
            return self.composition.resolve(self.layout.profile(self.profile), self.layout.domains_dir)
        except FAILURES:
            return None

    def _identified(self) -> Caller:
        if self.profile is None:
            return Caller(why="NO_PROFILE")
        if self._who is None:
            return Caller(why="NO_SESSION")
        try:
            agent, why = self._who(self._argv, self._given)
            if (agent is None) == (why is None) or not (isinstance(agent, str) and agent or why in WHY):
                raise ValueError("not an answer")
        except FAILURES as exc:
            self.failed(exc)
            return Caller(why="UNREADABLE")
        if agent is None:
            return Caller(why=why)
        try:
            roles = mediation.declared(self.resolved[0].config, self.actions)  # type: ignore[index]
        except FAILURES:
            roles = {}
        found = [name for name, given in roles.items() if agent in given.get("profiles", ())]
        if len(found) != 1:
            return Caller(why="SEVERAL_ROLES" if found else "NO_ROLE")
        return Caller(found[0], roles[found[0]])

    def failed(self, exc: BaseException | None) -> None:
        """Its class, if it is of SAWE or of Python. Its text may have a credential, a path or something of another profile."""
        kind = type(exc)
        if exc is not None and (of := kind.__module__.partition(".")[0]) and (
                of.startswith("sawe") or of == "builtins" or of in sys.stdlib_module_names):
            self.raised = kind.__name__

    @cached_property
    def service(self) -> Service:
        # What is neutral needs no profile: if only that is asked for, none is read.
        providers = [_neutral(self), *([] if self.only == NEUTRAL or self.resolved is None else [_mediated(self)])]
        for provider in providers:
            for binding in provider.bindings:
                if not binding.neutral and type(binding.run) is not _Judged:
                    raise ValueError(f"{binding.descriptor.get('id')} does not go by the gate")
        return Service(providers, mediation=_Mediation(self), context=lambda: self.context, offers=(QUERY, LOCAL),
                       diagnose=lambda name, what, exc: self.failed(exc))


class _Mediation:
    """What the CTK asks. A yes of either is no authorization: only the gate gives one."""

    def __init__(self, host: Host):
        self._host = host

    def visible(self, context: Any, descriptor: Mapping[str, Any]) -> bool:
        caller = context.caller
        return caller.role is not None and NAMES[descriptor["id"]] in caller.allows["actions"]

    def decide(self, context: Any, descriptor: Mapping[str, Any], value: Any) -> tuple[Mapping[str, Any], ...]:
        host, asked = self._host, ACTIONS[NAMES[descriptor["id"]]]
        good = (context is host.context and context.caller.role is not None and host.resolved is not None
                and asked.kind == descriptor["effects"]["class"])
        return () if good else ({"code": "CONTEXT_INSUFFICIENT", "message": "This call is not of a recognized role"},)


# --- what each one does ---

def _shown(name: str, card: Card, kind: str, prefix: str = "", **more: Any) -> dict[str, Any]:
    base, version = name.split("@")
    return {"id": name, "descriptorVersion": 1, "description": card.description, "effects": {"class": kind},
            "inputType": f"{prefix}{base}.input@{version}", "outputType": f"{base}.output@{version}", **more}


def _neutral(host: Host) -> Provider:
    """What says nothing of the state that is managed."""
    def whoami(value: Any, call: Any) -> dict[str, Any]:
        caller = Caller(why="UNREADABLE") if call.context is None else call.context.caller
        known = caller.role is not None
        return {"recognized": known, "why": caller.why, "role": caller.role, "profile": call.context.profile if known else None,
                "assurance": "corroborated" if known else "unknown"}

    def verify(value: Any, call: Any) -> Any:
        found = planning_ir.verify(value)
        if found["status"] == "verified":
            return found
        code = found.get("code") or "NOT_VERIFIED"
        return Outcome("unknown" if found["status"] == "incomplete" else "refused", reasons=({"code": code},), details={**found, "code": code})
    card = CARDS[NEUTRAL]
    types, bindings = dict(TYPES), [
        Binding(_shown("host.whoami@1", Card("Whether you are recognized.", {}, {}, {}), QUERY, examples=[{}]), QUERY, whoami, neutral=True)]
    if host.only in (None, NEUTRAL, "workflow.plan@1"):  # what one gives is what the other takes
        types |= {"workflow.plan.output@1": _open(PLAN), "planning.verify.output@1": _open(card.gives),
                  "planning.verify.details@1": _open(card.details or {})}
        shown = _shown(NEUTRAL, card, QUERY, examples=[card.example], detailsType="planning.verify.details@1")
        bindings.append(Binding({**shown, "inputType": "workflow.plan.output@1"}, QUERY, verify, neutral=True))
    return Provider("sawe", types, tuple(bindings))


class _Apart(JournalReading):
    """For ``context``: of an operation of another profile, only its id, its state and its capability are there to be read. So its
    domain neither tells the rest nor asks its executor or anybody else about it."""

    def __init__(self, path: Path, domain: str, profile: str):
        super().__init__(path)
        self._of = (domain, profile)

    def _own(self, row: dict[str, Any]) -> bool:
        return (row["domain"], row["profile"]) == self._of

    def _told(self, row: dict[str, Any]) -> dict[str, Any]:
        return row if self._own(row) else {**row, "dispatch_id": None, "resource": None, "origin": None, "expectation": "{}", "observation": "{}"}

    def of_unit(self, domain: str, unit_id: str) -> list[dict[str, Any]]:
        return [self._told(row) for row in super().of_unit(domain, unit_id)]

    def get(self, operation_id: str) -> dict[str, Any] | None:
        row = super().get(operation_id)
        return None if row is None else self._told(row)

    def attempts(self, operation_id: str) -> list[dict[str, Any]]:
        row = super().get(operation_id)
        return super().attempts(operation_id) if row is not None and self._own(row) else []


def _context(ctx: cli.Context) -> Mapping[str, Any]:
    with closing(_Apart(ctx.journal_path, ctx.runtime.domain, ctx.profile.name)) as journal:
        result = ctx.ask("context", ctx.args.target, command="context", journal=journal)
    return context.compact(result) if ctx.args.compact else result


HANDLERS: Mapping[str, Callable[[cli.Context], Any]] = {
    "domain list": cli._domain, "domain show": cli._domain, "profile list": cli._profile, "profile show": cli._profile,
    "context": _context, "operation show": cli._show, "status": cli._status, "doctor": cli._doctor, "check": cli._perform,
    "plan": cli._plan, "step": cli._step, "next": cli._next, "operation register": cli._register}
# What the runtime has to have. One that lacks it does not have the capability.
NEEDS = {"context": ("context",), "plan": ("plan",), "step": ("plan", "guided_parameters"), "next": ("next", "compact"),
         "check": ("capability",), "operation register": ("register",), "operation track": ("track", "role_facts"),
         "operation associate": ("associate", "role_facts"), "reconcile": ("reconcile", "role_facts"),
         "reconcile --dry-run": ("reconcile",)}


def _serves(runtime: Any, action: str, card: Card) -> bool:
    event, machine = mediation._event(action.partition(" --")[0]), getattr(runtime, "role_machine", None)
    return (all(callable(getattr(runtime, name, None)) for name in NEEDS.get(action, ()))
            and ("target" not in card.takes["properties"] or callable(getattr(runtime, "role_target", None)))
            and (event not in ("track", "associate", "reconcile") or machine is not None and event in machine.events)
            and (action != "step" or getattr(runtime, "supports_guided", False) is True is getattr(runtime, "supports_bindings", False))
            and (action != "reconcile --dry-run" or getattr(runtime, "supports_dry_run", False) is True))


def _mediated(host: Host) -> Provider:
    """The ones that are not neutral, for the domain of the profile. Nothing else makes one, and each goes by the gate."""
    runtime: Any = host.resolved[2]  # type: ignore[index]
    types, bindings = {}, []
    for name, card in CARDS.items():
        action = NAMES[name]
        kind = ACTIONS[action].kind
        if name == NEUTRAL or host.only not in (None, name) or kind not in (QUERY, LOCAL) or not _serves(runtime, action, card):
            continue
        base, takes, example, more = name.split("@")[0], card.takes, dict(card.example), {}
        if card.extended:
            added = getattr(runtime, "role_inputs", {}).get(action, {})
            takes = _closed(" ".join([*takes["required"], *added.get("required", ())]), **takes["properties"], **added.get("properties", {}))
            example |= added.get("example", {})
        if kind == LOCAL:
            more["detailsType"] = RECORDING
        elif card.details is not None:
            more["detailsType"] = f"{base}.details@1"
            types[more["detailsType"]] = _open(card.details)
        shown = _shown(name, card, kind, f"{runtime.domain}." if card.extended else "", examples=[example], **more)
        types[shown["inputType"]] = takes
        if name != "workflow.plan@1":  # that one is also what ``planning.verify@1`` takes
            types[shown["outputType"]] = _open(card.gives)
        bindings.append(Binding(shown, kind, _Judged(host, action, kind, _open(card.gives))))
    return Provider(runtime.domain, types, tuple(bindings))


class _Mine(mediation._Own):
    """For ``status``: also what is counted is only of the profile."""

    def summary(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for row in self.every():
            if (row["domain"], row["profile"]) == self._of:
                found[row["state"]] = found.get(row["state"], 0) + 1
        return found


class _Query(mediation.Query):
    @cached_property
    def journal(self) -> JournalReading:  # type: ignore[override]
        kind, of = (_Mine, self.owner) if self.args.cmd == "status" else (JournalReading, ())
        return mediation._read(self.journal_path, kind, *of)


class _Judged:
    """An action of today behind a name: its scope, then the gate, then what may be told of the answer."""

    def __init__(self, host: Host, action: str, kind: str, gives: Mapping[str, Any]):
        self._host, self._action, self._kind, self._gives = host, action, kind, gives

    def __call__(self, value: Mapping[str, Any], call: Any) -> Any:
        host, caller, watch = self._host, call.context.caller, None
        try:
            profile, domain, runtime = host.resolved  # type: ignore[misc]
            args = self._scoped(value, profile, domain, runtime)
            ctx = (_Query if self._kind == QUERY else cli.Context)(args, host.composition)
            ctx._resolved = host.resolved  # type: ignore[misc, assignment]
            if self._kind == LOCAL:
                watch = _Watch(ctx.journal_path, (runtime.domain, profile.name), value.get("target"), args.operation, value.get("dispatch"))
            said = mediation.answer(ctx, self._action, caller.role, caller.allows, lambda _: EXPECTED, host.actions,
                                    **({} if watch is None else {"doing": watch.doing}))
            if said["status"] != "done":
                return _refused(said, self._kind)
            told = json.loads(cli._json(self._told(ctx, said["result"])))
            if watch is not None and (wrong := problem(snapshot(told), self._gives)):
                raise ValueError(f"not of its type, at {wrong.path}")
            return OUTCOMES.get(self._action, lambda told: told)(told)
        except _Outside as exc:
            return _error(exc.args[0])
        except FAILURES as exc:
            # A dispatch that is of another profile and one that is not there have to end the same, also in what is said of it.
            if self._action != "operation register":
                host.failed(exc)
            return _error("REQUEST_FAILED") if watch is None else watch.after()

    def _scoped(self, value: Mapping[str, Any], profile: ProjectProfile, domain: Domain, runtime: Any) -> argparse.Namespace:
        """The arguments of the command, once everything that they name is of the profile. Nothing was asked of anybody yet."""
        host, words, given = self._host, self._action.partition(" --")[0].split(), dict(value)
        if "name" in given:
            if given["name"] != (host.profile if words[0] == "profile" else domain.name):
                raise _Outside("NOT_FOUND")
            given["name"] = host.profile if words[0] == "profile" else str(domain.directory)
        mine, journal = (runtime.domain, profile.name), Path(host.state_dir).expanduser() / "journal.db"
        if "operation" in given:
            with closing(mediation._read(journal)) as copy:
                record = _found(copy, given["operation"])
            if record is None or (record["domain"], record["profile"]) != mine:
                raise _Outside("UNKNOWN_OPERATION")
            given["operation"] = record["operation_id"]
        if "target" in given:
            try:
                runtime.role_target(profile, given["target"])
            except ValueError:
                raise _Outside("REQUEST_FAILED") from None
        if "dispatch" in given:
            with closing(mediation._read(journal)) as copy:
                try:
                    record = copy.by_dispatch(given["dispatch"])
                except JournalError:  # of more than one executor: it names none
                    raise _Outside("REQUEST_FAILED") from None
            if record is not None and (record["domain"], record["profile"]) != mine:
                raise _Outside("REQUEST_FAILED")
        parser = argparse.ArgumentParser(add_help=False)
        if hasattr(runtime, "options"):
            runtime.options(" ".join(words), parser)
        return argparse.Namespace(**{
            "operation": None, "compact": False, "goal": None, "max_depth": planning.Limits.max_depth,
            "max_states": planning.Limits.max_states, "pddl": False, "ir": False, "bindings": False, "capability": None,
            **{a.dest: a.default for a in parser._actions}, **given,
            "cmd": words[0], f"{words[0]}_cmd": words[-1], "handler": HANDLERS.get(self._action), "profile": host.profile, "live": False,
            "confirm": None, "config_dir": host.layout.root, "state_dir": host.state_dir, "authorization": None, "config": None})

    def _told(self, ctx: cli.Context, result: Any) -> Any:
        """What may be told of the answer. A query may have read the whole installation; the profile sees its own part."""
        host = self._host
        profile, domain, runtime = host.resolved  # type: ignore[misc]
        if self._action in ("domain list", "profile list"):
            return {"domains": [domain.name]} if self._action == "domain list" else {"profiles": [host.profile]}
        if self._action == "domain show":
            return {k: result[k] for k in ("name", "version", "description", "capabilities")}
        if self._action == "profile show":
            return {"name": host.profile, "domain": result["domain"], "config_keys": result["config_keys"]}
        if self._action == "doctor":
            of_domain = [f"domain:{n}" for n in host.layout.list_domains() if host.layout.domain(n).resolve() == domain.directory.resolve()]
            mine = (f"profile:{host.profile}", *of_domain)
            return {"checks": [{"check": c["check"], "ok": c["ok"]} for c in result["checks"]
                               if c["check"] in mine or not c["check"].startswith(("profile:", "domain:"))]}
        if self._action == "status":
            result = {"journal": result["journal"], "pending": result["pending"],
                      "pending_elsewhere": ctx.journal.elsewhere}  # type: ignore[attr-defined]
        with closing(mediation._read(ctx.journal_path)) as copy:
            rows = {row["operation_id"]: row for row in copy.every()}
        mine = (runtime.domain, profile.name)
        others = {i: row for i, row in rows.items() if (row["domain"], row["profile"]) != mine}
        hides = getattr(runtime, "role_hidden", lambda row: ())

        def names(some: Iterable[Mapping[str, Any]]) -> set[Any]:
            return {x for row in some for x in (row["dispatch_id"], *hides(row)) if x}
        hidden = names(others.values()) - names(row for i, row in rows.items() if i not in others)
        return _cleaned(result, others, hidden, profile.name)


# What an answer says in the words of whoever failed. A text of somebody else may have anything in it.
SAID = frozenset({"detail", "error", "notes", "unread", "why"})
WHOLE = frozenset({"model", "pddl", "proposal"})  # a digest is of each of them, as it is
OF_ANOTHER = ("operation_id", "id", "state", "recorded_state", "capability")


def _cleaned(value: Any, others: Mapping[str, Any], hidden: set[Any], profile: str) -> Any:
    """An answer without the text of a failure and, of an operation of another profile, with its id, its state and its capability only.
    What is said about one is left out, unless it is a reason of the answer: that has its code too."""
    def its(one: Mapping[str, Any]) -> bool:
        return any(isinstance(one.get(k), str) and one[k] in others for k in ("operation_id", "id"))
    def about(one: Any) -> bool:
        return isinstance(one, Mapping) and isinstance(one.get("operation"), str) and one["operation"] in others
    if isinstance(value, Mapping):
        if about(value):
            return {k: value[k] for k in ("code", "operation", *OF_ANOTHER[2:]) if k in value}
        if its(value):
            return {k: value[k] for k in OF_ANOTHER if k in value}
        return {k: v if k in WHOLE else _cleaned(v, others, hidden, profile) for k, v in value.items()
                if k not in SAID and not (isinstance(v, str) and (v in hidden or k == "profile" and v != profile))}
    if isinstance(value, (list, tuple)):
        return [_cleaned(one, others, hidden, profile) for one in value if not (isinstance(one, str) and one in hidden) and not (
            about(one) and "code" not in one) and not (
            isinstance(one, Mapping) and not its(one) and any(isinstance(v, str) and v in hidden for v in one.values()))]
    return value


def _found(copy: JournalReading, name: str) -> dict[str, Any] | None:
    try:
        return copy.get(name) or copy.by_dispatch(name)
    except JournalError:  # of more than one executor: it names none
        return None


# --- how each answer ends ---

def _error(code: str, **more: Any) -> Outcome:
    return Outcome("error", reasons=({"code": code},), **more)


REFUSALS = {**dict.fromkeys(("UNKNOWN_OPERATION", "NOT_FOUND", "REQUEST_FAILED"), "error"),
            **dict.fromkeys(("NOT_OF_ROLE", "ANOTHER_AGENT", "UNKNOWN_ACTION", "HUMAN_ONLY"), "error"),
            **dict.fromkeys(("NOT_ADMITTED", "NOT_MEDIATED"), "refused"), **dict.fromkeys(("STATE_UNKNOWN", "CHANGED_MEANWHILE"), "unknown")}


def _refused(said: Mapping[str, Any], kind: str) -> Outcome:
    """A refusal of the gate keeps what it is, also after a record that came first. What the gate did not say itself is of the policy."""
    reasons = [str(code) for code in said["reasons"]]
    status = REFUSALS.get(reasons[0], "denied") if len(reasons) == 1 else "denied"
    if status == "error":
        reasons = ["UNKNOWN_CAPABILITY"] if reasons[0] in ("NOT_OF_ROLE", "ANOTHER_AGENT", "UNKNOWN_ACTION", "HUMAN_ONLY") else reasons
    details = {k: said[k] for k in ("prepared", "state", "unmet", "missing") if k in said} if kind == LOCAL else {}
    return Outcome(status, reasons=tuple({"code": code} for code in reasons), **({"details": details} if details else {}))


def _codes(reasons: Iterable[Any]) -> tuple[dict[str, str], ...]:
    return tuple({"code": str(one["code"] if isinstance(one, Mapping) else one)} for one in reasons)


def _planned(told: Mapping[str, Any]) -> Any:
    status = {"plan_found": "ok", "goal_satisfied": "ok", "unsolvable_in_model": "blocked", "invalid_model": "error"}.get(told["status"], "unknown")
    if status == "ok":
        return told
    return _error("INVALID_MODEL", details=told) if status == "error" else Outcome(status, reasons=_codes(told.get("reasons", ())), details=told)


def _proposed(told: Mapping[str, Any]) -> Any:
    if told["status"] == "goal_satisfied":
        return told
    if told["status"] == "proposed":
        return Outcome("observed", details=told)
    lacking = told["status"] != "blocked" or any(one["code"] == "abstention" or one["code"] == "not_planned" and one.get("status") in (
        "abstain", "search_limit") for one in told["reasons"])
    return Outcome("unknown" if lacking else "blocked", reasons=_codes(told["reasons"]), details=told)


def _checked(told: Mapping[str, Any]) -> Outcome:
    if told["status"] == "observed":
        return Outcome("observed", details={"allowed": told["allowed"]})
    if told["status"] == "denied":
        return Outcome("denied", reasons=_codes(told["reasons"]), details={"allowed": False})
    return Outcome("unknown", reasons=({"code": "UNKNOWN_ANSWER"},))


def _examined(told: Mapping[str, Any]) -> Any:
    return told if all(c["ok"] for c in told["checks"]) else Outcome("blocked", reasons=({"code": "CHECK_FAILED"},), details=told)


OUTCOMES: Mapping[str, Callable[[Any], Any]] = {"plan": _planned, "step": _proposed, "check": _checked, "doctor": _examined}


class _Marks(NamedTuple):
    whole: Any  # changes with anything that is recorded, of whoever it is
    own: Any  # and this, only with what is of the operation that was asked for


class _Watch:
    """What the journal said right before a record was tried, to tell what is known if it fails (7.4). It tries nothing again."""

    def __init__(self, path: Path, mine: tuple[str, str], target: str | None, operation: str | None, dispatch: str | None):
        self._path, self._mine, self._target, self._operation, self._dispatch = path, mine, target, operation, dispatch
        self._before: _Marks | None = None
        self._ran = self._prepared = False

    def _look(self) -> _Marks:
        with closing(mediation._read(self._path)) as copy:
            if self._operation is not None:
                own: Any = copy.current(self._operation)[1]
            else:
                row = None if self._dispatch is None else copy.by_dispatch(self._dispatch)
                own = row["operation_id"] if row and (row["domain"], row["profile"], row["target"]) == (*self._mine, self._target) else None
            return _Marks(copy.marks(), own)

    def _now(self) -> _Marks | None:
        try:
            return self._look()
        except FAILURES:
            return None

    def doing(self, act: Callable[[Seen | None], Any], seen: Seen | None) -> Any:
        self._before = self._look()  # if it cannot be read, nothing is tried
        self._ran = True
        try:
            return act(seen)
        except Prepared:
            self._prepared, self._before = True, self._now()
            raise
        except StaleError:
            if seen is not None:  # nothing was recorded, and what changed is not of this request
                self._before = self._now()
            raise

    def after(self) -> Outcome:
        """What can be said of a record that failed. An error only if nothing at all changed."""
        made: dict[str, Any] = {"prepared": True} if self._prepared else {}
        named = self._operation
        if self._ran:
            now = self._now()
            if now is None or self._before is None:
                made["recorded"] = "unknown"
            elif now.own != self._before.own:
                made["recorded"], named = "seen", named or now.own
            elif now.whole != self._before.whole:
                made["recorded"] = "unknown"
        if not made:
            return _error("REQUEST_FAILED")
        return Outcome("uncertain", reasons=({"code": "AFTER_RECORD"},), details=made, **(
            {} if named is None else {"operation": {"owner": "sawe", "id": named, "observe": OBSERVE}}))


# --- the command line ---

LOOK = "Observe it again before asking for it"
# One fixed line for each code, with what to do next. Nothing that records is ever told to be run.
ADVICE = {
    "UNKNOWN_CAPABILITY": "See host.whoami@1 and reflect.list@1. A person can use the commands of sawe --help",
    "INVALID_INPUT": "See its type with reflect.describe@1", "EXECUTE_REQUIRED": "What records needs --mode execute before its name",
    "POLICY_UNAVAILABLE": "Check policies/role.rego of the domain, and that opa is installed",
    "NOT_ADMITTED": LOOK, "STATE_UNKNOWN": LOOK, "CHANGED_MEANWHILE": LOOK, "REQUEST_FAILED": LOOK,
    **dict.fromkeys(("AFTER_RECORD", "IMPLEMENTATION_FAILED"), f"Do not repeat it: it may have been recorded. Observe the operation with {OBSERVE}"
                    " or, if the role may, see workflow.reconcile.preview@1"),
    "NO_PROFILE": "Give --profile NAME before the name", "NO_SESSION": "Only an agent of a known session is recognized",
    "NOT_THIS_COMMAND": "Give this command alone, with the JSON as an argument", "UNREADABLE": "The session could not be read",
    "NO_ROLE": "See the roles of the profile: none that coordinates has this agent",
    "SEVERAL_ROLES": "See the roles of the profile: more than one that coordinates has this agent"}
USAGE = "usage: sawe [--profile NAME] [--mode observe|execute] NAME@VERSION [--value] [--format json|human] [JSON]"


def _front(argv: Sequence[str]) -> tuple[str | None, bool, list[str]]:
    """The profile, whether the execution is asked for, and what is left to the CTK. ``ValueError``: it is not of the grammar."""
    words, found = list(argv), {}
    while words and words[0].startswith("-"):
        option = words.pop(0)
        if option not in ("--profile", "--mode") or option in found or not words:
            raise ValueError("before the name go --profile NAME and --mode observe|execute, each once")
        found[option] = words.pop(0)
    if "--profile" in found and not PROFILE.fullmatch(found["--profile"]) or found.get("--mode", "observe") not in ("observe", "execute"):
        raise ValueError("that is no name of a profile, or no mode")
    return found.get("--profile"), found.get("--mode") == "execute", words


def _given(words: Sequence[str]) -> bool:
    """Whether the value is one of the arguments, or none is needed. The CTK already took these words."""
    left = list(words[1:])
    while left and left[0] in ("--value", "--format", "--help"):
        if left[0] == "--help":
            return True
        left = left[2 if left[0] == "--format" else 1:]
    return bool(left)


class _Listened:
    """The service, made when the words were found to be of the grammar: before that nothing is read. It keeps what was answered."""

    def __init__(self, host: Host):
        self._host, self.answer = host, {}  # type: ignore[var-annotated]

    def invoke(self, name: str, value: Any, *, execute: bool = False) -> dict[str, Any]:
        self._host.only = name if name in NAMES else None  # a reflection or a composition needs every one
        self.answer = self._host.service.invoke(name, value, execute=execute)
        return self.answer


def main(argv: Sequence[str], *, runtimes: Iterable[Runtime], extensions: Iterable[Any] = (), who: Who | None = None,
         config_dir: Path | None = None, state_dir: Path | None = None) -> int:
    """Answer ``sawe [context] NAME@VERSION ...``. The folders are of the host, and there is no option for them."""
    try:
        profile, execute, words = _front(argv)
    except ValueError as exc:
        print(f"{exc}\n{USAGE}", file=sys.stderr)
        return 1
    host = Host(runtimes=runtimes, extensions=extensions, profile=profile, who=who, argv=argv, given=_given(words),
                config_dir=config_dir, state_dir=state_dir)
    listened = _Listened(host)
    code = command(listened, words, execute=execute, prog=USAGE.removeprefix("usage: ").partition(" NAME@")[0])  # type: ignore[arg-type]
    told = listened.answer
    codes = [one["code"] for one in (*told.get("reasons", ()), *([told["error"]] if "error" in told else ()))]
    if told.get("capability") == "host.whoami@1" and told["status"] == "ok" and told["result"]["why"]:
        codes = [told["result"]["why"]]
    for one in dict.fromkeys(codes):
        if one in ADVICE and not (one == "IMPLEMENTATION_FAILED" and told["status"] != "uncertain"):
            failed = f" ({host.raised})" if host.raised and one in ("REQUEST_FAILED", "AFTER_RECORD", "UNREADABLE", "IMPLEMENTATION_FAILED") else ""
            print(f"{one}{failed}: {ADVICE[one]}.", file=sys.stderr)
    return code
