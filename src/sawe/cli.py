"""Generic SAWE command line.

The kernel owns these commands, how a profile leads to a domain and the durable journal. What a target means, the options that describe it, the
observers and any other command come from the host: see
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

from . import context, planning, planning_ir
from .composition import Composition, CompositionError, Extension, Runtime
from .contracts import RULES, semantics
from .domain import Domain, DomainError, load_domain
from .engine import Action, Capability, Decision, Engine
from .journal import VERSION, Journal, JournalReading
from .layout import ConfigLayout, default_state_root
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain
from .rules import RuleError

# Names no extension may take, also when a composition does not offer the command.
COMMANDS = ("domain", "profile", "next", "context", "plan", "operation", "status", "doctor", "reconcile", "demo",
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
        return found

    @property
    def profile(self) -> ProjectProfile:
        return self._resolved[0]

    @property
    def runtime(self) -> Runtime:
        """The domain of the profile. There is no other way to it, and no default."""
        return self._resolved[2]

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


# --- the commands every composition may have ---

def _domain(ctx: Context) -> Mapping[str, Any]:
    if ctx.args.domain_cmd == "list":
        return {"domains": ctx.layout.list_domains()}
    domain = load_domain(ctx.layout.domain(ctx.args.name))
    return {
        "name": domain.name, "version": domain.version, "description": domain.description,
        "directory": str(domain.directory),
        "capabilities": sorted(domain.capabilities),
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
    return profile, domain, runtime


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
    with closing(JournalReading(ctx.journal_path)) as journal:
        result = dict(ctx.ask("plan", ctx.args.target, command="plan", journal=journal, goal=ctx.args.goal,
                              limits=limits, declared=ctx._resolved[1].capabilities))
    if not ctx.args.pddl and isinstance(result.get("pddl"), Mapping):  # the digests always; the texts when asked
        result["pddl"] = {k: v for k, v in result["pddl"].items() if k.endswith("_sha256")}
    if not ctx.args.ir and isinstance(result.get("model"), Mapping):  # the model's digests always; its parts when asked
        result["model"] = {k: v for k, v in result["model"].items() if k not in ("domain", "problem")}
    return result


def _register(ctx: Context) -> Mapping[str, Any]:
    return ctx.ask("register", ctx.args.target, ctx.args.dispatch, ctx.args.purpose, command="operation register")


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
        return ctx.ask(method, record, *(getattr(ctx.args, name) for name in given),
                       command=f"operation {method}")
    return handler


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

    parser = made(prog="sawe")
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    parser.add_argument("--state-dir", type=Path, default=default_state_root())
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
        extend("plan", planned)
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
    print(json.dumps({**known, "status": "error", "type": type(exc).__name__, "message": str(exc),
                      "note": "Inspect the journal and the executor before retrying."}))
    return 1


def code(args: argparse.Namespace, result: Any) -> int:
    """How an invocation that answered ``result`` ends."""
    if isinstance(result, dict) and result.get("status") in ("denied", "refused"):
        return 2
    if args.cmd == "doctor" and any(not c.get("ok") for c in result["checks"]):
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
        if word in ("--profile", "--consumer", "--mode", "--config-dir", "--state-dir"):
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
