"""The part of a task that depends on its purpose and on its permission set, to be pasted in it (B-12, #118).

SAWE does not read the text of a task (D-120-9): it gives the text that the two tasks of the 1.1.0 pilot lacked. Every
command in it is asked first of what judges the set, so it promises none that the set refuses.
"""
from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from sawe_dev import effects as contracted_effects

from .. import acp
from . import OPENCODE, judge, rules

# (what is shown, what is asked of the set in its place): of each group, what an agent most needs. Not all that it has.
_NUMBER = "NUMBER"
_COMMANDS = {
    "inspect": ("git status", "git diff", "git log", "git show", "git fetch origin", "gh pr view", "gh pr diff", "gh pr checks",
                "gh issue view", "ls", "cat", "head", "tail", "grep", "rg", "find"),
    "test": ("pytest", "python -m pytest", "uv run pytest", "ruff check", "mypy"),
    "setup": ("uv sync", "python3 -m venv .venv", ".venv/bin/pip install"),
    "deliver": tuple(f"orca orchestration {verb}" for verb in ("ask", "check", "task-update", "send"))}
_COMMIT = ("git add", "git commit")
_PUSH, _TELL = "git push origin HEAD", "orca orchestration send"
_COMMENT = f"gh pr comment {_NUMBER} --body-file FILE"
_NOWHERE = "/nonexistent"  # the set is judged before there is a worktree: what is shown names no file of one


def _may(found: Mapping[str, Any], agent: str, commands: Sequence[str]) -> set[str]:
    """Those that the set lets run, by what decides it. In doubt a command is left out."""
    asked = {c: c.replace(_NUMBER, "1") for c in commands}
    told = (rules.refused if agent == OPENCODE else judge.refused)(_NOWHERE, {**found["set"], "must": list(asked.values())})
    return {c for c, line in asked.items() if not any(why.startswith(f"{line}: ") for why in told)}


def _envelope(config: Mapping[str, Any], report: str) -> str:
    """The least that SAWE needs to take a report for one of this type."""
    roles = config.get("acp_role_types") or acp.ROLE_TYPES
    return json.dumps({
        "protocol_version": max(config.get("acp_versions") or ["1.0"]), "report_id": "A NEW UUID", "report_type": report,
        "role": next((role for role, types in roles.items() if report in types), "ROLE"), "repository": config.get("repository"),
        "pr": _NUMBER, "head_sha": "FULL SHA OF THE HEAD", "base": {"sha": "FULL SHA OF THE BASE"}}, indent=1).replace(
            f'"{_NUMBER}"', _NUMBER)


def task_text(config: Mapping[str, Any], spec: Mapping[str, Any], found: Mapping[str, Any], agent: str) -> str:
    """``spec``: the purpose. ``found``: its set, as this agent is dispatched with it (``permissions.of``)."""
    given, writes = found["set"], spec["writes"]
    creates = [f'gh pr create --base {b} --title "TITLE" --body-file FILE' for b in given.get("base", ())]
    opened = [c for g in given.get("groups", ()) for c in _COMMANDS.get(g, ())]
    exact = [c for c in dict.fromkeys((*map(rules.typed, given.get("run", ())), *given.get("must", ()))) if c not in opened]
    may = _may(found, agent, [*_COMMIT, _PUSH, *creates, _COMMENT, _TELL, *opened, *exact])

    def shown(commands: Sequence[str]) -> list[str]:
        return [f"`{c}`" for c in commands if c in may]
    places = ["the worktree" if p == "." else json.dumps(p, ensure_ascii=False) for p in given.get("write", ())]
    steps = []
    if writes and shown(_COMMIT):
        steps.append(f"Commit on the current branch, with {' and '.join(shown(_COMMIT))}.")
    if writes and _PUSH in may:
        steps.append(f"Push it, only as `{_PUSH}`.")
        if shown(creates):
            steps.append(f"If there is no PR yet, open it, only as {' or '.join(shown(creates))}.")
    elif writes:
        steps.append("Do not push nor open a PR: you are not allowed to. Leave the work in the worktree.")
    steps.append(f"Write the report in a file. You may write only here: {', '.join(places)}." if places else
                 "You may write no file: give the whole report in your last answer.")
    if contracted_effects.contracted(config, spec):
        steps.append("Do not publish the report on GitHub: SAWE publishes it, once, after you end.")
    elif places and _COMMENT in may:
        steps.append(f"Publish the report as a comment of the PR, only as `{_COMMENT}`.")
    else:
        steps.append("Do not publish the report on GitHub: you are not allowed to.")
    steps.append(f"Last, after all the others, tell Orca that the task ended, as it asked you to, with `{_TELL}`."
                 if _TELL in may else "Then end. You are not allowed to call Orca.")
    reports = spec["reports"]
    return "\n".join([
        f"Report: {' and '.join(f'`{r}`' for r in reports)}, with exactly one ACP envelope in {'it' if len(reports) == 1 else 'each'}:"
        " a JSON object in an HTML comment, with at least these fields and the others that the protocol asks for.", "",
        *(line for r in reports for line in ("<!--", _envelope(config, r), "-->", "")),
        "Delivery, in this order:", *(f"{n}. {step}" for n, step in enumerate(steps, 1)), "",
        *(["Commands you may run without asking, one at a time. With arguments, only those that read or check: an option that writes,"
           " or a path out of the worktree, may not be allowed.", *(f"- {c}" for c in shown(opened)), ""] if shown(opened) else []),
        *(["Commands you may run only as they are here:", *(f"- {c}" for c in shown(exact)), ""] if shown(exact) else []),
        f"Anything else is {'refused' if given['other'] == 'deny' else 'asked of a person, who may not be there'}: do not count on it."])
