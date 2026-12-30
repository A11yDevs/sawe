"""Authorizations that a human types on a terminal: one for a review (#106), one to publish a
review that is ready (SEP-0004, E4), or one to close an attempt (#114).

    python -m sawe_orca.grants review OWNER/REPO#PR --profile P --purpose U --agent A --model M --output FILE [--hours N]
    python -m sawe_orca.grants publish OPERATION --profile P --body-file TEXT --output FILE [--state-dir DIR] [--hours N]
    python -m sawe_orca.grants settle OPERATION --profile P --output FILE [--state-dir DIR] [--hours N]

Each shows on the terminal what would be authorized, and writes a new file only after ``AUTHORIZE`` is typed there. None
starts a worker, publishes or writes in a journal.

``review`` reads the profile and the PR. It opens a connection to GitHub as a publication would, and sends nothing through
it: a review that could not be published is not authorized. Nor is one that the domain of the profile does not declare, or whose
model OpenCode does not list in the directory where this is run; of agy, whose list is not whole, it is only said. The file is what the pilot hosts take as ``authorization``:
``dispatch_pilot`` for the dispatch and ``review_pilot`` for the publication. It has to be kept between the two: no host
removes it.

``publish`` is for a review that is ready and has no valid authorization, such as one whose grant expired. It shows the whole
text, asks what a publication asks right before its call, and writes the exact authorization for that text, by that operation,
about those revisions: it dispatches nothing, and publishes nothing else.

``settle`` reads the journal and Orca, as the closing it authorizes will again. It is for an attempt left ``uncertain``
without a receipt: one that Orca proves to have started nothing (``operation recover --not-started``), or one whose brief
was not delivered, which a human gives up at their own risk (``operation close --undelivered``). It is also for a review
whose worker ended and whose call to publish was never answered, if nothing in the PR, which is read whole, could be of that
call (``operation close --unanswered``).

Typing the word is no barrier against a process of the same user, which could write the same file.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import termios
import time
import uuid
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, TextIO

from sawe.authorization import parameters_digest
from sawe.effective import PARTS, Configuration
from sawe.engine import Action
from sawe.journal import JournalReading
from sawe.layout import ConfigLayout, default_state_root
from sawe.profile import ProjectProfile, load_profile, resolve_domain
from sawe_dev import DOMAIN
from sawe_dev import effects as contracted_effects
from sawe_dev.operations import purpose as purpose_of

from . import permissions, preflight, publishing, recovery, review_transport, unanswered
from .adapter import ATTESTATIONS, EXECUTOR, SCOPED
from .github import GitHub, GitHubError
from .orca import Orca, shown_text
from .publishing import ADAPTER as PUBLISHER
from .publishing import CAPABILITY as PUBLISH
from .runtime import OrcaRuntime

WORD = "AUTHORIZE"
DEFAULT_HOURS, MAX_HOURS = 4, 8
_TARGET = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]{0,18})")
_SHA = re.compile(r"[0-9a-f]{40}")
# What the human attests with the same word, because SAWE cannot observe it: one sentence for each of ATTESTATIONS.
_ATTESTED = dict(zip(ATTESTATIONS, (
    "this single launch is within the global limit of workers",
    "the model and the account were verified",
    "the dependencies and the exclusive use of the worktree were verified"), strict=True))


class Refused(Exception):
    """Nothing was authorized, and nothing was written."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise Refused(message)


def parser() -> argparse.ArgumentParser:
    root = _Parser(prog="python -m sawe_orca.grants", allow_abbrev=False, description="authorizations typed by a human")
    commands = root.add_subparsers(dest="command", required=True)
    review = commands.add_parser("review", allow_abbrev=False,
                                 help="authorize one review of a PR: its dispatch and its publication")
    review.add_argument("target", help="OWNER/REPO#PR")
    review.add_argument("--profile", required=True)
    review.add_argument("--purpose", required=True)
    review.add_argument("--agent", required=True)
    review.add_argument("--model", required=True)
    settle = commands.add_parser("settle", allow_abbrev=False,
                                 help="authorize closing an uncertain operation whose attempt has no receipt, or one"
                                      " held by a call to publish that was never answered")
    settle.add_argument("operation", help="the id of the operation, as SAWE says it")
    settle.add_argument("--profile", required=True)
    settle.add_argument("--state-dir", type=Path, default=default_state_root())
    publish = commands.add_parser("publish", allow_abbrev=False,
                                  help="authorize publishing one text, as the review of one operation")
    publish.add_argument("operation", help="the id of the operation, as SAWE says it")
    publish.add_argument("--profile", required=True)
    publish.add_argument("--body-file", type=Path, required=True, help="the review, UTF-8: the file that will be published")
    publish.add_argument("--state-dir", type=Path, default=default_state_root())
    configuration = commands.add_parser("configuration", allow_abbrev=False,
                                        help="show what a grant written by hand says of the configuration it is given under")
    configuration.add_argument("--profile", required=True)
    configuration.add_argument("--capability", action="append", required=True, help="each one of the grant (repeatable)")
    configuration.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    for command in (review, publish, settle):
        command.add_argument("--output", type=Path, required=True, help="the authorization file to create; it must not exist")
        command.add_argument("--hours", type=int, default=DEFAULT_HOURS,
                             help=f"how long it is valid, from 1 to {MAX_HOURS} (default: {DEFAULT_HOURS})")
        command.add_argument("--config-dir", type=Path, default=ConfigLayout().root)
    return root


def _shown(name: str, value: Any) -> str:
    """A value a human can trust the look of: with a control character, or a space at an end, what is seen would not be
    what is authorized."""
    if not isinstance(value, str) or not value or value != value.strip() or not value.isprintable() or value.startswith("-"):
        raise Refused(f"invalid {name}")
    return value


def _purpose(profile: ProjectProfile, name: str) -> dict[str, Any]:
    """The purpose, if one grant can dispatch it and publish its report: a developer always needs an exact one (B-08)."""
    spec = purpose_of(profile.config, name)
    if spec["capability"] not in SCOPED or spec["writes"]:
        raise Refused(f"{name} is not a review: it needs an exact authorization")
    if not contracted_effects.contracted(profile.config, spec):
        raise Refused(f"the profile has no contract for {name}: its report could not be published. Add {json.dumps(name)} to operations.contracts")
    return spec


def _declared(profile: ProjectProfile, layout: ConfigLayout, capability: str | None = None) -> None:
    """Refused if the domain does not declare what the grant is for, to publish and maybe to dispatch, each with the adapter that serves it: they
    would fail once it was typed (B-09)."""
    domain = resolve_domain(profile, layout.domains_dir)
    needed, found = {**({capability: EXECUTOR} if capability else {}), PUBLISH: PUBLISHER}, domain.capabilities
    wrong = {name: {"adapter": adapter} for name, adapter in needed.items() if name not in found or found[name]["adapter"] != adapter}
    if wrong:
        said = " nor ".join(name if name not in found else f"{name} with that adapter (it has {json.dumps(found[name]['adapter'])})"
                            for name in wrong)
        raise Refused(f"the domain of the profile does not declare {said}. Put in capabilities, in"
                      f" {domain.directory / 'domain.json'}: {json.dumps(wrong)[1:-1]}")


def _under(configuration: Mapping[str, Any]) -> str:
    """The configuration as it is shown: all of what is written of it."""
    return "\n".join(f"  {name + ':':<16}{configuration[name]}" for name in ("schema", *PARTS))


def _shown_configuration(args: argparse.Namespace) -> dict[str, Any]:
    """The ``configuration`` of a grant that is written by hand (D-C3G-9). It writes nothing and asks nobody."""
    layout = ConfigLayout(args.config_dir.expanduser())
    profile = load_profile(layout.profile(args.profile), ATTESTATIONS)
    known = {*resolve_domain(profile, layout.domains_dir).capabilities, recovery.RECOVER, recovery.SETTLE, recovery.ABANDON}
    if unknown := sorted(set(args.capability) - known):
        raise Refused(f"no capability of the domain of the profile: {', '.join(unknown)}")
    return {"configuration": _configuration(profile, layout, args.capability)}


def _resolved(profile: ProjectProfile, layout: ConfigLayout) -> ProjectProfile:
    return replace(profile, configuration=Configuration(profile, resolve_domain(profile, layout.domains_dir), layout.domains_dir, OrcaRuntime))


def _configuration(profile: ProjectProfile, layout: ConfigLayout, capabilities: Sequence[str]) -> dict[str, Any]:
    return _resolved(profile, layout).configuration.told(capabilities)


def review_grant(profile: ProjectProfile, spec: Mapping[str, Any], *, repository: str, pr: int, head: str, base: str,
                 agent: str, model: str, expires_at: datetime, permission_set: Mapping[str, Any] | None = None,
                 configuration: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The grant of one review of a PR at its revisions, with an ``authority_id`` that no other grant has.

    ``permission_set``: what its agent may do, if the profile gives the purpose a set and the agent has an adapter."""
    return {"approved": True, "authority_id": f"review-{uuid.uuid4().hex}", "expires_at": expires_at.isoformat(),
            "profile": profile.name, "target": f"{repository}#{pr}", "grant_mode": "scoped",
            "capabilities": [spec["capability"], PUBLISH], "purposes": [spec["purpose"]],
            "scope_digest": parameters_digest({"repository": repository, "pr": pr, "head": head, "base": base}),
            "allowed_agents": [agent], "allowed_models": [model],
            **({"permissions": [permission_set["ref"]]} if permission_set is not None else {}),
            **({"configuration": dict(configuration)} if configuration is not None else {}), **dict.fromkeys(ATTESTATIONS, True)}


def _discard_pending(terminal: TextIO) -> None:
    """Forget what was typed or pasted before the screen was shown: it authorizes nothing that was not seen."""
    try:
        termios.tcflush(terminal.fileno(), termios.TCIFLUSH)
    except termios.error as exc:
        raise Refused(f"the terminal cannot be asked: {exc}") from None


def _write_new(path: Path, grant: Mapping[str, Any]) -> None:
    """A new file of the user alone. What is there already, a link included, is never written over."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise Refused(f"{path} already exists") from None
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            os.fchmod(file.fileno(), 0o600)  # whatever the umask is
            file.write(json.dumps(grant, indent=2, ensure_ascii=False) + "\n")
    except BaseException:
        path.unlink(missing_ok=True)  # half a grant is none
        raise


def _reached(reach: Callable[[], Any]) -> None:
    """Refused if the connection of the publication cannot be made now (A-17, #115)."""
    try:
        reach().close()
        return
    except Exception as exc:
        why = review_transport.unreachable(exc)
    raise Refused(f"the report could not be published from here: {why}")


def _askable(args: argparse.Namespace, terminal: TextIO, screen: TextIO) -> None:
    if not (terminal.isatty() and screen.isatty()):
        raise Refused("an authorization is typed by a human on a terminal, and there is none")
    if not 1 <= args.hours <= MAX_HOURS:
        raise Refused(f"--hours goes from 1 to {MAX_HOURS}")


def _output(args: argparse.Namespace) -> Path:
    output = args.output.expanduser()
    if os.path.lexists(output):  # told before anybody types; what decides is how it is created
        raise Refused(f"{output} already exists")
    if not output.parent.is_dir():
        raise Refused(f"{output.parent} is not a directory")
    return output


def _until(hours: int) -> datetime:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).astimezone().replace(microsecond=0)


def _typed(terminal: TextIO, screen: TextIO) -> None:
    """Refused unless the word is typed after the screen was shown."""
    _discard_pending(terminal)
    print(f"Type {WORD} to authorize, or anything else to give up: ", end="", file=screen, flush=True)
    if terminal.readline().strip() != WORD:
        raise Refused("not authorized")


def _review(args: argparse.Namespace, github: GitHub, terminal: TextIO, screen: TextIO, reach: Callable[[], Any],
            readers: Mapping[str, Any]) -> dict[str, Any]:
    _askable(args, terminal, screen)
    found = _TARGET.fullmatch(args.target)
    if found is None:
        raise Refused("the target is OWNER/REPO#PR")
    agent, model = _shown("--agent", args.agent), _shown("--model", args.model)
    output = _output(args)
    layout = ConfigLayout(args.config_dir.expanduser())
    profile = load_profile(layout.profile(args.profile), ATTESTATIONS)
    _shown("profile name", profile.name)
    spec = _purpose(profile, args.purpose)
    _shown("purpose", spec["purpose"])
    _declared(profile, layout, spec["capability"])
    allowed, uncovered = permissions.of(profile.config, spec["purpose"], agent)
    repository, number = profile.config.get("repository"), int(found[2])
    if not isinstance(repository, str) or repository.casefold() != found[1].casefold():
        raise Refused(f"profile {profile.name} is not of {found[1]}")
    pull = github.pull_request_state(repository, number)
    head, base = pull.get("headRefOid"), pull.get("baseRefOid")
    if pull.get("state") != "OPEN":
        raise Refused(f"{repository}#{number} is not open")
    if not all(isinstance(sha, str) and _SHA.fullmatch(sha) for sha in (head, base)):
        raise Refused(f"GitHub did not tell the revisions of {repository}#{number}")
    listed = preflight.model(readers, agent, model, os.getcwd())  # no worktree is known here: OpenCode may tell other models in it
    if listed.refusal is not None:
        raise Refused(f"{listed.refusal}. It was asked in {os.getcwd()}: if the worktree of the review has a configuration of its"
                      " own, run this there")
    _reached(reach)
    expires_at = _until(args.hours)
    grant = review_grant(profile, spec, repository=repository, pr=number, head=head, base=base, agent=agent, model=model,
                         expires_at=expires_at, permission_set=allowed,
                         configuration=_configuration(profile, layout, (spec["capability"], PUBLISH)))
    if allowed is not None:
        may = "The agent may do this without asking, and nothing else:\n\n" if allowed["set"]["other"] == "deny" else (
            "The agent may do this without asking, and has to ask for anything else:\n\n")
        may += "\n".join(f"  {line}" for line in permissions.described(allowed, agent)) + "\n\n"
    else:
        may = f"Permissions: {uncovered['why']}.\n\n" if uncovered is not None else ""
    print(f"""One authorization to dispatch a review and to publish its report, as a comment, without asking again.

  PR:       {grant['target']}
  HEAD:     {head}
  base:     {base}
  purpose:  {spec['purpose']} (profile {profile.name})
  agent:    {agent}
  model:    {model}
            ({listed.note or f'it is in the list of models of {agent}'})
  valid:    {args.hours} h, until {grant['expires_at']}
  file:     {str(output)!r}

It is only valid under the configuration there is now. If any of this changes, it covers nothing:
{_under(grant['configuration'])}

{may}It also covers an explicit new attempt of the same review (--supersedes). With it you state that:
{chr(10).join(f'  - {sentence};' for sentence in _ATTESTED.values())}
""", file=screen, flush=True)
    _typed(terminal, screen)
    _write_new(output, grant)
    return {"status": "written", "authorization": str(output), "authority_id": grant["authority_id"],
            "target": grant["target"], "head": head, "base": base, "purpose": spec["purpose"],
            "expires_at": grant["expires_at"], **({"permissions": allowed["ref"]} if allowed is not None else {})}


def _visible(text: str) -> str:
    """The whole text, each line marked. What a terminal would obey, or would not show, is written as its code: the text is
    of an agent, and could otherwise hide what is being authorized."""
    return "\n".join("  | " + "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in line)
                     for line in text.split("\n"))


def _publish(args: argparse.Namespace, orca: Orca, github: GitHub, terminal: TextIO, screen: TextIO,
             reach: Callable[[], Any], validator: Any) -> dict[str, Any]:
    """Authorize publishing this text, by this operation, about the revisions it was asked for (M-4)."""
    _askable(args, terminal, screen)
    body, output = publishing.read_body(args.body_file.expanduser()), _output(args)  # read once: it is what is shown and bound
    layout = ConfigLayout(args.config_dir.expanduser())
    profile = load_profile(layout.profile(args.profile), ATTESTATIONS)
    _shown("profile name", profile.name)
    _declared(profile, layout)
    with closing(JournalReading(args.state_dir.expanduser() / "journal.db")) as journal:  # a copy: nothing is written in it
        if not journal.exists or not journal.available:
            raise Refused(f"the journal could not be read: {journal.detail or 'there is none'}")
        row = journal.get(args.operation)
        if row is None:
            raise Refused(f"unknown operation: {args.operation}")
        if (row["domain"], row["profile"]) != (DOMAIN, profile.name) or (row.get("executor") or "") not in ("", EXECUTOR):
            raise Refused(f"{args.operation} is not an operation of Orca of profile {profile.name}")
        runtime = OrcaRuntime(orca=orca, github=github, validator=validator, runtimes={}, allow_dispatch=False)
        expectation = runtime.followed(profile, row)
        if runtime.unsupported(expectation.get("contract")) or contracted_effects.requirement(expectation.get("contract")) is None:
            raise Refused(f"{args.operation} has no contract to publish a report")
        asked, expires_at = publishing.material(row, expectation, body), _until(args.hours)
        grant = {"approved": True, "authority_id": f"publish-{uuid.uuid4().hex}", "expires_at": expires_at.isoformat(),
                 "profile": profile.name, "target": row["target"], "capabilities": [PUBLISH],
                 "parameters_digest": parameters_digest(asked), "configuration": _configuration(profile, layout, (PUBLISH,))}
        profile = _resolved(profile, layout)
        # Judged with the grant itself, by what judges it again when it is published. The publisher has nothing to send with.
        judge = publishing.Publishing(runtime, publishing.ReviewPublisher(_nothing_is_sent, profile.config.get("repository")),
                                      profile, grant, journal)
        facts, intent, notes = judge.judged(Action(PUBLISH, row["target"], {"operation": args.operation, "body": body}))
    if facts["already_called"]:
        raise Refused(f"{args.operation} already made its call, or may have, and it is not made again: see sawe operation track")
    if lacking := publishing.missing(facts):
        if judge.validation is not None and judge.validation.status != "available":
            notes.append(f"nobody validated the report (acp_validator: {judge.validation.status}"
                         f"{', ' + judge.validation.detail if judge.validation.detail else ''})")
        why = "; ".join(shown_text(note) or "not said" for note in notes)  # they may be the words of gh, Orca or the validator
        raise Refused(f"it could not be published now: {', '.join(lacking)}{': ' if why else ''}{why}")
    _reached(reach)
    origin = "dispatched by SAWE" if row.get("origin") is None else "started outside SAWE, and registered"
    print(f"""The text that would be published:

{_visible(body)}

One authorization to publish the text above as a comment, by one operation, and nothing else.

  PR:        {_shown('target', row['target'])}
  HEAD:      {asked['head']}
  base:      {asked['base']}
  operation: {args.operation} (profile {profile.name}), {origin}
  report:    {_shown('report', intent['report'])} ({intent['report_type']})
  text:      {str(args.body_file)!r}, {len(body.encode())} bytes, sha256 {asked['version']}
  valid:     {args.hours} h, until {grant['expires_at']}
  file:      {str(output)!r}

If the text, the HEAD or the base changes, nothing is published. It dispatches nothing.
It is only valid under the configuration there is now. If any of this changes, it covers nothing:
{_under(grant['configuration'])}
""", file=screen, flush=True)
    _typed(terminal, screen)
    _write_new(output, grant)
    return {"status": "written", "authorization": str(output), "authority_id": grant["authority_id"], "operation": args.operation,
            "target": grant["target"], "head": asked["head"], "base": asked["base"], "version": asked["version"],
            "expires_at": grant["expires_at"]}


def _nothing_is_sent(*_: Any, **__: Any) -> Any:
    raise RuntimeError("an authorization sends nothing")


def _settle(args: argparse.Namespace, orca: Orca, github: GitHub, terminal: TextIO, screen: TextIO) -> dict[str, Any]:
    """Authorize closing one attempt, in the only way that what Orca says of it now allows (A-30)."""
    _askable(args, terminal, screen)
    output = _output(args)
    profile = load_profile(ConfigLayout(args.config_dir.expanduser()).profile(args.profile), ATTESTATIONS)
    _shown("profile name", profile.name)
    with closing(JournalReading(args.state_dir.expanduser() / "journal.db")) as journal:  # a copy: nothing is written in it
        if not journal.exists or not journal.available:
            raise Refused(f"the journal could not be read: {journal.detail or 'there is none'}")
        row = journal.get(args.operation)
        if row is None:
            raise Refused(f"unknown operation: {args.operation}")
        if row["profile"] != profile.name or (row.get("executor") or "") not in ("", EXECUTOR):
            raise Refused(f"{args.operation} is not an operation of Orca of profile {profile.name}")
        if row["state"] == "worker_completed":
            runtime = OrcaRuntime(orca=orca, github=github, runtimes={}, allow_dispatch=False)
            said = unanswered.judged(journal, runtime, profile, args.operation, time.time())
        else:
            said = recovery.judged(journal, orca, args.operation, time.time())
    if said["code"] not in (None, "brief_not_delivered"):
        wait = f": wait {said['seconds']} s" if "seconds" in said else ""
        which = f": {', '.join(map(str, said['reviews']))}" if "reviews" in said else ""
        raise Refused(f"{args.operation} cannot be closed this way now ({said['code']}){wait}{which}")
    call, expires_at = said.get("call"), _until(args.hours)
    if call is not None:
        read, dispatch, failure = said["read"], None, "; ".join(shown_text(d) or "" for d in said["doubts"]) or "not recorded"
        asked = unanswered.material(args.operation, call)
    else:
        attempt, read, dispatch = said["attempt"], said["read"], said.get("dispatch")
        failure = shown_text(attempt["detail"]) or "not recorded"
        asked = recovery.settlement(args.operation, attempt["attempt_id"], dispatch)
    grant = {"approved": True, "authority_id": f"settle-{uuid.uuid4().hex}", "expires_at": expires_at.isoformat(),
             "profile": profile.name, "target": row["target"],
             "capabilities": [recovery.SETTLE if dispatch is None and call is None else recovery.ABANDON],
             "parameters_digest": parameters_digest(asked)}
    source, what = "Orca", "is uncertain"
    if call is not None:
        source, what = "GitHub", "ended without an answer about its publication"
        says = (f"the PR has {read['reviews']} reviews, all read; none of them can be of the call to publish {call},\n"
                "             by its date and its text")
        ends = "the operation ends abandoned; the call stays without an answer"
        warning = ("It is NOT proven that the call published nothing: nobody answered it. With the word you give the operation up\n"
                   "and take that risk. Nothing is sent again, and nothing is told as published.")
        closing_it, why = ["close", args.operation, "--profile", profile.name, "--unanswered", call], "its publication was not answered"
    elif dispatch is None:
        says = f"nothing of this attempt started ({read['workers']} workers read, twice; none of the task that may have run)"
        ends = "the operation and its attempt end not_committed"
        warning = "Orca proves that nothing started. With the word you decide that the operation is closed."
        closing_it, why = ["recover", args.operation, "--profile", profile.name, "--not-started"], "nothing started"
    else:
        _shown("dispatch", dispatch)
        cause = said["cause"] or "not said"
        says = f"dispatch {dispatch} failed as its task was being delivered: {cause}"
        ends = "the operation ends abandoned; its attempt stays uncertain"
        warning = ("It is NOT proven that the agent read nothing: Orca only says that the delivery failed and that the worker\n"
                   "ended. With the word you give the operation up and take that risk.")
        closing_it, why = ["close", args.operation, "--profile", profile.name, "--undelivered", dispatch], "the task was not delivered"
    given = [x for option, value, default in (("--config-dir", args.config_dir, ConfigLayout().root),
                                              ("--state-dir", args.state_dir, default_state_root()))
             if value != default for x in (option, str(value))]
    command = shlex.join(["sawe", *given, "--authorization", str(output.absolute()), "operation", *closing_it, "--reason", why])
    print(f"""One authorization to close an operation that {what}, and nothing else.

  operation: {args.operation} (profile {profile.name})
  target:    {_shown('target', row['target'])}
  failure:   {failure}
  {source} says: {says}
  result:    {ends}
  valid:     {args.hours} h, until {grant['expires_at']}
  file:      {str(output)!r}

{warning}
Its work may then be dispatched again, with --supersedes and an authorization of its own.
""", file=screen, flush=True)
    _typed(terminal, screen)
    _write_new(output, grant)
    return {"status": "written", "authorization": str(output), "authority_id": grant["authority_id"], "operation": args.operation,
            "target": grant["target"], "capability": grant["capabilities"][0], "expires_at": grant["expires_at"],
            **({"dispatch": dispatch} if dispatch is not None else {}), **({"call": call} if call is not None else {}), "command": command}


def main(argv: Sequence[str] | None = None, *, github: GitHub | None = None,
         reach: Callable[[], Any] | None = None, orca: Orca | None = None,
         model_readers: Mapping[str, Any] | None = None, validator: Callable[[Mapping[str, Any]], bool] | None = None) -> int:
    """``validator``: of a host that has its own, for ``publish``; without it, it is the one of the profile."""
    try:
        args = parser().parse_args(argv)
        if args.command == "configuration":
            told = _shown_configuration(args)
        elif args.command == "settle":
            told = _settle(args, orca or Orca(), github or GitHub(), sys.stdin, sys.stderr)
        elif args.command == "publish":
            told = _publish(args, orca or Orca(), github or GitHub(), sys.stdin, sys.stderr, reach or review_transport.connect, validator)
        else:
            told = _review(args, github or GitHub(), sys.stdin, sys.stderr, reach or review_transport.connect,
                           preflight.model_readers() if model_readers is None else model_readers)
    except (Refused, GitHubError, ValueError, OSError, KeyboardInterrupt) as exc:
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc),
                          "note": "Nothing was authorized or written."}))
        return 1
    print(json.dumps(told, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
