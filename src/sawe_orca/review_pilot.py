"""The host of the R21 pilot: publishing one technical review, composed on purpose by a trusted host.

Nothing imports this module by default: ``sawe_orca.cli`` stays observational and has no ``review`` command. A host
of the operator calls ``pilot_main`` with its own configuration, journal, authorization, profile, repository and
credential, none of which can come from the command line. Every publication goes the public way: ``sawe.cli.main``,
``Context.perform``, the policy of the profile, ``Publishing``, ``ReviewPublisher`` and ``ReviewTransport``.

That the worker cannot write where the host keeps its files is up to the system it runs on, not to this module.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from sawe import cli
from sawe_dev import DOMAIN

from . import publishing, review_transport
from .adapter import EXECUTOR
from .runtime import OrcaRuntime

_TARGET = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]{0,18}")


def _body(path: Path) -> str:
    """The text of the review: a regular file, UTF-8, with something in it. Read before anything else is."""
    if not path.is_file():
        raise ValueError(f"--body-file is not a regular file: {path}")
    try:
        body = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("--body-file is not UTF-8") from None
    if not body.strip():
        raise ValueError("--body-file is empty")
    return body


class ReviewPilotExtension:
    """``review publish``: evaluates, and with ``--live`` makes, the publication of one review of one operation."""

    namespace = "review"
    help = "pilot review publication (composed explicitly by a trusted host)"
    domain = DOMAIN

    def register_commands(self, commands: Any, parents: Sequence[argparse.ArgumentParser]) -> None:
        publish = commands.add_parser("publish", parents=parents, help="publish the technical review of an operation")
        publish.add_argument("target", help="OWNER/REPO#PR")
        publish.add_argument("--profile", required=True)
        publish.add_argument("--operation", required=True, help="operation id or dispatch id")
        publish.add_argument("--body-file", type=Path, required=True, help="the review, UTF-8")
        publish.add_argument("--live", action="store_true", help="publish; default is observe")
        publish.set_defaults(handler=self._publish)

    @staticmethod
    def _publish(ctx: cli.Context) -> Mapping[str, Any]:
        body = _body(ctx.args.body_file)
        asked = ctx.args.operation
        record = ctx.journal.get(asked) or ctx.journal.by_dispatch(asked, EXECUTOR)
        if record is None:
            raise ValueError(f"unknown operation: {asked}")
        return ctx.perform(publishing.CAPABILITY, ctx.args.target, {"operation": record["operation_id"], "body": body},
                           live=ctx.args.live)


def pilot_runtime(repository: str, credential: Callable[[], str], *, orca: Any = None, github: Any = None,
                  validator: Any = None, runtimes: Mapping[str, Any] | None = None, **transport: Any) -> OrcaRuntime:
    """A runtime that can publish a review on ``repository`` and do nothing else: no developer is dispatched from it."""
    runtime = OrcaRuntime(orca=orca, github=github, validator=validator, runtimes=runtimes,
                          publisher=review_transport.publisher(repository, credential, **transport), allow_dispatch=False)
    if set(runtime.capabilities) != {(publishing.ADAPTER, publishing.CAPABILITY)}:
        raise RuntimeError("the pilot runtime must publish reviews and do nothing else")
    return runtime


class _Refused(Exception):
    pass


class _Allowed(argparse.ArgumentParser):
    """The one invocation a host accepts; anything else is refused, never printed and exited from."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise _Refused(message)


def _asked(argv: Sequence[str]) -> argparse.Namespace:
    if "--" in argv:
        raise _Refused("-- is not accepted")
    parser = _Allowed(prog="review publish", add_help=False, allow_abbrev=False)
    parser.add_argument("target")
    parser.add_argument("--operation", required=True)
    parser.add_argument("--body-file", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(list(argv))
    if not _TARGET.fullmatch(args.target):
        raise _Refused(f"not a pull request: {args.target!r}")
    if not args.operation or args.operation.startswith("-"):
        raise _Refused("not an operation")
    return args


def _refused(kind: str, message: str) -> int:
    print(json.dumps({"status": "error", "type": kind, "message": message, "note": "Nothing was evaluated or sent."}))
    return 1


def pilot_main(argv: Sequence[str], *, config_dir: Path, state_dir: Path, authorization: Path, profile: str,
               repository: str, credential: Callable[[], str], runtime: OrcaRuntime | None = None) -> int:
    """``target --operation ID --body-file PATH [--live]``, with everything else fixed by the host."""
    try:
        args = _asked(argv)
    except _Refused as exc:
        return _refused("Refused", str(exc))
    try:
        review_transport.usable_credential(credential)
    except review_transport.TransportRefused as exc:  # its words are fixed: nothing of the provider is in them
        return _refused("TransportRefused", exc.diagnostic)
    composed = runtime if runtime is not None else pilot_runtime(repository, credential)
    return cli.main(["--config-dir", str(config_dir), "--state-dir", str(state_dir), "--authorization", str(authorization),
                     "review", "publish", args.target, "--profile", profile, "--operation", args.operation,
                     "--body-file", str(args.body_file), *(["--live"] if args.live else [])],
                    runtimes=[composed], extensions=[ReviewPilotExtension()])
