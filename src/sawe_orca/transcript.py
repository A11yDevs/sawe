"""What one dispatch did, as its agent runtime recorded it.

The runtime writes when each command ran and what it answered. That answer is
what confirms a publication: GitHub's own identifier, returned to a command that
publishes, while GitHub dates the publication. Text written by the agent is not.
"""
from __future__ import annotations

import fnmatch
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
_DELETES = ("-d", "--delete", "--prune", "--mirror")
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
_LEADS = r"^[\s({!]*(?:(?:\w+=\S*|env|exec|command|time|nohup|sudo|rtk|then|do|else|if|while|until)\s+)*"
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
        known = re.match(r"\$\{?(\w+)", word)
        return _MADE.match(word) is not None and not (known and given.get(known[1]) and not any(
            re.match(r"-|[$`']|$", value) for value in given[known[1]]))
    for command in re.split(r"\n|;|&&|\|\|?|" + _BACKGROUND, _script(written)):
        call = _CALLS_PUSH.search(command)
        if call is None:
            continue
        dry, deletes, refs, remote, named, words = False, False, [], None, [], iter(command[call.end():].split())
        for word in words:
            if word in _VALUED:
                remote = next(words, None) if word == "--repo" else (next(words, None), remote)[1]
            elif re.match(r"\d*[<>]", word):
                continue
            elif word.startswith("-"):
                if re.match(r"--(?:no-)?dr|-[^\W_o]*n", word):  # the last one counts
                    dry = not word.startswith("--no-")
                deletes = deletes or word in _DELETES
                refs += [_EVERY[word]] if word in _EVERY else []
                remote = word.partition("=")[2] if word.startswith("--repo=") else remote
            elif word.strip("(){}"):
                dry = None if made(word) else dry
                named.append(word.strip("(){}") if "$" not in word else word)
        remote, specs = (named[0], named[1:]) if named else (remote, [])
        while "tag" in specs[:-1]:  # ``tag name``
            at = specs.index("tag")
            specs[at:at + 2] = [f"refs/tags/{specs[at + 1]}"]
        refs += [_ref(spec, redirected) for spec in specs]
        found.append(_Call(dry, remote, tuple(refs) or ((None, None),), frozenset(
            sha for source, _, target in (spec.rpartition(":") for spec in specs) for sha in _SHA.findall(source or target)),
            deletes or any(re.match(r"\+?:.", spec) for spec in specs)))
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

    def hidden(self) -> int:
        """How much of it may have moved a branch without showing so."""
        return int(not _HARMLESS.fullmatch(self.tool)) if self.tool else _hidden(self.written if self.ran is None else self.ran)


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
        on this PR. ``exclusive``: it asked GitHub nothing else, so the identifier
        cannot come from reading what somebody else published.
        """
        found: dict[str, bool | None] | None = None
        for step in self.steps:
            if step.ended is None or not step.began - _CLOCKS <= published_at <= step.ended + _CLOCKS:
                continue
            if not re.search(rf"(?<!\d){re.escape(remote_id)}(?!\d)", step.answer):
                continue
            calls = [c for c in (_publishes(c, repository, pr) for c in commands(step.written)) if c is not None]
            seen = {"succeeded": step.ok, "published": True in calls, "exclusive": bool(calls) and all(calls)}
            if found is None or sum(v is True for v in seen.values()) > sum(v is True for v in found.values()):
                found = seen
        return found

    def committed(self, head: str, at: float | None) -> bool:
        """This dispatch created the commit, which does not say that it was pushed."""
        return self.created(head, at) is not None

    def created(self, head: str, at: float | None, known: Iterable[str] = ()) -> float | None:
        """When the command that created the commit began, if this dispatch did.

        ``git commit`` named it or, when quiet, was running at the date of the
        commit and its answer lists it. A listed commit of another date is not its,
        and what may be another one of those ``known`` names none.
        """
        others = [sha for sha in known if sha != head]
        names = lambda found: any(head.startswith(c) and not any(o.startswith(c) for o in others) for c in found)  # noqa: E731
        for step in self.steps:
            if not any(_COMMITS.search(c) for c in commands(step.written)):
                continue
            if names(_COMMITTED.findall(step.answer)):
                return step.began
            if at is not None and step.ended is not None and step.began - 1 <= at <= step.ended and names(
                    _LISTED.findall(step.answer)):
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
        deleted = any(c.deletes for s in self.steps for c in _calls(s.written)) or any(
            re.search(r"^ - \[deleted\]", s.answer, re.M) for s in self.steps)

        def left(old: str, until: float) -> bool:
            """A push of this session had left the branch there, and nothing tells that it was deleted."""
            return not deleted and any(_same(p.new, old) and p.began <= until for p in known)
        for n, step in enumerate(self.steps):
            script = _script(step.written)
            calls, answers = _calls(step.written, redirected), _answers(step.answer, script)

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
            repeats = _REPEATS.search(script) is not None
            paired = len(calls) == len(answers) and not repeats and not _PARALLEL.search(script)
            if not paired and (any(c.dry is not False for c in calls) or len(answers) > len(calls) and not repeats):
                whole = False  # whose answer each one is cannot be told
                continue
            if len(answers) < len(calls) or repeats:
                whole = False
            remotes = self._remotes(n)
            moves, only = [], real[0] if len({c.remote for c in real}) == 1 else None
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
                        forced and any(c.may_update(branch, "tags", *(() if left(old, step.ended or latest) else ("short",))) for c in of)
                        for old, _, _, forced in mine):
                    whole = False
                else:
                    shas = {sha for c in ([call] if paired else real) for sha in c.shas}
                    moves += [(old, next(iter(full)) if len(full := {s for s in shas if s.startswith(new)}) == 1 else new)
                              for old, new, *_ in mine]
            in_turn = (paired and len(moves) > 1 and all(_same(was[1], now[0]) for was, now in zip(moves, moves[1:]))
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
