"""The host of the supervised dispatch: a developer, a reviewer or an architect, each with the purpose it is for.

TD1 and TD2 of #49 for a developer and a reviewer; DA1 to DA5 of #55 for an architect (``architectural_review`` and
``reassessment``), dispatched as a reviewer is.

Nothing imports this module by default: ``sawe_orca.cli`` stays observational, and ``OrcaRuntime()`` dispatches only
the developer it always did, without a purpose. A host of the operator calls ``pilot_main`` with its own configuration,
journal, authorization, profile and repository, none of which can come from the command line. Every dispatch goes the
public way: ``sawe.cli.main``, ``Context.perform``, the policy of the profile and ``PurposedDispatch``, which records
what the operation has to achieve with its receipt. It never publishes a review: ``publish_review`` is not composed here.

That the worker cannot write where the host keeps its files is up to the system it runs on, not to this module.
"""
from __future__ import annotations

import argparse
import functools
import json
import re
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from sawe import cli, guided, mediation
from sawe.layout import ConfigLayout, default_state_root
from sawe.machine import ADMITTED
from sawe.mediation import QUERY, SENSITIVE, Asked
from sawe_dev import DOMAIN
from sawe_dev.operations import purpose as purpose_of

from . import permissions, publishing
from .permissions.brief import task_text
from .adapter import EXECUTOR, PURPOSES
from .runtime import FOLLOW, OrcaRuntime

_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_TARGET = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#[1-9][0-9]{0,18}")
_SHA = re.compile(r"[0-9a-f]{40}")
_OPERATION = re.compile(r"op_[A-Za-z0-9_-]+")
CAPABILITIES = ("dispatch_developer", "dispatch_reviewer", "dispatch_architect")
# The event of the machine that each command asks for.
_EVENTS = {"operation track": "track", "reconcile": "reconcile", "operation recover": "recover", "operation close": "close"}


PERMISSIONS = {"show": "the set of a purpose, or of a role that coordinates, and its digest", "apply": "give the agent of a worktree its set",
               "check": "whether a worktree has its set applied", "log": "what agents asked, and what was refused",
               "remove": "take the file of SAWE out of a worktree"}


def _permission_options(name: str, parser: argparse.ArgumentParser) -> None:
    """The options of one ``worker permissions``, for the command and for the host that restricts it."""
    if name == "log":
        parser.add_argument("--operation", help="only of this operation")
        parser.add_argument("--refused", action="store_true", help="only what was not allowed")
        return
    parser.add_argument("--profile", required=True)
    if name != "remove":
        whose = parser.add_mutually_exclusive_group(required=True)
        whose.add_argument("--purpose")
        whose.add_argument("--role", help="a role of the profile that coordinates, in place of a purpose")
    for option in ("--agent",) if name == "show" else ("--agent", "--worktree"):
        parser.add_argument(option, required=True)


def _revisions(head: str | None, base: str | None) -> dict[str, str]:
    if (head is None) != (base is None):
        raise ValueError("--head and --base go together")
    if head is not None and not (_SHA.fullmatch(head) and _SHA.fullmatch(base or "")):
        raise ValueError("--head and --base must be full commit SHAs")
    return {"head": head, "base": base} if head is not None else {}


class _Unsupported(Exception):
    def __init__(self, missing: Sequence[str]):
        self.missing = missing


def _not_supported(agent: str, missing: Sequence[str]) -> dict[str, Any]:
    return {"status": "refused", "reasons": ["not_supported"], "agent": agent, "missing": [{"id": n, "why": permissions.FOR_A_ROLE[n]} for n in missing]}


class DispatchPilotExtension:
    """``worker dispatch``: evaluates, and with ``--live`` makes, one dispatch with its purpose.

    ``worker permissions``: what its agent may do (#107). Only ``apply`` and ``remove`` write, and only in the worktree;
    a dispatch verifies and applies nothing.
    """

    namespace = "worker"  # "dispatch" is a command of every composition
    help = "pilot dispatch with an expected effect (composed explicitly by a trusted host)"
    domain = DOMAIN
    # What ``sawe-role`` takes of it. The rules of a role are looked at by whoever applies them, so ``--role`` is not there.
    role_actions = {
        "worker permissions show": Asked(QUERY, ("--purpose", "--agent"), True),
        "worker permissions check": Asked(QUERY, ("--purpose", "--agent", "--worktree"), True),
        "worker permissions log": Asked(QUERY, ("--operation", "--refused"), of=True),
        **{f"worker {name}": Asked(SENSITIVE, person=f"worker {name}, by the host of the dispatch")
           for name in ("permissions apply", "permissions remove", "dispatch")}}

    def register_commands(self, commands: Any, parents: Sequence[argparse.ArgumentParser]) -> None:
        dispatch = commands.add_parser("dispatch", parents=parents, help="dispatch a developer, a reviewer or an architect for a purpose")
        dispatch.add_argument("target", help="OWNER/REPO#NUMBER: an issue, or a PR")
        dispatch.add_argument("--profile", required=True)
        dispatch.add_argument("--purpose", required=True)
        dispatch.add_argument("--task", required=True, help="existing task id")
        dispatch.add_argument("--worktree", required=True, help="exact worktree selector (id: or identity:)")
        dispatch.add_argument("--agent", required=True)
        dispatch.add_argument("--model", required=True)
        dispatch.add_argument("--finding", action="append", default=[], help="finding key to address (repeatable)")
        dispatch.add_argument("--head", help="HEAD of the PR it is authorized at")
        dispatch.add_argument("--base", help="base of the PR it is authorized at")
        dispatch.add_argument("--supersedes", help="operation id being explicitly superseded")
        dispatch.add_argument("--live", action="store_true", help="dispatch; default is observe")
        dispatch.set_defaults(handler=self._dispatch)
        allowed = commands.add_parser("permissions", parents=parents, help="what a dispatched agent may do without asking")
        actions = allowed.add_subparsers(dest="permissions_cmd", required=True)
        for name, text in PERMISSIONS.items():
            action = actions.add_parser(name, parents=parents, help=text)
            action.set_defaults(handler=getattr(self, f"_{name}"))
            _permission_options(name, action)

    @staticmethod
    def _dispatch(ctx: cli.Context) -> Mapping[str, Any]:
        args = ctx.args
        spec = purpose_of(ctx.profile.config, args.purpose)
        if spec["capability"] not in PURPOSES:
            raise ValueError(f"purpose {args.purpose} is of {spec['capability']}, which is not dispatched here")
        parameters = {"purpose": args.purpose, "task_id": args.task, "worktree": args.worktree, "agent": args.agent,
                      "model": args.model, "findings": sorted(set(args.finding)), **_revisions(args.head, args.base),
                      **({"supersedes": args.supersedes} if args.supersedes is not None else {})}
        told = ctx.perform(spec["capability"], args.target, parameters, live=args.live)
        uncovered = permissions.of(ctx.profile.config, args.purpose, args.agent)[1]
        return {**told, "permissions": uncovered} if uncovered is not None else told

    @staticmethod
    def _show(ctx: cli.Context) -> Mapping[str, Any]:
        """The set of a purpose and its reference, which an exact authorization has in its material as ``permissions``, and
        ``task_text``: what to paste in the task, so that it asks for the report and for nothing the set refuses (B-12)."""
        if ctx.args.role is not None:
            found, missing = DispatchPilotExtension._of_role(ctx)
            return {"status": "no_set"} if found is None else _not_supported(ctx.args.agent, missing) if missing else {
                "status": "shown", "permissions": found, "told": permissions.described(found, ctx.args.agent)}
        found, uncovered = permissions.of(ctx.profile.config, ctx.args.purpose, ctx.args.agent)
        if found is None:
            return {"status": "not_covered", "permissions": uncovered} if uncovered else {"status": "no_set"}
        return {"status": "shown", "permissions": found, "told": permissions.described(found, ctx.args.agent),
                "task_text": task_text(ctx.profile.config, purpose_of(ctx.profile.config, ctx.args.purpose), found, ctx.args.agent)}

    @staticmethod
    def _of_role(ctx: cli.Context) -> tuple[dict[str, Any] | None, list[str]]:
        """The set of a role that coordinates, and what this agent cannot be held to of it (D-E3B-8)."""
        config, name = ctx.profile.config, ctx.args.role
        roles = mediation.declared(config, mediation.offered(ctx.composition.extensions))
        if name not in roles:
            raise ValueError(f"no role of the profile that coordinates: {name}")
        return permissions.of_role(config, ctx.profile.name, name, roles[name], ctx.args.agent,
                                   [ctx.layout.root, ctx.journal_path.parent, ConfigLayout().root, default_state_root()])

    @staticmethod
    def _of_worktree(ctx: cli.Context) -> tuple[dict[str, Any], str]:
        """The set asked for, of a role or of a purpose, and the worktree."""
        if ctx.args.role is not None:
            found, missing = DispatchPilotExtension._of_role(ctx)
            if missing:
                raise _Unsupported(missing)
            why = f"the profile gives {ctx.args.role} no permission set"
        else:
            found, uncovered = permissions.of(ctx.profile.config, ctx.args.purpose, ctx.args.agent)
            why = uncovered["why"] if uncovered else f"the profile gives {ctx.args.purpose} no permission set"
        if found is None:
            raise ValueError(why)
        return found, ctx.runtime.orca.worktree_info(ctx.args.worktree)["directory"]

    @staticmethod
    def _apply(ctx: cli.Context) -> Mapping[str, Any]:
        try:
            found, directory = DispatchPilotExtension._of_worktree(ctx)
        except _Unsupported as exc:
            return _not_supported(ctx.args.agent, exc.missing)
        if ctx.args.role is not None and (why := permissions.serving(directory, ctx.journal_path.parent)):
            raise ValueError(f"{why}: nothing was written")
        path = permissions.apply(found, directory, ctx.args.agent, ctx.journal_path.parent,
                                 ctx.runtime.runtimes.get(permissions.OPENCODE))
        warnings = permissions.linked_out(found, directory, ctx.args.agent)
        return {"status": "applied", "file": str(path), "permissions": found["ref"], **({"warnings": warnings} if warnings else {})}

    @staticmethod
    def _check(ctx: cli.Context) -> Mapping[str, Any]:
        try:
            found, directory = DispatchPilotExtension._of_worktree(ctx)
        except _Unsupported as exc:
            return _not_supported(ctx.args.agent, exc.missing)
        why = permissions.difference(found, directory, ctx.args.agent, ctx.journal_path.parent)
        warnings = permissions.linked_out(found, directory, ctx.args.agent)
        if ctx.args.agent == permissions.OPENCODE:  # a dispatch compares the file; here OpenCode is asked too
            why = why or permissions.in_use(found, directory, ctx.runtime.runtimes.get(permissions.OPENCODE))
            # The rules of a role are of no operation, so none of them ended with one.
            warning = None if ctx.args.role is not None else permissions.left_behind(directory, ctx.journal_path.parent, time.time(), ctx.owner)
            warnings += [warning] if warning is not None else []
        return {"status": "applied" if why is None else "refused", "permissions": found["ref"],
                **({"reasons": [why]} if why is not None else {}), **({"warnings": warnings} if warnings else {})}

    @staticmethod
    def _log(ctx: cli.Context) -> Mapping[str, Any]:
        """What agy asked SAWE, from its file, and what OpenCode refused, from its sessions as they are now (#119).

        To a role, only what is of the operations of its profile, and how many requests of others there are (E3B-08)."""
        state_dir, operation = ctx.journal_path.parent, ctx.args.operation
        asked = [{**line, "source": "sawe"} for line in permissions.recorded(state_dir, operation, ctx.args.refused)]
        elsewhere = {}
        if ctx.owner is not None:
            mine = {row["operation_id"] for row in ctx.journal.every() if (row["domain"], row["profile"]) == ctx.owner}
            own = [line for line in asked if line["operation"] in mine]
            elsewhere, asked = {"requests_elsewhere": len(asked) - len(own)} if operation is None else {}, own
        readers = getattr(ctx.composition.of(DOMAIN), "runtimes", {})  # it is of no profile: the log is of the journal
        refused, unread = permissions.refused_by_opencode(state_dir, readers.get(permissions.OPENCODE), operation, ctx.owner)
        return {"requests": [*asked, *refused], "unread": unread, **elsewhere}

    @staticmethod
    def _remove(ctx: cli.Context) -> Mapping[str, Any]:
        if ctx.args.agent not in permissions.ADAPTERS:
            raise ValueError(f"SAWE has no permission adapter for {ctx.args.agent}")
        path, there = permissions.remove(ctx.runtime.orca.worktree_info(ctx.args.worktree)["directory"], ctx.args.agent)
        return {"status": "removed" if there else "absent", "file": str(path)}


class GuidedRuntime(OrcaRuntime):
    """The runtime of the pilot host: what it dispatches, always with a purpose, it can also be guided to (G-2)."""

    supports_guided = True
    role_options = {**OrcaRuntime.role_options, "step": ("--task", "--worktree", "--agent", "--model", "--supersedes")}

    def binding_registries(self):
        """All three capabilities are dispatched by ``PurposedDispatch``, not by the legacy ``OrcaDomain`` (D-G2-6)."""
        found = super().binding_registries()
        return {**found, "implementations": {(EXECUTOR, name): "sawe_orca.purposed_dispatch@1" for name in CAPABILITIES}}

    @staticmethod
    def options(command, parser):
        if command != "step":
            return OrcaRuntime.options(command, parser)
        for name in ("--task", "--worktree", "--agent", "--model"):
            parser.add_argument(name, required=True)
        parser.add_argument("--supersedes")

    @staticmethod
    def parameters(command, args):
        if command != "step":
            return OrcaRuntime.parameters(command, args)
        return {"task_id": args.task, "worktree": args.worktree, "agent": args.agent, "model": args.model,
                **({"supersedes": args.supersedes} if args.supersedes else {})}

    @staticmethod
    def _awaited(state: str, worker: str, told_of: Mapping[str, Any] | None) -> dict[str, Any]:
        """What a review that owes its publication waits for, with what was read to say it (D-G3-1, A-05)."""
        possible = told_of is not None and told_of["possible"] is not False
        more = {} if told_of is None else {"publication": told_of}
        if state == "worker_completed":
            return {"worker": worker, "awaits": "publication" if possible else "another_attempt", **more}
        if worker in ("failed", "cancelled"):
            return {"worker": worker}
        return {"awaits": "publication" if possible or told_of is None else "another_attempt", "worker": worker, **more}

    def guided_operations(self, journal, operations):
        """Orient review operations with a contract and no publish call that was, or may have been, sent to publish before tracking (D-G2-8),
        unless their worker is known to have ended without success: nothing of it is publishable (D-G3-1).

        One already tracked (``worker_completed``) is still published if its worker is known to have ended well
        (D-120-1, #117); otherwise it takes another attempt. It may be closed in both cases. Of a worker that ended well,
        ``publication`` says whether its report may still be of the PR as it is now (A-05).

        Which commands are told is for the machine ``dev.follow`` to say (SEP-0004): here only the facts are read. What is
        not known is told to it as such, and then it admits nothing that depends on it."""
        told = []
        for op in operations:
            facts, worker, told_of = self.followed_by(journal, op["operation_id"], op["state"])
            awaited = {} if worker is None else self._awaited(op["state"], worker, told_of)
            # ``operation close`` is told where it is admitted, whatever the composition offers, as it always was (D-G2-8).
            # A command that is no event of the machine is not for it to decide, and stays.
            commands = [c for c in dict.fromkeys((*op["commands"], "operation close"))
                        if c not in _EVENTS or FOLLOW.decide(op["state"], _EVENTS[c], facts).kind == ADMITTED]
            told.append({**op, "commands": commands, **awaited})
        return told

    def guided_parameters(self, step, answer, profile, target, **execution):
        """Translate a planned software step into ``(capability, parameters)`` in fixed precedence order (D-G2-5)."""
        capability, purpose = step.get("capability"), step.get("purpose")
        if capability is None:
            raise guided.Blocked("no_direct_capability", action=step["action"], stage=step["stage"])
        if purpose is None:
            raise guided.Blocked("purpose_undeclared", action=step["action"], capability=capability)
        spec = purpose_of(profile.config, purpose)
        stages = profile.config.get("report_stages") or {}
        if spec["capability"] != capability:
            raise guided.Blocked("purpose_mismatch", action=step["action"], purpose=purpose)
        due = {r for r, s in stages.items() if s == step["stage"]}
        if due and not due & set(spec["reports"]):
            raise guided.Blocked("purpose_not_of_stage", action=step["action"], purpose=purpose, stage=step["stage"],
                                 stage_expects=sorted(due), purpose_expects=spec["reports"])
        return capability, {"purpose": purpose, **execution, **answer["snapshot"],
                            "findings": sorted(answer["blocking_open_findings"]) if purpose == "correction" else []}


def pilot_runtime(repository: str, *, capabilities: Sequence[str] = CAPABILITIES, orca: Any = None, github: Any = None,
                  validator: Any = None, runtimes: Mapping[str, Any] | None = None, worker_limit: int = 8) -> OrcaRuntime:
    """A runtime that dispatches, with a purpose and on ``repository`` only, what ``capabilities`` names: nothing else."""
    if not isinstance(repository, str) or not _REPOSITORY.fullmatch(repository):
        raise ValueError(f"not a repository: {repository!r}")
    asked = tuple(capabilities)
    if not asked or not set(asked) <= set(CAPABILITIES):
        raise ValueError(f"capabilities must be some of {', '.join(CAPABILITIES)}")
    runtime = GuidedRuntime(orca=orca, github=github, validator=validator, runtimes=runtimes, worker_limit=worker_limit,
                            allow_dispatch=False)
    for name in asked:
        runtime.capabilities[EXECUTOR, name] = functools.partial(runtime.purposed, repository=repository)
    if (publishing.ADAPTER, publishing.CAPABILITY) in runtime.capabilities or set(runtime.capabilities) != {
            (EXECUTOR, name) for name in asked}:
        raise RuntimeError("the dispatch pilot runtime must dispatch with a purpose and do nothing else")
    return runtime


class _Refused(Exception):
    pass


class _Allowed(argparse.ArgumentParser):
    """The one invocation a host accepts; anything else is refused, never printed and exited from."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise _Refused(message)


def _asked(argv: Sequence[str], repository: str) -> argparse.Namespace:
    if "--" in argv:
        raise _Refused("-- is not accepted")
    parser = _Allowed(prog="worker dispatch", add_help=False, allow_abbrev=False)
    parser.add_argument("target")
    for name in ("--purpose", "--task", "--worktree", "--agent", "--model"):
        parser.add_argument(name, required=True)
    parser.add_argument("--finding", action="append", default=[])
    parser.add_argument("--head")
    parser.add_argument("--base")
    parser.add_argument("--supersedes")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(list(argv))
    found = _TARGET.fullmatch(args.target)
    if found is None or found[1].casefold() != repository.casefold():
        raise _Refused(f"not an issue or a PR of {repository}: {args.target!r}")
    for name in ("purpose", "task", "worktree", "agent", "model", *(["head", "base"] if args.head or args.base else [])):
        value = getattr(args, name)
        if not value or value.startswith("-"):
            raise _Refused(f"not a value for --{name}")
    if any(not f or f.startswith("-") for f in args.finding):
        raise _Refused("not a finding key")
    if args.supersedes is not None and (args.supersedes.startswith("-") or not _OPERATION.fullmatch(args.supersedes)):
        raise _Refused("not an operation id for --supersedes")
    try:
        _revisions(args.head, args.base)
    except ValueError as exc:
        raise _Refused(str(exc)) from None
    return args


def _refused(kind: str, message: str) -> int:
    print(json.dumps({"status": "error", "type": kind, "message": message, "note": "Nothing was evaluated or started."}))
    return 1


def pilot_main(argv: Sequence[str], *, config_dir: Path, state_dir: Path, authorization: Path, profile: str,
               repository: str, capabilities: Sequence[str] = CAPABILITIES, runtime: OrcaRuntime | None = None,
               worker_limit: int = 8) -> int:
    """``target --purpose P --task T --worktree W --agent A --model M [--finding K]... [--head H --base B]
    [--supersedes OP] [--live]``, with everything else fixed by the host."""
    try:
        args = _asked(argv, repository)
    except _Refused as exc:
        return _refused("Refused", str(exc))
    composed = runtime if runtime is not None else pilot_runtime(repository, capabilities=capabilities,
                                                                 worker_limit=worker_limit)
    return cli.main(["--config-dir", str(config_dir), "--state-dir", str(state_dir), "--authorization", str(authorization),
                     "worker", "dispatch", args.target, "--profile", profile, "--purpose", args.purpose,
                     "--task", args.task, "--worktree", args.worktree, "--agent", args.agent, "--model", args.model,
                     *(x for f in args.finding for x in ("--finding", f)),
                     *(["--head", args.head, "--base", args.base] if args.head else []),
                     *(["--supersedes", args.supersedes] if args.supersedes is not None else []),
                     *(["--live"] if args.live else [])],
                    runtimes=[composed], extensions=[DispatchPilotExtension()])


def permissions_main(argv: Sequence[str], *, config_dir: Path, state_dir: Path, profile: str, repository: str,
                     runtime: OrcaRuntime | None = None) -> int:
    """``show|apply|check|log|remove`` with the options of ``worker permissions``, and everything else fixed by the host.

    It takes no authorization: it dispatches nothing, and what a set allows counts only for an operation that was
    dispatched with it."""
    parser = _Allowed(prog="worker permissions", add_help=False, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True, parser_class=_Allowed)
    for name in PERMISSIONS:
        _permission_options(name, actions.add_parser(name, add_help=False, allow_abbrev=False))
    given = list(argv)
    fixed = [] if given[:1] == ["log"] else ["--profile", profile]
    try:
        if "--" in given or any(a == "--profile" or a.startswith("--profile=") for a in given):
            raise _Refused("-- and --profile are not accepted")
        parser.parse_args([*given, *fixed])
    except _Refused as exc:
        return _refused("Refused", str(exc))
    return cli.main(["--config-dir", str(config_dir), "--state-dir", str(state_dir), "worker", "permissions", *given, *fixed],
                    runtimes=[runtime if runtime is not None else pilot_runtime(repository)], extensions=[DispatchPilotExtension()])


def _asked_step(argv: Sequence[str], repository: str) -> argparse.Namespace:
    if "--" in argv:
        raise _Refused("-- is not accepted")
    parser = _Allowed(prog="step", add_help=False, allow_abbrev=False)
    parser.add_argument("target")
    for name in ("--task", "--worktree", "--agent", "--model"):
        parser.add_argument(name, required=True)
    for name in ("--goal", "--supersedes", "--confirm"):
        parser.add_argument(name)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(list(argv))
    found = _TARGET.fullmatch(args.target)
    if found is None or found[1].casefold() != repository.casefold():
        raise _Refused(f"not a PR of {repository}: {args.target!r}")
    for name in ("task", "worktree", "agent", "model", "goal", "supersedes", "confirm"):
        value = getattr(args, name)
        if value is not None and (not value or value.startswith("-")):
            raise _Refused(f"not a value for --{name}")
    if args.supersedes is not None and not _OPERATION.fullmatch(args.supersedes):
        raise _Refused("not an operation id for --supersedes")
    if args.confirm is not None and not re.fullmatch(r"[0-9a-f]{64}", args.confirm):
        raise _Refused("not a digest for --confirm")
    if args.live != (args.confirm is not None):
        raise _Refused("--live and --confirm go together")
    return args


def guided_main(argv: Sequence[str], *, config_dir: Path, state_dir: Path, authorization: Path, profile: str,
                repository: str, capabilities: Sequence[str] = CAPABILITIES, runtime: OrcaRuntime | None = None,
                worker_limit: int = 8) -> int:
    """``target --task T --worktree W --agent A --model M [--goal G] [--supersedes OP] [--confirm SHA256 --live]``."""
    try:
        args = _asked_step(argv, repository)
    except _Refused as exc:
        return _refused("Refused", str(exc))
    composed = runtime if runtime is not None else pilot_runtime(repository, capabilities=capabilities,
                                                                 worker_limit=worker_limit)
    optional = [x for k in ("goal", "supersedes", "confirm") if getattr(args, k) is not None
                for x in (f"--{k}", getattr(args, k))]
    return cli.main(["--config-dir", str(config_dir), "--state-dir", str(state_dir), "--authorization", str(authorization),
                     "step", args.target, "--profile", profile, "--task", args.task, "--worktree", args.worktree,
                     "--agent", args.agent, "--model", args.model, *optional, *(["--live"] if args.live else [])],
                    runtimes=[composed], extensions=[DispatchPilotExtension()])
