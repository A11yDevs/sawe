"""Generic SAWE command line.

The kernel owns these commands, how a profile leads to a domain, policy evaluation
and the durable journal. What a target means, the options that describe it, the
observers, the executors and any other command come from the host: see
``sawe.composition``.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from contextlib import closing
from functools import cached_property
from pathlib import Path
from typing import Any, Iterable, Mapping, NoReturn, Sequence

from . import context, guided, planning, planning_binding, planning_ir
from .composition import Composition, CompositionError, Extension, Runtime
from .contracts import RULES, semantics
from .domain import Domain, DomainError, load_domain
from .engine import Action, Capability, Decision, Engine
from .journal import VERSION, Journal, JournalReading, OperationExistsError
from .layout import ConfigLayout, default_state_root
from .opa import OPA
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain
from .rules import RuleError

# Names no extension may take, also when a composition does not offer the command.
COMMANDS = ("domain", "profile", "next", "context", "plan", "step", "operation", "status", "doctor", "reconcile", "check", "dispatch", "demo",
            "model")


class DemoPolicy:
    def evaluate(self, action, facts):
        ok = action.name == "validate_file" and facts.get("exists") is True
        return Decision(ok, () if ok else ("FILE_MISSING",))


def demo(path: Path):
    engine = Engine(DemoPolicy(), {"validate_file": Capability(
        lambda _: {"exists": path.is_file()},
        lambda _: {"bytes": len(path.read_bytes())})})
    return engine.run(Action("validate_file", str(path)), execute=True)


class Context:
    """One invocation, as its handler sees it. Nothing is read or opened before it is asked for."""

    # (domain, profile) of the only operations that may be shown, when a role asks; None for a person, who sees them all.
    owner: tuple[str, str] | None = None

    def __init__(self, args: argparse.Namespace, composition: Composition):
        self.args, self.composition = args, composition
        self.layout = ConfigLayout(Path(args.config_dir).expanduser())
        self.journal_path = Path(args.state_dir).expanduser() / "journal.db"

    @cached_property
    def journal(self) -> Journal:
        return Journal(self.journal_path)

    @cached_property
    def _resolved(self) -> tuple[ProjectProfile, Domain, Runtime]:
        name = getattr(self.args, "profile", None)
        if not name:
            raise ValueError("give --profile NAME (see: sawe profile list)")
        found = self.composition.resolve(self.layout.profile(name), self.layout.domains_dir)
        extension = getattr(self.args, "extension", None)
        if extension is not None and extension.domain not in (None, found[2].domain):
            raise ProfileError(f"{extension.namespace} is for {extension.domain}; profile {name} is of {found[2].domain}")
        try:
            named = "configuration" in self.authorization
        except (OSError, ValueError):  # it is said to who asks for the authorization
            named = False
        if named:  # before anything else is read: a grant given meanwhile is not of what this process loaded (C3g)
            found[0].configuration.hold()
        return found

    @property
    def profile(self) -> ProjectProfile:
        return self._resolved[0]

    @property
    def runtime(self) -> Runtime:
        """The domain of the profile. There is no other way to it, and no default."""
        return self._resolved[2]

    @cached_property
    def authorization(self) -> dict[str, Any]:
        chosen = self.args.authorization or self.args.config
        path = Path(chosen).expanduser() if chosen else self.layout.authorization_file
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("authorization must be an object")
        return data

    def ask(self, method: str, *given: Any, command: str, journal: Journal | None = None, **parameters: Any) -> Any:
        """The answer of the domain of the profile to a command that every domain may have."""
        answer = getattr(self.runtime, method, None)
        if answer is None:
            raise ValueError(f"{self.runtime.domain} does not support {command}")
        return answer(self.journal if journal is None else journal, self.profile, *given, **parameters, **self.parameters(command))

    def parameters(self, command: str) -> dict[str, Any]:
        return self.runtime.parameters(command, self.args) if hasattr(self.runtime, "parameters") else {}

    def shown(self, row: Mapping[str, Any]) -> Mapping[str, Any]:
        runtime = self.composition.of(row["domain"])
        return runtime.record(row) if hasattr(runtime, "record") else dict(row)

    def settling(self, operation: str) -> str | None:
        """The command that authorizes closing an uncertain attempt, on the configuration and the state of this one."""
        given = [x for option, value, default in (
            ("--config-dir", self.args.config_dir, ConfigLayout().root), ("--state-dir", self.args.state_dir, default_state_root()))
            if value != default for x in (option, str(value))]
        told = getattr(self.runtime, "settling", None)
        return None if told is None else told(operation, self.profile.name, given)

    def perform(self, capability: str | None, target: str, parameters: Mapping[str, Any] | None = None, *,
                live: bool = False, basis: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Evaluate one capability under the policy of its domain and, only if ``live``, execute it.

        It is the one way from a command to an effect.
        """
        profile, domain, runtime = self._resolved
        requested = capability or (next(iter(domain.capabilities)) if len(domain.capabilities) == 1 else None)
        if requested is None or requested not in domain.capabilities:
            raise ValueError(f"give --capability ({', '.join(sorted(domain.capabilities))})")
        spec, parameters = domain.capabilities[requested], dict(parameters or {})
        registered = runtime.capability(spec["adapter"], requested, spec, profile=profile, parameters=parameters,
                                        authorization=self.authorization, journal=self.journal)
        engine = Engine(OPA(domain.policy.file, domain.policy.query), {requested: registered})
        try:
            return engine.run(Action(requested, target, parameters, basis=basis), execute=live)
        except Exception as exc:
            operation = getattr(exc, "uncertain", None)  # said by ``coordination.attempt``
            if operation is not None and (command := self.settling(operation)) is not None:
                exc.advice = (f"{operation} is uncertain. If the executor says that nothing started, or that the task was not"
                              f" delivered, a human authorizes closing it with: {command}")
            if (operation := getattr(exc, "not_committed", None)) is not None:
                exc.advice = (f"{operation} is not_committed: nothing was started, so there is nothing to close."
                              " Another attempt of its work has to supersede it")
            raise


# --- the commands every composition may have ---

def _domain(ctx: Context) -> Mapping[str, Any]:
    if ctx.args.domain_cmd == "list":
        return {"domains": ctx.layout.list_domains()}
    domain = load_domain(ctx.layout.domain(ctx.args.name))
    return {
        "name": domain.name, "version": domain.version, "description": domain.description,
        "directory": str(domain.directory),
        "policy": {"file": str(domain.policy.file), "query": domain.policy.query},
        "capabilities": {name: {"adapter": spec["adapter"]} for name, spec in sorted(domain.capabilities.items())},
    }


def _described(ctx: Context, name: str) -> tuple[ProjectProfile, Domain, Runtime | None]:
    """A profile that is only looked at: its domain may be none of this composition."""
    path = ctx.layout.profile(name)
    profile = load_profile(path)
    domain = resolve_domain(profile, ctx.layout.domains_dir)
    try:
        runtime = ctx.composition.select(domain)
    except ProfileError:
        return profile, domain, None
    return load_profile(path, getattr(runtime, "attestations", ())), domain, runtime


def _profile(ctx: Context) -> Mapping[str, Any]:
    if ctx.args.profile_cmd == "list":
        return {"profiles": ctx.layout.list_profiles()}
    profile, domain, _ = _described(ctx, ctx.args.name)
    return {"name": profile.name, "file": str(profile.file), "domain": domain.name, "config_keys": sorted(profile.config)}


def _next(ctx: Context) -> Mapping[str, Any]:
    result = ctx.ask("next", ctx.args.target, command="next")
    return ctx.runtime.compact(result) if ctx.args.compact else result


def _context(ctx: Context) -> Mapping[str, Any]:
    # A copy of the journal as it is now: the one in use is neither created nor written.
    with closing(JournalReading(ctx.journal_path)) as journal:
        result = ctx.ask("context", ctx.args.target, command="context", journal=journal)
    return context.compact(result) if ctx.args.compact else result


def _plan(ctx: Context) -> Mapping[str, Any]:
    """A plan in shadow mode, over a copy of the journal: nothing is created, written or executed."""
    limits = planning.Limits(ctx.args.max_depth, ctx.args.max_states)
    # A runtime that says it supports bindings (S-2a) plans with the capabilities its domain declares, and checks,
    # when asked, each action against them and against what it installed. Asking another is refused before reading.
    _, domain, runtime = ctx._resolved
    bound = {}
    if getattr(runtime, "supports_bindings", False) is True:
        bound = {"declared": planning_binding.declared_of(domain), "bindings": ctx.args.bindings}
    elif ctx.args.bindings:
        raise ValueError(f"{runtime.domain} does not support --bindings")
    with closing(JournalReading(ctx.journal_path)) as journal:
        result = dict(ctx.ask("plan", ctx.args.target, command="plan", journal=journal, goal=ctx.args.goal,
                              limits=limits, **bound))
    result.pop("qualified_reading", None)
    if not ctx.args.pddl and isinstance(result.get("pddl"), Mapping):  # the digests always; the texts when asked
        result["pddl"] = {k: v for k, v in result["pddl"].items() if k.endswith("_sha256")}
    if not ctx.args.ir and isinstance(result.get("model"), Mapping):  # the model's digests always; its parts when asked
        result["model"] = {k: v for k, v in result["model"].items() if k not in ("domain", "problem")}
    return result


def _step(ctx: Context) -> Mapping[str, Any]:
    """One guided step (G-1): propose without writing, or with ``--confirm`` and ``--live`` recheck and perform."""
    live, confirm = bool(getattr(ctx.args, "live", False)), getattr(ctx.args, "confirm", None)
    if live and not confirm:
        raise ValueError("--live requires --confirm SHA256")
    if confirm and not live:
        raise ValueError("--confirm requires --live")
    profile, domain, runtime = ctx._resolved
    if getattr(runtime, "supports_guided", False) is not True or not callable(getattr(runtime, "guided_parameters", None)):
        raise ValueError(f"{runtime.domain} does not support step")
    if getattr(runtime, "supports_bindings", False) is not True:
        raise ValueError(f"{runtime.domain} does not support --bindings")
    limits = planning.Limits(ctx.args.max_depth, ctx.args.max_states)
    offered = {"operation show"}
    if ctx.composition.offers("track") and hasattr(runtime, "track"):
        offered.add("operation track")
    if ctx.composition.offers("reconcile") and hasattr(runtime, "reconcile"):
        offered.add("reconcile")
    if ctx.composition.offers("recover") and hasattr(runtime, "recover"):
        offered.add("operation recover")
    with closing(JournalReading(ctx.journal_path)) as journal:
        answer = dict(ctx.ask("plan", ctx.args.target, command="plan", journal=journal, goal=ctx.args.goal,
                              limits=limits, declared=planning_binding.declared_of(domain), bindings=True,
                              include_qualified=True))
    if answer.get("status") == "goal_satisfied":
        goal = answer.get("goal")
        return {
            "guided": True,
            "status": "goal_satisfied",
            "work_unit": {"domain": answer.get("domain"), "id": answer.get("work_unit")},
            "goal": goal["name"] if isinstance(goal, Mapping) else goal,
            "reasons": [],
            "comparison": answer.get("comparison"),
        }
    failed = guided.guards(answer)
    if failed:
        ops = guided.pending_operations(answer, offered=offered)
        if ops and callable(getattr(runtime, "guided_operations", None)):
            with closing(JournalReading(ctx.journal_path)) as journal:
                ops = runtime.guided_operations(journal, ops)
        return {
            "guided": True,
            "status": "refused" if live else "blocked",
            "reasons": failed,
            "proposal": None,
            "proposal_sha256": None,
            **({"plan_status": answer.get("status")} if "status" in answer else {}),
            **({"operations": ops} if ops else {}),
        }
    first = answer["steps"][0]
    try:
        capability, params = runtime.guided_parameters(first, answer, profile, ctx.args.target, **ctx.parameters("step"))
    except guided.Blocked as exc:
        return {"guided": True, "status": "refused" if live else "blocked", "reasons": [exc.reason], "proposal": None,
                "proposal_sha256": None, "plan_status": answer.get("status")}
    prop = guided.proposal(answer, capability, params, target=ctx.args.target)
    digest = guided.proposal_sha256(prop)
    if not live:
        return {"guided": True, "status": "proposed", "proposal": prop, "proposal_sha256": digest, "reasons": []}
    mismatch = guided.guards(answer, confirm=confirm, proposal_digest=digest)
    if mismatch:
        return {"guided": True, "status": "refused", "reasons": mismatch, "proposal": prop, "proposal_sha256": digest}
    recorded_basis = guided.basis(prop=prop, answer=answer, proposal_digest=digest, authorization=ctx.authorization)
    try:
        performed = ctx.perform(capability, ctx.args.target, params, live=True, basis=recorded_basis)
    except OperationExistsError as exc:
        return {
            "guided": True,
            "status": "refused",
            "reasons": [{"code": "operation_exists", "operation_id": exc.operation_id, "state": exc.state}],
            "proposal": prop,
            "proposal_sha256": digest,
            "operations": [{"operation_id": exc.operation_id, "state": exc.state, "commands": ["operation show"]}],
        }
    if performed.get("status") == "denied":
        return {"guided": True, "status": "denied", "reasons": list(performed.get("reasons") or ()),
                **({"notes": performed["notes"]} if "notes" in performed else {}),
                "proposal": prop, "proposal_sha256": digest}
    op_id = (performed.get("operation_id")
             or (performed.get("receipt") or {}).get("operation_id")
             or ctx.journal.by_guided_proposal(digest))
    return {"guided": True, **performed, "operation_id": op_id, "proposal": prop, "proposal_sha256": digest}


def _perform(ctx: Context) -> Mapping[str, Any]:
    return ctx.perform(ctx.args.capability, ctx.args.target, ctx.parameters(ctx.args.cmd),
                       live=getattr(ctx.args, "live", False))


def _register(ctx: Context) -> Mapping[str, Any]:
    return ctx.ask("register", ctx.args.target, ctx.args.dispatch, ctx.args.purpose, command="operation register",
                   authorization=ctx.authorization)


def _record(ctx: Context) -> dict[str, Any]:
    record = ctx.journal.get(ctx.args.operation) or ctx.journal.by_dispatch(ctx.args.operation)
    if record is None:
        raise ValueError(f"unknown operation: {ctx.args.operation}")
    return record


def _show(ctx: Context) -> Mapping[str, Any]:
    record = _record(ctx)
    expectation = json.loads(record["expectation"] or "null")
    return {**ctx.shown(record), **({"judged_by": semantics(expectation)} if expectation else {}), "expectation": expectation,
            "observation": json.loads(record["observation"] or "null"),
            "events": ctx.journal.events(record["operation_id"])}


def _followed(method: str, *given: str):
    def handler(ctx: Context) -> Mapping[str, Any]:
        record = _record(ctx)
        if record["domain"] != ctx.runtime.domain:
            raise ProfileError(f"{record['operation_id']} is of domain {record['domain'] or 'unknown'};"
                               f" profile {ctx.profile.name} is of {ctx.runtime.domain}")
        if record["profile"] != ctx.profile.name:
            raise ProfileError(f"{record['operation_id']} belongs to profile {record['profile']}")
        return ctx.ask(method, record, *(getattr(ctx.args if name != "authorization" else ctx, name) for name in given),
                       command=f"operation {method}")
    return handler


def _recover(ctx: Context) -> Mapping[str, Any]:
    """S-1b3: candidates are listed; a receipt is recovered only for the one named, with a human authorization.

    ``--not-started`` (#114) says the opposite, that there is nothing to name: the executor has to prove it, and a human
    to authorize it."""
    record = _record(ctx)
    if record["domain"] != ctx.runtime.domain or record["profile"] != ctx.profile.name:
        raise ProfileError(f"{record['operation_id']} is not of profile {ctx.profile.name}")
    dispatch, reason = ctx.args.dispatch, ctx.args.reason
    if ctx.args.not_started:
        if not (reason or "").strip():
            raise ValueError("--not-started needs a --reason")
        if dispatch is not None:
            raise ValueError("--not-started says that there is no dispatch to name: it does not go with --dispatch")
        asked = {"command": "operation recover --not-started", "settling": ctx.settling(record["operation_id"])}
        if not ctx.args.dry_run:
            return ctx.ask("not_started", record, reason, ctx.authorization, **asked)
        with closing(JournalReading(ctx.journal_path)) as copy:
            return ctx.ask("not_started", record, reason, {}, reading=copy, **asked)
    if not ctx.args.dry_run:
        return ctx.ask("recover", record, dispatch, reason, ctx.authorization, command="operation recover")
    with closing(JournalReading(ctx.journal_path)) as copy:
        return ctx.ask("recover", record, dispatch, reason, ctx.authorization, command="operation recover",
                       dry_run=True, reading=copy)


def _close(ctx: Context) -> Mapping[str, Any]:
    """An ended operation is given up; with ``--undelivered`` (#114), one whose task did not reach its executor; with
    ``--unanswered``, one held by a call that nobody knows the end of."""
    method = next((name for name in ("undelivered", "unanswered") if getattr(ctx.args, name) is not None), None)
    if method is None:
        return _followed("close", "reason", "authorization")(ctx)
    record = _record(ctx)
    if record["domain"] != ctx.runtime.domain or record["profile"] != ctx.profile.name:
        raise ProfileError(f"{record['operation_id']} is not of profile {ctx.profile.name}")
    return ctx.ask(method, record, getattr(ctx.args, method), ctx.args.reason, ctx.authorization,
                   command=f"operation close --{method}", settling=ctx.settling(record["operation_id"]))


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not a number of JSON")


def _verify_model(ctx: Context) -> Mapping[str, Any]:
    """S-3b: whether a saved answer of ``sawe plan --ir`` is a well-formed model and the one its digests and PDDL say.

    It reads the file and nothing else: no journal, no profile, no authorization, no runtime, and it writes nothing.
    A file that cannot be read as a JSON object is an error, told without its content."""
    path = Path(ctx.args.file).expanduser()
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not text in UTF-8") from None
    try:
        saved = json.loads(text, parse_constant=_refuse_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not JSON: line {exc.lineno}, column {exc.colno}") from None
    if not isinstance(saved, dict):
        raise ValueError(f"{path} is not a JSON object: a model is verified from an answer of sawe plan --ir")
    return planning_ir.verify(saved)


def _status(ctx: Context) -> Mapping[str, Any]:
    states = {r.domain: r.status(ctx.journal) for r in ctx.composition.runtimes if hasattr(r, "status")}
    several = len(ctx.composition.runtimes) > 1
    return {"journal": ctx.journal.summary(), "pending": [ctx.shown(r) for r in ctx.journal.pending()],
            **({"runtimes": states} if several else {"runtime": state for state in states.values()})}


def _reconcile(ctx: Context) -> Mapping[str, Any]:
    runtimes = [r for r in ctx.composition.runtimes if hasattr(r, "reconcile")]
    if not getattr(ctx.args, "dry_run", False):
        return {"observations": [seen for r in runtimes for seen in r.reconcile(ctx.journal)]}
    # The same decisions, on a copy of the journal: nothing is written, and what would be is said (S-1b2, D-R4).
    refused = [r.domain for r in runtimes if getattr(r, "supports_dry_run", False) is not True]
    if refused:
        raise ValueError(f"{', '.join(refused)} does not support --dry-run")
    with closing(JournalReading(ctx.journal_path)) as journal:
        return {"dry_run": True, "observations": [seen for r in runtimes for seen in r.reconcile(journal, dry_run=True)]}


def _doctor(ctx: Context) -> Mapping[str, Any]:
    layout, checks = ctx.layout, []
    checks.append({"check": "config-dir", "ok": layout.root.is_dir(), "path": str(layout.root)})
    for name in layout.list_domains():
        try:
            load_domain(layout.domain(name))
            checks.append({"check": f"domain:{name}", "ok": True})
        except DomainError as exc:
            checks.append({"check": f"domain:{name}", "ok": False, "detail": str(exc)})
    for name in layout.list_profiles():
        try:
            runtime = _described(ctx, name)[2]
            checks.append({"check": f"profile:{name}", "ok": True, "runtime": runtime and runtime.domain})
        except ProfileError as exc:
            checks.append({"check": f"profile:{name}", "ok": False, "detail": str(exc)})
    try:
        checks.append({"check": "rules", "ok": True, "versions": RULES.conclude((), ()).trace["rules"]})
    except RuleError as exc:
        checks.append({"check": "rules", "ok": False, "detail": str(exc)})
    checks.append({"check": "opa", "ok": shutil.which("opa") is not None})
    ok = Journal.compatible(ctx.journal_path) is not False
    checks.append({"check": "journal", "ok": ok, **({} if ok else {"detail": f"this SAWE needs format {VERSION}"})})
    for runtime in ctx.composition.runtimes:
        if hasattr(runtime, "doctor"):
            checks.extend(runtime.doctor(layout))
    return {"checks": checks}


class _Parser(argparse.ArgumentParser):
    """A command line that cannot be read is an error (1), never a denial (2). Its subcommands are of this class too."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        print(_json({"status": "error", "type": "UsageError", "message": f"{self.prog}: {message}",
                     "note": "Nothing was evaluated."}))
        self.exit(1)


def _exact(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Options only by their whole name, in every command, whoever made its parser.

    An abbreviation would pass any rule that looks for the name, such as a permission.
    """
    parser.allow_abbrev = False
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for command in action.choices.values():
                _exact(command)
    return parser


def _parser(composition: Composition, selected: Runtime | None, made: type[_Parser] = _Parser) -> argparse.ArgumentParser:
    """The commands of this composition, with the options that ``selected`` adds to the common ones."""
    def extend(command: str, parser: argparse.ArgumentParser) -> None:
        if hasattr(selected, "options"):
            selected.options(command, parser)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config-dir", type=Path, default=argparse.SUPPRESS,
                        help="configuration root (default: ~/.config/sawe)")
    common.add_argument("--state-dir", type=Path, default=argparse.SUPPRESS,
                        help="journal directory (default: $XDG_STATE_HOME/sawe)")
    common.add_argument("--authorization", type=Path, default=argparse.SUPPRESS,
                        help="authorization file (default: <config-dir>/pilot.json)")
    common.add_argument("--config", type=Path, default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    parser = made(prog="sawe")
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    parser.add_argument("--state-dir", type=Path, default=default_state_root())
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="cmd", required=True)

    domain = sub.add_parser("domain", parents=[common], help="list or show external domain definitions")
    domain.set_defaults(handler=_domain)
    domain_sub = domain.add_subparsers(dest="domain_cmd", required=True)
    domain_sub.add_parser("list", parents=[common])
    show = domain_sub.add_parser("show", parents=[common])
    show.add_argument("name")

    profile = sub.add_parser("profile", parents=[common], help="list or show project profiles")
    profile.set_defaults(handler=_profile)
    profile_sub = profile.add_subparsers(dest="profile_cmd", required=True)
    profile_sub.add_parser("list", parents=[common])
    pshow = profile_sub.add_parser("show", parents=[common])
    pshow.add_argument("name")

    def add(commands, name: str, handler, help: str, *, target: bool = False, operation: bool = False,
            profile: bool | None = None) -> argparse.ArgumentParser:
        """``profile``: whether it is required; None if the command takes none."""
        found = commands.add_parser(name, parents=[common], help=help)
        found.set_defaults(handler=handler)
        if target:
            found.add_argument("target", help="the work, as its domain names it")
        if operation:
            found.add_argument("operation", help="operation or dispatch id")
        if profile is not None:
            found.add_argument("--profile", required=profile, help="project profile name")
        return found

    if composition.offers("next"):
        nxt = add(sub, "next", _next, "read-only next transition of one piece of work", target=True, profile=True)
        if composition.offers("compact"):
            nxt.add_argument("--compact", action="store_true",
                             help="only the decision, its impediments and evidence references")
        else:
            nxt.set_defaults(compact=False)
        extend("next", nxt)
    if composition.offers("context"):
        seen = add(sub, "context", _context, "what is known of one piece of work, its sources and gaps; writes nothing",
                   target=True, profile=True)
        seen.add_argument("--compact", action="store_true", help="without what only a diagnosis needs")
        extend("context", seen)
    if composition.offers("plan"):
        planned = add(sub, "plan", _plan, "shadow plan for one piece of work, compared with next; "
                      "writes and executes nothing", target=True, profile=True)
        planned.add_argument("--goal", help="goal of the planning catalog (default: the catalog's)")
        planned.add_argument("--max-depth", type=int, default=planning.Limits.max_depth)
        planned.add_argument("--max-states", type=int, default=planning.Limits.max_states)
        planned.add_argument("--pddl", action="store_true", help="include the domain and problem texts")
        planned.add_argument("--ir", action="store_true", help="include the domain and problem of the planning IR (S-3a)")
        planned.add_argument("--bindings", action="store_true",
                             help="diagnostic (S-2a): what each action is bound to, declared and installed; changes no plan")
        extend("plan", planned)
        step = add(sub, "step", _step, "guided next step for one piece of work; without --live, proposes and writes nothing",
                   target=True, profile=True)
        step.add_argument("--goal", help="goal of the planning catalog (default: the catalog's)")
        step.add_argument("--max-depth", type=int, default=planning.Limits.max_depth)
        step.add_argument("--max-states", type=int, default=planning.Limits.max_states)
        step.add_argument("--confirm", help="proposal_sha256 confirmed by a human (required with --live)")
        step.add_argument("--live", action="store_true", help="operator-only; default is propose without writing")
        extend("step", step)
    operation = sub.add_parser("operation", parents=[common],
                               help="follow operations dispatched outside SAWE; never dispatches")
    operations = operation.add_subparsers(dest="operation_cmd", required=True)
    if composition.offers("register"):
        register = add(operations, "register", _register, "record a dispatch that already happened",
                       target=True, profile=True)
        register.add_argument("--dispatch", required=True, help="dispatch id given by the orchestrator")
        register.add_argument("--purpose", required=True, help="purpose configured in the profile")
        extend("operation register", register)
    if composition.offers("track"):
        add(operations, "track", _followed("track"), "observe the worker, its delivery and objective",
            operation=True, profile=True)
    if composition.offers("associate"):
        extend("operation associate", add(operations, "associate", _followed("associate"),
                                          "tell what resource came out of an operation", operation=True, profile=True))
    add(operations, "show", _show, "recorded operation and its events", operation=True)
    if composition.offers("recover"):
        recovering = add(operations, "recover", _recover, "list the candidates for the receipt of an uncertain attempt;"
                         " record the one a human names, with an authorization", operation=True, profile=True)
        recovering.add_argument("--dispatch", help="the dispatch a human names (never chosen by SAWE)")
        recovering.add_argument("--not-started", action="store_true",
                                help="settle an attempt that started nothing, if the executor proves it and a human authorized it")
        recovering.add_argument("--reason", help="why, required with --dispatch and with --not-started")
        recovering.add_argument("--dry-run", action="store_true", help="decide on a copy of the journal; write nothing")
    if composition.offers("close"):
        close = add(operations, "close", _close,
                    "give up an ended operation; needs a human authorization", operation=True, profile=True)
        close.add_argument("--reason", required=True)
        doubtful = close.add_mutually_exclusive_group()
        doubtful.add_argument("--undelivered", metavar="DISPATCH", help="give up an uncertain attempt whose only dispatch, this"
                              " one, failed before its task was delivered: that it ran nothing is not proven")
        doubtful.add_argument("--unanswered", metavar="CALL", help="give up an ended operation whose only call without an"
                              " answer is this one: that it had no effect is not proven")
    model = sub.add_parser("model", parents=[common], help="verify a planning model that sawe plan --ir emitted")
    models = model.add_subparsers(dest="model_cmd", required=True)
    verifying = add(models, "verify", _verify_model, "whether a saved answer of sawe plan --ir is a well-formed model,"
                    " with the digests and PDDL it says; reads the file only")
    verifying.add_argument("file", help="the answer of sawe plan --ir, with or without --pddl")
    add(sub, "status", _status, "operations in the journal")
    add(sub, "doctor", _doctor, "check installation, configuration and dependencies")
    if composition.offers("reconcile"):
        reconciling = add(sub, "reconcile", _reconcile, "reconcile pending operations with the environment")
        reconciling.add_argument("--dry-run", action="store_true",
                                 help="decide on a copy of the journal and write nothing; say what would be written")
    if composition.offers("capability"):
        for name, text in (("check", "evaluate whether a capability may be executed"),
                           ("dispatch", "evaluate a capability and, with --live, execute it")):
            p = add(sub, name, _perform, text, target=True, profile=False)
            p.add_argument("--capability", help="capability when the domain declares several")
            extend(name, p)
            if name == "dispatch":
                p.add_argument("--live", action="store_true", help="operator-only; default is observe")
    add(sub, "demo", lambda ctx: demo(ctx.args.path), "local file domain; no executor or OPA required").add_argument(
        "path", type=Path)
    for extension in composition.extensions:
        own = sub.add_parser(extension.namespace, parents=[common], help=extension.help)
        own.set_defaults(extension=extension)
        try:
            extension.register_commands(own.add_subparsers(dest="extension_cmd", required=True), [common])
        except (argparse.ArgumentError, ValueError) as exc:  # which one depends on the Python
            raise CompositionError(f"{extension.namespace}: {exc}") from None
    return _exact(parser)


def _chosen(argv: list[str]) -> argparse.Namespace:
    """Profile and configuration of an invocation, before knowing which options its domain adds."""
    parser = _Parser(prog="sawe", add_help=False, allow_abbrev=False)
    parser.add_argument("--profile")
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    return parser.parse_known_args(argv)[0]


def _json(result: Any) -> str:
    """The answer as JSON that anybody can read, also if something recorded is not: that is told as it can be."""
    try:
        text = json.dumps(result, ensure_ascii=False, allow_nan=False)
        text.encode()
        return text
    except ValueError:  # a number that is none, or half of a character
        return json.dumps(json.loads(json.dumps(result), parse_constant=str))


def _failed(exc: Exception, **known: Any) -> int:
    # Never retry a possibly dispatched action. Check the journal and the executor.
    print(json.dumps({**known, "status": "error", "type": type(exc).__name__, "message": str(exc),
                      "note": " ".join(["Inspect the journal and the executor before retrying.",
                                        *([exc.advice] if hasattr(exc, "advice") else [])]),
                      **({"notes": exc.notes} if getattr(exc, "notes", None) else {}),
                      **getattr(exc, "told", {})}))  # what is shown and not recorded
    return 1


def code(args: argparse.Namespace, result: Any) -> int:
    """How an invocation that answered ``result`` ends."""
    if isinstance(result, dict) and result.get("status") in ("denied", "refused"):
        return 2
    if args.cmd == "doctor" and any(not c.get("ok") for c in result["checks"]):
        return 1
    if getattr(args, "operation_cmd", None) == "recover" and result.get("kind") not in (
            ("would_settle", "not_started") if args.not_started else ("list", "would_recover", "recover")):
        return 1
    if getattr(args, "operation_cmd", None) == "close" and (
            args.undelivered is not None or args.unanswered is not None) and result.get("kind") != "abandoned":
        return 1
    if args.cmd == "model" and result.get("status") != "verified":
        return 1
    return 0


def named(argv: Sequence[str]) -> bool:
    """Whether the word in the place of the command is a name with a version, as ``workflow.plan@1``: no command has ``@``."""
    words = iter(argv)
    for word in words:
        if not word.startswith("-"):
            return "@" in word
        if word in ("--profile", "--mode", "--config-dir", "--state-dir", "--authorization", "--config"):
            next(words, None)
    return False


def main(argv: Iterable[str] | None = None, *, runtimes: Iterable[Runtime] = (),
         extensions: Iterable[Extension] = ()) -> int:
    """``runtimes`` and ``extensions`` are all there is: nothing is discovered or imported by name."""
    argv = list(sys.argv[1:] if argv is None else argv)
    composition = Composition(runtimes, extensions, COMMANDS)
    selected, chosen = composition.runtimes[0] if len(composition.runtimes) == 1 else None, None
    if len(composition.runtimes) > 1:
        chosen = _chosen(argv)
        if chosen.profile:
            layout = ConfigLayout(chosen.config_dir.expanduser())
            try:
                selected = composition.resolve(layout.profile(chosen.profile), layout.domains_dir)[2]
            except (ValueError, OSError) as exc:
                if not {"-h", "--help"} & set(argv):  # help needs no valid profile
                    return _failed(exc)
    args = _parser(composition, selected).parse_args(argv)
    try:
        if chosen is not None and (getattr(args, "profile", None), args.config_dir) != (chosen.profile, chosen.config_dir):
            raise ValueError("--profile and --config-dir are ambiguous here: they choose the domain")
        if not callable(getattr(args, "handler", None)):
            raise CompositionError(f"{args.cmd}: the command has no handler")
        result = args.handler(Context(args, composition))
        print(_json(result))
        return code(args, result)
    except Exception as exc:
        return _failed(exc)
