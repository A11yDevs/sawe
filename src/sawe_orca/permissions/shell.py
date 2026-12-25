"""A command line as the simple commands in it, for ``judge``. It runs nothing and expands nothing but ``$HOME``.

What cannot be known without running it is refused: a substitution, a variable, a brace expansion, a subshell. So is
what shells disagree about. A line it takes apart is one that ``sh``, ``bash`` and ``zsh`` read the same way.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


class Refused(Exception):
    """Why something is not allowed, in words the agent can act on."""


class Word(str):
    """One word, without its quotes. ``live``: it has a wildcard that the shell would expand."""

    live = False


@dataclass
class Command:
    words: list[Word] = field(default_factory=list)
    redirects: list[tuple[str, Word]] = field(default_factory=list)
    before: str = ""  # the operator that comes before it, and after it: "&&", "||", "|", "|&", ";", "&" or none
    after: str = ""
    text: str = ""  # as it was written, with its redirections


_OPERATOR = re.compile(r"&&|\|\||\|&|[;&|\n]")
_REDIRECT = re.compile(r"&>>?|>\||>>?&?|<&?")
_HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'(\w+)'|\"(\w+)\")(?=[\s;&|<>]|$)")


class _Reader:
    def __init__(self, line: str):
        self.line, self.at, self.start = line, 0, 0
        self.found: list[Command] = []
        self.command = Command()
        self.text, self.started, self.live = "", False, False
        self.bare = True  # the word so far is written as it is read: no quote, no backslash, no variable
        self.wants: str | None = None  # the redirection that waits for its target
        self.bodies: list[tuple[str, bool]] = []  # the here-documents whose text comes after this line

    def push(self) -> None:
        if self.started:
            word = Word(self.text)
            word.live = self.live and self.text != "["  # which is a command
            if self.wants is not None:
                self.command.redirects.append((self.wants, word))
                self.wants = None
            else:
                self.command.words.append(word)
        self.text, self.started, self.live, self.bare = "", False, False, True

    def close(self, operator: str) -> None:
        self.push()
        if self.wants is not None:
            raise Refused("a redirection without a target")
        self.command.after, self.command.text = operator, self.line[self.start:self.at].strip()
        if self.command.words or self.command.redirects:
            self.found.append(self.command)
            self.command = Command(before=operator)
        elif operator not in ("\n", ""):
            raise Refused(f"nothing before {operator}")

    def add(self, text: str, live: bool = False) -> None:
        self.text, self.started, self.live = self.text + text, True, self.live or live

    def variable(self) -> None:
        match = re.match(r"\$(?:HOME\b|\{HOME\})", self.line[self.at:])
        if match and self.line[self.at + len(match[0]):].startswith("\\\n"):
            raise Refused("a variable whose name may go on in the next line")
        if match:
            self.add(str(Path.home()))
            self.at += len(match[0])
        elif self.line.startswith("$?", self.at):
            self.add("0")
            self.at += 2
        elif re.match(r"\$(?:[\s/.,:%)|]|$)", self.line[self.at:]):
            self.add("$")
            self.at += 1
        else:
            raise Refused("a variable or a substitution: write the value itself in the command")

    def single(self) -> str:
        """What single quotes hold."""
        close = self.line.find("'", self.at)
        if close < 0:
            raise Refused("a quote that is not closed")
        text, self.at = self.line[self.at:close], close + 1
        return text

    def double(self) -> None:
        line, start = self.line, self.at
        self.add("")
        while self.at < len(line) and line[self.at] != '"':
            c, following = line[self.at], line[self.at + 1:self.at + 2]
            if c == "\\" and following == "\n":
                self.at += 2
            elif c == "\\" and following and following in '"\\$`':
                self.add(following)
                self.at += 2
            elif c == "`":
                raise Refused("a command substitution")
            elif c == "$" and following == '"':
                self.add("$")
                self.at += 1
            elif c == "$":
                self.variable()
            else:
                self.add(c)
                self.at += 1
        if self.at >= len(line):
            raise Refused("a quote that is not closed")
        self.at += 1
        self.within(line[start:self.at])

    def within(self, text: str) -> None:
        if self.bodies and "\n" in text:
            raise Refused("a line that goes on after the start of a here-document")

    def skip_bodies(self) -> None:
        """The text of each here-document, from the start of a line. Its delimiter is quoted: it is only text."""
        for delimiter, tabs in self.bodies:
            while True:
                if self.at >= len(self.line):
                    raise Refused("a here-document that does not end")
                end = self.line.find("\n", self.at)
                end = len(self.line) if end < 0 else end
                row, self.at = self.line[self.at:end], end + 1
                if (row.lstrip("\t") if tabs else row) == delimiter:
                    break
        self.bodies = []

    def read(self) -> list[Command]:
        line = self.line
        while self.at < len(line):
            c, rest = line[self.at], line[self.at:]
            self.bare = self.bare and (c not in "'\"\\$" or rest.startswith("\\\n"))
            if c == "'":
                self.at += 1
                text = self.single()
                self.within(text)
                self.add(text)
            elif c == '"':
                self.at += 1
                self.double()
            elif c == "\\":
                if len(rest) == 1:
                    raise Refused("a line that ends in a backslash")
                if rest[1:2] == "\n":
                    self.within("\n")
                else:
                    self.add(rest[1:2])
                self.at += 2
            elif c == "`":
                raise Refused("a command substitution")
            elif c == "$":
                self.variable()
            elif c in " \t":
                self.push()
                self.at += 1
            elif c == "#" and not self.started:
                end = line.find("\n", self.at)
                self.at = len(line) if end < 0 else end
            elif c in "<>" or rest.startswith("&>"):
                self.redirect(rest)
            elif c in "\n;|&":
                operator = _OPERATOR.match(rest)[0]  # type: ignore[index]
                self.close(operator)
                self.at += len(operator)
                if operator == "\n":
                    self.skip_bodies()
                self.start = self.at
            elif c in "()":
                raise Refused("a group or a subshell: run the commands one by one")
            elif c in "{}":
                match = re.match(r"\{[\w-]*(?:\.\d+)?\}", rest)  # as in stash@{0}: a word, and no list to expand
                if not match or not self.started:
                    raise Refused("a group or a brace expansion: write each word")
                self.add(match[0])
                self.at += len(match[0])
            else:
                self.add(c, live=c in "*?[")
                self.at += 1
        if self.bodies:
            raise Refused("a here-document that does not end")
        self.close("")
        return self.found

    def redirect(self, rest: str) -> None:
        if self.bare and self.text.isdigit() and rest[0] != "&":  # a descriptor; quoted, it would be a word
            self.text, self.started = "", False
        self.push()
        if self.wants is not None:
            raise Refused("a redirection without a target")
        if heredoc := _HEREDOC.match(rest):
            self.bodies.append((heredoc[2] or heredoc[3], bool(heredoc[1])))
            self.at += len(heredoc[0])
            return
        if rest[:2] in ("<<", "<(", ">(", "<>"):
            raise Refused("a redirection that cannot be checked: quote the delimiter of a here-document, as in <<'EOF'")
        match = _REDIRECT.match(rest)
        self.wants, self.at = match[0], self.at + len(match[0])  # type: ignore[index]


def commands(line: str) -> list[Command]:
    """The simple commands of a line, or ``Refused``."""
    return _Reader(line).read()
