"""Asks TLC one question and says what its answer proves (SEP-0003, Q2B-06 to Q2B-09). It knows nothing of the kernel.

What TLC says decides, and never how it exits alone: it exits with 0, and finds no error, when nothing was asked and when no
state was looked at. Whatever is not known to be an answer is ``inconclusive``, which is no approval. It downloads nothing:
the .jar is given, and is run only if it is the one of ``SHA256``."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Any, Iterable, Mapping, NamedTuple

APPROVED, VIOLATED, INCONCLUSIVE = "approved", "violated", "inconclusive"
VERSION = "1.7.4"  # a final release. That of v1.8.0 is built again under the same name
SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
SECONDS, HEAP = 60, "1g"
AMBIENT = ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH")  # they would change the command that is told


@dataclass(frozen=True)
class Question:
    """What is asked of the first of ``modules``. The others are those that it extends. ``constants`` are (name, text in
    TLA+), and ``hypotheses`` says in words what the answer rests on. A property of progress is asked alone (Q2B-06), and with no ``view`` nor ``action_constraint``.
    Whoever asks invariants with an ``action_constraint`` answers for it cutting nothing off: the runner cannot tell."""
    name: str
    modules: tuple[Path, ...]
    constants: tuple[tuple[str, str], ...] = ()
    invariants: tuple[str, ...] = ()
    properties: tuple[str, ...] = ()  # temporal ones
    spec: str = "Spec"
    view: str = ""
    action_constraint: str = ""
    hypotheses: tuple[str, ...] = ()
    seconds: float = SECONDS

    @property
    def config(self) -> str:
        return "\n".join([
            f"SPECIFICATION {self.spec}", *(["CONSTANTS"] if self.constants else []), *(f"  {k} = {v}" for k, v in self.constants),
            *(f"INVARIANT {i}" for i in self.invariants), *(f"PROPERTY {p}" for p in self.properties),
            *([f"VIEW {self.view}"] if self.view else []),
            *([f"ACTION_CONSTRAINT {self.action_constraint}"] if self.action_constraint else []), ""])


class Step(NamedTuple):
    action: str
    state: Mapping[str, Any]


@dataclass(frozen=True)
class Answer:
    verdict: str
    broken: str | None = None  # the property, if it is ``violated``
    why: str | None = None  # if it is ``inconclusive``
    trace: tuple[Step, ...] = ()
    counts: Mapping[str, Any] = field(default_factory=dict)
    out: str = ""  # all that TLC said. It has paths of the machine: only the manifest is for others
    manifest: Mapping[str, Any] = field(default_factory=dict)


# --- what TLC writes ------------------------------------------------------------------------------------------------------

TOKEN = re.compile(r'\s*(<<|>>|\|->|[\[\]{},]|"(?:[^"\\]|\\.)*"|-?\d+|TRUE\b|FALSE\b|[A-Za-z_]\w*)|\s*(\S)')


def value(text: str) -> Any:
    """A value as TLC writes it: FALSE, 0 and "" stay different. What is not known is an error, and never left out."""
    tokens = [found[1] or found[2] for found in TOKEN.finditer(text)][::-1]  # the second is what is no token: an error

    def take(*wanted: str) -> str:
        token = tokens.pop() if tokens else "the end"
        if wanted and token not in wanted:
            raise ValueError(f"{token} where {' or '.join(wanted)} was expected")
        return token

    def items(end: str, named: bool = False) -> Iterable[Any]:
        more = tokens[-1:] != [end] or take() != end
        while more:
            yield (take(), take("|->") and one()) if named else one()
            more = take(",", end) == ","

    def one() -> Any:
        token = take()
        if token in ("<<", "{", "["):
            return tuple(items(">>")) if token == "<<" else frozenset(items("}")) if token == "{" else dict(items("]", named=True))
        if token in ("TRUE", "FALSE"):
            return token == "TRUE"
        if token[0] == '"' and len(token) > 1:
            return re.sub(r"\\(.)", r"\1", token[1:-1])
        if re.fullmatch(r"-?\d+", token):
            return int(token)
        raise ValueError(f"{token} is no value that is known")
    whole = one()
    if tokens:
        raise ValueError(f"{tokens[-1]} after a whole value")
    return whole


def printed(out: str, tag: str) -> list[tuple[Any, ...]]:
    """What the model told by PrintT(ToString(<<tag, ...>>)), without the tag."""
    return [value(value(line))[1:] for line in out.splitlines() if line.startswith(f'"<<\\"{tag}\\"')]


def trace(out: str) -> tuple[Step, ...]:
    """The states of a counterexample, numbered from 1 with none left out; or the initial one, if it is what breaks."""
    first = re.search(r"^Error: Invariant \w+ is violated by the initial state:\n((?:.+\n)+)", out, re.M)
    if TEMPORAL in out and not re.search(r"^(?:State \d+: Stuttering|Back to state )", out, re.M):
        raise ValueError("it does not say how the sequence goes on for ever")
    blocks = [("1", "<Initial predicate>", first[1])] if first else re.findall(r"^State (\d+): (<.*>)\n((?:.+\n)+)", out, re.M)
    if not blocks or [int(n) for n, *_ in blocks] != list(range(1, len(blocks) + 1)):
        raise ValueError("there is none, or its states are not numbered from 1 on")
    steps = []
    for _, action, said in blocks:
        parts = re.split(r"^/\\ ", said, flags=re.M)
        pairs = [part.split(" = ", 1) for part in (parts[1:] if len(parts) > 1 else parts)]
        if len(names := [name.strip() for name, _ in pairs]) != len({*names}) or steps and {*names} != {*steps[0].state}:
            raise ValueError("its states do not have the same variables, each one once")
        steps.append(Step(action, {name.strip(): value(text) for name, text in pairs}))
    return tuple(steps)


# --- the verdict ----------------------------------------------------------------------------------------------------------

DONE = "Model checking completed. No error has been found."
TEMPORAL = "Temporal properties were violated."
DECIDES = re.compile(  # and the rest has what is of the machine
    r"TLC2 Version|Error:|Model checking|State \d+:|Back to state|/\\ |\s+\S|[\d,]+ states generated|The depth|Finished in")
COUNTS = re.compile(r"^([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue\.$", re.M)


def read(question: Question, out: str, code: int) -> Answer:
    """What ``out`` proves of what was asked (Q2B-07), with how TLC ended."""
    asked, counts = (*question.invariants, *question.properties), {}
    if found := COUNTS.findall(out):
        counts = dict(zip(("generated", "distinct", "queue"), (int(n.replace(",", "")) for n in found[-1])))
    if chance := re.findall(r"^  (calculated|based on)[^:]*:\s+val = (\S+)$", out, re.M):
        counts["collision"] = {{"calculated": "optimistic", "based on": "actual"}[how]: p for how, p in chance}

    def no(why: str) -> Answer:
        return Answer(INCONCLUSIVE, why=why, counts=counts, out=out)
    if not asked:
        return no("nothing was asked: there is no property")
    if question.properties and len(asked) != 1:
        return no("a property of progress is asked alone: TLC does not say which one was violated")
    if question.properties and (question.view or question.action_constraint):
        return no("a property of progress is asked of the whole graph: with a view or a constraint, what violates it may be cut off")
    if not re.search(r"^Finished in .*\n?\Z", out, re.M):
        return no(f"TLC did not get to its end (exit {code})")
    errors = re.findall(r"^Error: (.*)$", out, re.M)
    broken = re.match(r"Invariant (\w+) is violated(?:\.| by the initial state:)$", errors[0]) if errors else None
    if (broken or errors[:1] == [TEMPORAL]) and code:
        name = broken[1] if broken else asked[0]
        if broken and name not in question.invariants:
            return no(f"it is {name} that is violated, and it was not asked")
        if not broken and not question.properties:
            return no("a property of progress is violated, and none was asked")
        try:
            steps = trace(out)
        except (TypeError, ValueError) as exc:
            return no(f"{name} is violated, by a sequence that cannot be read: {exc}")
        return Answer(VIOLATED, broken=name, trace=steps, counts=counts, out=out)
    if errors:
        return no(" ".join(re.search(r"^Error: ((?:(?!Finished in|Error: ).+\n?)+)", out, re.M)[1].split()))
    if code or DONE not in out.splitlines():
        return no(f"TLC did not say that it is complete (exit {code})")
    if counts.get("queue") != 0:
        return no("there were states left to look at")
    if not counts["distinct"]:
        return no("there is no state: nothing was looked at")
    return Answer(APPROVED, counts=counts, out=out)


def unproven(answer: Answer, question: Question, controls: Iterable[Answer]) -> list[str]:
    """What cannot be taken for proven: all of it if it was not approved, and else what no control violated (Q2B-08)."""
    broken = {c.broken for c in controls if c.verdict == VIOLATED}
    return [name for name in (*question.invariants, *question.properties) if answer.verdict != APPROVED or name not in broken]


# --- one execution --------------------------------------------------------------------------------------------------------

def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def differs(manifest: Mapping[str, Any], question: Question) -> list[str]:
    """In what the manifest is of something else than this question, as its files are now."""
    now = {"question": question.name, "tool_sha256": SHA256, "config_sha256": digest(question.config.encode()),
           "modules": {m.name: digest(m.read_bytes()) for m in question.modules},
           "properties": [*question.invariants, *question.properties], "hypotheses": list(question.hypotheses)}
    return [key for key, was in now.items() if manifest.get(key) != was]


@cache
def told(*command: str) -> str | None:
    try:
        done = subprocess.run(command, cwd=Path(__file__).parent, capture_output=True, text=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if done.returncode else (done.stdout + done.stderr).strip()


def ask(question: Question, jar: Path, *, java: str = "java") -> Answer:
    """One execution, in a folder of its own, of copies: the digests are of what was run. Two at the same time in one
    ``java.io.tmpdir`` spoil each other, because TLC writes its standard modules there under a fixed name."""
    options = ["-XX:+UseParallelGC", f"-Xmx{HEAP}", "-cp", "tla2tools.jar", "tlc2.TLC", "-workers", "1", "-fp", "0",
               "-config", "run.cfg", question.modules[0].name]
    copies: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as folder:
        work, code, began = Path(folder).resolve(), None, monotonic()
        try:
            for name, content in [("tla2tools.jar", jar.read_bytes()), ("run.cfg", question.config.encode()),
                                  *((m.name, m.read_bytes()) for m in question.modules)]:
                (work / name).write_bytes(content)
                copies[name] = digest((work / name).read_bytes())
            if copies["tla2tools.jar"] != SHA256:
                raise ValueError(f"the .jar is not that of {VERSION}: it was not run")
            done = subprocess.run([java, f"-Djava.io.tmpdir={work}", *options], cwd=work, capture_output=True, text=True,
                                  timeout=question.seconds, env={k: v for k, v in os.environ.items() if k not in AMBIENT})
            code, answer = done.returncode, read(question, done.stdout, done.returncode)
        except subprocess.TimeoutExpired:
            answer = Answer(INCONCLUSIVE, why=f"more than {question.seconds} s")
        except OSError as exc:
            answer = Answer(INCONCLUSIVE, why=f"{Path(exc.filename or 'a file').name} is not there, or cannot be used")
        except ValueError as exc:
            answer = Answer(INCONCLUSIVE, why=str(exc))
        said = [line.replace(str(work), ".") for line in answer.out.splitlines() if DECIDES.match(line)]
    return Answer(**{**vars(answer), "manifest": {
        "question": question.name, "tool": f"TLC of tla2tools {VERSION}", "commit": told("git", "rev-parse", "HEAD"),
        "changed": told("git", "status", "--porcelain") != "",
        "java": re.sub(r'(?s).*?version "([^"]+)".*', r"\1", told(java, "-version") or "") or None,
        "tool_sha256": copies.get("tla2tools.jar"), "config": question.config, "config_sha256": copies.get("run.cfg"),
        "model": question.modules[0].name, "modules": {m.name: copies.get(m.name) for m in question.modules},
        "properties": [*question.invariants, *question.properties], "hypotheses": list(question.hypotheses),
        "limits": {"seconds": question.seconds, "heap": HEAP, "workers": 1},
        "command": ["java", "-Djava.io.tmpdir=.", *options], "exit": code, "seconds": round(monotonic() - began, 2),
        "counts": dict(answer.counts), "said": said, "verdict": answer.verdict, "broken": answer.broken,
        "why": answer.why and answer.why.replace(str(work), ".")}})


def keep(answer: Answer, folder: Path) -> Path:
    path = folder / (re.sub(r"\W+", "-", answer.manifest["question"]).strip("-") + ".json")
    path.write_text(json.dumps(answer.manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path
