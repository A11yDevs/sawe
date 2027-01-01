"""Requests as the tests have always written them, by the words that the commands had until 1.4.0 (SEP-0006, E1-d).

It is no command line of SAWE, which has only names with a version. It goes straight to what answers a name (``sawe.requests`` and the
runtime of the profile), without the mediation, so that what a domain does is checked with all that it says: by name, the text of a
failure is not told. What goes by the mediation is checked in ``test_capabilities*.py``, ``test_consumers*.py`` and ``test_by_name.py``.
"""
from __future__ import annotations

import argparse
import json
from contextlib import closing
from functools import partial
from pathlib import Path

from sawe import context, planning, planning_ir, requests
from sawe.composition import Composition
from sawe.journal import JournalReading
from sawe.layout import ConfigLayout, default_state_root
from sawe.profile import ProfileError

# What each command was, and the name that has it now.
NAMES = {"domain list": "domain.list@1", "domain show": "domain.show@1", "profile list": "profile.list@1", "profile show": "profile.show@1",
         "next": "workflow.next@1", "context": "workflow.context@1", "plan": "workflow.plan@1", "status": "workflow.status@1",
         "doctor": "host.doctor@1", "reconcile": "workflow.reconcile@1", "reconcile --dry-run": "workflow.reconcile.preview@1",
         "operation register": "workflow.register@1", "operation track": "workflow.track@1", "operation associate": "workflow.associate@1",
         "operation show": "workflow.operation@1", "model verify": "planning.verify@1"}
TAKES = {"next": "target", "context": "target", "plan": "target", "operation register": "target", "operation track": "operation",
         "operation associate": "operation", "operation show": "operation", "domain show": "name", "profile show": "name", "model verify": "file"}


def _context(ctx):
    with closing(JournalReading(ctx.journal_path)) as journal:
        found = ctx.ask("context", ctx.args.target, capability="workflow.context@1", journal=journal)
    return context.answer(found, compacted=ctx.args.compact, stages=ctx.args.stages)


def _register(ctx):
    return ctx.ask("register", ctx.args.target, ctx.args.dispatch, ctx.args.purpose, capability="workflow.register@1")


def _followed(method, ctx):
    record = ctx.journal.get(ctx.args.operation) or ctx.journal.by_dispatch(ctx.args.operation)
    if record is None:
        raise ValueError(f"unknown operation: {ctx.args.operation}")
    if record["domain"] != ctx.runtime.domain:
        raise ProfileError(f"{record['operation_id']} is of domain {record['domain']}; profile {ctx.profile.name} is of {ctx.runtime.domain}")
    if record["profile"] != ctx.profile.name:
        raise ProfileError(f"{record['operation_id']} belongs to profile {record['profile']}")
    return ctx.ask(method, record, capability=f"workflow.{method}@1")


def _reconcile(ctx):
    runtimes = [r for r in ctx.composition.runtimes if hasattr(r, "reconcile")]
    if not ctx.args.dry_run:
        return {"observations": [seen for r in runtimes for seen in r.reconcile(ctx.journal)]}
    if refused := [r.domain for r in runtimes if getattr(r, "supports_dry_run", False) is not True]:
        raise ValueError(f"{', '.join(refused)} does not support --dry-run")
    with closing(JournalReading(ctx.journal_path)) as journal:
        return {"dry_run": True, "observations": [seen for r in runtimes for seen in r.reconcile(journal, dry_run=True)]}


HANDLERS = {"domain list": requests.domains, "domain show": requests.domain, "profile list": requests.profiles, "profile show": requests.profile,
            "next": requests.next_of, "context": _context, "plan": requests.plan, "status": requests.status, "doctor": requests.doctor,
            "reconcile": _reconcile, "operation register": _register, "operation track": partial(_followed, "track"),
            "operation associate": partial(_followed, "associate"), "operation show": requests.operation,
            "model verify": lambda ctx: planning_ir.verify(json.loads(Path(ctx.args.file).read_text(encoding="utf-8")))}


def _parser(command, runtime):
    parser = argparse.ArgumentParser(prog=command, allow_abbrev=False)
    parser.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    parser.add_argument("--state-dir", type=Path, default=default_state_root())
    parser.add_argument("--profile")
    if command in TAKES:
        parser.add_argument(TAKES[command])
    for option in {"next": ["--compact"], "context": ["--compact", "--stages"], "plan": ["--pddl", "--ir"], "reconcile": ["--dry-run"]}.get(command, ()):
        parser.add_argument(option, action="store_true")
    if command == "plan":
        parser.add_argument("--goal")
        parser.add_argument("--max-depth", type=int, default=planning.Limits.max_depth)
        parser.add_argument("--max-states", type=int, default=planning.Limits.max_states)
    if command == "operation register":
        parser.add_argument("--dispatch", required=True)
        parser.add_argument("--purpose", required=True)
    added = getattr(runtime, "inputs", {}).get(NAMES[command], {})
    for name, of in added.get("properties", {}).items():
        parser.add_argument(f"--{name}", required=name in added.get("required", ()), **(
            {"action": "append", "default": []} if of["type"] == "array" else {"type": int} if of["type"] == "integer" else {}))
    return parser


def main(argv, *, runtimes=()) -> int:
    """Answer in JSON, with 0; or say the failure, with its text, and 1."""
    folders, words = argparse.ArgumentParser(add_help=False, allow_abbrev=False), list(map(str, argv))
    for option in ("--config-dir", "--state-dir", "--profile"):
        folders.add_argument(option)
    composition, (given, rest) = Composition(runtimes), folders.parse_known_args(words)
    command = next(c for c in (" ".join(rest[:2]), rest[0]) if c in HANDLERS)
    layout = ConfigLayout() if given.config_dir is None else ConfigLayout(Path(given.config_dir))
    try:
        runtime = composition.resolve(layout.profile(given.profile), layout.domains_dir)[2] if given.profile else None
        args = _parser(command, runtime).parse_args([*words_of(given), *rest[len(command.split()):]])
        args.capability = NAMES[command]
        answer = HANDLERS[command](requests.Context(args, composition))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc)}))
        return 1
    print(requests.as_json(answer))
    failed = command == "doctor" and not all(c["ok"] for c in answer["checks"]) or command == "model verify" and answer["status"] != "verified"
    return int(failed)


def words_of(given):
    return [word for name, value in vars(given).items() if value is not None for word in (f"--{name.replace('_', '-')}", value)]
