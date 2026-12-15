import argparse
import json
from pathlib import Path
from sawe import Action, Capability, ConfigLayout, Decision, Engine, load_domain, load_profile, resolve_domain
from sawe.opa import OPA
from .adapter import OrcaDomain, validate_config
from .local import Journal

JOURNAL_DIR = Path.home() / ".local/state/sawe"


class DemoPolicy:
    def evaluate(self, action, facts):
        ok = action.name == "validate_file" and facts.get("exists") is True
        return Decision(ok, () if ok else ("FILE_MISSING",))


def demo(path):
    engine = Engine(DemoPolicy(), {"validate_file": Capability(
        lambda _: {"exists": path.is_file()},
        lambda _: {"bytes": len(path.read_bytes())})})
    return engine.run(Action("validate_file", str(path)), execute=True)


def _layout(args) -> ConfigLayout:
    return ConfigLayout(Path(args.config_dir).expanduser())


def _authorization(args, layout: ConfigLayout) -> Path:
    chosen = args.authorization or args.config
    return Path(chosen).expanduser() if chosen else layout.authorization_file


def _select(args):
    if not args.profile:
        raise ValueError("informe --profile NAME (veja: sawe profile list)")
    layout = _layout(args)
    profile = load_profile(layout.profile(args.profile))
    return profile, resolve_domain(profile, layout.domains_dir)


def _orca_domain(domain, profile, authorization_path: Path, journal: Journal) -> OrcaDomain:
    authorization = {}
    if authorization_path.is_file():
        loaded = json.loads(authorization_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("authorization must be an object")
        authorization = loaded
    overlap = sorted(set(profile.config) & set(authorization))
    if overlap:
        raise ValueError(f"authorization must not redefine profile configuration: {', '.join(overlap)}")
    return OrcaDomain(validate_config({**profile.config, **authorization}), journal)


def _capabilities(domain, orca: OrcaDomain, requested: str | None):
    names = sorted(domain.capabilities)
    if requested is None:
        if len(names) != 1:
            raise ValueError(f"informe --capability ({', '.join(names)})")
        requested = names[0]
    if requested not in domain.capabilities:
        raise ValueError(f"unknown capability: {requested}")
    adapter = domain.capabilities[requested]["adapter"]
    if adapter != "orca":
        raise ValueError(f"unsupported adapter for {requested}: {adapter}")
    return requested, {requested: Capability(orca.observe, orca.execute)}


def _domain_summary(domain):
    return {
        "name": domain.name,
        "version": domain.version,
        "description": domain.description,
        "directory": str(domain.directory),
        "policy": {"file": str(domain.policy.file), "query": domain.policy.query},
        "capabilities": {name: {"adapter": spec["adapter"]} for name, spec in sorted(domain.capabilities.items())},
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sawe")
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root,
                        help="configuration root (default: ~/.config/sawe)")
    parser.add_argument("--authorization", type=Path, help="authorization file (default: <config-dir>/pilot.json)")
    parser.add_argument("--config", type=Path, help=argparse.SUPPRESS)  # deprecated alias of --authorization
    sub = parser.add_subparsers(dest="cmd", required=True)

    domain = sub.add_parser("domain", help="list or show external domain definitions")
    domain_sub = domain.add_subparsers(dest="domain_cmd", required=True)
    domain_sub.add_parser("list")
    show = domain_sub.add_parser("show")
    show.add_argument("name")

    profile = sub.add_parser("profile", help="list or show project profiles")
    profile_sub = profile.add_subparsers(dest="profile_cmd", required=True)
    profile_sub.add_parser("list")
    pshow = profile_sub.add_parser("show")
    pshow.add_argument("name")

    sub.add_parser("status")
    for name in ("check", "dispatch"):
        p = sub.add_parser(name)
        p.add_argument("target", help="owner/repo#issue")
        p.add_argument("--profile", help="project profile name")
        p.add_argument("--capability", help="capability to run when the domain declares several")
        if name == "dispatch":
            p.add_argument("--live", action="store_true", help="operator-only pilot; default is observe")
    p = sub.add_parser("demo", help="local file domain; no Orca or OPA required")
    p.add_argument("path", type=Path)
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    layout = _layout(args)
    try:
        if args.cmd == "demo":
            result = demo(args.path)
        elif args.cmd == "domain":
            if args.domain_cmd == "list":
                result = {"domains": layout.list_domains()}
            else:
                result = _domain_summary(load_domain(layout.domain(args.name)))
        elif args.cmd == "profile":
            if args.profile_cmd == "list":
                result = {"profiles": layout.list_profiles()}
            else:
                profile = load_profile(layout.profile(args.name))
                domain = resolve_domain(profile, layout.domains_dir)
                result = {"name": profile.name, "file": str(profile.file), "domain": domain.name,
                          "config_keys": sorted(profile.config)}
        else:
            journal = Journal(JOURNAL_DIR)
            with journal.locked():
                if args.cmd == "status":
                    result = {"status": "local_journal", "record": journal.read(),
                              "global_worker_inventory": "not_implemented"}
                else:
                    profile, domain = _select(args)
                    orca = _orca_domain(domain, profile, _authorization(args, layout), journal)
                    capability, capabilities = _capabilities(domain, orca, args.capability)
                    engine = Engine(OPA(domain.policy.file, domain.policy.query), capabilities)
                    result = engine.run(Action(capability, args.target), execute=getattr(args, "live", False))
        print(json.dumps(result, ensure_ascii=False))
        return 2 if result.get("status") == "denied" else 0
    except Exception as exc:
        # Never retry a possibly dispatched action. Check journal and Orca manually.
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc),
                          "note": "Inspect journal and Orca before retrying."}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
