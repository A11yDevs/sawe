"""``sawe.role.main``: the entry of a role that coordinates, by a command of its own (SEP-0004, E3a).

It only reads what was written and tells the answer. What is asked is judged in ``sawe.mediation``. It is transitory: it takes no
other action, option or name (SEP-0005, D-C3A-4), and nothing but its own command depends on it.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NoReturn

from . import cli, mediation
from .composition import Composition, Runtime
from .journal import JournalReading
# Those that nothing here uses are for who took them from this module before they had their own.
from .mediation import (ACTIONS, ANOTHER, DECISION, EXPECTED, FORBIDDEN, LIMITS, LOCAL, NOT_OFFERED, POLICY, QUERY, SENSITIVE, Asked,
                        Gate, Mediated, Prepared, Seen, declared, offered, refused)


class _Usage(ValueError):
    """It is no invocation of this entry. What was written is not told again."""


class _Parser(cli._Parser):
    def error(self, message: str) -> NoReturn:
        raise _Usage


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
        ctx = (mediation.Query if asked.kind == QUERY else cli.Context)(args, composition)
        answer = mediation.answer(ctx, action, role, roles[role], agent, actions)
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
