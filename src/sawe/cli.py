"""Generic SAWE command line.

The kernel owns the commands, domain/profile resolution, policy evaluation and the
durable journal. What a target means, the options that describe it, the observers
and the executors come from a host, through the ``Runtime`` protocol below.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol

from .domain import Domain, DomainError, load_domain
from .engine import Action, Capability, Decision, Engine
from .journal import VERSION, Journal, Upgrade
from .layout import ConfigLayout, default_state_root
from .opa import OPA
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain


class Runtime(Protocol):
    """What a host provides: a domain, its observers and its executors.

    The kernel never imports a host, and targets are names only the host reads. A
    host may leave out the commands it does not support.
    """

    attestations: Iterable[str]  # fields only the authorization may carry
    upgrades: Mapping[int, Upgrade]  # journal formats this host can translate

    def options(self, command: str, parser: argparse.ArgumentParser) -> None:
        """Add the options of the domain to ``command``."""

    def parameters(self, command: str, args: argparse.Namespace) -> dict[str, Any]:
        """Those options, as the arguments of the method that answers ``command``."""

    def record(self, row: Mapping[str, Any]) -> Mapping[str, Any]:
        """A journal record in the words of the domain."""

    def capability(self, adapter: str, name: str, spec: Mapping[str, Any], *, profile: ProjectProfile,
                   authorization: Mapping[str, Any], parameters: Mapping[str, Any],
                   journal: Journal) -> Capability: ...

    def status(self, journal: Journal) -> Mapping[str, Any]: ...

    def reconcile(self, journal: Journal) -> list[Mapping[str, Any]]: ...

    def next(self, journal: Journal, profile: ProjectProfile, target: str) -> Mapping[str, Any]: ...

    def compact(self, result: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, *,
                 authorization: Mapping[str, Any], **parameters: Any) -> Mapping[str, Any]: ...

    def associate(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  **parameters: Any) -> Mapping[str, Any]: ...

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def close(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
              authorization: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def doctor(self, layout: ConfigLayout) -> list[Mapping[str, Any]]: ...


class DemoPolicy:
    def evaluate(self, action, facts):
        ok = action.name == "validate_file" and facts.get("exists") is True
        return Decision(ok, () if ok else ("FILE_MISSING",))


def demo(path: Path):
    engine = Engine(DemoPolicy(), {"validate_file": Capability(
        lambda _: {"exists": path.is_file()},
        lambda _: {"bytes": len(path.read_bytes())})})
    return engine.run(Action("validate_file", str(path)), execute=True)


def _layout(args) -> ConfigLayout:
    return ConfigLayout(Path(args.config_dir).expanduser())


def _authorization(args, layout: ConfigLayout) -> dict[str, Any]:
    chosen = args.authorization or args.config
    path = Path(chosen).expanduser() if chosen else layout.authorization_file
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("authorization must be an object")
    return data


def _profile(args, runtime: Runtime | None, name: str | None = None) -> ProjectProfile:
    if not (name or args.profile):
        raise ValueError("informe --profile NAME (veja: sawe profile list)")
    return load_profile(_layout(args).profile(name or args.profile), getattr(runtime, "attestations", ()))


def _shown(runtime: Runtime | None, row: Mapping[str, Any]) -> Mapping[str, Any]:
    return runtime.record(row) if hasattr(runtime, "record") else dict(row)


def _domain_summary(domain: Domain) -> dict[str, Any]:
    return {
        "name": domain.name, "version": domain.version, "description": domain.description,
        "directory": str(domain.directory),
        "policy": {"file": str(domain.policy.file), "query": domain.policy.query},
        "capabilities": {name: {"adapter": spec["adapter"]} for name, spec in sorted(domain.capabilities.items())},
    }


def _parser(runtime: Runtime | None = None) -> argparse.ArgumentParser:
    def extend(command: str, parser: argparse.ArgumentParser) -> None:
        if hasattr(runtime, "options"):
            runtime.options(command, parser)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config-dir", type=Path, default=argparse.SUPPRESS,
                        help="configuration root (default: ~/.config/sawe)")
    common.add_argument("--state-dir", type=Path, default=argparse.SUPPRESS,
                        help="journal directory (default: $XDG_STATE_HOME/sawe)")
    common.add_argument("--authorization", type=Path, default=argparse.SUPPRESS,
                        help="authorization file (default: <config-dir>/pilot.json)")
    common.add_argument("--config", type=Path, default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(prog="sawe")
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    parser.add_argument("--state-dir", type=Path, default=default_state_root())
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="cmd", required=True)

    domain = sub.add_parser("domain", parents=[common], help="list or show external domain definitions")
    domain_sub = domain.add_subparsers(dest="domain_cmd", required=True)
    domain_sub.add_parser("list", parents=[common])
    show = domain_sub.add_parser("show", parents=[common])
    show.add_argument("name")

    profile = sub.add_parser("profile", parents=[common], help="list or show project profiles")
    profile_sub = profile.add_subparsers(dest="profile_cmd", required=True)
    profile_sub.add_parser("list", parents=[common])
    pshow = profile_sub.add_parser("show", parents=[common])
    pshow.add_argument("name")

    nxt = sub.add_parser("next", parents=[common], help="read-only next transition of one piece of work")
    nxt.add_argument("target", help="the work, as its domain names it")
    nxt.add_argument("--compact", action="store_true",
                     help="only the decision, its impediments and evidence references")
    nxt.add_argument("--profile", required=True, help="project profile name")
    extend("next", nxt)
    operation = sub.add_parser("operation", parents=[common],
                               help="follow operations dispatched outside SAWE; never dispatches")
    operation_sub = operation.add_subparsers(dest="operation_cmd", required=True)
    register = operation_sub.add_parser("register", parents=[common], help="record a dispatch that already happened")
    register.add_argument("target", help="the work, as its domain names it")
    register.add_argument("--profile", required=True, help="project profile name")
    register.add_argument("--dispatch", required=True, help="dispatch id given by the orchestrator")
    register.add_argument("--purpose", required=True, help="purpose configured in the profile")
    extend("operation register", register)
    track = operation_sub.add_parser("track", parents=[common], help="observe the worker, its delivery and objective")
    track.add_argument("operation", help="operation or dispatch id")
    track.add_argument("--profile", required=True, help="project profile name")
    associate = operation_sub.add_parser("associate", parents=[common], help="tell what resource came out of an operation")
    associate.add_argument("operation", help="operation or dispatch id")
    associate.add_argument("--profile", required=True, help="project profile name")
    extend("operation associate", associate)
    show = operation_sub.add_parser("show", parents=[common], help="recorded operation and its events")
    show.add_argument("operation", help="operation or dispatch id")
    close = operation_sub.add_parser("close", parents=[common],
                                     help="give up an ended operation; needs a human authorization")
    close.add_argument("operation", help="operation or dispatch id")
    close.add_argument("--profile", required=True, help="project profile name")
    close.add_argument("--reason", required=True)
    journal = sub.add_parser("journal", parents=[common], help="format of the journal")
    migrate = journal.add_subparsers(dest="journal_cmd", required=True).add_parser(
        "migrate", parents=[common], help="bring a journal of an earlier release to this format, after a backup")
    migrate.add_argument("--check", action="store_true", help="try it on a temporary copy; change nothing")
    sub.add_parser("status", parents=[common], help="operations in the journal")
    sub.add_parser("doctor", parents=[common], help="check installation, configuration and dependencies")
    sub.add_parser("reconcile", parents=[common], help="reconcile pending operations with the environment")
    for name in ("check", "dispatch"):
        p = sub.add_parser(name, parents=[common])
        p.add_argument("target", help="the work, as its domain names it")
        p.add_argument("--profile", help="project profile name")
        p.add_argument("--capability", help="capability when the domain declares several")
        extend(name, p)
        if name == "dispatch":
            p.add_argument("--live", action="store_true", help="operator-only; default is observe")
    p = sub.add_parser("demo", parents=[common], help="local file domain; no executor or OPA required")
    p.add_argument("path", type=Path)
    return parser


def main(argv=None, *, runtime: Runtime | None = None) -> int:
    args = _parser(runtime).parse_args(argv)
    layout = _layout(args)
    try:
        if args.cmd == "demo":
            result = demo(args.path)
        elif args.cmd == "domain":
            result = ({"domains": layout.list_domains()} if args.domain_cmd == "list"
                      else _domain_summary(load_domain(layout.domain(args.name))))
        elif args.cmd == "profile":
            if args.profile_cmd == "list":
                result = {"profiles": layout.list_profiles()}
            else:
                profile = _profile(args, runtime, args.name)
                result = {"name": profile.name, "file": str(profile.file),
                          "domain": resolve_domain(profile, layout.domains_dir).name,
                          "config_keys": sorted(profile.config)}
        elif args.cmd == "doctor":
            result = {"checks": _doctor(layout, runtime, Path(args.state_dir).expanduser() / "journal.db")}
        elif args.cmd == "journal":
            result = Journal.migrate(Path(args.state_dir).expanduser() / "journal.db",
                                     getattr(runtime, "upgrades", {}), check=args.check)
        else:
            state_dir = Path(args.state_dir).expanduser()
            legacy = state_dir / "journal.json"
            journal = Journal(state_dir / "journal.db")
            if legacy.is_file():
                journal.migrate_legacy(legacy)
            if args.cmd == "status":
                result = {"journal": journal.summary(), "pending": [_shown(runtime, r) for r in journal.pending()],
                          **({"runtime": runtime.status(journal)} if runtime else {})}
            elif args.cmd == "next":
                if runtime is None:
                    raise ValueError("next requires an integration runtime")
                result = runtime.next(journal, _profile(args, runtime), args.target,
                                      **_parameters(runtime, "next", args))
                if args.compact:
                    result = runtime.compact(result)
            elif args.cmd == "operation":
                result = _operation(args, layout, journal, runtime)
            elif args.cmd == "reconcile":
                if runtime is None:
                    raise ValueError("reconcile requires an integration runtime")
                result = {"observations": runtime.reconcile(journal)}
            else:
                if runtime is None:
                    raise ValueError("check/dispatch require an integration runtime")
                profile = _profile(args, runtime)
                domain = resolve_domain(profile, layout.domains_dir)
                authorization = _authorization(args, layout)
                requested = args.capability or (next(iter(domain.capabilities)) if len(domain.capabilities) == 1 else None)
                if requested is None or requested not in domain.capabilities:
                    raise ValueError(f"informe --capability ({', '.join(sorted(domain.capabilities))})")
                parameters = _parameters(runtime, args.cmd, args)
                adapter = domain.capabilities[requested]["adapter"]
                capability = runtime.capability(adapter, requested, domain.capabilities[requested],
                                                profile=profile, authorization=authorization,
                                                parameters=parameters, journal=journal)
                engine = Engine(OPA(domain.policy.file, domain.policy.query), {requested: capability})
                result = engine.run(Action(requested, args.target, parameters), execute=getattr(args, "live", False))
        print(json.dumps(result, ensure_ascii=False))
        if isinstance(result, dict) and result.get("status") == "denied":
            return 2
        if args.cmd == "doctor" and any(not c.get("ok") for c in result.get("checks", [])):
            return 1
        return 0
    except Exception as exc:
        # Never retry a possibly dispatched action. Check the journal and the executor.
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc),
                          "note": "Inspect the journal and the executor before retrying."}))
        return 1


def _parameters(runtime: Runtime, command: str, args: argparse.Namespace) -> dict[str, Any]:
    return runtime.parameters(command, args) if hasattr(runtime, "parameters") else {}


def _operation(args, layout: ConfigLayout, journal: Journal, runtime: Runtime | None) -> Mapping[str, Any]:
    if args.operation_cmd == "register":
        if runtime is None:
            raise ValueError("operation register requires an integration runtime")
        return runtime.register(journal, _profile(args, runtime), args.target, args.dispatch, args.purpose,
                                authorization=_authorization(args, layout),
                                **_parameters(runtime, "operation register", args))
    record = journal.get(args.operation) or journal.by_dispatch(args.operation)
    if record is None:
        raise ValueError(f"unknown operation: {args.operation}")
    if args.operation_cmd != "show":
        if runtime is None:
            raise ValueError(f"operation {args.operation_cmd} requires an integration runtime")
        profile = _profile(args, runtime)
        if args.operation_cmd == "track":
            return runtime.track(journal, profile, record)
        if args.operation_cmd == "associate":
            return runtime.associate(journal, profile, record, **_parameters(runtime, "operation associate", args))
        return runtime.close(journal, profile, record, args.reason, _authorization(args, layout))
    return {**_shown(runtime, record), "expectation": json.loads(record["expectation"] or "null"),
            "observation": json.loads(record["observation"] or "null"),
            "events": journal.events(record["operation_id"])}


def _doctor(layout: ConfigLayout, runtime: Runtime | None, journal: Path) -> list[dict[str, Any]]:
    checks = []
    checks.append({"check": "config-dir", "ok": layout.root.is_dir(), "path": str(layout.root)})
    for name in layout.list_domains():
        try:
            load_domain(layout.domain(name))
            checks.append({"check": f"domain:{name}", "ok": True})
        except DomainError as exc:
            checks.append({"check": f"domain:{name}", "ok": False, "detail": str(exc)})
    for name in layout.list_profiles():
        try:
            profile = load_profile(layout.profile(name), getattr(runtime, "attestations", ()))
            resolve_domain(profile, layout.domains_dir)
            checks.append({"check": f"profile:{name}", "ok": True})
        except ProfileError as exc:
            checks.append({"check": f"profile:{name}", "ok": False, "detail": str(exc)})
    checks.append({"check": "opa", "ok": shutil.which("opa") is not None})
    version = Journal.version(journal)
    checks.append({"check": "journal", "ok": version in (None, VERSION), "version": version,
                   **({} if version in (None, VERSION) else {"detail": f"this SAWE needs format {VERSION}"})})
    if runtime is not None:
        checks.extend(runtime.doctor(layout))
    return checks
