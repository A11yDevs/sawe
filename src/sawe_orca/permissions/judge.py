"""Decide cada pedido de ferramenta do agy numa worktree de parecer. O agy chama este arquivo; ninguém o executa à mão.

    gancho_agy.py WORKTREE ARQUIVO_DO_PARECER REGISTRO

O que está liberado responde auto_approve; o resto responde deny, com o motivo. Nada vira pergunta. Uma regra explícita do
próprio agy continua valendo por cima. Cada recusa vai para REGISTRO.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

HOME = Path.home()
SKILLS = (HOME / ".agents/skills", HOME / ".gemini/config/skills")
PROTOCOLS = HOME / ".config/coding-agents/protocols"
QUIET = ("update_steps", "manage_task", "schedule", "wait", "wait_5_seconds", "command_status", "list_permissions")
PLAIN = {"ls", "cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "find", "sort", "uniq", "cut", "tr", "jq", "diff", "cmp", "comm",
         "pwd", "echo", "printf", "test", "[", "which", "type", "true", "false", ":", "sleep", "date", "uname", "nl", "stat", "file", "basename",
         "dirname", "realpath", "sed", "awk", "shasum", "sha256sum", "tree", "column", "uuidgen"}
GIT = {"status", "diff", "log", "show", "blame", "grep", "ls-files", "ls-tree", "rev-parse", "rev-list", "merge-base", "cat-file", "describe",
       "shortlog", "diff-tree", "show-ref", "for-each-ref", "name-rev", "check-ignore", "version"}
GH = {("pr", "view"), ("pr", "diff"), ("pr", "checks"), ("pr", "list"), ("pr", "status"), ("issue", "view"), ("issue", "list"),
      ("run", "view"), ("run", "list"), ("run", "watch"), ("workflow", "view"), ("workflow", "list"), ("release", "view"), ("release", "list"),
      ("repo", "view"), ("label", "list"), ("ruleset", "list"), ("ruleset", "view"), ("ruleset", "check"), ("auth", "status"), ("search", "issues"),
      ("search", "prs"), ("search", "code"), ("search", "commits")}
FIELDS = ("-f", "-F", "--field", "--raw-field", "--input")
ENV = {"PYTHONDONTWRITEBYTECODE", "NO_COLOR", "GH_PAGER", "GIT_PAGER", "PAGER", "GH_PROMPT_DISABLED", "GH_NO_UPDATE_NOTIFIER"}


class Refused(Exception):
    pass


def words(line):
    """Separa a linha em comandos simples: [(palavras, redirecionamentos)]. O que não dá para saber sem executar é recusado."""
    line, bodies = heredocs(line.replace("\\\n", " "))
    found, current, redirects, word, quoted, i, wants = [], [], [], "", False, 0, None

    def push():
        nonlocal word, quoted, wants
        if word or quoted:
            if wants is not None:
                redirects.append((wants, word))
                wants = None
            else:
                current.append(word)
        word, quoted = "", False

    def close():
        nonlocal current, redirects
        push()
        if wants is not None:
            raise Refused("redirecionamento incompleto")
        if current or redirects:
            found.append((current, redirects))
        current, redirects = [], []

    def variable(at):
        """O texto de uma variável conhecida, ou recusa."""
        match = re.match(r"\$(?:HOME\b|\{HOME\}|\?)", line[at:])
        if match:
            return ("0" if match[0] == "$?" else str(HOME)), at + len(match[0])
        if re.match(r"\$[A-Za-z_{(0-9@*#!$'\"-]", line[at:]):
            raise Refused("variável ou substituição de comando: escreva o valor no comando")
        return "$", at + 1

    while i < len(line):
        c = line[i]
        if c == "'":
            end = line.find("'", i + 1)
            if end < 0:
                raise Refused("aspas abertas")
            word, quoted, i = word + line[i + 1:end], True, end + 1
        elif c == '"':
            i, quoted = i + 1, True
            while i < len(line) and line[i] != '"':
                if line[i] == "\\" and line[i + 1:i + 2] in ('"', "\\", "$", "`"):
                    word, i = word + line[i + 1], i + 2
                elif line[i] == "`":
                    raise Refused("substituição de comando")
                elif line[i] == "$":
                    text, i = variable(i)
                    word += text
                else:
                    word, i = word + line[i], i + 1
            if i >= len(line):
                raise Refused("aspas abertas")
            i += 1
        elif c == "\\":
            word, quoted, i = word + line[i + 1:i + 2], True, i + 2
        elif c == "`":
            raise Refused("substituição de comando")
        elif c == "$":
            text, i = variable(i)
            word += text
        elif c in " \t":
            push()
            i += 1
        elif c == "#" and not word and not quoted:
            end = line.find("\n", i)
            i = len(line) if end < 0 else end
        elif c in "<>" or (c == "&" and line[i + 1:i + 2] == ">"):
            descriptor = word if word.isdigit() and not quoted else ""
            if descriptor:
                word = ""
            push()
            match = re.match(r"&>>?|>\||>>?&?|<&?", line[i:])
            if line[i:i + 2] in ("<<", "<(", ">("):
                raise Refused("redirecionamento que não sei conferir")
            wants, i = match[0], i + len(match[0])
        elif c in "\n;|&":
            close()
            i += 2 if line[i:i + 2] in ("&&", "||", "|&", ";;") else 1
        elif c in "(){}" and not word:
            raise Refused("grupo ou subshell: rode os comandos separados")
        else:
            word, i = word + c, i + 1
    close()
    return found, bodies


def heredocs(line):
    """Tira o corpo de cada heredoc com delimitador entre aspas: ele é só texto."""
    bodies = 0
    while match := re.search(r"<<-?[ \t]*(['\"])(\w+)\1([^\n]*)\n(.*?)(?:^|\n)[ \t]*\2[ \t]*(?=\n|$)", line, re.S):
        line, bodies = line[:match.start()] + match[3] + line[match.end():], bodies + 1
    return line, bodies


class Judge:
    def __init__(self, worktree, given):
        self.root = self.at = Path(worktree).resolve()
        asked = lambda key: [Path(os.path.realpath(self.root / os.path.expanduser(p))) for p in given.get(key, ())]  # noqa: E731
        self.writable, self.readable = asked("write"), [self.root, *asked("read"), *asked("write")]
        self.runs = [list(r) for r in given.get("run", ())]

    def place(self, text):
        path = Path(os.path.expanduser(text.removeprefix("file://")))
        return Path(os.path.realpath(path if path.is_absolute() else self.at / path))

    @staticmethod
    def inside(path, roots):
        return any(path == r or r in path.parents for r in roots)

    def may_read(self, text):
        path = self.place(text)
        if path.name == ".env" or path.name.startswith(".env.") and path.name != ".env.example":
            raise Refused(f"arquivo de ambiente: {text}")
        if str(path) != "/dev/null" and not self.inside(path, self.readable):
            raise Refused(f"leitura fora da worktree, da skill e do protocolo: {text}")

    def may_write(self, text):
        path = self.place(text)
        if str(path) != "/dev/null" and not self.inside(path, self.writable):
            raise Refused(f"escrita fora do que foi autorizado: {text}")

    def tool(self, name, args):
        path = args.get("Path") or args.get("AbsolutePath") or args.get("TargetFile") or args.get("DirectoryPath") or args.get("SearchPath")
        if name in QUIET:
            return
        if name in ("read_file", "view_file", "list_dir", "grep_search", "find_by_name"):
            if not isinstance(path, str):
                raise Refused("caminho ausente")
            return self.may_read(path)
        if name in ("write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"):
            if not isinstance(path, str):
                raise Refused("caminho ausente")
            return self.may_write(path)
        if name == "run_command":
            return self.line(str(args.get("CommandLine") or ""), args.get("Cwd"))
        raise Refused(f"ferramenta não liberada neste parecer: {name}")

    def line(self, text, cwd=None):
        self.at = self.root
        if cwd:
            self.move(cwd)
        found, _ = words(text)
        if not found:
            raise Refused("comando vazio")
        for command, redirects in found:
            for kind, target in redirects:
                if kind.endswith("&"):
                    if not (target.isdigit() or target == "-"):
                        self.may_write(target)
                elif kind.startswith("<"):
                    self.may_read(target)
                else:
                    self.may_write(target)
            while command and (match := re.fullmatch(r"(\w+)=(.*)", command[0], re.S)):
                if match[1] not in ENV and not (match[1] == "PYTHONPATH" and self.inside(self.place(match[2]), [self.root])):
                    raise Refused(f"variável antes do comando: {match[1]}")
                command = command[1:]
            if command:
                self.command(command)

    def move(self, target):
        path = self.place(target)
        if not self.inside(path, [self.root]):
            raise Refused(f"cd para fora da worktree: {target}")
        self.at = path

    def paths(self, args):
        """Argumentos que são caminhos de fora: absolutos, com ~ ou com .., que existem ou ficam numa pasta que existe."""
        for arg in args:
            options = {arg, arg.partition("=")[2]}
            if arg.startswith("-") and "/" in arg:
                options.add(arg[arg.index("/"):])
            for text in filter(None, options):
                if text.startswith("~") or ".." in text.split("/"):
                    self.may_read(re.split(r"[*?\[]", text)[0])
                elif text.startswith("/"):
                    path = self.place(re.split(r"[*?\[]", text)[0] or "/")
                    if path.exists() or (path.parent.exists() and str(path.parent) != "/"):
                        self.may_read(str(path))
                elif text == ".env" or text.endswith("/.env"):
                    self.may_read(text)
                elif (self.at / text).is_symlink():
                    self.may_read(text)

    def command(self, words_):
        name, args = words_[0], words_[1:]
        if words_ in self.runs:  # exactly as it was authorized
            return self.paths(args)
        base = os.path.basename(name)
        if "/" in name and os.path.dirname(name) in ("/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin"):
            name = base
        if base == "cd":
            return self.move(args[0] if args else "~")
        if base == "command" and args[:1] in (["-v"], ["-V"]):
            return
        if base in ("timeout", "time", "nice", "env"):
            rest = args[1:] if base == "timeout" and args and re.fullmatch(r"[\d.]+[smh]?", args[0]) else args
            if rest and not rest[0].startswith("-") and "=" not in rest[0]:
                return self.command(rest)
            raise Refused(f"{base} com opções")
        if name == "git":
            return self.git(args)
        if name == "gh":
            return self.gh(args)
        if base in ("orca", "orca-ide"):
            if args[:1] == ["orchestration"] and args[1:2] and args[1] in ("send", "ask", "check", "task-update", "--help") or args in (["--help"], ["status"], ["status", "--json"]):
                return
            raise Refused("do Orca, só avisar, perguntar, ler mensagens e atualizar a própria tarefa")
        if base in PLAIN and "/" not in name:
            return self.plain(base, args)
        if base in ("mkdir", "touch") and "/" not in name:
            return [self.may_write(a) for a in args if not a.startswith("-")] and None
        if base in ("cp", "mv") and "/" not in name and len([a for a in args if not a.startswith("-")]) == 2:
            source, target = [a for a in args if not a.startswith("-")]
            (self.may_write if base == "mv" else self.may_read)(source)
            return self.may_write(target)
        if name == "docker":
            return self.docker(args)
        return self.python(name, base, args)

    def plain(self, base, args):
        if base == "find" and any(re.match(r"-(exec|ok|delete|fprint|fls)", a) for a in args):
            raise Refused("find que executa, apaga ou escreve")
        if base == "sort" and any(re.match(r"(-o|--output|--compress-program|-[a-zA-Z]*o)", a) for a in args):
            raise Refused("sort que escreve")
        if base == "rg" and any(a.startswith("--pre") or a.startswith("--hostname-bin") for a in args):
            raise Refused("rg que executa")
        if base == "tree" and "-o" in args or base == "date" and any(a in ("-s", "--set") for a in args):
            raise Refused(f"{base} que escreve")
        if base == "uniq" and len([a for a in args if not a.startswith("-")]) > 1:
            raise Refused("uniq que escreve")
        if base == "file" and any(a in ("-C", "--compile") for a in args):
            raise Refused("file que escreve")
        if base == "sed":
            scripts = [a for a in args if not a.startswith("-")][:1]
            if any(re.match(r"-[a-zA-Z]*[if]|--(in-place|file|expression)|-[a-zA-Z]*e", a) for a in args) or not scripts or not re.fullmatch(
                    r"(?:[\d$,+~ ]*(?:/[^/]*/)?(?:,(?:/[^/]*/|[\d$+]+))?[pdq=] *;? *)+", scripts[0]):
                raise Refused("sed: só imprimir trechos, como sed -n '1,20p'")
        if base == "awk" and (any(a.startswith("-") and not a.startswith(("-F", "-v")) for a in args) or any(
                re.search(r"system|getline|>(?!=)|\||close|ENVIRON|@", a) for a in args)):
            raise Refused("awk que executa, redireciona ou lê programa de arquivo")
        self.paths(args)

    def git(self, args):
        while args and args[0].startswith("-"):
            if args[0] == "-C" and len(args) > 1:
                if not self.inside(self.place(args[1]), [self.root]):
                    raise Refused("git em outra pasta")
                args = args[2:]
            elif args[0] in ("--no-pager", "-P", "--no-optional-locks", "--version"):
                args = args[1:]
            else:
                raise Refused(f"opção do git: {args[0]}")
        if not args:
            return
        verb, rest = args[0], args[1:]
        if any(re.match(r"--(output|ext-diff|textconv|open-files-in-pager|filters|upload-pack|exec|force|no-index|contents)|-O", a) for a in rest):
            raise Refused("opção do git que executa ou escreve")
        plain = [a for a in rest if not a.startswith("-")]
        good = (verb in GIT or verb == "branch" and all(re.match(r"-(a|r|v|vv|l)$|--(show-current|list|all|remotes|contains|merged|no-merged|format|sort)", a)
                                                         for a in rest if a.startswith("-")) and (not plain or any(a.startswith(("--list", "--contains", "--merged", "--no-merged", "-l")) for a in rest))
                or verb == "remote" and (rest in ([], ["-v"], ["--verbose"]) or rest[:1] == ["get-url"])
                or verb == "config" and (rest[:1] in (["--get"], ["--list"], ["-l"], ["get"]) or rest in (["user.name"], ["user.email"]))
                or verb == "worktree" and rest[:1] == ["list"] or verb == "stash" and rest[:1] == ["list"]
                or verb == "fetch" and plain[:1] == ["origin"] and all(":" not in a and not a.startswith("+") for a in plain)
                and all(a in ("-q", "--quiet", "--no-tags", "-v", "--verbose") or a.startswith("--depth") for a in rest if a.startswith("-")))
        if not good:
            raise Refused(f"git {verb}: só leitura")
        self.paths(rest)

    def gh(self, args):
        if args in (["--version"], ["version"], ["--help"]):
            return
        if args[:1] == ["api"]:
            return self.api(args[1:])
        if tuple(args[:2]) not in GH:
            raise Refused(f"gh {' '.join(args[:2])}: só leitura, e nada é publicado daqui")
        if any(a in ("--web", "-w", "--show-token", "-t") and args[0] == "auth" or a in ("--web",) for a in args):
            raise Refused("opção do gh não liberada")

    def api(self, args):
        method = next((args[i + 1] if a in ("-X", "--method") and i + 1 < len(args) else a.partition("=")[2] if a.startswith("--method=") else a[2:]
                       for i, a in enumerate(args) if a in ("-X", "--method") or a.startswith("--method=") or a.startswith("-X")), None)
        values = [args[i + 1] if a in FIELDS and i + 1 < len(args) else a for i, a in enumerate(args)
                  if a in FIELDS or re.match(r"-[fF].|--(field|raw-field|input)=", a)]
        if any(a.startswith("--hostname") or a.startswith("--input") for a in args) or any(re.search(r"=@", v) for v in values):
            raise Refused("gh api com arquivo ou outro servidor")
        if "graphql" in args:
            queries = [v.partition("=")[2] for v in values if re.sub(r"^-[fF]|^--[\w-]+=", "", v).startswith("query=")]
            if len(queries) == 1 and re.match(r"\s*(query\b|\{)", queries[0].removeprefix("query=")) and not re.search(r"\b(mutation|subscription)\b", queries[0]):
                if method in (None, "POST", "GET"):
                    return
            raise Refused("graphql: só uma consulta de leitura")
        if method not in (None, "GET", "HEAD") or values and method != "GET":
            raise Refused("gh api: só GET")

    def docker(self, args):
        if args[:1] in (["version"], ["info"], ["ps"], ["images"], ["--version"]):
            return
        if args[:1] == ["build"] and "docker/verapdf-validate.Dockerfile" in args and not any(
                re.match(r"-o|--(output|push|secret|ssh|allow|build-context|network|iidfile|metadata-file|cache-to)", a) for a in args):
            return self.paths(args)
        raise Refused("do docker, só ver versões e construir a imagem do veraPDF")

    def python(self, name, base, args):
        own = self.place(name) if "/" in name else None
        venv = own is None or Path(os.path.abspath(self.at / os.path.expanduser(name))).parent == self.root / ".venv/bin"
        if not venv:
            raise Refused(f"programa fora da worktree: {name}")
        if base == "uv":
            return self.uv(args)
        if base in ("pytest", "ruff", "mypy"):
            return self.check(base, args)
        if re.fullmatch(r"python(3(\.\d+)?)?", base):
            if args in (["--version"], ["-V"]):
                return
            while args and args[0] in ("-B", "-I", "-s", "-u"):
                args = args[1:]
            if args[:1] == ["-m"] and args[1:2]:
                module, rest = args[1], args[2:]
                if module in ("pytest", "ruff", "mypy"):
                    return self.check(module, rest)
                if module == "json.tool" and len([a for a in rest if not a.startswith("-")]) < 2 or module == "venv" and rest == [".venv"] or module == "unittest":
                    return self.paths(rest)
                if module == "pip" and own is not None and rest[:1] == ["install"]:
                    return self.paths(rest)
            elif args and args[0].endswith(".py") and self.inside(self.place(args[0]), [r for r in self.readable if r != self.root and r not in self.writable]):
                return self.paths(args[1:])
            raise Refused("do Python, só testes, ruff, mypy e os scripts da skill e do protocolo")
        if base == "pip" and own is not None and args[:1] == ["install"]:
            return self.paths(args)
        raise Refused(f"comando não liberado: {base}")

    def check(self, tool, args):
        if tool == "ruff" and (args[:1] not in (["check"], ["format"], ["--version"]) or any(a.startswith(("--fix", "--unsafe-fixes", "--add-noqa", "-o", "--output-file")) for a in args)
                               or args[:1] == ["format"] and not {"--check", "--diff"} & set(args)):
            raise Refused("ruff que altera arquivo")
        self.paths(args)

    def uv(self, args):
        if args[:1] == ["sync"] or args in (["--version"], ["python", "list"]):
            return self.paths(args)
        if args[:1] != ["run"]:
            raise Refused("do uv, só sync e run")
        args = args[1:]
        while args and args[0].startswith("-"):
            if args[0] in ("--offline", "--no-project", "--frozen", "--no-sync", "--locked", "--quiet", "-q", "--isolated", "--all-extras"):
                args = args[1:]
            elif args[0] == "--with" and args[1:2] and re.match(r"jsonschema\b", args[1]) or args[0] in ("--extra", "--python") and args[1:2]:
                args = args[2:]
            else:
                raise Refused(f"opção do uv run: {args[0]}")
        if not args or "/" in args[0]:
            raise Refused("uv run sem um comando conhecido")
        self.python(args[0], args[0], args[1:])


def decide(worktree, given, name, args):
    """(allowed, why not), of the set that was authorized."""
    try:
        Judge(worktree, given).tool(name, args)
    except Refused as why:
        return False, str(why)
    return True, None
