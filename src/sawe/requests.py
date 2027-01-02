"""What is done of a request, once it is known who asks and that it may be answered (``sawe.capabilities``, ``sawe.mediation``).

The kernel has here how a profile leads to a domain, the durable journal, and what is the same in every domain. What a target means,
the observers and what a domain adds to a request come from the host: see ``sawe.composition``. Nobody asks here directly: there is
one command line, and it takes names with a version (SEP-0006, D-SEP6-05).
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import stat
from contextlib import closing
from functools import cached_property, partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Mapping

from . import planning
from .composition import Composition, Runtime
from .contracts import RULES, semantics
from .rules import RuleError
from .domain import Domain, load_domain
from .journal import VERSION, Journal, JournalReading
from .layout import ConfigLayout
from .profile import ProjectProfile


class Context:
    """One request, as what answers it sees it. Nothing is read or opened before it is asked for.

    ``args``: what was given, by its name, with ``profile``, ``config_dir`` and ``state_dir``."""

    def __init__(self, args: SimpleNamespace, composition: Composition):
        self.args, self.composition = args, composition
        self.layout = ConfigLayout(Path(args.config_dir).expanduser())
        self.journal_path = Path(args.state_dir).expanduser() / "journal.db"

    @cached_property
    def journal(self) -> Journal:
        return Journal(self.journal_path)

    @cached_property
    def _resolved(self) -> tuple[ProjectProfile, Domain, Runtime]:
        name = getattr(self.args, "profile", None)
        if not name:
            raise ValueError("give --profile NAME")
        return self.composition.resolve(self.layout.profile(name), self.layout.domains_dir)

    @property
    def profile(self) -> ProjectProfile:
        return self._resolved[0]

    @property
    def runtime(self) -> Runtime:
        """The domain of the profile. There is no other way to it, and no default."""
        return self._resolved[2]

    def ask(self, method: str, *given: Any, capability: str, journal: Journal | None = None, **parameters: Any) -> Any:
        """The answer of the domain of the profile to what every domain may have."""
        answer = getattr(self.runtime, method, None)
        if answer is None:
            raise ValueError(f"{self.runtime.domain} does not support {capability}")
        own = self.runtime.parameters(capability, vars(self.args)) if hasattr(self.runtime, "parameters") else {}
        return answer(self.journal if journal is None else journal, self.profile, *given, **parameters, **own)

    def shown(self, row: Mapping[str, Any]) -> Mapping[str, Any]:
        runtime = self.composition.of(row["domain"])
        return runtime.record(row) if hasattr(runtime, "record") else dict(row)


def domains(ctx: Context) -> Mapping[str, Any]:
    return {"domains": ctx.layout.list_domains()}


def domain(ctx: Context) -> Mapping[str, Any]:
    found = load_domain(ctx.layout.domain(ctx.args.name))
    return {"name": found.name, "version": found.version, "description": found.description, "capabilities": sorted(found.capabilities)}


def _described(composition: Composition, layout: ConfigLayout, name: str) -> tuple[ProjectProfile, Domain, Runtime | None]:
    """A profile that is only looked at, already resolved: its domain may be none of this composition."""
    return composition.describe(layout.profile(name), layout.domains_dir)


def profiles(ctx: Context) -> Mapping[str, Any]:
    return {"profiles": ctx.layout.list_profiles()}


def profile(ctx: Context) -> Mapping[str, Any]:
    found, of, _ = _described(ctx.composition, ctx.layout, ctx.args.name)
    return {"name": found.name, "domain": of.name, "config_keys": sorted(found.config)}


def next_of(ctx: Context) -> Mapping[str, Any]:
    result = ctx.ask("next", ctx.args.target, capability="workflow.next@1")
    return ctx.runtime.compact(result) if ctx.args.compact else result


def _planned(ctx: Context, capability: str, **more: Any) -> dict[str, Any]:
    """What the domain answers over a copy of the journal: nothing is created, written or executed."""
    limits = planning.Limits(ctx.args.max_depth, ctx.args.max_states)
    with closing(JournalReading(ctx.journal_path)) as journal:
        return {"base": None, **ctx.ask("plan", ctx.args.target, capability=capability, journal=journal, goal=ctx.args.goal,
                                        limits=limits, declared=ctx._resolved[1].capabilities, **more)}


def plan(ctx: Context) -> Mapping[str, Any]:
    """A plan in shadow mode."""
    result = _planned(ctx, "workflow.plan@1")
    if not ctx.args.pddl and isinstance(result.get("pddl"), Mapping):  # the digests always; the texts when asked
        result["pddl"] = {k: v for k, v in result["pddl"].items() if k.endswith("_sha256")}
    if not ctx.args.ir and isinstance(result.get("model"), Mapping):  # the model's digests always; its parts when asked
        result["model"] = {k: v for k, v in result["model"].items() if k not in ("domain", "problem")}
    return result


# What an answer of ``check`` has, always. ``base`` is null when nothing was read that a plan could start from.
CHECKED = ("shadow", "domain", "work_unit", "profile", "catalog", "goal", "base", "status", "steps", "reasons")


def check(ctx: Context) -> Mapping[str, Any]:
    """Whether the model admits, over what is there now, the steps that somebody proposes. It authorizes nothing."""
    given = {k: v for k in ("steps", "catalog", "based_on") if (v := getattr(ctx.args, k, None)) is not None}
    result = _planned(ctx, "workflow.plan.check@1", proposed=given)
    return {k: result[k] for k in CHECKED}


def operation(ctx: Context) -> Mapping[str, Any]:
    record = ctx.journal.get(ctx.args.operation) or ctx.journal.by_dispatch(ctx.args.operation)
    if record is None:
        raise ValueError(f"unknown operation: {ctx.args.operation}")
    expectation = json.loads(record["expectation"] or "null")
    return {**ctx.shown(record), **({"judged_by": semantics(expectation)} if expectation else {}), "expectation": expectation,
            "observation": json.loads(record["observation"] or "null"),
            "events": ctx.journal.events(record["operation_id"])}


def status(ctx: Context) -> Mapping[str, Any]:
    """What the journal says. No executor is asked who is running."""
    return {"journal": ctx.journal.summary(), "pending": [ctx.shown(r) for r in ctx.journal.pending()]}


def _astray(path: Path) -> Path | None:
    """Of a file that is not found, the link that keeps it from being made there: a folder on the way to it that is a link to nothing,
    or itself, when the folder where it leads is not there either."""
    if path.is_symlink():
        return None if os.path.isdir(os.path.dirname(os.path.realpath(path))) else path
    there = next(folder for folder in path.absolute().parents if os.path.lexists(folder))
    return None if there.exists() else there


def _journal(path: Path) -> dict[str, Any]:
    """``present``: whether there is a file, without opening it. It is left out when that cannot be known, which is not that there is none."""
    found: dict[str, Any] = {"check": "journal", "ok": True, "path": str(path)}
    try:
        found["present"] = stat.S_ISREG(os.stat(path).st_mode)
    except FileNotFoundError:
        if (link := _astray(path)) is not None:
            return {**found, "ok": False, "present": False, "detail": f"{link} is a link to something that is not there"}
        return {**found, "present": False}  # a new installation has none, and that is not wrong
    except NotADirectoryError as exc:  # there is none, and none can be made there
        return {**found, "ok": False, "present": False, "detail": str(exc)}
    except OSError as exc:
        return {**found, "ok": False, "detail": str(exc)}
    if not found["present"]:
        return {**found, "ok": False, "detail": "what is there is not a regular file"}
    try:
        return found if Journal.compatible(path) is not False else {**found, "ok": False, "detail": f"this SAWE needs format {VERSION}"}
    except (OSError, sqlite3.Error) as exc:  # it is there, and it cannot be read
        return {**found, "ok": False, "detail": str(exc)}


def installation(composition: Composition, layout: ConfigLayout, journal_path: Path) -> list[dict[str, Any]]:
    """Whether what is configured can be read, and why not. It asks no other program and reads nothing that was recorded."""
    checks: list[dict[str, Any]] = [{"check": "config-dir", "ok": layout.root.is_dir(), "path": str(layout.root)}]

    def looked(name: str, look: Callable[[], Mapping[str, Any]]) -> None:
        try:
            checks.append({"check": name, "ok": True, **look()})
        except (ValueError, OSError, RuleError) as exc:
            checks.append({"check": name, "ok": False, "detail": str(exc)})
        except Exception as exc:  # what a runtime did not foresee in a file is wrong in that file, and the others are still told
            checks.append({"check": name, "ok": False, "detail": f"it has not the form that is expected ({type(exc).__name__}: {exc})"})

    def of_profile(name: str) -> Mapping[str, Any]:
        profile, _, runtime = _described(composition, layout, name)
        if hasattr(runtime, "check_profile"):
            runtime.check_profile(profile)  # what every request would refuse, without its reason
        return {"runtime": runtime and runtime.domain}

    def of_domain(name: str) -> Mapping[str, Any]:
        load_domain(layout.domain(name))
        return {}
    for name in layout.list_domains():
        looked(f"domain:{name}", partial(of_domain, name))
    for name in layout.list_profiles():
        looked(f"profile:{name}", partial(of_profile, name))
    looked("rules", lambda: {"versions": RULES.conclude((), ()).trace["rules"]})
    checks.append({"check": "opa", "ok": shutil.which("opa") is not None})
    checks.append(_journal(journal_path))
    return checks


def doctor(ctx: Context) -> Mapping[str, Any]:
    checks = installation(ctx.composition, ctx.layout, ctx.journal_path)
    asking, of_asking = None, None
    if ctx.args.profile:
        try:
            asking, _, of_asking = _described(ctx.composition, ctx.layout, ctx.args.profile)
        except Exception:  # what cannot be read is told by ``installation``, as one check of its own
            asking = None
    for runtime in ctx.composition.runtimes:
        if hasattr(runtime, "doctor"):
            checks.extend(runtime.doctor(ctx.layout))
        if asking is not None and runtime is of_asking and hasattr(runtime, "doctor_profile"):  # only the runtime of its domain
            try:
                checks.extend(runtime.doctor_profile(ctx.layout, asking))
            except (ValueError, OSError):  # what is wrong in the profile is told by ``installation``
                pass
    return {"checks": checks}


def as_json(result: Any) -> str:
    """The answer as JSON that anybody can read, also if something recorded is not: that is told as it can be."""
    try:
        text = json.dumps(result, ensure_ascii=False, allow_nan=False)
        text.encode()
        return text
    except ValueError:  # a number that is none, or half of a character
        return json.dumps(json.loads(json.dumps(result), parse_constant=str))
