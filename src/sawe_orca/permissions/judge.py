"""Whether a permission set allows one tool call of an agent in its worktree.

It decides on what is asked, before it runs, and runs nothing. What is not known to be allowed is refused, with a
reason. It is no sandbox: the code of the tests that an agent may run does what the user may do.

What a group allows is fixed here, and the digest a human authorizes covers only its name: to change what a group of
``sawe.permissions@1`` allows is to make ``sawe.permissions@2``.
"""
from __future__ import annotations

import glob
import itertools
import os
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .shell import Command, Refused, Word, commands

# What a tool of agy reads or writes is in one of these arguments.
_PLACES = ("Path", "AbsolutePath", "TargetFile", "DirectoryPath", "SearchPath")
_READERS = {"read_file", "view_file", "list_dir", "grep_search", "find_by_name"}
_WRITERS = {"write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"}
# Of the agent itself: they reach neither the worktree nor anybody.
_QUIET = {"update_steps", "manage_task", "schedule", "wait", "wait_5_seconds", "command_status", "list_permissions"}

_PLAIN = {"ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "find", "sort", "uniq", "cut", "tr", "jq", "diff", "cmp",
          "comm", "pwd", "echo", "printf", "test", "[", "which", "type", "true", "false", ":", "sleep", "date", "uname", "nl", "stat",
          "file", "basename", "dirname", "realpath", "sed", "awk", "shasum", "sha256sum", "tree", "column", "uuidgen"}
_GIT = {"status", "diff", "log", "show", "blame", "grep", "ls-files", "ls-tree", "rev-parse", "rev-list", "merge-base", "cat-file",
        "describe", "shortlog", "diff-tree", "show-ref", "for-each-ref", "name-rev", "check-ignore", "version"}
_GH = {("pr", "view"), ("pr", "diff"), ("pr", "checks"), ("pr", "list"), ("pr", "status"), ("issue", "view"), ("issue", "list"),
       ("run", "view"), ("run", "list"), ("run", "watch"), ("workflow", "view"), ("workflow", "list"), ("release", "view"),
       ("release", "list"), ("repo", "view"), ("label", "list"), ("ruleset", "list"), ("ruleset", "view"), ("ruleset", "check"),
       ("auth", "status"), ("search", "issues"), ("search", "prs"), ("search", "code"), ("search", "commits")}
_ORCA = ("send", "ask", "check", "task-update")
_SYSTEM = ("/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin")
# Before a command: what may be set, and to what.
_ENV = {**dict.fromkeys(("PYTHONDONTWRITEBYTECODE", "NO_COLOR", "GH_PROMPT_DISABLED", "GH_NO_UPDATE_NOTIFIER"), r"\w*"),
        **dict.fromkeys(("GH_PAGER", "GIT_PAGER", "PAGER"), "|cat")}  # any other pager is a program that would run
# Of a jq program: it would show the tokens of the user, or read a file that no argument names.
_BEYOND = re.compile(r"""\bENV\b|(?<![.\w"])(?:env|import|include)\b""")
_JQ = re.compile(r"-[nrcCMaSsejR]+|--(?:null-input|raw-output0?|raw-input|compact-output|color-output|monochrome-output|ascii-output|sort-keys|"
                 r"slurp|exit-status|join-output|tab|indent|unbuffered|stream|seq|arg|argjson|args|jsonargs|slurpfile|rawfile)")
# Never written, whatever the set says: they decide what the agent is asked, and what git runs.
_KEPT = (".agents/hooks.json", ".git")


def _is(argument: str, *options: str) -> bool:
    """Whether it is one of these long options, also abbreviated, as many programs accept."""
    name = argument.partition("=")[0]
    return len(name) > 2 and name.startswith("--") and any(option.startswith(name) for option in options)


def _operands(args: Iterable[Word]) -> list[Word]:
    return [a for a in args if a == "-" or not a.startswith("-")]


class Judge:
    def __init__(self, worktree: str | Path, given: Mapping[str, Any], task: str | None = None):
        self.root = Path(os.path.realpath(worktree))
        self.places = [self.root]  # where the command may be running: more than one if a cd may not have been made
        self.groups, self.task = set(given.get("groups", ())), task
        self.write = self._roots(given.get("write", ()))
        self.read = [*self._roots(given.get("read", ())), *self.write]
        self.runs = [[os.path.expanduser(w) for w in run] for run in given.get("run", ())]

    def _roots(self, paths: Iterable[str]) -> list[Path]:
        """A path of the worktree that a link takes out of it is not what was authorized."""
        found = [(p, Path(os.path.realpath(self.root / os.path.expanduser(p)))) for p in paths]
        return [real for told, real in found if told.startswith(("/", "~")) or self._inside(real, [self.root])]

    # --- where things are -------------------------------------------------------------------

    @staticmethod
    def _inside(path: Path, roots: Iterable[Path]) -> bool:
        return any(path == r or r in path.parents for r in roots)

    def _named(self, text: str) -> list[Path]:
        """What a path may name, with its links followed."""
        text = text.removeprefix("file://")
        if text.startswith("~") and text != "~" and not text.startswith("~/"):
            raise Refused(f"a directory of somebody else: {text}")
        return [Path(os.path.realpath(at / os.path.expanduser(text))) for at in self.places]

    def may_read(self, text: str) -> None:
        for path in self._named(text):
            name = path.name.casefold()
            if name == ".env" or name.startswith(".env.") and name != ".env.example":
                raise Refused(f"a file of environment variables: {text}")
            if str(path) != "/dev/null" and not self._inside(path, [self.root, *self.read]):
                raise Refused(f"it reads outside the worktree and what the set lets read: {text}")

    def may_write(self, text: str) -> None:
        for path in self._named(text):
            if str(path) == "/dev/null":
                continue
            if not self._inside(path, self.write):
                raise Refused(f"it writes outside what the set lets write: {text}")
            folded = Path(str(path).casefold())
            for kept in (Path(str(self.root / k).casefold()) for k in _KEPT):
                if self._inside(folded, [kept]) or folded in kept.parents and path != self.root:
                    raise Refused(f"it is never written by an agent: {text}")

    def target(self, word: Word) -> None:
        """What a command writes. The shell may expand a wildcard to another name."""
        if word.live:
            raise Refused(f"it writes to a wildcard: {word}")
        self.may_write(word)

    def paths(self, args: Iterable[Word]) -> None:
        """What a command that only reads is given to read: each argument that names something, itself or in an option."""
        for arg in args:
            texts = {str(arg), arg.partition("=")[2]}
            if arg.startswith("-"):  # -f/etc/x, -f../x, -nf/etc/x
                texts |= {arg[arg.index(mark):] for mark in ("/", "..") if mark in arg}
                if not arg.startswith("--"):  # nothing says here which letter of -nfx takes the rest as its value
                    texts |= {arg[i:] for i in range(2, len(arg))}
            for text in filter(None, texts):
                self._seen(text, getattr(arg, "live", False))

    def _seen(self, text: str, live: bool) -> None:
        if live:
            if "[" in text:  # shells negate [^x] and know classes that glob does not: what it finds here may be another file
                raise Refused(f"a wildcard with [ ]: write the names, or quote it if it is no wildcard: {text}")
            literal = re.split(r"[*?\[]", text)[0]
            if text.startswith(("/", "~")) or ".." in literal.split("/"):
                self.may_read(literal[:literal.rfind("/") + 1] or literal)
            for at in self.places:
                pattern = os.path.join(glob.escape(str(at)), os.path.expanduser(text))
                for count, name in enumerate(itertools.islice(glob.iglob(pattern, recursive=True), 1001)):
                    if count == 1000:
                        raise Refused(f"a wildcard of too many files: {text}")
                    self.may_read(name)
        elif text.startswith("~") or ".." in text.split("/"):
            self.may_read(text)
        elif text.startswith("/"):  # it may be no path: a pattern, or a route of an API
            parent = os.path.dirname(text.rstrip("/"))
            if os.path.lexists(text) or parent != "/" and os.path.exists(parent):
                self.may_read(text)
        elif any(os.path.lexists(at / text) for at in self.places):
            self.may_read(text)

    # --- tools ------------------------------------------------------------------------------

    def need(self, group: str, what: str) -> None:
        if group not in self.groups:
            raise Refused(f"{what}: the set does not have the group {group}")

    def tool(self, name: str, args: Mapping[str, Any]) -> None:
        if name in _QUIET:
            if args.get("Input"):
                raise Refused("input to a command that is running")
            return
        if name in _READERS or name in _WRITERS:
            named = [args[k] for k in _PLACES if args.get(k) is not None]
            if not named or not all(isinstance(p, str) and p for p in named):
                raise Refused(f"{name} without a path")
            for path in named:
                if name in _WRITERS:
                    self.may_write(path)
                    continue
                self.may_read(path)
                if not all(self._inside(p, self.read) for p in self._named(path)):
                    self.need("inspect", "reading the worktree")
            return
        if name == "run_command":
            line, cwd = args.get("CommandLine"), args.get("Cwd")
            if not isinstance(line, str) or not (cwd is None or isinstance(cwd, str)):
                raise Refused("run_command without a command line")
            return self.line(line, cwd)
        raise Refused(f"the tool {name} is not in the set")

    def line(self, text: str, cwd: str | None = None) -> None:
        self.places = [self.root]
        if cwd:
            self.places = self.moved(cwd)
        found = commands(text)
        if not found:
            raise Refused("no command")
        ever = list(self.places)
        for command in found:
            if command.before not in ("&&", "|", "|&", ""):
                self.places = list(ever)  # what was joined by && ended, and nothing says whether its cd was made
            self.redirects(command)
            words = self.assigned(command.words)
            if words[:1] == ["cd"]:
                if len(words) != 2 or words[1].startswith("-") or words[1].live:
                    raise Refused("cd to one directory, by its name")
                there = self.moved(words[1])
                ever += [p for p in there if p not in ever]
                sure = command.after == "&&" and command.before not in ("||", "|", "|&")
                self.places = there if sure else list(ever)
            elif words:
                self.command(words)

    def redirects(self, command: Command) -> None:
        for kind, target in command.redirects:
            if kind.endswith("&") and (target.isdigit() or target == "-"):
                continue
            if kind.startswith("<"):
                self.may_read(target)
                if target.live:
                    raise Refused(f"it reads a wildcard: {target}")
            else:
                self.target(target)

    def assigned(self, words: list[Word]) -> list[Word]:
        while words and (match := re.fullmatch(r"(\w+)=(.*)", words[0], re.S)):
            name, value = match[1], match[2]
            if name == "PYTHONPATH":
                self.need("test", "PYTHONPATH")
                if not all(self._inside(p, [self.root]) for part in value.split(":") for p in self._named(part)):
                    raise Refused("PYTHONPATH outside the worktree")
            elif name not in _ENV or not re.fullmatch(_ENV[name], value):
                raise Refused(f"a variable before the command: {name}")
            words = words[1:]
        return words

    def moved(self, text: str) -> list[Path]:
        there = self._named(text)
        if not all(self._inside(p, [self.root]) for p in there):
            raise Refused(f"it leaves the worktree: {text}")
        return list(dict.fromkeys(there))

    # --- commands ---------------------------------------------------------------------------

    def command(self, words: list[Word]) -> None:
        if self.places == [self.root] and not any(w.live for w in words) and [
                os.path.expanduser(w) for w in words] in self.runs:
            return  # word by word, and where it was authorized
        name, args = str(words[0]), words[1:]
        if os.path.dirname(name) in _SYSTEM:
            name = os.path.basename(name)
        if words[0].live:
            raise Refused(f"a command by a wildcard: {name}")
        if name == "command" and args[:1] in (["-v"], ["-V"]):
            return
        if name in ("timeout", "time", "nice"):
            rest = args[1:] if name == "timeout" and args and re.fullmatch(r"[\d.]+[smh]?", args[0]) else args
            if not rest or rest[0].startswith("-"):
                raise Refused(f"{name} with options")
            return self.command(rest)
        if name == "git":
            return self.git(args)
        if name == "gh":
            return self.gh(args)
        if name in ("orca", "orca-ide"):
            return self.orca(args)
        if name in _PLAIN:
            self.need("inspect", name)
            return self.plain(name, args)
        if name in ("mkdir", "touch", "cp", "mv"):
            return self.files(name, args)
        if name == "docker":
            self.need("setup", name)
            if args in (["version"], ["--version"], ["info"], ["ps"], ["images"]):
                return
            raise Refused("docker only tells its version and what it has")
        if name == "uv":
            return self.uv(args)
        self.python(name, args)

    def files(self, name: str, args: list[Word]) -> None:
        options, operands = [a for a in args if a not in _operands(args)], _operands(args)
        if not all(re.fullmatch({"mkdir": "-[pv]+", "touch": "-[acm]+", "cp": "-[pfnv]+", "mv": "-[fnv]+"}[name], o) for o in options):
            raise Refused(f"an option of {name}")
        if name in ("cp", "mv"):
            # One file, by its name. A directory may take links with it, and what comes later in the line is judged on
            # the disk as it is now: it would be written or read through a link that was not there. cp takes none
            # without -r, and copies what a link points to.
            if len(operands) != 2 or operands[0].live:
                raise Refused(f"{name} of one file, by its name, to one place")
            source = operands.pop(0)
            if name == "mv":
                self.target(source)
                if any(os.path.islink(p) or os.path.isdir(p) for p in (at / os.path.expanduser(source.rstrip("/")) for at in self.places)):
                    raise Refused(f"mv of a directory or a link: {source}")
            else:
                self.paths([source])
            self.target(operands[0])  # and, if it is a directory, the file in it that takes the name of the source
            self.may_write(os.path.join(operands[0], os.path.basename(os.path.normpath(source))))
        for operand in operands:
            self.target(operand)

    def plain(self, name: str, args: list[Word]) -> None:
        if name in ("echo", "printf") and not any(a.live for a in args):
            return  # only text
        bad = {
            "find": lambda a: re.match(r"-(exec|ok|delete|fprint|fls|files0)", a),
            "sort": lambda a: re.match(r"-[a-zA-Z]*o", a) or _is(a, "--output", "--compress-program", "--files0-from"),
            "wc": lambda a: _is(a, "--files0-from"),
            "rg": lambda a: a.startswith(("--pre", "--hostname-bin")),
            "tree": lambda a: re.match(r"-[a-zA-Z]*[oR]", a),
            "date": lambda a: re.match(r"-[uRj]*s", a) or _is(a, "--set"),
            "file": lambda a: re.match(r"-[a-zA-Z]*C", a) or _is(a, "--compile"),
            "sed": lambda a: a.startswith("-") and not re.fullmatch(r"-[nErsu]+|--quiet|--silent", a),
            "awk": lambda a: a.startswith("-") and not a.startswith(("-F", "-v")) or re.search(
                r"system|getline|>(?!=)|\||close|ENVIRON|ARGV|ARGC|SYMTAB|FUNCTAB|PROCINFO|@", a),
            "jq": lambda a: _BEYOND.search(a) or a.startswith("-") and not _JQ.fullmatch(a),
        }.get(name, lambda a: False)
        for arg in args:
            if bad(arg):
                raise Refused(f"{name} that runs, writes or shows more than a file: {arg}")
        operands = _operands(args)
        if name == "uniq" and len(operands) > 1:
            raise Refused("uniq that writes")
        if name == "sed" and not (operands and re.fullmatch(
                r"(?:[\d$,+~ ]*(?:/[^/]*/)?(?:,(?:/[^/]*/|[\d$+]+))?[pdq=] *;? *)+", operands[0])):
            raise Refused("sed only shows parts of a file, as in sed -n '1,20p'")
        self.paths(args)

    def git(self, args: list[Word]) -> None:
        self.need("inspect", "git")
        places = self.places
        try:
            self.git_command(args)
        finally:
            self.places = places  # -C is of this command alone

    def git_command(self, args: list[Word]) -> None:
        while args and args[0].startswith("-"):
            if args[0] == "-C" and len(args) > 1:
                self.places = self.moved(args[1])  # what it names after this is from there
                args = args[2:]
            elif args[0] in ("--no-pager", "-P", "--no-optional-locks", "--version"):
                args = args[1:]
            else:
                raise Refused(f"an option of git: {args[0]}")
        if not args:
            return
        verb, rest = str(args[0]), args[1:]
        for a in rest:
            if a != "--text" and _is(a, "--output", "--ext-diff", "--textconv", "--open-files-in-pager", "--filters", "--upload-pack",
                                     "--exec", "--no-index", "--contents") or a.startswith("-O") or (
                    verb == "grep" and re.match(r"-[a-zA-Z]*O", a)):
                raise Refused(f"an option of git that runs, writes or leaves the repository: {a}")
        options, operands = [a for a in rest if a.startswith("-")], _operands(rest)
        listing = r"-(a|r|v|vv|l)|--(show-current|list|all|remotes)|--(contains|merged|no-merged|format|sort)(=.*)?"
        good = {
            "branch": all(re.fullmatch(listing, o, re.S) for o in options) and (not operands or any(
                re.match(r"-l$|--(list|contains|merged|no-merged)", o) for o in options)),
            "remote": rest in ([], ["-v"], ["--verbose"]) or rest[:1] == ["get-url"],
            "config": rest[:1] in (["--get"], ["--list"], ["-l"], ["get"]) or rest in (["user.name"], ["user.email"]),
            "worktree": rest[:1] == ["list"],
            "stash": rest[:1] == ["list"],
            "fetch": operands[:1] == ["origin"] and not any(":" in o or o.startswith("+") for o in operands) and all(
                re.fullmatch(r"-q|--quiet|--no-tags|-v|--verbose|--depth=\d+", o) for o in options),
        }.get(verb, verb in _GIT)
        if not good:
            raise Refused(f"git {verb}: only what reads")
        self.paths(rest)

    def gh(self, args: list[Word]) -> None:
        self.need("inspect", "gh")
        if args in (["--version"], ["version"], ["--help"]):
            return
        if args[:1] == ["api"]:
            return self.api(args[1:])
        if tuple(args[:2]) not in _GH:
            raise Refused(f"gh {' '.join(args[:2])}: only what reads")
        if args[0] == "auth" and not set(args[2:]) <= {"-a", "--active"}:
            raise Refused("an option of gh that shows a token")
        for before, a, after in zip(args[1:], args[2:], [*args[3:], ""]):
            if before in ("-S", "--search"):
                continue  # what is searched for, which may start with a -
            short = re.match(r"-[a-zA-Z]+", a)  # one or more options, the last one with its value
            if a.startswith("--web") or short and "w" in short[0] and args[:2] != ["run", "list"]:  # there, -w is a workflow
                raise Refused("gh that opens a browser")
            if a.startswith("--jq") or short and "q" in short[0]:
                program = a.partition("=" if a.startswith("--") else "q")[2]
                if _BEYOND.search(program) or _BEYOND.search(after):
                    raise Refused("gh that shows the environment")

    def api(self, args: list[Word]) -> None:
        """``gh api`` of one address, that reads it. Every option is known, so that no value is taken for another thing."""
        short = {"-X": "--method", "-f": "--raw-field", "-F": "--field", "-H": "--header", "-q": "--jq", "-p": "--preview", "-t": "--template"}
        given: dict[str, list[str]] = {name: [] for name in (*short.values(), "--cache")}
        addresses, left = [], list(args)
        while left:
            a = str(left.pop(0))
            name, has, value = a.partition("=")
            if a[:2] in short and not a.startswith("--"):
                name, has, value = short[a[:2]], a[2:], a[2:]
            if name in given:
                if not has and not left:
                    raise Refused(f"gh api: {a} without a value")
                given[name].append(value if has else str(left.pop(0)))
            elif a.startswith("-"):
                if a not in ("-i", "--include", "--paginate", "--slurp", "--silent"):
                    raise Refused(f"an option of gh api: {a}")
            else:
                addresses.append(a)
        fields = [f.partition("=")[::2] for f in (*given["--raw-field"], *given["--field"])]
        if len(addresses) != 1 or "://" in addresses[0] or re.search(r"\s", addresses[0]):
            raise Refused("gh api of one address of the API")
        if any(v.startswith("@") for _, v in fields) or any(_BEYOND.search(q) for q in given["--jq"]):
            raise Refused("gh api that sends a file or shows the environment")
        if not all(re.fullmatch(r"(accept|x-github-api-version) *:[ -~]*", h, re.I) for h in given["--header"]):
            raise Refused("a header of gh api")
        methods = {m.upper() for m in given["--method"]}
        if addresses[0].strip("/") == "graphql":
            queries = [v for name, v in fields if name == "query"]
            if len(queries) == 1 and methods <= {"GET", "POST"} and re.match(r"\s*(query\b|\{)", queries[0]) and not re.search(
                    r"\b(mutation|subscription)\b", queries[0]):
                return
            raise Refused("graphql: only one query, that reads")
        if not methods <= {"GET", "HEAD"} or fields and not methods:
            raise Refused("gh api: only GET")

    def orca(self, args: list[Word]) -> None:
        self.need("deliver", "orca")
        if args in (["--help"], ["status"], ["status", "--json"]):
            return
        if args[:1] != ["orchestration"] or not args[1:] or args[1] not in (*_ORCA, "--help"):
            raise Refused(f"of Orca, only orchestration {', '.join(_ORCA)}")
        if args[1] == "task-update" and self.task is not None:
            named = {t for a in args for t in re.findall(r"\btask_\w+", a)}
            if named - {self.task}:
                raise Refused("the task of another worker")
        self.paths(args[2:])

    # --- Python -----------------------------------------------------------------------------

    def python(self, name: str, args: list[Word]) -> None:
        base, venv = os.path.basename(name), "/" in name
        if venv and not all(Path(os.path.abspath(at / os.path.expanduser(name))).parent == self.root / ".venv/bin" for at in self.places):
            raise Refused(f"a program that is not in the set: {name}")
        if base in ("pytest", "ruff", "mypy"):
            return self.check(base, args)
        if base == "pip" and venv:
            return self.pip(args)
        if not re.fullmatch(r"python(3(\.\d+)?)?", base):
            raise Refused(f"a command that is not in the set: {name}")
        if args in (["--version"], ["-V"]):
            return
        while args and args[0] in ("-B", "-I", "-s", "-u"):
            args = args[1:]
        module, rest = (str(args[1]), args[2:]) if args[:1] == ["-m"] and args[1:] else (None, [])
        if module in ("pytest", "ruff", "mypy", "unittest"):
            return self.check(module, rest)
        if module == "json.tool" and len(_operands(rest)) < 2:
            self.need("inspect", "json.tool")
            return self.paths(rest)
        if module == "venv" and rest == [".venv"]:
            return self.need("setup", "venv")
        if module == "pip" and venv:
            return self.pip(rest)
        raise Refused("Python only runs the checks of the project and the commands that the set names")

    def check(self, tool: str, args: list[Word]) -> None:
        """The checks of the project. None is asked to change a file; what the code they run does is not known here."""
        self.need("test", tool)
        if tool == "ruff":
            if args[:1] not in (["check"], ["format"], ["--version"]) or args[:1] == ["format"] and not {"--check", "--diff"} & set(args) \
                    or any(a.startswith(("--fix", "--unsafe-fixes", "--add-noqa", "--output-file")) or re.match(r"-[a-zA-Z]*o", a) for a in args) \
                    or any(a.startswith("--config") or re.match(r"-[a-zA-Z]*c", a) for a in args):  # which may say fix = true
                raise Refused("ruff that changes files")
        if tool == "mypy" and any(_is(a, "--install-types", "--python-executable", "--cache-dir", "--config-file") or re.match(r"--[\w-]+-report\b", a) or
                                  _is(a, "--junit-xml") for a in args):
            raise Refused("mypy that installs, runs or writes")
        if tool == "pytest":
            for i, a in enumerate(args):
                # Another configuration, whole or one value of it, may ask for any of the others.
                if a.startswith(("--pastebin", "--snapshot-update", "--debug", "--override-ini", "--config-file")) or re.match(r"-[qvxslh]*[oc]", a):
                    raise Refused(f"pytest that sends or changes files, or with another configuration: {a}")
                option, has, value = a.partition("=")
                value = value if has else str(args[i + 1]) if i + 1 < len(args) else ""
                if option in ("--junitxml", "--junit-xml", "--log-file", "--basetemp", "--report-log", "--html"):
                    self.may_write(value)
                elif option == "--cov-report" and not re.fullmatch(r"(term(-missing)?(:skip-covered)?)?", value):
                    kind, named, place = value.partition(":")
                    if not named:
                        raise Refused(f"a report of coverage without its place, as in {kind}:PLACE")
                    self.may_write(place)
        self.paths(args)

    def pip(self, args: list[Word]) -> None:
        self.need("setup", "pip")
        if args[:1] != ["install"] or any(re.match(r"-[a-zA-Z]*t", a) or _is(
                a, "--target", "--root", "--prefix", "--src", "--log", "--report", "--cache-dir", "--python") for a in args):
            raise Refused("pip only installs in .venv")
        self.paths(args[1:])

    def uv(self, args: list[Word]) -> None:
        if args in (["--version"], ["python", "list"]):
            return
        if args[:1] == ["sync"]:
            self.need("setup", "uv sync")
            return self.paths(args[1:])
        if args[:1] != ["run"]:
            raise Refused("uv only does sync and run")
        args = args[1:]
        while args and args[0].startswith("-"):
            if args[0] in ("--offline", "--no-project", "--frozen", "--no-sync", "--locked", "--quiet", "-q", "--isolated", "--all-extras"):
                args = args[1:]
            elif args[0] in ("--extra", "--group", "--python") and args[1:] and re.fullmatch(r"[\w.-]+", args[1]):
                args = args[2:]
            else:
                raise Refused(f"an option of uv run: {args[0]}")
        if not args or "/" in args[0]:
            raise Refused("uv run without a known command")
        self.python(str(args[0]), args[1:])


def decide(worktree: str | Path, given: Mapping[str, Any], name: str, args: Mapping[str, Any],
           task: str | None = None) -> tuple[bool, str | None]:
    """(allowed, why not), of a permission set as it was authorized."""
    try:
        Judge(worktree, given, task).tool(name, args)
    except Refused as why:
        return False, str(why)
    return True, None


def refused(worktree: str | Path, given: Mapping[str, Any]) -> Sequence[str]:
    """What the set has to allow (``must``) and does not, each with its reason."""
    decided = ((line, decide(worktree, given, "run_command", {"CommandLine": line})) for line in given.get("must", ()))
    return [f"{line}: {why}" for line, (good, why) in decided if not good]
