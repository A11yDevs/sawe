"""The entry of a role that coordinates, and the mediation of what it asks (SEP-0004, E3a).

What is asked is judged by its class, which is code; by the actions of the role; by the machine of the domain, when an
operation is to be recorded of; and by a policy of its own. Each one has to say yes, and what is recorded of an operation is
recorded only on the revision that was judged. None of it authorizes an effect: those are for a person, by the command line.

It mediates what goes through it, and is no sandbox: another process, a shell or a changed file does not pass here.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping, NoReturn, Protocol

from . import cli
from .composition import Composition, Runtime
from .domain import Domain
from .engine import Action, DecisionEngine
from .journal import Journal, JournalReading, StaleError
from .machine import ADMITTED, UNKNOWN, Machine
from .opa import OPA
from .profile import ProfileError, ProjectProfile

QUERY, LOCAL, SENSITIVE = "query", "local", "sensitive"  # it only reads; it records here; anything else, which is for a person


@dataclass(frozen=True)
class Asked:
    """One action of the entry. ``options``: those of the kernel that it takes; the ones of a domain are for its runtime to say.
    ``operation``: it is about one, of the profile that is asked with; ``of``: it may name one, with ``--operation``.
    ``person``: what a person would write instead."""
    kind: str
    options: tuple[str, ...] = ()
    profile: bool = False  # whether the command itself takes one
    operation: bool = False
    person: str | None = None
    of: bool = False


LIMITS = ("--goal", "--max-depth", "--max-states")
ACTIONS: Mapping[str, Asked] = {
    "status": Asked(QUERY), "doctor": Asked(QUERY), "model verify": Asked(QUERY),
    "domain list": Asked(QUERY), "domain show": Asked(QUERY), "profile list": Asked(QUERY), "profile show": Asked(QUERY),
    "check": Asked(QUERY, ("--capability",), True), "context": Asked(QUERY, ("--compact",), True),
    "plan": Asked(QUERY, (*LIMITS, "--pddl", "--ir", "--bindings"), True), "step": Asked(QUERY, LIMITS, True),
    "operation show": Asked(QUERY, operation=True), "reconcile --dry-run": Asked(QUERY, operation=True),
    "next": Asked(LOCAL, ("--compact",), True), "operation register": Asked(LOCAL, ("--dispatch", "--purpose"), True),
    "operation track": Asked(LOCAL, (), True, True), "operation associate": Asked(LOCAL, (), True, True),
    "reconcile": Asked(LOCAL, operation=True),
    "dispatch": Asked(SENSITIVE, person="sawe dispatch TARGET --profile NAME --live"),
    "operation close": Asked(SENSITIVE, person="sawe operation close OPERATION --profile NAME --reason TEXT"),
    "operation recover": Asked(SENSITIVE, person="sawe operation recover OPERATION --profile NAME")}
NOT_OFFERED = ("demo",)
# What no action takes, whoever says that it does: an effect, an authorization, or another configuration or state.
FORBIDDEN = ("--live", "--confirm", "--authorization", "--config", "--config-dir", "--state-dir")
# The policy of a role is a file of the domain apart from the one that decides its effects, always this one (D-E3A-3).
POLICY, DECISION = Path("policies") / "role.rego", "data.sawe.role.decision"
EXPECTED, ANOTHER = "expected", "another"


def declared(config: Mapping[str, Any], actions: Mapping[str, Asked] = ACTIONS) -> dict[str, Mapping[str, Any]]:
    """The roles of the profile that coordinate: those with ``actions``, each one of the entry that is not for a person (D-E3B-1).

    ``profiles`` are the names of its agents where it works. A role without ``actions`` is not looked at."""
    operations = config.get("operations")
    roles = operations.get("roles") if isinstance(operations, Mapping) else None
    found = {n: r for n, r in roles.items() if isinstance(r, Mapping) and "actions" in r} if isinstance(roles, Mapping) else {}
    for name, given in found.items():
        told = given["actions"]
        if not isinstance(told, list) or not told or not all(isinstance(a, str) for a in told) or len(set(told)) != len(told):
            raise ProfileError(f"role {name}: actions must list different actions")
        if wrong := sorted(a for a in told if a not in actions or actions[a].kind == SENSITIVE):
            raise ProfileError(f"role {name}: not for a role: {', '.join(wrong)}")
        if "profiles" in given and not (isinstance(who := given["profiles"], list) and who and all(
                isinstance(w, str) and w.strip() for w in who)):
            raise ProfileError(f"role {name}: profiles must list the names of its agents")
    return found


def offered(extensions: Iterable[Any]) -> dict[str, Asked]:
    """The actions of the kernel, and those that each extension gives a class to (``role_actions``): one that only reads, or one
    that is for a person. None changes one of the kernel, and none records: it would have neither machine nor revision (D-E3B-5)."""
    found = dict(ACTIONS)
    for extension in extensions:
        for name, asked in getattr(extension, "role_actions", {}).items():
            if not name.startswith(f"{extension.namespace} ") or name in found or asked.kind not in (QUERY, SENSITIVE):
                raise ValueError(f"not an action that {extension.namespace} may give a class to: {name}")
            found[name] = asked
    return found


class Prepared(Exception):
    """What was asked needed another record first, and it was made, on what was judged. All is judged again on what there is now."""


class Mediated(Protocol):
    """What a runtime says so that a role may record of its operations. One that says none of it is as valid as before.

    For each event of ``role_machine`` (``track``, ``associate``, ``reconcile``) the method of that name takes ``revision``, and
    ``reconcile`` also ``operation``. With a revision nothing is tried again there: any other is ``StaleError``, and a record that
    has to come first is made on it and told with ``Prepared``."""
    role_machine: Machine
    role_options: Mapping[str, Collection[str]]  # by command, the options of the domain that a role may use

    def role_facts(self, journal: Journal, profile: ProjectProfile, record: Mapping[str, Any], event: str) -> Mapping[str, Any]:
        """What is known now of an operation, for ``event``. It writes nothing; what could not be read is None."""


@dataclass(frozen=True)
class Seen:
    """An operation as it was read at one revision, with the facts of that moment."""
    state: str | None
    revision: int
    facts: Mapping[str, Any]


@dataclass(frozen=True)
class Gate:
    """Who asks and by what it is judged. ``agent``: whoever acts, as it was observed: expected, another, or None if not known."""
    role: str
    allows: Collection[str]
    policy: DecisionEngine
    agent: Callable[[], str | None] = field(default=lambda: None)
    actions: Mapping[str, Asked] = field(default_factory=lambda: ACTIONS)

    def ask(self, action: str, target: str, act: Callable[[Seen | None], Any], *, machine: Machine | None = None,
            observe: Callable[[], Seen] | None = None) -> dict[str, Any]:
        """Judge ``action`` and do it. With ``observe`` there is an operation to judge by ``machine``.

        If something else was recorded meanwhile, it is all observed and judged once more, and then left to whoever asks again.
        A record that has to come first (``Prepared``) also leads to a new judgement, once, and is no change of another."""
        asked = self.actions.get(action)
        if asked is None:
            return refused("UNKNOWN_ACTION")
        if asked.kind == SENSITIVE:  # whatever the role, the machine or the policy says
            return refused("HUMAN_ONLY", command=asked.person)
        if action not in self.allows:
            return refused("NOT_OF_ROLE")
        changed = prepared = 0
        while changed < 2 and prepared < 2:
            made = {"prepared": True} if prepared else {}
            agent = self.agent()
            if agent not in (EXPECTED, ANOTHER, None):
                raise ValueError("the observed agent is expected, another or None")
            seen, said = None, None
            facts: dict[str, Any] = {"role": self.role, "kind": asked.kind, "agent": agent, "operation": observe is not None}
            if observe is not None and machine is not None:
                seen = observe()
                said = machine.decide(seen.state, _event(action), seen.facts)
                known = {"state": seen.state, "machine": said.machine, "digest": said.digest}
                if said.kind != ADMITTED:
                    return refused("STATE_UNKNOWN" if said.kind == UNKNOWN else "NOT_ADMITTED", **known, **made,
                                   unmet=list(said.unmet), missing=list(said.missing))
                facts.update(admitted=True, revision=seen.revision, **known)
            if asked.kind == LOCAL and agent == ANOTHER:  # no policy opens it
                return refused("ANOTHER_AGENT", **made)
            try:
                decision = self.policy.evaluate(Action(f"role.{action.replace(' --', '.').replace(' ', '.')}", target), facts)
                if type(decision.allowed) is not bool or decision.allowed == bool(decision.reasons):
                    raise ValueError("inconsistent decision")
            except Exception:
                return refused("POLICY_UNAVAILABLE", **made)
            if not decision.allowed:
                return refused(*decision.reasons, **made)
            try:
                result = act(seen)
            except StaleError:
                if seen is None:
                    raise
                changed += 1
            except Prepared:
                prepared += 1
            else:
                return {"status": "done", "agent": agent or "unknown", "result": result, **({} if seen is None or said is None else {
                    "transition": said.transition, "machine": said.machine, "digest": said.digest, "revision": seen.revision})}
        return refused("CHANGED_MEANWHILE", **({"prepared": True} if prepared else {}))


def refused(*reasons: str, **more: Any) -> dict[str, Any]:
    return {"status": "refused", "reasons": list(reasons), **{k: v for k, v in more.items() if v}}


def _event(action: str) -> str:
    return action.rpartition(" ")[2]


class _Usage(ValueError):
    """It is no invocation of this entry. What was written is not told again."""


class _Parser(cli._Parser):
    def error(self, message: str) -> NoReturn:
        raise _Usage


class _Own(JournalReading):
    """For ``status``: a copy whose pending operations are the ones of one profile. ``elsewhere``: how many others there are."""

    def __init__(self, path: Path, domain: str, profile: str):
        super().__init__(path)
        self._of = (domain, profile)

    def pending(self) -> list[dict[str, Any]]:
        return [r for r in super().pending() if (r["domain"], r["profile"]) == self._of]

    @property
    def elsewhere(self) -> int:
        return len(super().pending()) - len(self.pending())


class _Query(cli.Context):
    """What a query reads of the journal is a copy. One that is there and cannot be read is an error, and never an empty one.

    It is all of it, because what others do counts for what is asked. Only ``status`` lists those of the profile, and an
    extension those of ``owner``."""

    @property
    def owner(self) -> tuple[str, str]:  # type: ignore[override]
        return self.runtime.domain, self.profile.name

    @cached_property
    def journal(self) -> JournalReading:  # type: ignore[override]
        if self.args.cmd != "status":
            return _read(self.journal_path)
        return _read(self.journal_path, _Own, self.runtime.domain, self.profile.name)


def _read(path: Path, kind: type[JournalReading] = JournalReading, *of: str) -> JournalReading:
    copy = kind(path, *of)
    if not copy.available:
        copy.close()
        raise ValueError(f"the journal could not be read: {copy.detail}")
    return copy


def _asked(argv: list[str]) -> tuple[str, str, list[str]]:
    """The role, the profile and the words of the command. The first two come before it, each by its whole name."""
    given = dict(zip(argv[:4:2], argv[1:4:2]))
    if set(given) != {"--role", "--profile"} or any(not v or v.startswith("-") for v in given.values()) or not argv[4:]:
        raise _Usage
    return given["--role"], given["--profile"], argv[4:]


def _action(words: list[str], actions: Mapping[str, Asked]) -> tuple[str | None, list[str]]:
    """Which action they ask for, and what is given to it."""
    if any(w == "--" or w.partition("=")[0] in FORBIDDEN for w in words):
        raise _Usage
    if words[0] == "reconcile" and "--dry-run" in words:
        words = ["reconcile", "--dry-run", *(w for w in words[1:] if w != "--dry-run")]
    for size in (3, 2, 1):
        if " ".join(words[:size]) in actions:
            return " ".join(words[:size]), words[size:]
    return None, []


def _parsed(action: str, given: list[str], profile: str, composition: Composition, runtime: Runtime,
            actions: Mapping[str, Asked]) -> argparse.Namespace:
    """The arguments of the command over ``runtime``, with nothing but the options that this entry decided to take."""
    asked, command = actions[action], action.partition(" --")[0]
    options = {*asked.options, *getattr(runtime, "role_options", {}).get(command, ())} - {*FORBIDDEN}
    if any(w.startswith("-") and w.partition("=")[0] not in options for w in given):
        raise _Usage
    operation = None
    if command == "reconcile":  # the command of the kernel names no operation
        if len(given) != 1:
            raise _Usage
        operation, given = given[0], []
    args = cli._parser(composition, runtime, _Parser).parse_args(
        [*action.split(), *given, *(("--profile", profile) if asked.profile else ())])
    args.profile = profile
    if operation is not None:
        args.operation = operation
    return args


def _readings(action: str, given: list[str], profile: str, composition: Composition,
              runtimes: Iterable[Runtime], actions: Mapping[str, Asked]) -> dict[str, argparse.Namespace]:
    """The arguments as each domain reads them. What none of them takes is no invocation, whatever the profile says."""
    read = {}
    for runtime in runtimes:
        try:
            read[runtime.domain] = _parsed(action, given, profile, composition, runtime, actions)
        except _Usage:
            pass
    if not read:
        raise _Usage
    return read


def _policy(domain: Domain) -> OPA:
    file = (domain.directory / POLICY).resolve()
    if not file.is_relative_to(domain.directory.resolve()):  # it is not of the domain: nothing is there to ask
        file = domain.directory / POLICY / "none"
    return OPA(file, DECISION)


def _reconciled(ctx: cli.Context, operation: str) -> dict[str, Any]:
    with closing(_read(ctx.journal_path)) as copy:
        return {"dry_run": True, "observations": ctx.runtime.reconcile(copy, dry_run=True, operation=operation)}  # type: ignore[call-arg]


def _recorded(ctx: cli.Context, action: str, record: Mapping[str, Any], seen: Seen) -> Any:
    """What was asked, on the revision that was judged. Only here is the journal opened to be written."""
    if action == "reconcile":
        return {"observations": ctx.runtime.reconcile(  # type: ignore[call-arg]
            ctx.journal, operation=record["operation_id"], revision=seen.revision)}
    return ctx.ask(_event(action), record, command=action, revision=seen.revision)


def _answer(ctx: cli.Context, action: str, role: str, allows: Mapping[str, Any],
            agent: Callable[[Mapping[str, Any]], str | None], actions: Mapping[str, Asked]) -> dict[str, Any]:
    """``allows``: the role as the profile declares it."""
    asked, args = actions[action], ctx.args
    profile, domain, runtime = ctx._resolved
    record = None
    if asked.operation:
        with closing(_read(ctx.journal_path)) as copy:
            record = copy.get(args.operation) or copy.by_dispatch(args.operation)
        if record is None or (record["domain"], record["profile"]) != (runtime.domain, profile.name):
            return refused("UNKNOWN_OPERATION")
    elif asked.of and args.operation is not None:
        with closing(_read(ctx.journal_path)) as copy:
            named = copy.get(args.operation)
        if named is None or (named["domain"], named["profile"]) != (runtime.domain, profile.name):
            return refused("UNKNOWN_OPERATION")
    gate = Gate(role, allows["actions"], _policy(domain), lambda: agent(allows) if asked.kind == LOCAL else None, actions)
    target = record["target"] if record is not None else getattr(args, "target", "")
    machine = getattr(runtime, "role_machine", None)
    if action.startswith("reconcile") and (machine is None or "reconcile" not in machine.events):
        return refused("NOT_MEDIATED")  # neither can it be asked of one operation
    if record is not None and action == "reconcile --dry-run":
        return gate.ask(action, target, lambda _: _reconciled(ctx, record["operation_id"]))
    if record is None or asked.kind == QUERY:
        return gate.ask(action, target, lambda _: args.handler(ctx))
    event = _event(action)
    if machine is None or event not in machine.events:
        return refused("NOT_MEDIATED")

    def observe() -> Seen:
        with closing(_read(ctx.journal_path)) as copy:
            now, revision = copy.current(record["operation_id"])
            return Seen(now["state"], revision, runtime.role_facts(copy, profile, now, event))  # type: ignore[attr-defined]
    return gate.ask(action, target, lambda seen: _recorded(ctx, action, record, seen), machine=machine, observe=observe)


def main(argv: Iterable[str], *, runtimes: Iterable[Runtime], config_dir: Path, state_dir: Path, extensions: Iterable[Any] = (),
         agent: Callable[[Mapping[str, Any]], str | None] = lambda role: None) -> int:
    """``--role ROLE --profile NAME COMMAND ...``. Everything else is given by the host, and nothing of it by who asks.

    The actions of the role are in the profile, and only restrict. ``agent``: who acts, as the host observed it, given what the
    profile says of the role. It is asked only of what records.
    """
    runtimes, extensions = tuple(runtimes), tuple(extensions)
    told: dict[str, Any] = {"action": None, "role": None}
    try:
        composition, actions = Composition(runtimes, extensions, cli.COMMANDS), offered(extensions)
        role, name, words = _asked(list(argv))
        action, given = _action(words, actions)
        told["action"] = action
        if action is None:
            return _told(refused("UNKNOWN_ACTION"), told, 2)
        asked = actions[action]
        if asked.kind == SENSITIVE:
            return _told(refused("HUMAN_ONLY", command=asked.person), told, 2)
        read = _readings(action, given, name, composition, runtimes, actions)
        layout = cli.ConfigLayout(Path(config_dir).expanduser())
        profile, _, chosen = composition.resolve(layout.profile(name), layout.domains_dir)
        roles, domain = declared(profile.config, actions), chosen.domain
        told["role"] = role if role in roles else None  # what nobody declared is not told again
        if domain not in read:  # an option of another domain: it is no invocation, whoever asks
            raise _Usage
        if role not in roles or action not in roles[role]["actions"]:
            return _told(refused("NOT_OF_ROLE"), told, 2)
        args = read[domain]
        args.config_dir, args.state_dir, args.authorization, args.config = Path(config_dir), Path(state_dir), None, None
        ctx = (_Query if asked.kind == QUERY else cli.Context)(args, composition)
        answer = _answer(ctx, action, role, roles[role], agent, actions)
        if answer["status"] != "done":
            return _told(answer, told, 2)
        result = answer["result"]
        if action == "status":
            answer["result"] = result = {**result, "pending_elsewhere": ctx.journal.elsewhere}  # type: ignore[attr-defined]
        if asked.kind == QUERY:
            with closing(JournalReading(ctx.journal_path)) as copy:
                answer["journal"] = {"exists": copy.exists, "available": copy.available}
        return _told(answer, told, cli.code(args, result))
    except _Usage:
        return _told({"status": "error", "type": "UsageError", "message": "not an invocation of this entry",
                      "note": "Nothing was evaluated."}, told, 1)
    except Exception as exc:
        return cli._failed(exc, **told)


def _told(answer: Mapping[str, Any], told: Mapping[str, Any], code: int) -> int:
    print(cli._json({**told, **answer}))
    return code
