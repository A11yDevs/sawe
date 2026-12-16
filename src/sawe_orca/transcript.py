"""What one dispatch did, as its agent runtime recorded it.

The runtime writes when each command ran and what it answered. That answer is
what confirms a publication: GitHub's own identifier, returned to a command that
publishes, while GitHub dates the publication. Text written by the agent is not.
"""
from __future__ import annotations

import fnmatch
import itertools
import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from sawe.managed import ALLOWED, ASKS, DENIED, UNKNOWN


class RuntimeEvidenceError(RuntimeError):
    """The agent runtime did not answer, or answered something else."""


_CLOCKS = 2  # seconds between this host and GitHub, which truncates to seconds
_GH = re.compile(r"\bgh\s+(\S+)(?:\s+(\S+))?")
_WRITES = re.compile(r"\s(?:-f|-F|--field|--raw-field|--input)\b")
_METHOD = re.compile(r"\s(?:-X|--method)[ =]?(\w+)")
_REPOSITORY = re.compile(r"\s(?:-R|--repo)[ =](\S+)")
_COMMITS = re.compile(r"\bgit\b.*\scommit\b")
_PUSHES = re.compile(r"\bgit\b.*\spush\b")
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\b", re.S | re.M)
_QUOTED = re.compile(r"""\"((?:\\.|[^"\\])*)\"|'([^']*)'""", re.S)
# ``[branch 1a2b3c4] subject`` (git) or ``ok 1a2b3c4`` (rtk).
_COMMITTED = re.compile(r"^(?:\[[^\]\n]*\s|ok )([0-9a-f]{7,40})\b", re.M)
_LISTED = re.compile(r"\b[0-9a-f]{7,40}\b")
_PUSHED = re.compile(r"([0-9a-f]{7,40})\.{2,3}([0-9a-f]{7,40})\s+\S+ -> (\S+)")
# ``a & b``, not ``a && b``, ``2>&1`` or ``&>file``.
_BACKGROUND = r"(?<![&<>|])&(?![&>])"
_PARALLEL = re.compile(_BACKGROUND + r"|\b(?:xargs|parallel|coproc)\b")
_REPEATS = re.compile(r"\b(?:for|while|until|xargs|parallel)\b")
_CALLS_PUSH = re.compile(r"\bgit\b(?!.*\sstash\s).*?\spush(?=[\s)]|$)")
_SHA = re.compile(r"\b[0-9a-f]{40}\b")
_URL = re.compile(r"(?:(?:https?|ssh|git)://)?(?:[^@/\s]+@)?([^:/\s]+)(?::\d+(?=/))?[:/]+(\S+?)(?:\.git)?/*")
_REMOTE = re.compile(r"^(\S+)\s+(\S+)\s+\(push\)", re.M)
_SETS_REMOTE = re.compile(r"\bgit\b.*\sremote\s+(?:add|set-url)\s+(?:-\S+\s+)*([^-\s]\S*)\s+(\S+)")
_FETCHES = re.compile(r"\bgh\s|\bgit\b.*\s(?:fetch|pull|clone|ls-remote|remote|submodule)\b")
# Git could not even ask the remote what it has, so it sent nothing.
_UNSENT = re.compile(r"fatal: (?:unable to access\b|Authentication failed for |could not read (?:Username|Password) for )")
_CUTS = re.compile(r"\|&?\s*(?:head|tail|grep|rg|sed|awk)\b")
_EVERY = {"--all": ("heads", None), "--branches": ("heads", None), "--tags": ("tags", None), "--mirror": (None, None)}
_DELETES = re.compile(r"-[^\W_o]*d[^\W_]*|--(?:delete|prune|mirror)")
# Other ways of deleting a branch of GitHub.
_DROPS = re.compile(r"\bgh\s+pr\s+(?:merge|close)\b.*\s(?:-\w*d\b|--delete-branch\b)|\bgh\s+api\b.*\bDELETE\b")
# ``remote.<name>.push``, set or told: what a refspec without a destination updates.
_REDIRECTS = re.compile(r"\bremote\.\S+\.push\b(?!\.)|^\s*push\s*=", re.M | re.I)
# What may change where a remote goes, beyond an address that is written there.
_MOVES_REMOTE = re.compile(r"\bgit\b.*\s(?:remote\s+(?:rename|rm|remove)\b|config\b.*(?:\bremote\.|\burl\.|\s(?:-e|--edit)\b))")
_ELSEWHERE = re.compile(r"(?:^|\s)(?:cd|pushd|popd|-C|--git-dir|--work-tree)\b[^;&|\n]*|\bGIT_(?:DIR|WORK_TREE)=\S*", re.M)
# A word that the shell makes: it may be an option. What git answers is a name, and no name begins as one.
_MADE = re.compile(r"(?!\$\(git\))[$`']")
_SETS = re.compile(r"(?:^|[\s;(])(?:(\w+)=([^\s;&|)]*)|for\s+(\w+)\s+in\s+([^;\n]*))")
_ASKS_GIT = re.compile(r"\$\(\s*git\s+(?:-C\s+\S+\s+)?(?:branch|describe|name-rev|rev-parse|symbolic-ref)\b[^()$`;&|]*\)")
_HOLDS = re.compile(r"(?:\$\(|`)[^()`]*\bgit\b[^()`]*\spush\b")  # kept, or in a phrase
# Programs whose commands are somewhere else, so that what they did is only what they answer.
_LEADS = r"^[\s({!]*(?:(?:\w+=\S*|timeout\s+\S+|env|exec|command|time|nohup|sudo|rtk|then|do|else|if|while|until)\s+)*"
_RUNS = re.compile(_LEADS + r"(\S+)(.*)", re.S)
_SHELLS = re.compile(r"(?:ba|z|da|k|fi)?sh|python[\d.]*|node|ruby|perl|eval|source|\.")
_TASKS = re.compile(r"make|gmake|just|task|rake|tox|nox|npm|pnpm|yarn|npx|bunx?|uvx|act")
_GIT_OPTIONS = re.compile(r"\s*(?:(?:-[cC]\s+\S+|-\S+)\s+)*(\S+)?")
# Commands of git that update no remote. Any other name is an alias, or an extension.
_LOCAL = frozenset("""add am annotate apply archive bisect blame branch bundle cat-file check-attr check-ignore check-ref-format
    checkout cherry cherry-pick clean clone commit commit-graph commit-tree config count-objects describe diff diff-files diff-index
    diff-tree difftool fast-export fetch for-each-ref format-patch fsck gc grep hash-object help init interpret-trailers log ls-files
    ls-remote ls-tree maintenance merge merge-base merge-file merge-tree mergetool mv name-rev notes pack-refs patch-id prune pull
    range-diff read-tree rebase reflog remote repack replace rerere reset restore rev-list rev-parse revert rm shortlog show
    show-branch show-ref sparse-checkout stash status stripspace submodule switch symbolic-ref tag update-index update-ref
    update-server-info var verify-commit verify-tag version whatchanged worktree write-tree""".split())
# Other ways of moving a branch of GitHub, which answer as no push does.
_UPDATES = re.compile(r"\bgh\s+(?:pr\s+update-branch|repo\s+sync)\b|\bgh\s+api\b.*/(?:git/refs|merges|merge-upstream|contents)\b")
_MUTATES = re.compile(r"\bgh\s+api\s+graphql\b.*\b(?:createCommitOnBranch|updateRefs?|mergeBranch|updatePullRequestBranch)\b", re.S)
_VALUED = ("-o", "--push-option", "--receive-pack", "--exec", "--repo")


# What a call to git says of the configuration, which may change where a remote goes or what it updates.
_CONFIGURED = re.compile(r"\s-c\s+\S*(?:remote|url)\.|\s--config-env\b|\bGIT_CONFIG", re.I)
_REDIRECTION = re.compile(r"(?:\d*|&)(?:>>?|<)\s*(?:&\d|[^\s&;|<>()]+)")
_SENT_AWAY = re.compile(r"(?:2|&)>{1,2}\s*([^&\s]\S*)|(?<![\d&>])1?>{1,2}\s*([^&\s]\S*)\s+2>&1")
_KEYWORDS = re.compile(r"^[\s({!]*(?:if|then|else|elif|for|while|until|case|do|function|\w+\s*\(\))(?:\s|$)")
_LEAVES = re.compile(_LEADS + r"(?:exit|return|exec|break|continue)\b(?!\s+[1-9])")
# Programs that print nothing which could be taken for what another one answered.
_MUTE = frozenset("""cd pushd popd export set unset shopt echo printf true false : test [ [[ sleep mkdir cp mv rm rmdir touch pwd date
    ls wait umask chmod ln basename dirname mktemp read local declare shift trap ulimit which type exit return for case in fi done esac then else
    do { } ( ) wc""".split())
# Commands of git that print what is in a file, a message or a log, where there may be anything.
_SHOWS = frozenset("log show diff grep cat-file blame annotate reflog shortlog whatchanged notes stash range-diff difftool".split())
_READERS = frozenset("cat bat tail head less more grep rg sed awk tee jq yq diff sort uniq cut".split())
_MOVES_HERE = frozenset("fetch pull clone remote submodule".split())
# What may print a revision as the one that is looked for.
_NAMES_REVISIONS = {f"git {name}" for name in _SHOWS | set("rev-parse rev-list branch describe for-each-ref show-ref ls-remote ls-tree name-rev merge-base".split())}
# What does not move HEAD, nor takes the commands after it to another checkout.
_STAYS = {"git status", "git add", "git push", "git tag", "echo", "printf", "true", "test", "[", "sleep", "date", "wait"}
# A format that does not begin with the revision.
_FORMATTED = re.compile(r"--(?:format|pretty)(?!=[\"']?(?:t?format:)?(?:%[Hh]|oneline|short|medium|fuller|full|reference))")
_AS_HEAD = r"(?:\s+(?:--(?:no-)?(?:decorate|color|pager|patch|abbrev-commit)|--oneline|-s|--(?:format|pretty)(?:[= ]\S*)?))*"
_READS_HEAD = re.compile(r"git rev-parse(?:\s+(?:--verify|--short(?:=\d+)?|-q))*\s+HEAD"
                         rf"|git log{_AS_HEAD}\s+(?:-1|-n\s*1|--max-count=1){_AS_HEAD}(?:\s+HEAD)?|git show{_AS_HEAD}\s+(?:-s|--no-patch){_AS_HEAD}(?:\s+HEAD)?")
_CAPTURED = re.compile(r"(?:\$\(|`)\s*([^()`]*)")
_NOT_COMMITTED = re.compile(r"nothing (?:added )?to commit|no changes added to commit|^Aborting commit|^fatal: ", re.M)
_TEXT = r'"(?:[^"\\]|\\.)*"'
# An object of JSON that was cut: what it said first, up to its identity.
_CUT_OBJECT = re.compile(rf'\{{\s*(?:{_TEXT}\s*:\s*(?:{_TEXT}|[\w.+-]+)\s*,\s*)*?"(?:id|html_url)"\s*:\s*("[^"]*"|\d+)(?=\s*[,}}])')
_QUIETLY = re.compile(r"\s(?:-[a-zA-Z]*?(?<![mFcCtSu])q|--quiet)")
_ONLY_SHOWS = re.compile(r"\s--(?:dry-run|short|porcelain|long)\b")
# What a command gives as the text to publish, which is not what it asks to be told.
_GIVES_BODY = re.compile(r"(?:-f|-F|--field|--raw-field)[ =]*[\"']?body=@?|--body(?:-file)?\b")


def strings(value: Any) -> str:
    """Every text inside a JSON value, one per line."""
    if isinstance(value, str):
        return value
    items = value.values() if isinstance(value, Mapping) else value if isinstance(value, (list, tuple)) else ()
    return "\n".join(filter(None, map(strings, items)))


def commands(written: str) -> list[str]:
    """Simple commands of a script, without the documents and phrases it only carries.

    What a report or a commit message says about ``gh`` or ``git`` runs nothing.
    """
    return [c.strip() for c in re.split(r"\n|;|&&|\|\|?", _script(written)) if c.strip()]


@dataclass(frozen=True)
class _Pipeline:
    """Commands of a script joined by ``|``. ``after``: what joins it to the one before: ``;``, ``&``, ``&&`` or ``||``."""
    commands: tuple[str, ...]
    after: str = ";"


def _pipelines(script: str) -> list[_Pipeline]:
    """The script in the order it is written, as ``_script`` leaves it."""
    found, joined = [], ";"
    for n, part in enumerate(re.split(r"(\n|;|&&|\|\||" + _BACKGROUND + ")", script)):
        if n % 2:
            joined = part if part in ("&&", "||", "&") else joined if joined in ("&&", "||") else ";"
        elif part.strip():
            found.append(_Pipeline(tuple(c.strip() for c in re.split(r"\|&?", part)), joined))
            joined = ";"
    return found


def _certain(pipelines: Sequence[_Pipeline], ok: bool | None) -> list[bool]:
    """Which of them ran for sure. A step that ended well ran all of its last list, if it has only ``&&``."""
    if any(_KEYWORDS.match(c) or _LEAVES.match(c) for p in pipelines for c in p.commands):
        return [False] * len(pipelines)
    if ok is not True and any(re.match(r"[\s({]*(?:set\s+-\w*e|exit\b)", c) for p in pipelines for c in p.commands):
        return [False] * len(pipelines)
    start = max((n for n, p in enumerate(pipelines) if p.after not in ("&&", "||")), default=0)
    whole = ok is True and all(p.after == "&&" for p in pipelines[start + 1:])
    return [p.after not in ("&&", "||") or (whole and n >= start) for n, p in enumerate(pipelines)]


def _program(command: str) -> tuple[str, str]:
    """What a command runs, without where that is, and the rest: for git, its subcommand as ``git commit``."""
    run = _RUNS.match(command)
    if run is None:
        return "", ""
    name = run[1].rpartition("/")[2]
    if name != "git":
        return name, run[2]
    call = _GIT_OPTIONS.match(run[2])
    return f"git {call[1] or ''}".rstrip("() "), run[2][call.end():]


def _mute(pipeline: _Pipeline, written: str) -> bool:
    """Whether nothing it prints could be taken for the answer of another command of the same script."""
    def quiet(command: str) -> bool:
        name, rest = _program(command)
        if name in ("echo", "printf"):  # what it repeats may be of something else
            return all(quiet(inner) or _GH.search(inner) for inner in _CAPTURED.findall(_ASKS_GIT.sub("", _HEREDOC.sub(r"\3\n", written))))
        if name.startswith("git "):
            called = name[4:]
            if called in _MOVES_HERE and (called != "remote" or "update" in rest):  # it says where each thing came from, unless that is cut
                return len(pipeline.commands) == 1 and not (_CUTS.search(written) and re.search(r"[({]", written))
            return called in _LOCAL and called not in _SHOWS
        return not name or name in _MUTE or re.match(r"\w+=", name) is not None or (
            name in _READERS and re.search(r"(?<![\d&<>])1?>{1,2}\s*[^&\s]", rest) is not None)
    return all(map(quiet, pipeline.commands))


def _kept_lines(pipeline: _Pipeline, at: int) -> int | None:
    """How many of the last lines of one of its commands it lets through, 0 if all or the first ones; None if it may be none."""
    after = pipeline.commands[at + 1:]
    if not after:
        return 0
    if len(after) > 1 or not (cut := re.fullmatch(r"(head|tail)(?:\s+(?:-n\s*|-{1,2}lines[= ]|-)(\d+))?", after[0])):
        return None
    lines = int(cut[2] or 10)
    return None if not lines else lines if cut[1] == "tail" else 0


def _script(written: str) -> str:
    script = _ASKS_GIT.sub("$(git)", _HEREDOC.sub(r"\3\n", written.replace("\\\n", " ")))
    return _QUOTED.sub(lambda m: "''" if re.search(r"\s", m[1] or m[2] or "") else m[1] or m[2] or "", script)


def located(url: str | None) -> str | None:
    """``host/owner/name`` of a remote, however it is written; None if the address does not say which host it is."""
    match = _URL.fullmatch(url or "")
    if match is None or "." not in match[1]:  # a path, or an alias that only the configuration of ssh resolves
        return None
    host = match[1].lower()
    return f"{ {'ssh.github.com': 'github.com', 'www.github.com': 'github.com'}.get(host, host)}/{match[2].lower()}"


@dataclass(frozen=True)
class _Call:
    """A ``git push`` as it was written.

    ``refs``: what it may update, as (namespace, name or None if it may be any). The namespace is
    ``heads``, ``tags`` for any other one, None if it may be either, or ``short`` if it is the one
    that the remote has by that name. Git answers with the name alone. ``dry``: whether it was only
    a rehearsal, None if a word that the shell made may have told so.
    """
    dry: bool | None
    remote: str | None
    refs: tuple[tuple[str | None, str | None], ...]
    shas: frozenset[str]
    deletes: bool = False
    silent: bool = False  # it tells of nothing but what it could not do
    pipeline: int = 0  # which one of the script it is in, and which command of it
    place: int = 0

    def may_update(self, name: str | None, *spaces: str) -> int:
        """How many of its refspecs may be for this name in one of these namespaces."""
        return sum((space is None or space in spaces) and named in (None, name) for space, named in self.refs)


def _ref(spec: str, redirected: bool) -> tuple[str | None, str | None]:
    """What a refspec updates. ``redirected``: the configuration may tell where one without a destination goes."""
    source, colon, target = spec.lstrip("+").rpartition(":")
    if target in ("", "HEAD", "@"):  # the current branch, or all those that match
        return (None if source else "heads", None)
    if redirected and not colon:
        return (None, None)
    space, slash, name = target.removeprefix("refs/").partition("/")
    unknown = re.compile(r"[$*`']")
    if not colon and slash and space == "heads":  # a configuration nobody showed may send it to a tag of that name
        return None, None if unknown.search(name) else name
    if slash and not unknown.search(space) and (target.startswith("refs/") or space in ("heads", "tags")):
        return "heads" if space == "heads" else "tags", None if unknown.search(name) else name
    return (None, None) if unknown.search(target) else ("short" if colon else None, target)


def _calls(written: str, redirected: bool = False) -> list[_Call]:
    found = []
    given: dict[str, list[str]] = {}  # what this same script gives to each of its variables
    for name, value, each, values in _SETS.findall(_script(written)):
        given.setdefault(name or each, []).extend([value] if name else values.split())

    def made(word: str) -> bool:
        """Whether the shell makes this word of something that may be an option."""
        option = re.compile(r"-|[$`']|$")
        if _MADE.match(word) is None:  # something with more than one word may follow what it begins with
            return any("'" in value for name in re.findall(r"\$\{?(\w+)", word) for value in given.get(name, ()))
        known = re.match(r"\$(?:(\w+)|\{(\w+)(?:(:?[-=+])([^}]*))?)", word)
        if known is None:
            return True
        # ``${NAME:+word}`` is the word or nothing, and ``${NAME:-word}`` the value or the word.
        values = [] if known[3] and "+" in known[3] else given.get(known[1] or known[2]) or ["$"]
        return any(option.match(value) for value in (*values, *([known[4]] if known[3] else [])))
    script = _script(written)
    for number, place, command in ((n, m, c) for n, p in enumerate(_pipelines(script)) for m, c in enumerate(p.commands)):
        call = _CALLS_PUSH.search(command)
        if call is None:
            continue
        told = _REDIRECTION.sub(" ", command[call.end():])
        sent = _SENT_AWAY.search(command)
        silent = sent is not None and script.count(sent[1] or sent[2]) == 1  # to a file that nothing reads
        dry, deletes, refs, remote, named, words = False, False, [], None, [], iter(told.split())
        for word in words:
            if word in _VALUED:
                remote = next(words, None) if word == "--repo" else (next(words, None), remote)[1]
            elif word.startswith("-"):
                if re.match(r"--(?:no-)?dr|-[^\W_o]*n", word):  # the last one counts
                    dry = not word.startswith("--no-")
                if re.match(r"--(?:quiet|verbose)$|-[^\W_o]*[qv]", word):
                    silent = silent or "q" in word
                deletes = deletes or _DELETES.fullmatch(word) is not None
                refs += [_EVERY[word]] if word in _EVERY else []
                remote = word.partition("=")[2] if word.startswith("--repo=") else remote
            elif word.strip("(){}"):
                dry = None if made(word) else dry
                named.append(word.strip("(){}") if "$" not in word else word)
        remote, specs = (named[0], named[1:]) if named else (remote, [])
        if _CONFIGURED.search(command[:call.end()]) or "GIT_CONFIG" in script:
            remote = None
        while "tag" in specs[:-1]:  # ``tag name``
            at = specs.index("tag")
            specs[at:at + 2] = [f"refs/tags/{specs[at + 1]}"]
        refs += [_ref(spec, redirected) for spec in specs]
        found.append(_Call(dry, remote, tuple(refs) or ((None, None),), frozenset(
            sha for source, _, target in (spec.rpartition(":") for spec in specs) for sha in _SHA.findall(source or target)),
            deletes or any(re.match(r"\+?:.", spec) for spec in specs), silent, number, place))
    return found


def _hidden(written: str) -> int:
    """How many commands may have moved a branch without showing what they ran: scripts, tasks, aliases of git."""
    found = len(_MUTATES.findall(written)) + len(_HOLDS.findall(_HEREDOC.sub("", written)))
    for command in commands(written):
        run = _RUNS.match(command)
        if run is None:
            continue
        place, _, program = run[1].rpartition("/")
        if program == "git":
            name = _GIT_OPTIONS.match(run[2])[1]
            found += name not in (None, "push") and name not in _LOCAL and _CALLS_PUSH.search(command) is None
        elif _SHELLS.fullmatch(program):
            words = run[2].split()
            inline = program == "eval" or not words or words[0].startswith(("-", "<"))
            # What it was given here can be read, and a module is a tool as any other.
            found += re.search(r"\bpush\b", written) is not None if inline else True
        else:
            found += (_TASKS.fullmatch(program) is not None or "$" in run[1] or run[1].startswith("`")
                      or bool(place) and not place.endswith("bin")
                      or _UPDATES.search(command) is not None and (" api" not in command or bool(_WRITES.search(command) or _METHOD.search(command))))
    return found


# Tools of the runtimes that only read, or write files and notes. Another one may do anything, or have others do it.
_HARMLESS = re.compile(r"read|write|edit|multiedit|(?:apply_)?patch|ls|list|glob|grep|find|todo\w*|skill|question|web\w*|lsp\w*")


def execution(name: Any, given: Any) -> dict[str, Any]:
    """What a step says of the tool that it used: the command apart from what only describes it."""
    given = given if isinstance(given, Mapping) else {}
    if isinstance(given.get("command"), str):
        return {"ran": given["command"], "place": str(given.get("workdir") or "")}
    return {"ran": "", "tool": str(name)}


@dataclass
class _Answer:
    """What git told of one push: where to, the moves ``(old, new, name, forced)``, the names that were
    left as they were and those of which it told something else. ``nothing``: no name was moved."""
    url: str | None = None
    moves: list[tuple[str, str, str, bool]] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    nothing: bool = False

    @property
    def pushed(self) -> bool:
        """Whether only a push answers so: other commands also write ``one -> other``."""
        return re.search("[/:]", self.url) is not None if self.url else not (self.moves or self.kept or self.others)


def _answers(answer: str, script: str) -> list[_Answer]:
    found: list[_Answer] = []
    open_, fetched = False, False
    # Git also says that everything is up to date when the connection was lost after it sent the push.
    told_all = not re.search(r"^(?:fatal|error|send-pack): ", answer, re.M) and not _CUTS.search(script)
    for line in answer.splitlines():
        if header := re.match(r"(To|From) (\S+)\s*$", line):
            fetched, open_ = header[1] == "From", header[1] == "To"
            if open_:
                found.append(_Answer(header[2]))
        elif line.strip() == "Everything up-to-date":
            found.append(_Answer(nothing=told_all))
            open_ = False
        elif _UNSENT.match(line) and not _FETCHES.search(script):
            found.append(_Answer(nothing=True))
            open_ = False
        elif (told := re.search(r"\S -> (\S+)", line)) and not fetched:
            if not open_:  # the line of the remote was cut
                found.append(_Answer())
                open_ = True
            move = _PUSHED.search(line)
            if move:
                found[-1].moves.append((move[1], move[2], move[3], "..." in move[0]))
            elif re.match(r"\s*(?:=|!\s+\[(?:rejected|remote rejected)\])", line):
                found[-1].kept.append(told[1])
            else:  # made, or sent and the remote did not say what became of it
                found[-1].others.append(told[1])
    return found


@dataclass(frozen=True)
class Push:
    """One move of a branch. ``turn``: which one it was of its command, if that did several in a known order."""
    old: str
    new: str
    step: int
    began: float
    ended: float
    turn: int | None = None


def _of_calls(step: Step, calls: list[_Call], answers: list[_Answer]) -> tuple[list[_Call], list[_Answer], bool]:
    """The calls and the answers that can only be theirs, and whether those are all of both.

    A push that was silenced only tells of what it could not do. And where something else of
    the same script may have printed what looks as the answer of a push, one counts if every
    call has to have told its own, or if it is the last thing told and a push was the last to run.
    """
    def tells(call: _Call, answer: _Answer) -> bool:
        return not call.silent or answer.nothing or bool(answer.kept)
    whole = True
    if any(c.silent for c in calls) and not (len(calls) == len(answers) and all(map(tells, calls, answers))):
        calls, whole = [c for c in calls if not c.silent], False
    script = _script(step.script)
    pipelines = _pipelines(script)
    of = {c.pipeline for c in calls}
    others = [n for n, p in enumerate(pipelines) if n not in of and not _mute(p, step.script)
              and not any(_CALLS_PUSH.search(c) for c in p.commands)]
    failed = any(line.startswith("fatal: ") and not _UNSENT.match(line) for line in step.answer.splitlines())
    if not others and not step.hidden():
        return calls, [] if failed and len(calls) > 1 and len(calls) == len(answers) else answers, whole
    ran = _certain(pipelines, step.ok)
    kept = {c: _kept_lines(pipelines[c.pipeline], c.place) for c in calls}
    if calls and len(calls) == len(answers) and not failed and _REPEATS.search(script) is None and all(
            ran[c.pipeline] and len(pipelines[c.pipeline].commands) == c.place + 1 and (a.url or a.nothing) and (
                len(a.moves) + len(a.kept) + len(a.others) <= 1 or not any(n > c.pipeline for n in others))
            for c, a in zip(calls, answers)):
        return calls, answers, whole
    last = next((c for c in calls if c.pipeline == len(pipelines) - 1), None)
    lines = [line for line in step.answer.splitlines() if line.strip()]
    if last is None or not ran[-1] or kept[last] is None or not lines or not re.search(r"\S -> \S", lines[-1]):
        return [], [], False
    return [last], _answers("\n".join(lines[-kept[last]:]), script)[-1:], False


def _same(one: str, other: str) -> bool:
    return one.startswith(other) or other.startswith(one)


def timeline(pushes: Sequence[Push]) -> dict[str, dict[str, Any]]:
    """When each revision was last pushed, as it is recorded: {revision: the ``pushed_*`` of its evidence}.

    A push is after another one if it began when that one had ended or if, at the same time,
    it moved the branch from where that one had left it. What that shows both ways round, or
    neither, stays without order. ``pushed_after`` has what the times alone do not tell.
    """
    size = range(len(pushes))

    def first(a: Push, b: Push) -> bool:
        if a.step == b.step:
            return a.turn is not None and b.turn is not None and a.turn < b.turn
        return (a.ended <= b.began and a.began < b.began) or (
            a.began < b.ended and b.began < a.ended and _same(a.new, b.old))
    before = [[first(a, b) for b in pushes] for a in pushes]
    for middle in size:
        for a in size:
            if before[a][middle]:
                before[a] = [was or then for was, then in zip(before[a], before[middle])]
    of = {new: [n for n in size if pushes[n].new == new] for new in dict.fromkeys(p.new for p in pushes)}
    found: dict[str, dict[str, Any]] = {}
    for new, mine in of.items():
        last = max((pushes[n] for n in mine), key=lambda p: (p.began, -1 if p.turn is None else p.turn))
        found[new] = {"pushed_at": last.began, "pushed_until": max(pushes[n].ended for n in mine),
                      **({} if last.turn is None else {"pushed_turn": last.turn})}
    for new, mine in of.items():
        after = {other: found[other]["pushed_at"] for other, theirs in of.items() if other != new
                 and any(all(before[a][b] and not before[b][a] for a in theirs) for b in mine)
                 and not follows_in_time(found[new], found[other])}
        if after:
            found[new]["pushed_after"] = after
    return found


def follows_in_time(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool | None:
    """Whether what is recorded of the pushes of two revisions orders them without knowing more of each; None if not."""
    def whole(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
        return a["pushed_at"] > b["pushed_at"] and a["pushed_at"] >= b.get("pushed_until", b["pushed_at"])
    if whole(one, other) or whole(other, one):
        return whole(one, other)
    turns = one.get("pushed_turn"), other.get("pushed_turn")
    if one["pushed_at"] == other["pushed_at"] and one.get("pushed_until") == other.get("pushed_until") and None not in turns:
        return turns[0] > turns[1]
    return None


def _publishes(command: str, repository: str, pr: int) -> bool | None:
    """Whether ``gh`` publishes on this PR; False if it does something else, None without ``gh``."""
    call = _GH.search(command)
    if call is None:
        return None
    if call[1] == "api":
        method = _METHOD.search(command)
        writes = method[1].upper() == "POST" if method else bool(_WRITES.search(command))
        return writes and re.search(
            rf"\brepos/{re.escape(repository)}/(?:issues|pulls)/{pr}/(?:comments|reviews)(?![\w/?])", command) is not None
    if (call[1], call[2]) not in (("pr", "comment"), ("pr", "review"), ("issue", "comment")):
        return False
    other = _REPOSITORY.search(command)
    named = re.search(rf"\s(?:{pr}|https://github\.com/{re.escape(repository)}/pull/{pr})(?=\s|$)", command)
    return named is not None and (other is None or other[1] == repository)


def evaluate(rules: Iterable[Any], required: Sequence[Mapping[str, str]]) -> dict[str, str]:
    """What ``rules`` say about each required action: the last match wins, no match is unknown."""
    found = {}
    for action in required:
        effect = None
        for rule in rules:
            if (isinstance(rule, Mapping) and fnmatch.fnmatchcase(action["action"], str(rule.get("action")))
                    and fnmatch.fnmatchcase(action["resource"], str(rule.get("resource")))):
                effect = rule.get("effect")
        found[f'{action["action"]}: {action["resource"]}'] = {
            "allow": ALLOWED, "deny": DENIED, "ask": ASKS}.get(str(effect), UNKNOWN)
    return found


def _returned(step: Step, remote_id: str, repository: str, pr: int) -> bool:
    """Whether a command that publishes on this PR told that this is what it published.

    The API answers with the object it made, whose own ``id`` or ``html_url`` names it, and the
    commands of ``gh`` with its address. The same number in the text of what was published, in a
    complaint or in something that was read beside it names another thing.
    """
    script, answer = _script(step.script), step.answer.strip()
    if re.search(rf"(?<!\d){re.escape(remote_id)}(?!\d)", step.script):
        return False  # nobody knew it before it was published
    pipelines = _pipelines(script)
    mine = [n for n, p in enumerate(pipelines) if any(_publishes(c, repository, pr) for c in p.commands)]
    others = [p for n, p in enumerate(pipelines) if n not in mine and not _mute(p, step.script)]
    if others:  # only what was printed last is of what ran last
        if mine[-1:] != [len(pipelines) - 1] or not _certain(pipelines, step.ok)[-1]:
            return False
    address = rf"https://github\.com/{re.escape(repository)}/(?:pull|issues)/{pr}#(?:issuecomment|pullrequestreview)-{re.escape(remote_id)}"
    same = lambda value: re.fullmatch(rf"{re.escape(remote_id)}|{address}", str(value)) is not None  # noqa: E731
    objects, rest, at = [], "", 0
    while (start := re.compile(r"^\s*\{", re.M).search(answer, at)) is not None:
        rest += answer[at:start.start()]
        begin = start.end() - 1
        try:
            value, at = json.JSONDecoder().raw_decode(answer, begin)
            objects.append(([value.get("id"), value.get("html_url"), value.get("url")], at))
        except ValueError:  # it was cut: what is left of it is all its
            cut = _CUT_OBJECT.match(answer, begin)
            objects.append(([cut[1].strip('"')] if cut else [], len(answer)))
            at = len(answer)
    rest += answer[at:]
    if objects:
        return any(any(map(same, names)) and (not others or not answer[end:].strip()) for names, end in objects)
    if any(_GH.search(c)[1] == "api" and re.search(r"\bbody\b", _GIVES_BODY.sub(" ", _HEREDOC.sub(r"\3\n", step.script)))
           for n in mine for c in pipelines[n].commands if _GH.search(c)):
        return False  # it asked for the text too, which may name any other
    lines = [line.strip() for line in rest.splitlines() if line.strip()]
    named = re.compile(rf"""(?:[\w ./-]*[:=]\s*)?["']?(?:{address}|{re.escape(remote_id)})["']?(?:\s+["']?(?:{address}|{re.escape(remote_id)})["']?)*""")
    return any(named.fullmatch(line) and not re.match(r"(?i)(?:http\b|gh:|error|fail|warn)", line) for line in (lines[-1:] if others else lines))


def _head_told(step: Step, pipelines: Sequence[_Pipeline], commit: int) -> str | None:
    """The revision that a quiet commit left, if what was read right after it names that one and no other.

    Only the forms that always begin with HEAD count (``git rev-parse HEAD``, ``git log -1``,
    ``git show -s``), in the same checkout, run only if the commit was made (``&&``) and with
    nothing between them that could move it. And what they told has to be told apart from all
    else that was printed: another reference, an ancestor or an older commit has a date too.
    """
    made, read = pipelines[commit].commands[0], None
    if len(pipelines[commit].commands) != 1 or re.match(r"[\s({]*!", made) or _FORMATTED.search(step.script):
        return None
    for n in range(commit + 1, len(pipelines)):
        if pipelines[n].after != "&&" or len(pipelines[n].commands) != 1:
            return None
        name, rest = _program(pipelines[n].commands[0])
        if _READS_HEAD.fullmatch(f"{name}{rest}".strip()):
            read = n
            break
        if name not in _STAYS:
            return None
    if read is None or any(re.search(r"[()]", c) for p in pipelines[commit:read + 1] for c in p.commands) or (
            _checkout(made) != _checkout(pipelines[read].commands[0])):
        return None
    others = [p for n, p in enumerate(pipelines) if n not in (commit, read)]
    quiet = [_mute(p, step.script) for p in others]
    if any(name in _NAMES_REVISIONS or name in (*_READERS, "gh") and not mute for p, mute in zip(others, quiet)
           for name, _ in map(_program, p.commands)) or not (all(quiet) or _certain(pipelines, step.ok)[read]):
        return None
    told = re.findall(r"^\s*(?:commit )?([0-9a-f]{7,40})(?=\s|$)", step.answer, re.M)
    return told[0] if len(told) == 1 and told[0] not in step.script else None


def _checkout(command: str) -> tuple[str, ...]:
    """Which checkout a command of git is told to work on, if it is told."""
    return tuple(re.findall(r"\bGIT_\w+=\S*|\s-C\s+\S+|\s--(?:git-dir|work-tree|namespace)[= ]\S+", command))


@dataclass(frozen=True)
class Step:
    """Something generated by the agent (``written``) and, for a command, its answer."""
    began: float
    written: str
    ended: float | None = None
    answer: str = ""
    ok: bool | None = None  # how the command ended, as the runtime recorded it
    ran: str | None = None  # the command alone, "" if it was not a command; None if that was not told apart
    tool: str | None = None  # what ran it, if not a shell
    place: str = ""  # the directory that was asked for

    @property
    def script(self) -> str:
        """What it ran, without what only describes it if that was told apart."""
        return self.written if self.ran is None else self.ran

    def hidden(self) -> int:
        """How much of it may have moved a branch without showing so."""
        return int(not _HARMLESS.fullmatch(self.tool)) if self.tool else _hidden(self.script)


@dataclass
class Session:
    """Evidence of one dispatch. ``profiles`` stays empty when the runtime has no such thing."""
    id: str
    steps: Sequence[Step]
    models: Iterable[str] = ()
    profiles: Iterable[str] = ()
    refusals: Mapping[str, int] = field(default_factory=dict)
    rules: Sequence[Mapping[str, Any]] = ()  # permissions granted or refused to this session only

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "profiles": sorted(set(self.profiles)), "models": sorted(set(self.models)),
                "refusals": dict(sorted(self.refusals.items()))}

    def mentions(self, report_id: str, published_at: float) -> bool:
        """The agent wrote this id before it was public: it had the report, not that it published it."""
        return any(report_id in s.written for s in self.steps if s.began < published_at + 1)

    def receipt(self, remote_id: str, published_at: float, repository: str, pr: int) -> dict[str, bool | None] | None:
        """What a command that was answered with this identifier, while GitHub dated it, shows.

        ``succeeded``: the runtime recorded its success. ``published``: it publishes
        on this PR, and this is how it was told to have named what it published.
        ``exclusive``: it asked GitHub nothing else, so the identifier cannot come
        from reading what somebody else published.
        """
        return self._receipt(remote_id, published_at, repository, pr, strict=True)

    def answered(self, remote_id: str, published_at: float, repository: str, pr: int) -> dict[str, bool | None] | None:
        """The same by the rule of operations without a contract, for which the identifier may be anywhere in the answer."""
        return self._receipt(remote_id, published_at, repository, pr, strict=False)

    def _receipt(self, remote_id: str, published_at: float, repository: str, pr: int, *, strict: bool) -> dict[str, bool | None] | None:
        found: dict[str, bool | None] | None = None
        for step in self.steps:
            if step.ended is None or not step.began - _CLOCKS <= published_at <= step.ended + _CLOCKS:
                continue
            if not re.search(rf"(?<!\d){re.escape(remote_id)}(?!\d)", step.answer):
                continue
            calls = [c for c in (_publishes(c, repository, pr) for c in commands(step.script if strict else step.written)) if c is not None]
            published = True in calls and (not strict or _returned(step, remote_id, repository, pr))
            seen = {"succeeded": step.ok, "published": published, "exclusive": bool(calls) and all(calls)}
            if found is None or sum(v is True for v in seen.values()) > sum(v is True for v in found.values()):
                found = seen
        return found

    def committed(self, head: str, at: float | None) -> bool:
        """The rule of operations without a contract: a command with a commit named it, or listed it at its date."""
        return any(any(_COMMITS.search(c) for c in commands(s.written)) and (
            any(head.startswith(c) for c in _COMMITTED.findall(s.answer)) or (
                at is not None and s.ended is not None and s.began - 1 <= at <= s.ended
                and any(head.startswith(c) for c in _LISTED.findall(s.answer)))) for s in self.steps)

    def created(self, head: str, at: float | None, known: Iterable[str] = ()) -> float | None:
        """When the command that created the commit began, if this dispatch did.

        ``git commit`` named it or, when quiet, was running at the date of the commit and
        HEAD was read right after it (``_head_told``). Two commits may have one date, so the
        date alone never tells which. What may be another one of those ``known`` names none.
        """
        others = [sha for sha in known if sha != head]
        names = lambda found: any(head.startswith(c) and not any(o.startswith(c) for o in others) for c in found)  # noqa: E731
        for step in self.steps:
            script = _script(step.script)
            pipelines = _pipelines(script)
            made = {n: [c for c in p.commands if _program(c)[0] == "git commit" and not _ONLY_SHOWS.search(c)] for n, p in enumerate(pipelines)}
            if not any(made.values()):
                continue
            told, loud = _COMMITTED.findall(step.answer), [c for some in made.values() for c in some if not _QUIETLY.search(c)]
            if names(told) and loud and (
                    all(made[n] or _mute(p, step.script) for n, p in enumerate(pipelines))
                    or len(told) <= len(loud) and not _NOT_COMMITTED.search(step.answer)):
                return step.began
            if at is not None and step.ended is not None and step.began - 1 <= at <= step.ended and not _NOT_COMMITTED.search(
                    step.answer) and any(made[n] and (told := _head_told(step, pipelines, n)) and names([told]) for n in made):
                return step.began
        return None

    def pushed(self, head: str, branch: str | None) -> bool:
        """The rule of operations without a contract: a command with a push that did not fail told of this move."""
        return any(s.ok is not False
                   and any(_PUSHES.search(c) and not re.search(r"\s(?:--dry-run|-n)\b", c) for c in commands(s.written))
                   and any(head.startswith(new) and target == branch for _, new, target in _PUSHED.findall(s.answer))
                   for s in self.steps)

    def shas(self) -> set[str]:
        """Whole names of objects that this session saw."""
        return {sha for s in self.steps for sha in _SHA.findall(f"{s.written}\n{s.answer}")}

    def pushes(self, branch: str | None, repository: str | None) -> tuple[list[Push], bool]:
        """Moves of ``branch`` of this GitHub repository that the pushes of this dispatch were answered with.

        An answer counts if it can only be that of a push that was not a rehearsal, was to that
        repository and moved that branch, and not a tag of the same name: git moves a tag only by
        force. It is what the remote confirmed, however the rest of the command ended. The second
        value is whether that is all: False if some push may have moved the branch and nothing
        tells that it did not, or if something else was answered as such a push is.
        """
        known: list[Push] = []
        while True:  # where one push left the branch tells which reference a later one found there
            found, whole = self._pushes(branch, repository, known)
            if len(found) <= len(known):
                return found, whole
            known = found

    def _pushes(self, branch: str | None, repository: str | None, known: Sequence[Push]) -> tuple[list[Push], bool]:
        wanted, found, whole = f"github.com/{repository}".lower() if repository else None, [], True
        latest = max((s.ended or s.began for s in self.steps), default=0.0)
        redirected = any(_REDIRECTS.search(f"{s.written}\n{s.answer}") for s in self.steps)
        deleted = any(c.deletes for s in self.steps for c in _calls(s.script)) or any(
            re.search(r"^ - \[deleted\]", s.answer, re.M) or any(_DROPS.search(c) for c in commands(s.script)) for s in self.steps)

        def left(old: str, step: Step, before: Sequence[tuple[str, str]]) -> bool:
            """A push before this one, or beside it, had left the branch there, and nothing may have deleted it since."""
            return not deleted and (any(_same(new, old) for _, new in before) and not step.hidden() or any(
                _same(p.new, old) and self.steps[p.step] is not step and p.began <= (step.ended or latest) and not any(
                    s.hidden() for s in self.steps if p.began <= s.began <= (step.ended or latest)) for p in known))
        for n, step in enumerate(self.steps):
            script = _script(step.script)
            calls, answers = _calls(step.script, redirected), _answers(step.answer, script)

            def settled(answer: _Answer, of: Sequence[_Call]) -> bool:
                """Whether an answer that tells of no move of the branch tells that there was none."""
                listed = step.ok is not False and answer.url and not _CUTS.search(script) and (
                    answer.moves or answer.others)  # git lists all that it changed
                refused = branch in answer.kept and sum(c.may_update(branch, "heads", "tags", "short") for c in of) <= 1
                return branch not in answer.others and bool(answer.nothing or refused or listed)
            # Answers as that of a push of the branch, and the calls that may have had them.
            named = [a for a in answers if any(m[2] == branch for m in a.moves) or branch in a.others]
            unsettled = [a for a in answers if a.pushed and a not in named and not settled(a, ())]
            if any(len([a for a in some if wanted is None or located(a.url) in (None, wanted)]) > could for some, could in (
                    (named, sum(c.may_update(branch, "heads", "tags", "short") > 0 for c in calls)), (unsettled, len(calls)))):
                whole = False
            if sum(a.pushed for a in answers) < len(calls) + hidden if (hidden := step.hidden()) else False:
                whole = False  # something that may have been a push told nothing
            real = [c for c in calls if c.dry is not True and c.may_update(branch, "heads", "short")]
            if not real:
                continue
            calls, answers, all_told = _of_calls(step, calls, answers)
            if not all_told:
                whole = False
            real = [c for c in calls if c in real]
            if not real:
                continue
            repeats = _REPEATS.search(script) is not None
            paired = len(calls) == len(answers) and not repeats and not _PARALLEL.search(script)
            if not paired and (any(c.dry is not False for c in calls) or len(answers) > len(calls) and not repeats):
                whole = False  # whose answer each one is cannot be told
                continue
            if len(answers) < len(calls) or repeats:
                whole = False
            remotes = self._remotes(n)
            moves, only = [], real[0] if len({c.remote for c in real}) == 1 else None
            if not paired and len({c.remote for c in calls}) > 1 and _CUTS.search(script):
                whole = False  # a line without its header looks as if it were of the remote before
                continue
            for call, answer in zip(calls if paired else [only] * len(answers), answers):
                if paired and call not in real:
                    continue
                where = located(answer.url) if answer.url else None if call is None else (
                    remotes.get(call.remote) or located(call.remote))
                mine = [m for m in answer.moves if m[2] == branch]
                if where is not None and wanted is not None and where != wanted:
                    continue
                of = [call] if paired else [c for c in calls if c.dry is not True]
                if not mine:
                    whole = whole and settled(answer, of)
                elif where is None or wanted is None or any(c.dry is None for c in of) or any(
                        forced and any(c.may_update(branch, "tags", *(() if left(old, step, moves if paired else ()) else ("short",))) for c in of)
                        for old, _, _, forced in mine):
                    whole = False
                else:
                    shas = {sha for c in ([call] if paired else real) for sha in c.shas}
                    moves += [(old, next(iter(full)) if len(full := {s for s in shas if s.startswith(new)}) == 1 else new)
                              for old, new, *_ in mine]
            in_turn = (paired and all_told and len(moves) > 1 and all(_same(was[1], now[0]) for was, now in zip(moves, moves[1:]))
                       and not any(s.began == step.began and _calls(s.written) for m, s in enumerate(self.steps) if m != n))
            found += [Push(old, new, n, step.began, step.ended or latest, turn if in_turn else None)
                      for turn, (old, new) in enumerate(moves)]
        return found, whole

    def _remotes(self, number: int) -> dict[str | None, str | None]:
        """Where each remote pushed to when this step ran, as git had told this session by then.

        Only of the same directory, and without those that were more than one place or that
        something may have changed. What was told later says nothing of it.
        """
        told: dict[str | None, set[str | None]] = {}
        step = self.steps[number]
        place = (step.place, _ELSEWHERE.findall(_script(step.written)))
        for earlier in (*self.steps[:number], step):
            before = earlier is not step and earlier.ended is not None and earlier.ended <= step.began
            same = (earlier.place, _ELSEWHERE.findall(_script(earlier.written))) == place
            for command in commands(earlier.written):
                if re.search(r"\bgit\b.*\sremote\b", command):
                    for name, url in _REMOTE.findall(earlier.answer) if before and same else ():
                        told.setdefault(name, set()).add(located(url))
                    for name, url in _SETS_REMOTE.findall(command):
                        told.setdefault(name, set()).add(located(url) if before and same and earlier.ok else None)
                if _MOVES_REMOTE.search(command):
                    told = {name: {None} for name in told}
        return {name: next(iter(places)) for name, places in told.items() if len(places) == 1}

    def pulls(self, repository: str) -> dict[int, list[tuple[float, float]]]:
        """PRs named in the answer of a ``gh pr create``, and when it ran: candidates, not proof."""
        found: dict[int, list[tuple[float, float]]] = {}
        for step in self.steps:
            if step.ended is None or step.ok is False or not any(
                    (call := _GH.search(c)) and (call[1], call[2]) == ("pr", "create") for c in commands(step.written)):
                continue
            for number in re.findall(rf"https://github\.com/{re.escape(repository)}/pull/(\d+)", step.answer):
                found.setdefault(int(number), []).append((step.began - _CLOCKS, step.ended + _CLOCKS))
        return found


class Boundary:
    """Where one dispatch starts and ends in a session that may have served several."""

    def __init__(self, dispatch: str):
        self.dispatch, self.active, self.found = dispatch, False, False

    def brief(self, text: str) -> None:
        if self.dispatch in text:
            self.active = self.found = True
        elif "ctx_" in text:
            self.active = False
