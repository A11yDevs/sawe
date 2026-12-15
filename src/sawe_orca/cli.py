import argparse
import json
from pathlib import Path
from sawe import Action, Capability, Decision, Engine
from sawe.opa import OPA
from .adapter import OrcaDomain, load_config
from .local import Journal


class DemoPolicy:
    def evaluate(self, action, facts):
        ok = action.name == "validate_file" and facts.get("exists") is True
        return Decision(ok, () if ok else ("FILE_MISSING",))


def demo(path):
    engine = Engine(DemoPolicy(), {"validate_file": Capability(
        lambda _: {"exists": path.is_file()},
        lambda _: {"bytes": len(path.read_bytes())})})
    return engine.run(Action("validate_file", str(path)), execute=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sawe")
    parser.add_argument("--config", type=Path, default=Path.home()/".config/sawe/pilot.json")
    # No agent-supplied state path: all launches cooperate on the same journal.
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for name in ("check", "dispatch"):
        p = sub.add_parser(name)
        p.add_argument("target", help="owner/repo#issue")
        if name == "dispatch":
            p.add_argument("--live", action="store_true", help="operator-only pilot; default is observe")
    p = sub.add_parser("demo", help="local file domain; no Orca or OPA required")
    p.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "demo":
            result = demo(args.path)
        else:
            journal = Journal(Path.home()/".local/state/sawe")
            with journal.locked():
                if args.cmd == "status":
                    result = {"status": "local_journal", "record": journal.read(), "global_worker_inventory": "not_implemented"}
                else:
                    domain = OrcaDomain(load_config(args.config), journal)
                    policy = OPA(Path(__file__).parent/"policies/guard.rego", "data.sawe.orca.decision")
                    engine = Engine(policy, {"dispatch_developer": Capability(domain.observe, domain.execute)})
                    result = engine.run(Action("dispatch_developer", args.target), execute=getattr(args, "live", False))
        print(json.dumps(result, ensure_ascii=False))
        return 2 if result["status"] == "denied" else 0
    except Exception as exc:
        # Never retry a possibly dispatched action. Check journal and Orca manually.
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": "Inspect journal and Orca before retrying."}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
