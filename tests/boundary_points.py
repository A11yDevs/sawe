"""Q3-A (SEP-0003): each place where the real code asks something of somebody else, counted, so that a test may do something
in every one of them.

A **point** is a question to whoever is outside: Orca, GitHub, an agent, the ACP validator, the credential, the connection, or
the file of the journal. Time goes by only in one, and only in one may something fail. ``Points`` wraps those transports and
runs what it is given; the test runs it once, sees the points there were, and runs it again for each: a new question in the
code is a new case, that nobody writes. What is asked within a question is of the same one.

The three that dispatch and publish are here too. None of them reaches Orca, GitHub, a credential or the real time."""
from __future__ import annotations

import inspect
import itertools
import json
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple

from orca_fixtures import Knows, of_run
from sawe import Action, coordination
from sawe.engine import Engine
from sawe.journal import Journal, JournalError
from sawe_orca import adapter, review_transport
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.permissions import OPENCODE
from sawe_orca.publishing import CAPABILITY
from sawe_orca.runtime import OrcaRuntime, ValidatorUnavailable
from sawe_orca.transcript import RuntimeEvidenceError
from test_acquisition import hall_profile
from test_before_dispatch import Early
from test_managed import MODEL, TARGET
from test_orca import clients
from test_review_pilot import TOKEN, Line, Says, calls
from test_review_receipt import Press, written

# What each failure says: something that looks like a credential, which another rule takes out wherever a text is shown, and a
# word like any other, which only not being written keeps out of the journal.
SECRET, MARK = "never-a-real-credential", "zebra"
SAYS = f"Bearer {SECRET}, {MARK}"
FAILS: Mapping[str, type[Exception]] = {
    "orca": OrcaError, "github": GitHubError, "agent": RuntimeEvidenceError, "validator": ValidatorUnavailable,
    "journal": sqlite3.OperationalError, "connect": OSError, "credential": KeyError, "encoding": ValueError,
    "send": ConnectionResetError}


class Point(NamedTuple):
    of: str  # who is asked: a key of ``FAILS``
    what: str = ""  # the command of Orca or of ``gh``, or the method of the journal that opens its file


class Points:
    """The questions of one run, in ``asked``. The authorization, until ``limit``, expires as question ``late`` ends; question
    ``fails`` is not answered, and says ``SAYS``."""

    def __init__(self, patch, late: int | None = None, fails: int | None = None):
        self.asked: list[Point] = []
        self._late, self._fails, self._within, now = late, fails, False, time.time()
        self.limit = datetime.fromtimestamp(now + 3600, timezone.utc).isoformat()
        patch.setattr(time, "time", lambda: now + (7200 if self.expired else 0))

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(time.time(), tz)
        patch.setattr(adapter, "datetime", Clock)
        patch.setattr(time, "sleep", lambda _: None)  # whoever tries again does not wait for it
        patch.setattr(Journal, "_connect", self.of("journal", Journal._connect, lambda *_: _opener()))

    @property
    def expired(self) -> bool:
        return self._late is not None and len(self.asked) > self._late

    def of(self, name: str, call: Callable[..., Any], what: Callable[..., str] = lambda *_: "") -> Callable[..., Any]:
        """``call``, as a question to ``name``. ``what`` says which, of what it is asked with."""
        def asks(*args, **kwargs):
            if self._within:
                return call(*args, **kwargs)
            point, self._within = Point(name, what(*args)), True
            try:
                if len(self.asked) == self._fails:
                    raise FAILS[name](SAYS)
                return call(*args, **kwargs)
            finally:
                self._within = False
                self.asked.append(point)
        return asks

    def orca(self, runner):
        return self.of("orca", runner, lambda args: " ".join(args[1:3]))

    def github(self, runner):
        """A list of GraphQL has its own name: which one could not be read is not the same."""
        return self.of("github", runner, lambda args: " ".join(
            [*args[1:3], *(kind for kind in ("comments", "reviews") if args[2] == "graphql" and any(f" {kind}(" in arg for arg in args))]))


def _opener() -> str:
    """The method of the journal that opens the file: whoever called ``_connect``, itself or through ``transaction``."""
    frame = inspect.currentframe()
    while frame.f_code.co_name != "asks":
        frame = frame.f_back
    frame = frame.f_back
    while frame.f_code.co_name in ("transaction", "__enter__"):
        frame = frame.f_back
    return frame.f_code.co_name


class Ran(NamedTuple):
    """What one run did, and what it left."""
    asked: list[Point]
    acted: list[bool]  # each start, or each request that was sent: whether the authorization had expired by then
    left: Any  # of a dispatch, (state, attempts); of a publication, the end of each call
    told: str  # all that whoever asked for it is answered


def written_in(journal: Path) -> bytes:
    """Every byte of the journal, with what is still in its ``-wal``."""
    return b"".join(f.read_bytes() for f in sorted(journal.parent.glob(journal.name + "*")))


def _operation(journal: Journal) -> tuple[str | None, int]:
    rows = journal.every()
    return (rows[-1]["state"], len(journal.attempts(rows[-1]["operation_id"]))) if rows else (None, 0)


class Plain:
    """The dispatch without a purpose: ``OrcaDomain.execute``."""

    kinds = {"orca", "github", "agent", "journal"}

    def __init__(self, path: Path, cfg: Mapping[str, Any]):
        self.path, self.cfg, self._number = path, cfg, itertools.count()

    def fresh(self) -> Path:
        """The journal of a dispatch that nobody asked for before."""
        return self.path / f"{next(self._number)}.db"

    def run(self, monkeypatch, journal: Path, **when) -> Ran:
        with monkeypatch.context() as patch:
            own = Journal(journal)
            points, acted = Points(patch, **when), []
            cfg = {**self.cfg, "agent": OPENCODE, "expires_at": points.limit}
            orca, github = clients(cfg)
            others = orca.runner

            def runner(args):
                if args[2] == "worker-start":
                    acted.append(points.expired)
                return of_run(args, tasks=[cfg["task_id"]]) if args[2] in ("run-current", "task-list") else others(args)
            orca.runner, github.runner = points.orca(runner), points.github(github.runner)
            reader = Knows(cfg["model"])
            reader.models = points.of("agent", reader.models)
            domain = adapter.OrcaDomain(cfg, own, orca, github, model_readers={OPENCODE: reader})
            try:
                told = domain.execute(Action("dispatch_developer", domain.target))
            except (JournalError, coordination.NotStarted, *FAILS.values()) as exc:
                told = f"{type(exc).__name__}: {exc}"
        return Ran(points.asked, acted, _operation(Journal(journal)), f"{told} {domain.notes}")


class Purposed:
    """The dispatch of a review, by the command of the host, with its policy and an authorization of its own."""

    kinds = Plain.kinds

    def __init__(self, path: Path, capsys):
        self.path, self.capsys, self._number = path, capsys, itertools.count()

    def fresh(self) -> Path:
        path = self.path / str(next(self._number))
        path.mkdir()
        self.yard = Early(path, self.capsys)
        self.yard.listed = MODEL
        return path / "state/journal.db"

    def run(self, monkeypatch, journal: Path, **when) -> Ran:
        yard = self.yard
        with monkeypatch.context() as patch:
            points, acted, orca, authorize = Points(patch, **when), [], yard.orca, yard.authorize

            def runner(args):
                if args[1:3] == ["orchestration", "worker-start"]:
                    acted.append(points.expired)
                return orca(args)
            for name, asked in {"orca": points.orca(runner), "gh": points.github(yard.gh), "models": points.of("agent", yard.models),
                                "validate": points.of("validator", yard.validate),
                                "authorize": lambda **how: authorize(**how, expires_at=points.limit)}.items():
                patch.setattr(yard, name, asked, raising=False)
            _, told = yard.live()
        return Ran(points.asked, acted, _operation(Journal(journal)), json.dumps(told))


class Publication:
    """The publication of a review: ``Publishing``, over the real transport, to a GitHub that is simulated. ``lost``: the
    request is sent, and its answer does not come. The policy allows whatever it is told: what refuses is ``Publishing``."""

    kinds = {"orca", "github", "validator", "journal", "connect", "credential", "encoding", "send"}

    def __init__(self, press: Press, lost: bool = False):
        self.press, self.lost = press, lost
        self.dispatch, body = press.starts(), written()
        self.action = Action(CAPABILITY, TARGET, {"operation": press.operation(self.dispatch)["operation_id"], "body": body})
        self.authorization, self.profile = press.authorization(self.dispatch, body), hall_profile(press)
        self._state, self.kept = press.path / "state", press.path / "kept"
        shutil.copytree(self._state, self.kept)

    def fresh(self) -> Path:
        shutil.rmtree(self._state)
        shutil.copytree(self.kept, self._state)
        self.press.posted.clear()
        self.press.pull.reviews.clear()
        return self._state / "journal.db"

    def run(self, monkeypatch, journal: Path, **when) -> Ran:
        press, line = self.press, Line(self.press)
        with monkeypatch.context() as patch:
            points, acted, dumps = Points(patch, **when), [], json.dumps

            def send(*request, ready):
                acted.append(points.expired)
                answer = Line.send(line, *request, ready=ready)
                if self.lost:
                    raise ConnectionResetError(SAYS)
                return answer

            def encodes(value, *args, **kwargs):  # the last thing that is done before the request
                request = isinstance(value, dict) and set(value) == {"commit_id", "event", "body"}
                return (points.of("encoding", dumps) if request else dumps)(value, *args, **kwargs)
            line.send, line.connect = points.of("send", send), points.of("connect", line.connect)
            runtime = OrcaRuntime(orca=Orca(runner=points.orca(press.orca)), github=GitHub(runner=points.github(press.gh)), runtimes={},
                                  validator=points.of("validator", press.validate),
                                  publisher=line.publisher(points.of("credential", lambda: TOKEN)))
            capability = runtime.capability("github", CAPABILITY, {}, profile=self.profile, parameters={}, journal=Journal(journal),
                                            authorization={**self.authorization, "expires_at": points.limit})
            patch.setattr(review_transport.json, "dumps", encodes)
            try:
                told = dumps(Engine(Says(True), {CAPABILITY: capability}).run(self.action, execute=True))
            except (JournalError, *FAILS.values()) as exc:
                told = f"{type(exc).__name__}: {exc}"
        assert line.all_closed()
        return Ran(points.asked, acted, [end_of(call) for call in calls(press, self.dispatch)], told)


def end_of(call: Mapping[str, Any]) -> str:
    return call["unsent"] or ("answered" if call["answer"] else "doubt" if call["doubts"] else "open")
