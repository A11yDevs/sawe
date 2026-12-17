"""Declarative rules, run by CLIPS: facts in, conclusions out, and nothing in between.

A module of rules is code of a package, like any other of its files: it is named in the
source, never by a configuration, a journal or something that was read. What is read
enters as typed facts, which are data for CLIPS too: no text is ever parsed as a rule.

Each run has an environment of its own, so nothing of one evaluation reaches another. It
goes on until no rule has anything to add. One that cannot get there (a wrong fact, an
error inside a rule, a limit) concludes nothing: CLIPS stops at an error without saying so,
and what it had concluded until then would look like an answer. The time is looked at between
steps, so one of them may take longer than there was, but no answer comes out after it.

A text is a STRING, and ``None`` is the symbol ``nil``: not known.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import clips

FACTS, FIRINGS, SECONDS = 50_000, 200_000, 20.0
_SLICE = 1_000  # activations between two looks at the clock
_SYMBOLS = {"TRUE": True, "FALSE": False, "nil": None}

Fact = tuple[str, Mapping[str, Any]]


class RuleError(RuntimeError):
    """The rules did not get to an answer. It says nothing of what was asked."""


@dataclass(frozen=True)
class Module:
    """One file of rules. ``version`` is that of what they mean, and changes with it."""
    name: str
    version: int
    file: Path


@dataclass(frozen=True)
class Conclusions:
    """What the rules concluded, in an order that depends on nothing else, and from what."""
    found: Mapping[str, Sequence[Mapping[str, Any]]]
    trace: Mapping[str, Any]

    def __getitem__(self, template: str) -> Sequence[Mapping[str, Any]]:
        return self.found[template]


class _Told(clips.Router):
    """What CLIPS writes of an error, which is all it does to tell of one. Nothing reaches the terminal."""

    def __init__(self) -> None:
        super().__init__("sawe", 100)
        self.text = ""

    def query(self, name: str) -> bool:
        return name in ("stdout", "stderr", "stdwrn")

    def write(self, name: str, message: str) -> None:
        self.text += message if name != "stdout" else ""  # there it says that a slice of activations is over


class Rules:
    """A fixed set of modules, loaded in this order."""

    def __init__(self, *modules: Module):
        self.modules = modules
        self.versions = {m.name: m.version for m in modules}
        if len(self.versions) != len(modules):
            raise ValueError("two modules of rules with the same name")

    def conclude(self, facts: Iterable[Fact], wanted: Sequence[str], *, limit: int = FIRINGS,
                 seconds: float = SECONDS) -> Conclusions:
        """Everything of the ``wanted`` templates that follows from ``facts``, or ``RuleError``.

        Each file is read once. CLIPS only loads from a path, so it is given a private copy of
        what was read: the digest is of the very rules that gave the answer, whatever happens to
        the files meanwhile.
        """
        given, private = _canonical(facts), ""
        told, until = _Told(), time.monotonic() + seconds

        def in_time() -> None:
            if time.monotonic() > until:
                raise RuleError(f"not done in {seconds:g} seconds")
        try:
            environment = clips.Environment()
            environment.add_router(told)
            texts = [module.file.read_bytes() for module in self.modules]
            with tempfile.TemporaryDirectory(prefix="sawe-rules-") as private:
                for n, text in enumerate(texts):
                    copy = Path(private, f"{n}-{self.modules[n].file.name}")
                    copy.write_bytes(text)
                    environment.load(str(copy))
                    in_time()
            environment.reset()
            templates = {t.name: t for t in environment.templates()}
            for _, name, slots in given:
                templates[name].assert_fact(**slots)
                in_time()
            fired = 0
            while ran := environment.run(min(_SLICE, limit - fired)):
                fired += ran
                if told.text or fired >= limit:
                    break
                in_time()
            if told.text or any(True for _ in environment.activations()):
                raise RuleError(f"stopped after {fired} rules: {' '.join(told.text.split()) or 'limit reached'}")
            found = {}
            for name in wanted:
                found[name] = _ordered({s.name: _plain(fact[s.name]) for s in templates[name].slots}
                                       for fact in templates[name].facts())
                in_time()
        except RuleError:
            raise
        except (clips.CLIPSError, KeyError, TypeError, ValueError, IndexError, OverflowError, OSError) as exc:
            why = f"{type(exc).__name__}: {exc} {told.text}"
            if private:  # it is another one each time, and what is told of one same error is not
                why = why.replace(f"{private}{os.sep}", "")
            raise RuleError(" ".join(why.split())) from exc
        trace = {"rules": dict(self.versions), "digest": sha256(b"\0".join(texts)).hexdigest(), "facts": sha256(
            "\n".join(text for text, _, _ in given).encode()).hexdigest()}
        in_time()
        return Conclusions(found, trace)


def _canonical(facts: Iterable[Fact]) -> list[tuple[str, str, Mapping[str, Any]]]:
    """Each fact once, in one order, with nothing that CLIPS would cut or change."""
    found = {}
    for name, slots in facts:
        for value in slots.values():
            for one in value if isinstance(value, (list, tuple)) else (value,):
                if not (one is None or type(one) in (bool, str) or type(one) is int and abs(one) < 2 ** 63
                        or type(one) is float and math.isfinite(one)):
                    raise RuleError(f"{name}: {type(one).__name__} is not a value of a fact")
                if isinstance(one, str) and ("\0" in one or any("\ud800" <= c <= "\udfff" for c in one)):
                    raise RuleError(f"{name}: a text that cannot be told whole")
        found[json.dumps([name, slots], sort_keys=True, ensure_ascii=False)] = (name, slots)
        if len(found) > FACTS:
            raise RuleError(f"more than {FACTS} facts")
    return [(text, *found[text]) for text in sorted(found)]


def _plain(value: Any) -> Any:
    if isinstance(value, clips.Symbol):
        return _SYMBOLS.get(value, str(value))
    return tuple(map(_plain, value)) if isinstance(value, tuple) else value


def _ordered(found: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(found, key=lambda slots: json.dumps(slots, sort_keys=True, ensure_ascii=False))
