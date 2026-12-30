"""A permission set as the rules of OpenCode, which asks nobody: it reads them from a file of the worktree (#108).

A rule is ``{action, resource, effect}``, the last one that matches decides, and a resource is a text where ``*`` is
anything, spaces and ``/`` included, and ``?`` one character (``matches`` does as OpenCode 2 does). For a shell command
the resource is its text as it was written. So a rule cannot tell a quoted word from the same word without quotes, and
what must not be said is refused also when a quote, a backslash, a variable or a brace cuts it.

What OpenCode does not show to any rule cannot be refused here: a redirection that is not of one simple command
(``a | b > c``, ``a && b > c``), one without a command, ``export``, and what the code that a command runs does.
"""
from __future__ import annotations

import functools
import itertools
import json
import os
import re
import shlex
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from sawe.mediation import ACTIONS, LOCAL, NAMES

from .shell import Refused, commands

MARK = "sawe-permissions"
_CUTS = "\"'/$`{"  # what may split a word and leave it the same; a backslash is read as / by OpenCode
_LEAD = ("\t", *(f"{before}{c}" for before in " \"'" for c in "$`{"))  # a word that is known only when it runs

_READ = ("ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "find", "cut", "tr", "jq", "diff", "cmp", "comm", "echo",
         "printf", "test", "[", "which", "type", "sleep", "uname", "nl", "stat", "basename", "dirname", "realpath", "shasum",
         "sha256sum", "column", "command -v")
_GIT = ("status", "diff", "log", "show", "blame", "ls-files", "ls-tree", "rev-parse", "rev-list", "merge-base", "cat-file", "describe",
        "shortlog", "show-ref", "for-each-ref", "check-ignore")
_GH = ("pr view", "pr diff", "pr checks", "pr list", "pr status", "issue view", "issue list", "run view", "run list", "run watch",
       "workflow view", "workflow list", "release view", "release list", "repo view", "label list")
_PYTHONS = ("python", "python3", ".venv/bin/python", ".venv/bin/python3", "uv run python")
_ORCA = tuple(f"{o} orchestration {c}" for o in ("orca", "orca-ide") for c in ("send", "ask", "check", "task-update"))

# Of each group: what it allows followed by anything, and what it allows only as it is here.
_OPEN: dict[str, tuple[str, ...]] = {
    "inspect": (*_READ, *(f"git {v}" for v in _GIT), *(f"git --no-pager {v}" for v in ("diff", "log", "show", "status")),
                "git fetch origin", *(f"gh {v}" for v in _GH)),
    "test": (*(f"{at}{t}" for at in ("", "uv run ", ".venv/bin/") for t in ("pytest", "mypy", "ruff check", "ruff format --check",
                                                                           "ruff format --diff")),
             *(f"{p} -m {t}" for p in _PYTHONS for t in ("pytest", "unittest", "mypy", "ruff check", "ruff format --check"))),
    "setup": ("uv sync", ".venv/bin/pip install", ".venv/bin/python -m pip install"),
}
_ONLY: dict[str, tuple[str, ...]] = {
    "inspect": ("pwd", "true", "false", ":", "date", "date -u", "date -Iseconds", "sort", "sort -u", "sort -n", "sort -r", "sort -rn",
                "sort -nr", "uniq", "uniq -c", "uniq -d", "uniq -u", "git --version", "gh --version", "gh auth status"),
    "test": ("ruff --version", "mypy --version"),
    "setup": ("python -m venv .venv", "python3 -m venv .venv", "uv --version", "uv python list", "docker version", "docker info"),
}
# Reads that ``_NEVER`` would refuse by their first words. Nothing in them is open, so they may come after it.
_READS = ("git remote", "git remote -v", "git remote get-url origin", "git config user.name", "git config user.email",
          "git config --get user.name", "git config --get user.email", "git config --list", "git worktree list", "git stash list",
          "git branch", "git branch -a", "git branch -r", "git branch -v", "git branch -vv", "git branch --show-current", "git branch --list")
_PUSHES = ("git push origin HEAD", "git push -u origin HEAD")
# D-03: whatever the groups or ``run`` say.
_NEVER = ("git push*", *(f"git {o}*" for o in ("-c", "-C", "--git-dir", "--work-tree", "--exec-path", "--config-env", "--namespace")),
          "git --no-pager push*", *(f"git {v} *" for v in ("switch", "checkout", "config", "remote", "worktree", "symbolic-ref", "merge", "pull")),
          *(f"gh pr {v} *" for v in ("merge", "review", "close", "checkout")),
          *(f"gh issue {v} *" for v in ("create", "edit", "comment", "close", "reopen", "delete", "develop", "lock", "unlock", "pin",
                                        "unpin", "transfer")),
          *(f"gh release {v} *" for v in ("create", "edit", "upload", "delete", "delete-asset")),
          *(f"gh workflow {v} *" for v in ("run", "enable", "disable")), *(f"gh run {v} *" for v in ("rerun", "cancel", "delete")),
          "gh api graphql*", *(f"gh api*{o}*" for o in (" -X", " -f", " -F", " -i", "--method", "--field", "--raw-field", "--input")))


def matches(text: str, pattern: str) -> bool:
    """As OpenCode 2 compares a resource with a rule: ``\\`` is ``/``, and a last `` *`` may be nothing."""
    return _read_as(pattern).fullmatch(text.replace("\\", "/")) is not None


@functools.lru_cache(maxsize=4096)  # a set has a thousand, and each command is asked of all
def _read_as(pattern: str) -> re.Pattern[str]:
    head, last = (pattern[:-2], "(?: .*)?") if pattern.endswith(" *") else (pattern, "")
    found = "".join({"*": ".*", "?": "."}.get(c) or re.escape(c) for c in head.replace("\\", "/"))
    return re.compile(found + last, re.S)


def effect(rules: Iterable[Mapping[str, str]], action: str, resource: str) -> str:
    """What the rules say: the last one that matches, and ``ask`` if none does."""
    told = "ask"
    for rule in rules:
        if matches(action, rule["action"]) and matches(resource, rule["resource"]):
            told = rule["effect"]
    return told


def problem(given: Mapping[str, Any]) -> str | None:
    """What a set has that these rules cannot say as it was meant; None if nothing."""
    for path in (*given.get("read", ()), *given.get("write", ())):
        if re.search(r"[*?\\]", path):
            return f"OpenCode would read a wildcard in a path: {path}"
    for run in given.get("run", ()):
        if any(re.search(r"[*?\\]", word) for word in run):
            return f"OpenCode would read a wildcard in a command that has to be exact: {shlex.join(run)}"
    for branch in given.get("base", ()):
        if not re.fullmatch(r"\w[\w./-]*", branch):
            return f"not a branch that can be named in a rule: {branch}"
    return None


def _cut(*options: str) -> list[str]:
    """An option, and every way to write it cut."""
    return [text for o in options for text in (*(o[:i] + c for i in range(1, len(o)) if o[i - 1] != " " for c in _CUTS), o)]


def _quoted(heads: Sequence[str], command: str) -> list[tuple[str, bool]]:
    """(rule, whether it allows), in order: of a command that says a text, a ``>`` only inside its quotes.

    One is inside when an odd number of quotes comes before it. A rule says "at least so many", and the last one decides:
    after what 2 quotes allow comes the refusal of a ``>`` with an even number before, and then the same for 4. With more than
    4, a ``>`` is always refused; so it is with both kinds in pairs, or with a quote after a backslash."""
    found = [(f"{command}*>*", False)]
    for q in "\"'":
        def of(before: int, after: int, q: str = q) -> str:
            return f"{command}*{f'{q}*' * before}>*{f'{q}*' * after}"
        for count in (2, 4):
            found += [(f"{head} *{f'{q}*' * count}", True) for head in heads]
            found += [(of(before, count - before), False) for before in range(0, count + 1, 2)]
    for pairs in sorted(set(itertools.permutations("\"\"''"))):
        found += [(f"{command}*{'*'.join((*pairs[:i], '>', *pairs[i:]))}*", False) for i in range(5)]
    found += [(f"{command}*{'*'.join(two)}*", False) for q in "\"'" for two in ((f"/{q}", ">"), (">", f"/{q}"))]
    return found


def _word(word: str, at: str, double: bool) -> str:
    """One word as a shell reads it. ``at``: how the home is written."""
    rest = next((word[len(h):] for h in ("~", str(Path.home())) if word == h or word.startswith(f"{h}/")), None)
    told, before = (word, "") if rest is None else (rest, at)
    if double and not re.search(r'["$`!]', told) and (before or told != shlex.quote(told)):
        return f'"{before}{told}"' if before != "~" else f'~/"{told[1:]}"'
    return before + (shlex.quote(told) if told or rest is None else "")


def _exact(words: Sequence[str]) -> list[str]:
    """The ways to write one command, word by word: with each quote, and with each name of the home."""
    return list(dict.fromkeys(" ".join(_word(w, at, double) for w in words)
                              for at in ("~", "$HOME", str(Path.home())) for double in (False, True)))


def typed(words: Sequence[str]) -> str:
    """The way to tell somebody: one that these rules allow, and where the shell still reads the ``~``."""
    plain = " ".join(_word(w, "~", False) for w in words)
    return plain if not re.search(r"""~['"]""", plain) else " ".join(_word(w, "~", True) for w in words)


def _kept(*names: str) -> list[str]:
    """A name of the worktree and what is in it, wherever it is and in any case: some disks do not tell them apart."""
    found = []
    for name in names:
        ways = [(c.lower(), c.upper()) if c.isalpha() and (i % 2 or len(name) < 5) else ("?",) if c.isalpha() else (c,)
                for i, c in enumerate(name)]
        found += [f"{before}{''.join(way)}{after}" for way in itertools.product(*ways) for before in ("", "*/") for after in ("", "/*")]
    return found


def _places(paths: Iterable[str], root: Path) -> tuple[bool, list[str], list[str]]:
    """(whether the whole worktree is among them, those of the worktree, those out of it), as OpenCode names them.

    A path of the worktree that a link takes out of it is not what was authorized."""
    whole, inside, outside = False, [], []
    for told in paths:
        lexical = Path(os.path.normpath(root / os.path.expanduser(told)))
        real = Path(os.path.realpath(lexical))
        if real == root or real in root.parents:
            whole = True
        if real != root and root in real.parents:
            inside += [str(p.relative_to(root)) for p in (lexical, real) if root in p.parents]
        elif real != root and told.startswith(("/", "~")):
            outside += [str(lexical), str(real)]
    return whole, list(dict.fromkeys(inside)), list(dict.fromkeys(outside))


def rules(given: Mapping[str, Any], directory: str | Path) -> list[dict[str, str]]:
    """The rules of a set in its worktree. The order is the meaning: each part may take back what is before it."""
    root, other, groups = Path(os.path.realpath(directory)), given["other"], set(given.get("groups", ()))
    found: list[dict[str, str]] = []

    def say(action: str, told: str, resources: Iterable[str]) -> None:
        found.extend({"action": action, "resource": r, "effect": told} for r in dict.fromkeys(resources))

    def within(command: str, parts: Iterable[str], told: str = other) -> None:
        say("shell", told, (f"{command}*{part}*" for part in parts))

    say("*", other, ["*"])
    # Files. OpenCode names what is in the worktree from it, and what is out of it from /.
    whole, inside, outside = _places(given.get("write", ()), root)
    _, read_in, read_out = _places(given.get("read", ()), root)
    beyond = ("/*", "..", "../*")
    if "inspect" in groups or whole:
        say("read", "allow", ["*"])
        say("read", other, beyond)
    if "inspect" in groups:
        say("glob", "allow", ["*"])
        say("grep", "allow", ["*"])
    say("read", "allow", (x for p in (*inside, *read_in, *outside, *read_out) for x in (p, f"{p}/*")))
    say("read", other, ("*.env", "*.env.*"))
    say("read", "allow", ["*.env.example"])
    if whole:
        say("edit", "allow", ["*"])
        say("edit", other, beyond)
    say("edit", "allow", (x for p in (*inside, *outside) for x in (p, f"{p}/*")))
    say("edit", "deny", _kept(".git", ".opencode"))
    say("external_directory", other, ["*"])
    # It asks for the directory of a file, so a path that is a file opens its directory here, and ``read`` closes the rest.
    say("external_directory", "allow", (x for p in (*outside, *read_out) for x in (
        f"{p}/*", *([f"{os.path.dirname(p)}/*"] if os.path.dirname(p) != "/" and os.path.isfile(p) else []))))
    # A skill is text of a directory ``skills``: reading that directory, or the one of a skill, is what lets load it.
    say("skill", "allow", (("*" if p.name == "skills" else p.name) for p in map(Path, (*read_in, *read_out)) if "skills" in (
        p.name, p.parent.name)))

    # Commands that read, test and prepare. None writes with the shell: a redirection only joins the errors or drops them.
    chosen = [g for g in ("inspect", "test", "setup") if g in groups]
    opened = [c for g in chosen for c in _OPEN[g]]
    only = [c for g in chosen for c in _ONLY[g]]
    say("shell", "allow", (*(f"{c} *" for c in opened), *only))
    say("shell", other, ["*>*"])
    say("shell", "allow", (f"{c}{more} {end}" for end in ("2>&1", "2>/dev/null") for c in (*opened, *only) for more in (
        ("", " *") if c in opened else ("",))))
    say("shell", other, ["*>*>*"])
    if "inspect" in groups:
        within("find", (*_cut("-ex", "-ok", "-de", "-fp", "-fl"), *_LEAD))
        within("rg", (*_cut("--pre", "--ho"), *_LEAD))
        within("git", (*_cut("--ou"), *_LEAD))
        within("git fetch origin", (" -", ":", "+", '"', "'"))
        within("jq", ("env", "ENV"))
        within("gh", ("env", "ENV", *_cut("--web"), *_LEAD))
        for verb in _GH:
            if verb != "run list":  # where it is a workflow
                within(f"gh {verb}", _cut(" -w", " -cw"))
        say("shell", "allow", ("date +*",))
        within("date +", (" ?", "\t", ">"))
        # sed -n '1,20p' file: one program in single quotes, without a letter that runs, writes or reads a file.
        say("shell", "allow", ("sed -n '*'", "sed -n '*' ?*"))
        within("sed -n '", ("'*'", '"', " $", "`", "{", "\t", "\n", " -", "/-", ">", *(f"{c}*'" for c in "ewriWRF-")))
        say("shell", "allow", ("gh api repos/?*",))
        api = (*_LEAD, "\n", "env", "ENV", "graphql", '"-', "'-", "/-", ">")
        within("gh api", (" -", *api))
        say("shell", "allow", ("gh api repos/?* --paginate", "gh api repos/?* --jq ?*"))
        within("gh api", (" -* -", *api))
    if "test" in groups:  # what they are asked; what the code that they run does is not known here
        within("*ruff", ("--fix", "--unsafe-fixes", "--add-noqa", "--output-fi", "--config", " -o", " -c", " -qo", " -qc", " -vo", " -vc"))
        within("*mypy", ("--ins", "--python-e", "--cache-d", "--config", "-report", "--jun", "--any-e"))
        within("*pytest", ("--pastebin", "--snapshot-update", "--debug", "--override-ini", "--config-file", " -o", " -c", "--junit",
                            "--log-file", "--basetemp", "--report-log", "--html", *(f"--cov-report{by}{kind}" for by in "= " for kind in (
                                "html", "xml", "json", "lcov", "annotate", "markdown"))))
    if "setup" in groups:
        within("*pip install", (" -t", "--target", "--root", "--prefix", "--src", "--log", "--report", "--cache-dir", "--python"))

    # What is said to somebody has a text, where > is only a sign.
    def saying(heads: Sequence[str], command: str) -> None:
        for resource, good in _quoted(heads, command):
            say("shell", "allow" if good else other, [resource])

    if "deliver" in groups:
        say("shell", "allow", (*(f"{c} *" for c in _ORCA), "orca status", "orca status --json", "orca-ide status"))
        saying(_ORCA, "orca")
    if "commit" in groups:
        say("shell", "allow", ("git add *", "git commit *"))
        saying(["git commit"], "git commit")
        within("git add", (*_cut("--fo"), " -f", " -?f", ".opencode", ">", *_LEAD))
        within("git commit", (*_cut("--am"), " $", " {-", "\t-"))
    if "publish" in groups:
        # Three forms, whole. In the title there is no other quote of its kind, and after it one word: no other option fits.
        say("shell", "allow", (f"gh pr create --base {b} --title {q}*{q} --body-file ?*" for b in given.get("base", ()) for q in "\"'"))
        say("shell", "allow", (f"gh pr comment {n}* --body-file ?*" for n in range(1, 10)))
        for command in ("gh pr create ", "gh pr comment "):
            within(command, ("$", "`", "\t", "\n", '"*"*"', "'*'*'", *(f"--body-file*{c}" for c in "\"'{><"),
                             *(f"--body-file{c}" for c in (" -", "*.env", " /", " ~", "*../", "  ?", " ?* ?", "*--body-file"))))
        within("gh pr comment ", ('"', "'", "{", " ?* --body-file"))

    say("shell", "allow", (text for run in given.get("run", ()) for text in _exact(run)))
    # The end: what no set opens, and then what has nothing open in it.
    say("shell", "deny", _NEVER)
    say("shell", "deny", (text for run in given.get("run", ()) if _hides(run) for text in _exact(run)))
    if "inspect" in groups:
        say("shell", "allow", _READS)
    if "publish" in groups:
        say("shell", "allow", (f"{p}{end}" for p in _PUSHES for end in ("", " 2>&1")))
    return found


# A role that coordinates (SEP-0004, E3b): it runs its entry and what reads, and nothing else of SAWE, Orca, git or GitHub.
# Of Orca, what SAWE itself reads with, and what its documentation says that only reads. ``check`` without --peek takes a message.
_ORCA_READS = tuple(f"orca orchestration {c}" for c in ("run-current", "task-list", "worker-list", "worker-show", "worker-read", "dispatch-show"))
_ORCA_ONLY = ("orca orchestration check --peek", "orca orchestration check --peek --json")
_PROGRAMS = ("sawe", "sawe-role", "orca", "orca-ide")
_MODULES = ("*python* -m sawe*", "*python* -msawe*")
# By name, and by a path only before the groups: after them, a path would also close ``ls src/sawe``.
_AFTER = ("sawe*", "orca*", *_MODULES)  # git push is never open, whatever the set says
_BEFORE = (*_AFTER, "*python* -*m*sawe*", "gh*", *(f"*/{p}{end}" for p in (*_PROGRAMS, "gh", "git") for end in (" *", "\t*", ">*", "<*")))
_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")  # neither a wildcard, nor what a shell would need quotes for


def problem_of_role(given: Mapping[str, Any], role: str, profile: str) -> str | None:
    """What the set of a role that coordinates may not have, or what its rules cannot say; None if nothing (E3B-12)."""
    for name in (role, profile):
        if not _NAME.fullmatch(name):
            return f"a rule cannot name it exactly: {json.dumps(name)}"
    if beyond := sorted(set(given.get("groups", ())) - {"inspect"}):
        return f"a role that coordinates only has the group inspect: {', '.join(beyond)}"
    if given.get("write"):
        return "a role that coordinates writes nothing"
    for run in given.get("run", ()):
        for word in run:
            if os.path.basename(word.rstrip("/")) in (*_PROGRAMS, "git", "gh") or re.match(r"(-\w*m)?sawe(_\w+)?(\.|$)", word):
                return f"a role that coordinates runs it by its entry or not at all: {shlex.join(run)}"
    return None


# The names of ``sawe`` that say nothing of the state (SEP-0005, C3a part 1): whoever asks may have them.
_NEUTRAL = ("reflect.list@1", "reflect.describe@1", "reflect.validate@1", "reflect.help@1", "compose.check@1", "compose.run@1",
            "host.whoami@1", "planning.verify@1")


def _say(action: str, told: str, resources: Iterable[str]) -> list[dict[str, str]]:
    return [{"action": action, "resource": r, "effect": told} for r in dict.fromkeys(resources)]


def _by_name(profile: str, actions: Iterable[str]) -> list[dict[str, str]]:
    """What opens ``sawe NAME@VERSION`` with this profile, for these actions, each name whole: a new one is not opened by itself.
    Then what closes a line that the shell would read as something else. A { stays: the JSON has it, and a line that the shell
    changes is not the one that is running, so that nobody is recognized."""
    if not _NAME.fullmatch(profile):
        raise ValueError(f"a rule cannot name it exactly: {json.dumps(profile)}")
    given, entry = set(actions), f"sawe --profile {profile}"
    names = {name: ACTIONS[action].kind == LOCAL for name, action in NAMES.items() if action in given and name not in _NEUTRAL}
    return [*_say("shell", "allow", (f"{entry} {'--mode execute ' if records else ''}{name} *" for name, records in {
                **dict.fromkeys(_NEUTRAL, False), **names}.items())),
            *_say("shell", "deny", (f"sawe{at}{c}*" for c in (">", "<", "$", "`", ";", "&", "|", "\t", "\n") for at in ("", " *")))]


def by_name(profile: str) -> list[dict[str, str]]:
    """The rules of ``integration/opencode/coordinator-sawe.json``: who coordinates asks by name, and has no command. They go last,
    over a base of the operator that refuses the rest (D-C3A-13): what comes behind another program (``env sawe ...``) is of it."""
    return [*_say("shell", "deny", ("sawe", "sawe *", "*/sawe *", *_MODULES)), *_say("shell", "allow", ("sawe --help", "sawe -h")),
            *_by_name(profile, NAMES.values())]


def of_role(given: Mapping[str, Any], directory: str | Path, role: str, profile: str, closed: Sequence[str] = (),
            actions: Iterable[str] = ()) -> list[dict[str, str]]:
    """The rules of a set for a role. What it does not run is refused before the groups open what reads, and again after ``run``.

    ``actions``: those of the role. ``closed``: the folders of SAWE, where it edits nothing. A command behind another one (``env orca ...``) is of the rest."""
    say = _say
    base, *rest = rules(given, directory)
    whole, inside, outside = _places(closed, Path(os.path.realpath(directory)))
    entry = f"sawe-role --role {role} --profile {profile}"
    opened: list[dict[str, str]] = []
    for rule in rest:
        # What the groups leave to the rest again, of what was refused: a gh that they do not read with, and any command with a >.
        gh = rule["action"] == "shell" and rule["effect"] != "allow" and rule["resource"].startswith("gh")
        opened.append({**rule, "effect": "deny"} if gh else rule)
        if rule["action"] == "shell" and rule["resource"] in ("*>*", "*>*>*"):
            opened += say("shell", "deny", (b.removesuffix(">*") + rule["resource"][1:] for b in _BEFORE))
    return [base, *say("subagent", "deny", ["*"]), *say("shell", "deny", _BEFORE), *opened,
            *say("edit", "deny", ["*"] if whole else (x for p in (*inside, *outside) for x in (p, f"{p}/*"))),
            *say("shell", "deny", _AFTER),
            *say("shell", "allow", (f"{entry} *", *(f"{c} *" for c in _ORCA_READS), *_ORCA_ONLY)),
            *say("shell", "deny", (f"{head}*{c}*" for head in ("sawe-role", "orca") for c in (">", "<", "$", "`", "{", "\t", "\n"))),
            *_by_name(profile, actions)]


def of(found: Mapping[str, Any], directory: str | Path) -> list[dict[str, str]]:
    """The rules of what the profile gives a purpose, or a role."""
    role = found.get("role")
    return rules(found["set"], directory) if role is None else of_role(found["set"], directory, role["name"], role["profile"], role["closed"], role["actions"])


def _hides(run: Sequence[str]) -> bool:
    """A command that is never allowed, behind another one or a path: ``timeout 9 git push``, ``/usr/bin/gh pr merge``."""
    for i, word in enumerate(run):
        if (name := os.path.basename(word)) in ("git", "gh") and (i or name != word):
            text = " ".join([name, *run[i + 1:]])
            if any(matches(text, p) for p in _NEVER) and text not in _READS:
                return True
    return False


def document(found: Mapping[str, Any], directory: str | Path) -> dict[str, Any]:
    """The whole file. The agent is the one that the purpose is served with, and the one OpenCode starts with."""
    name = found["profile"]
    return {"$schema": "https://opencode.ai/config.json", "default_agent": name, "agents": {name: {
        "description": f"{MARK}: {found['ref']['name']}", "mode": "primary", "permissions": of(found, directory)}}}


def is_document(found: Any) -> bool:
    """Whether what a file has was written by ``document``, for whatever set."""
    agents = found.get("agents") if isinstance(found, dict) else None
    if not isinstance(agents, dict) or set(found) != {"$schema", "default_agent", "agents"} or list(agents) != [found["default_agent"]]:
        return False
    told = agents[found["default_agent"]]
    return isinstance(told, dict) and set(told) == {"description", "mode", "permissions"} and str(told["description"]).startswith(f"{MARK}: ")


def in_use(wanted: Sequence[Mapping[str, str]], seen: Sequence[Any]) -> bool:
    """Whether OpenCode has these rules, one after the other, and nothing after them but refusals."""
    told = [{k: r.get(k) for k in ("action", "resource", "effect")} if isinstance(r, Mapping) else {} for r in seen]
    last = next((i for i in range(len(told) - len(wanted), -1, -1) if told[i:i + len(wanted)] == list(wanted)), None)
    return last is not None and all(r.get("effect") == "deny" for r in told[last + len(wanted):])


def refused(directory: str | Path, given: Mapping[str, Any], written: Sequence[Mapping[str, str]] | None = None) -> list[str]:
    """What the set has to allow (``must``) and these rules do not, each with its reason. ``written``: those of a role."""
    written, root, found = rules(given, directory) if written is None else written, Path(os.path.realpath(directory)), []
    for line in given.get("must", ()):
        try:
            for command in commands(line):
                if any(kind.startswith("<<") for kind, _ in command.redirects) or "<<" in command.text:
                    raise Refused("a here-document cannot be told before it is written")
                if command.words[:1] == ["cd"]:
                    there = Path(os.path.normpath(root / os.path.expanduser(command.words[1] if command.words[1:] else "~")))
                    if there != root and root not in there.parents:
                        raise Refused(f"it leaves the worktree: {command.text}")
                elif (told := effect(written, "shell", command.text)) != "allow":
                    raise Refused(f"the rules answer {told} to {command.text}")
        except Refused as why:
            found.append(f"{line}: {why}")
    return found
