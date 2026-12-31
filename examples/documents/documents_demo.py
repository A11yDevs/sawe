"""A second domain on the same kernel: local documents, no software development.

    source -> extract -> validate -> correct -> validate -> (human) -> export

It is small and deterministic on purpose. Only what documents mean is here:
which revisions matter, what each activity must produce and what a human has to
see before an export. Reservation, attempts, uncertainty, the assessment of
results, transitions, policy and authorization are the kernel's.

Try it on a copy, because it writes next to the source:

    cp -r examples/documents /tmp/documents && cd /tmp/documents
    python documents_demo.py --config-dir . --state-dir state next report --profile documents
    python documents_demo.py --config-dir . --state-dir state context report --profile documents
    python documents_demo.py --config-dir . document inspect report --profile documents
"""
from __future__ import annotations

import hashlib
import json
from contextlib import closing
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from sawe import context as contexts
from sawe import supersession
from sawe.authorization import AuthorizationError, check_binding, parameters_digest, valid_at
from sawe.effective import check_configuration
from sawe.cli import main
from sawe.contracts import SHOWN, WITNESSES, bind, definition_unsupported, requirements, witnesses
from sawe.contracts import evaluate as judge
from sawe.coordination import OUTCOME, PLAN, NotStarted, attempt, held, holding, operation_key, pending_facts, released, submit
from sawe.engine import Action, Capability
from sawe.journal import ACTIVE, Journal, JournalError, JournalReading, RecordedOtherwise, StaleError
from sawe import planning, planning_basis, planning_binding, stateful_observation
from sawe.machine import ADMITTED, Machine
from sawe.managed import CONDITIONAL, SATISFIED, UNKNOWN, assess, comply, next_state, unaccepted
from sawe.mediation import Prepared
from sawe.rules import Module, Rules
from sawe.snapshot import matches
from sawe.transitions import evaluate, propose
from sawe.work_unit import ResourceRef, WorkUnit

DOMAIN, EXECUTOR, NAMESPACE = "documents-demo", "local-demo", "demo-library"
GOAL = "accessible_export"
# Capability: (artifact it has to produce, effect that proves).
PRODUCES = {"extract_structure": ("structure", "structure_available"), "validate_structure": ("validation", "validated"),
            "correct_structure": ("structure", "findings_corrected"), "export_document": ("export", "exported")}
# An export has a versioned contract; the other capabilities are judged by their one effect, as before.
# ``written``: this execution wrote the artifact. ``faithful``: it says what the structure of that revision says.
EFFECTS = {"written": {1: {"artifact": ("export",)}}, "faithful": {1: {"artifact": ("export",)}}}
CONTRACTS = {"export_document": {"id": "documents.export", "version": 1, "requires": {"all_of": [
    {"effect": "written", "version": 1, "with": {"artifact": "export"}},
    {"effect": "faithful", "version": 1, "with": {"artifact": "export"}}]}}}
# What each of them asks of the artifact that is there.
RULES = Rules(WITNESSES, Module("documents.effects", 2, Path(__file__).parent / "rules" / "documents.clp"))
# What the contracts that do not say their rules were made with. It is history: there, what was found at the path of the
# artifact when the execution ended counted as made by it. Nothing tells it apart now, so those are not judged any more.
BASELINE = {"sawe.witnesses": 1, "documents.effects": 1}
TRANSITIONS = (
    {"name": "extract", "capability": "extract_structure",
     "requires": {"source_available": True, "structure_available": False}},
    {"name": "validate", "capability": "validate_structure", "requires": {"structure_available": True, "validated": False}},
    {"name": "correct", "capability": "correct_structure", "requires": {"validated": True, "findings_open": True}},
    {"name": "decide_export", "capability": "export_document", "human_only": True, "requires": {"exported": False}},
)
# Which open operations are told to be tracked, in the answer of a guided step.
FOLLOW = Machine.load(Path(__file__).parent / "machines" / "follow.jsonc")
# Whether what an execution did may be recorded when it is asked for by name. It looks at the document, and ``step`` does not ask it.
TRACK = Machine.load(Path(__file__).parent / "machines" / "track.jsonc")
# The version of each tool, for ``plan --bindings`` (S-2b). The observer of its executions says its own (``binding``).
IMPLEMENTATIONS = {("local", name): f"documents.{name}@1" for name in PRODUCES}
# What a human has to see proven before deciding on an export.
HUMAN = {"validated": True, "findings_open": False}
# Planning in shadow mode (F06), for the profiles that opt in to it with ``"planning": "documents.planning@1"``.
# Only what is known before anything runs is expected: a new structure makes any validation and export of the
# old one say nothing of it, and what a validation finds is not known until it is read.
PLANNING = {
    "schema_version": 1, "id": "documents.planning", "version": 1, "default_goal": GOAL,
    "goals": {GOAL: {"export_proven": True}, "validated": {"validated": True}},
    "actions": [
        {"transition": "extract", "effects": {"structure_available": True, "validated": False, "findings_open": None,
                                              "exported": False, "export_proven": False}},
        {"transition": "validate", "effects": {"validated": True, "findings_open": None}},
        {"transition": "correct", "effects": {"structure_available": True, "validated": False, "findings_open": None,
                                              "exported": False, "export_proven": False}},
        {"transition": "decide_export", "contract": "documents.export@1",
         "effects": {"exported": True, "export_proven": True}},
    ]}
CHECKS = ("executor", "authorization")
# The ones a profile may say that a substitute resolves (``resolved_by_substitute``). A grant is of the execution it was given to.
RESOLVABLE = ("executor",)


# --- deterministic tools: each one writes an artifact, says in it who made it, and answers with the receipt ---

def _write(folder: Path, name: str, producer: str, **content: Any) -> dict[str, str]:
    """The receipt is of the bytes it writes itself, never of what is at the path, where others write too."""
    told = json.dumps({"producer": producer, **content}, sort_keys=True).encode()
    (folder / f"{name}.json").write_bytes(told)
    return _receipt(name, producer, hashlib.sha256(told).hexdigest())


def _receipt(artifact: str, producer: str, revision: str | None) -> dict[str, Any]:
    return {"artifact": artifact, "producer": producer, "revision": revision}


def extract(folder: Path, producer: str) -> dict[str, str]:
    lines = (folder / "source.txt").read_text().splitlines()
    return _write(folder, "structure", producer, of={"source": _revision(folder / "source.txt")}, blocks=[
        {"type": "heading", "text": line[2:]} if line.startswith("# ") else
        {"type": "image", "alt": line[2:line.index("]")]} if line.startswith("![") else
        {"type": "text", "text": line} for line in lines])


def validate(folder: Path, producer: str) -> dict[str, str]:
    structure = json.loads((folder / "structure.json").read_text())
    return _write(folder, "validation", producer, of=_revisions(folder), findings=[
        {"id": f"F{n}", "block": n, "problem": "image without description"}
        for n, block in enumerate(structure["blocks"]) if block["type"] == "image" and not block["alt"]])


def correct(folder: Path, producer: str) -> dict[str, str]:
    structure = json.loads((folder / "structure.json").read_text())
    findings = json.loads((folder / "validation.json").read_text())["findings"]
    for finding in findings:
        structure["blocks"][finding["block"]]["alt"] = "Chart of results by region"
    return _write(folder, "structure", producer, of=structure["of"], blocks=structure["blocks"],
                  corrects=[finding["id"] for finding in findings])


def rendered(structure: Mapping[str, Any]) -> str:
    return "\n".join(f"[{b['alt']}]" if b["type"] == "image" else b["text"] for b in structure["blocks"])


def export(folder: Path, producer: str) -> dict[str, str]:
    text = rendered(json.loads((folder / "structure.json").read_text()))
    return _write(folder, "export", producer, of=_revisions(folder), text=text, sha256=_digest(text))


# One that answers with no receipt of its own may have done its work, but proves nothing of an export.
Tool = Callable[[Path, str], Mapping[str, Any] | None]
TOOLS: Mapping[str, Tool] = {
    "extract_structure": extract, "validate_structure": validate,
    "correct_structure": correct, "export_document": export}


# --- observation: absent is False, unreadable is None ---

def _revision(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _revisions(folder: Path) -> dict[str, str | None]:
    return {"source": _revision(folder / "source.txt"), "structure": _revision(folder / "structure.json")}


Reading = tuple[bool | None, dict[str, Any], str | None]


def _artifact(folder: Path, name: str) -> Reading:
    """One of the three artifacts of a document."""
    there, content, revision = _read(folder / f"{name}.json", lambda told: _formed(name, told))
    if "of" in content:
        # Additional metadata can travel in the file. Only revision fields are bindings.
        content["of"] = {key: value for key, value in content["of"].items() if key in ("source", "structure")}
    return there, content, revision


def _execution(folder: Path, execution: str) -> Reading:
    """The record that the executor keeps of one execution, whatever its name is: also if it is that of an artifact."""
    return _read(folder / "executions" / f"{execution}.json", lambda told: _logs(execution, told))


def _read(path: Path, good: Callable[[Any], bool]) -> Reading:
    """(whether it is there, its content, its revision): all of one reading. Something of another form cannot be read."""
    try:
        told = path.read_bytes()
    except FileNotFoundError:
        return False, {}, None
    except OSError:
        return None, {}, None
    revision = hashlib.sha256(told).hexdigest()
    try:
        content = json.loads(told)
        json.dumps(content, ensure_ascii=False).encode()  # JSON can spell a text that is none: nobody could write it again
    except (ValueError, RecursionError):
        return None, {}, revision
    return (True, content, revision) if good(content) else (None, {}, revision)


def _texts(value: Any, *names: str) -> bool:
    return isinstance(value, dict) and all(isinstance(value.get(n), str | None) for n in names)


def _logs(execution: str, content: Any) -> bool:
    """Whether the record of an execution is of that one, and has what whoever reads it counts on."""
    return (isinstance(content, dict) and content.get("execution") == execution
            and content.get("outcome") in (None, "succeeded", "failed")
            and _texts(content.get("wrote", {}), "artifact", "producer", "revision"))


def _formed(name: str, content: Any) -> bool:
    """Whether an artifact has what whoever reads it counts on."""
    def each(value: Any, good: Callable[[Any], bool]) -> bool:
        return isinstance(value, list) and all(map(good, value))
    if not isinstance(content, dict):
        return False
    return _texts(content, "producer") and _texts(content.get("of", {}), "source", "structure") and (
        name != "structure" or each(content.get("blocks"), lambda b: isinstance(b, dict) and isinstance(b.get("type"), str) and (
            isinstance(b.get("alt" if b["type"] == "image" else "text"), str)))) and (
        name != "validation" or each(content.get("findings"), lambda f: isinstance(f, dict) and all(
            isinstance(f.get(n), str) for n in ("id", "problem"))))


def _own(wrote: Any, artifact: str, attempt_id: str) -> bool:
    """Whether a tool answered with the receipt of this artifact, written by this attempt."""
    revision = wrote.get("revision") if isinstance(wrote, dict) else None
    return isinstance(revision, str) and bool(revision) and wrote == _receipt(artifact, attempt_id, revision)


def _stands(folder: Path, artifact: str, execution: str, left: Any,
            recorded: Callable[[Path, str], Reading] = _execution) -> bool | None:
    """Whether what an execution made is there as it ``left`` it, or was followed by what another execution made. None: it is not known.

    Another one made it if its own record (``recorded``) has the receipt of this very content. It may be of nobody that SAWE knows."""
    there, content, revision = _artifact(folder, artifact)
    if not there:
        return there
    by = content.get("producer")
    if by == execution:
        return revision in left
    if not by or "\0" in by or Path(by).name != by or by.startswith("."):
        return False
    there, log, _ = recorded(folder, by)
    if not there:
        return there
    if "wrote" not in log:  # it failed, or it did not tell what it wrote: it may not have ended yet
        return False if log.get("outcome") == "failed" else None
    return log["wrote"] == _receipt(artifact, by, revision)


def _seen(folder: Path) -> tuple[dict[str, str | None], dict[str, tuple[bool | None, dict[str, Any], str | None]]]:
    """(the revisions there are, every artifact): each file is read once, so nothing is of two versions of it."""
    artifacts = {name: _artifact(folder, name) for name in ("structure", "validation", "export")}
    return {"source": _revision(folder / "source.txt"), "structure": artifacts["structure"][2]}, artifacts


def _whole(exported: Mapping[str, Any]) -> bool:
    text = exported.get("text")
    return isinstance(text, str) and exported.get("sha256") == _digest(text)


def document_facts(folder: Path) -> dict[str, bool | None]:
    now, artifacts = _seen(folder)
    source = folder / "source.txt"
    (structured, structure, _), (reported, validation, _), (written, exported, _) = (
        artifacts[name] for name in ("structure", "validation", "export"))
    if structured:  # of another source, it is not the structure of this document
        structured = matches(structure.get("of") or {}, {"source": now["source"]})
    if reported:
        # A report on another revision says nothing of this one, nor does a tool about its own work.
        reported = False if validation.get("producer") == structure.get("producer") else matches(
            validation.get("of") or {}, now)
    if written:
        written = matches(exported.get("of") or {}, now)
        if written:  # it is of these revisions: it also has to be whole, and to say what they say
            written = _whole(exported) and (rendered(structure) == exported["text"] if artifacts["structure"][0] else None)
    return {"source_available": now["source"] is not None if source.exists() else False if folder.is_dir() else None,
            "structure_available": structured, "validated": reported,
            "findings_open": bool(validation.get("findings")) if reported else None, "exported": written}


def look(folder: Path, binding: Mapping[str, Any], leaf: Mapping[str, Any], log: Mapping[str, Any], traces: list | None = None,
         seen: tuple | None = None):
    """The artifact itself is the evidence: what it is, what it was made from and what the executor logged are the facts.

    ``seen``: what was read of the folder, the same for every effect.
    """
    artifact, (now, artifacts) = leaf["with"]["artifact"], seen or _seen(folder)
    there, content, revision = artifacts[artifact]
    of, text = content.get("of") or {}, content.get("text")
    # Only against the structure it was made from: another one would say nothing of it.
    told, structure, _ = artifacts["structure"]
    same = told and of.get("structure") == now["structure"]
    concluded = RULES.conclude([
        ("wanted", {"requirement": leaf["id"], "effect": leaf["effect"], "artifact": artifact}),
        *(("revisions", {"when": when, **{k: some.get(k) for k in ("source", "structure")}}) for when, some in (
            ("start", binding["snapshot"]), ("now", now))),
        ("artifact", {"name": artifact, "there": there if there or folder.is_dir() else None, "revision": revision,
                      "producer": content.get("producer"), **{k: of.get(k) for k in ("source", "structure")},
                      "intact": _whole(content)}),
        ("text", {"artifact": artifact, "equal": rendered(structure) == text if same else None}),
        ("execution", {"id": log.get("execution")}),
        ("receipt", {k: (log.get("wrote") or {}).get(k) for k in ("artifact", "producer", "revision")})], SHOWN)
    if traces is not None:
        traces.append(concluded.trace)
    return witnesses(concluded, leaf["id"], lambda ref, strength: {
        "kind": "file", "origin": "library", "modality": "observed", "target": binding["target"], "sha256": revision, "of": of,
        "execution": log.get("execution")})


class DocumentsHost:
    """Composition of this domain with local files. ``tools`` is the explicit registry of what can run."""

    domain = DOMAIN
    code = {"documents_demo": Path(__file__)}  # what a grant that names its configuration is of (C3g)
    # ``plan`` takes the capabilities the domain declares, and checks the bindings of its actions (S-2a).
    supports_bindings = True
    # ``step`` proposes and, with human confirmation, dispatches the first planned action (G-1).
    supports_guided = True

    def __init__(self, tools: Mapping[str, Tool] = TOOLS, execution_observer: Any = None):
        self.tools = dict(tools)
        # What reads, and only reads, the state of a recorded execution for ``plan``: installed in code, or none.
        self.execution_observer = execution_observer
        self.capabilities = {("local", name) for name in self.tools if name in PRODUCES}

    def binding_registries(self) -> dict[str, Any]:
        """What this host declares of its tools to ``plan --bindings`` (S-2b, D-S2b-3), in one place: the version of
        each one installed, whether the installed F03 could judge each contract, and the observer, by the version it
        says itself (``binding``), if there is one that says one."""
        installed, observer = self.capabilities, getattr(self.execution_observer, "binding", None)
        return {"implementations": {pair: v for pair, v in IMPLEMENTATIONS.items() if pair in installed},
                "verifiers": {f"{c['id']}@{c['version']}": definition_unsupported(
                    {k: c[k] for k in ("id", "version", "requires")}, EFFECTS, rules=RULES.versions)
                    for c in CONTRACTS.values()},
                "observers": {} if observer is None else {pair: observer for pair in installed}}

    # What a target means.

    def _folder(self, profile, target: str) -> Path:
        if not target or Path(target).name != target or target.startswith("."):
            raise ValueError(f"a document is named by its folder in the library: {target!r}")
        return (profile.file.parent / profile.config["library"] / target).resolve()

    @staticmethod
    def _unit(target: str, profile) -> WorkUnit:
        return WorkUnit(DOMAIN, target, ResourceRef(NAMESPACE, "document", target), GOAL, profile.name)

    @staticmethod
    def _records(journal: Journal, target: str) -> list[dict[str, Any]]:
        return [r for r in journal.pending() if (r["domain"], r["unit_id"]) == (DOMAIN, target)]

    def _evaluated(self, journal: Journal, profile, target: str, but: str | None = None):
        """``but`` is the operation being attempted: it does not conflict with itself. The last two of what it answers are what each
        ended operation is told with, as ``supersession.told``, and what was read for it: it is decided here, once for each reading."""
        records = [r for r in self._records(journal, target) if r["operation_id"] != but]
        resolves = supersession.resolved_by(profile.config.get("resolved_by_substitute"), RESOLVABLE, "resolved_by_substitute")
        holds = holding(records, profile.config.get("compliance") or {}, [t["name"] for t in TRANSITIONS], CHECKS)
        found, consulted = self._superseded(journal, self._folder(profile, target), target, records, holds, resolves)
        gone = released(records, found, holds, resolves)
        facts = {**document_facts(self._folder(profile, target)), **pending_facts(records, gone)}
        told = {r["operation_id"]: supersession.told(r["operation_id"], found, gone) for r in records}
        return facts, evaluate(facts, TRANSITIONS, human=HUMAN, held=self._holds(profile, records, gone)), records, told, consulted

    @staticmethod
    def _holds(profile, records, gone: Mapping[str, Any]) -> dict[str, list[str]]:
        return held(records, profile.config.get("compliance") or {}, [t["name"] for t in TRANSITIONS], CHECKS, gone)

    def _superseded(self, journal: Journal, folder: Path, target: str, records, holds, resolves) -> tuple[
            dict[str, dict[str, Any]], tuple[dict[str, Reading], set[str]]]:
        """(which ended operations another one superseded, what was read to tell: the record of each execution, read once, and
        which artifacts). One clock dates every execution, in its record, so there is no margin."""
        logs: dict[str, Reading] = {}
        artifacts: set[str] = set()

        def recorded(folder: Path, execution: str) -> Reading:
            if execution not in logs:
                logs[execution] = _execution(folder, execution)
            return logs[execution]

        def told(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
            first, last = (self._last(journal, r)["attempt_id"] for r in (a, b))
            log, other = (recorded(folder, one)[1] for one in (first, last))
            artifacts.add(PRODUCES[b["capability"]][0])
            seen = json.loads(b["observation"])
            of, then = seen["snapshots"]["delivered"] or {}, seen["snapshots"]["current"]
            return {"same_work": a["target"] == b["target"], "covers": True,  # what it is for is its capability
                    "current_then": matches(of, {name: then.get(name) for name in of}),
                    "stands": _stands(folder, PRODUCES[b["capability"]][0], last, seen["delivery"]["confirmed"], recorded),
                    "began": log.get("started_at"), "other_began": other.get("started_at"), "other_delivered": other.get("ended_at"),
                    **({"ended": log["ended_at"]} if "ended_at" in log else {})}
        return supersession.superseded(records, lambda: journal.settled([target]), told, journal.events,
                                       holds=holds, resolves=resolves), (logs, artifacts)

    def next(self, journal: Journal, profile, target: str) -> dict[str, Any]:
        journal.register_unit(self._unit(target, profile), locator=str(self._folder(profile, target) / "source.txt"))
        return {k: v for k, v in self._state(journal, profile, target).items() if k != "consulted"}

    def _state(self, journal: Journal, profile, target: str) -> dict[str, Any]:
        """What ``next`` answers, and ``consulted``, what was read to tell which operations were superseded. It writes nothing."""
        folder = self._folder(profile, target)
        facts, evaluated, records, told, consulted = self._evaluated(journal, profile, target)
        settled = journal.settled([target])
        proven = any(r["capability"] == "export_document" and r["state"] == "committed" and matches(
            json.loads(r["expectation"])["snapshot"], _revisions(folder)) for r in settled)
        if facts["exported"] and proven:
            label, kind = GOAL, "terminal"
        else:
            label, kind = propose(evaluated, facts, uncertain=None in (
                facts["source_available"], facts["structure_available"], facts["validated"], facts["exported"]))
        # That it was exported is in the journal; the goal is that the export is there, and is the one of this document.
        goal = {"name": GOAL, "proven": proven and facts["exported"] is True, **({"was_proven": True} if proven and not facts["exported"] else {})}
        return {"work_unit": target, "goal": goal, "next": label,
                "next_kind": kind, "snapshot": _revisions(folder), "facts": facts, "transitions": evaluated,
                "decision": {"capability": "export_document", "parameters_digest": self._digest(folder, target)},
                "operations": [{**{k: r[k] for k in ("operation_id", "capability", "state")}, **told.get(r["operation_id"], {})}
                               for r in [*records, *settled]], "consulted": consulted}

    def compact(self, result: Mapping[str, Any]) -> dict[str, Any]:
        return {k: result[k] for k in ("work_unit", "goal", "next", "next_kind", "operations")}

    def plan(self, journal: JournalReading, profile, target: str, *, declared: Mapping[str, str],
             goal: str | None = None, limits: planning.Limits = planning.Limits(),
             bindings: bool = False, include_qualified: bool = False) -> dict[str, Any]:
        """A shadow plan over what ``next`` would see. It registers, writes and runs nothing.

        ``declared``: the adapter the domain declares for each capability (``planning_binding.declared_of``).
        ``bindings`` (S-2a): check each action, before anything is read, against the tools this host has;
        what ``PRODUCES`` describes is not a tool.
        """
        data = planning.enabled(profile.config, {f"{PLANNING['id']}@{PLANNING['version']}": PLANNING})
        contracts = {f"{c['id']}@{c['version']}": name for name, c in CONTRACTS.items()}
        checked = None
        if bindings:
            try:
                checked = planning_binding.check(data, TRANSITIONS, capabilities=set(declared), contracts=contracts,
                                                 declared=declared, installed=set(self.capabilities),
                                                 **self.binding_registries())
            except planning.PlanningError as exc:
                return {"domain": DOMAIN, "work_unit": target, "profile": profile.name,
                        **planning.invalid_model(exc, data, goal=goal)}
        folder = self._folder(profile, target)
        before, (_, first) = _revisions(folder), _seen(folder)
        rows = planning_basis.journal_rows(journal, targets=[target], unit=(DOMAIN, target))
        observer = self.execution_observer
        executions = None if observer is None else stateful_observation.observe(journal, rows, observer)
        now = self._state(journal, profile, target)
        records = self._records(journal, target)
        holds = self._holds(profile, records, {o["operation_id"]: o["releases"] for o in now["operations"] if "releases" in o})
        after, (_, last) = _revisions(folder), _seen(folder)
        unread = sorted(name for name, (found, _, _) in last.items() if found is None)
        reasons = [] if before == after == now["snapshot"] else [{"code": "snapshot_changed"}]
        assessed = None
        if observer is not None:
            again = stateful_observation.observe(journal, rows, observer)

            def assessed():
                return stateful_observation.assess(journal, rows, executions, again, unit=target)
        told = self._reading(folder, target, now, journal, (before, first), (after, last))
        told["coverage"] = {"complete": folder.is_dir() and not unread, "gaps": [f"unreadable: {n}" for n in unread]
                            + ([] if folder.is_dir() else ["the document is not there"])}
        result = planning_basis.observed(
            data, TRANSITIONS, told, planning.proposal_of(now["transitions"], now["next"], now["next_kind"], now["snapshot"]),
            capabilities=set(declared), contracts=contracts,
            goal=goal, limits=limits, human=HUMAN, held=holds, abstain=reasons, executions=assessed,
            include_qualified=include_qualified,
            **({} if checked is None else {"checked": checked}))
        return {"domain": DOMAIN, "work_unit": target, "profile": profile.name, **result}

    def guided_parameters(self, step: Mapping[str, Any], answer: Mapping[str, Any], profile,
                          target: str) -> tuple[str, dict[str, Any]]:
        """Translate a planned step into ``(capability, parameters)`` for ``sawe step`` (D-G1-4)."""
        action, capability = step.get("action"), step.get("capability")
        expected = next((t["capability"] for t in TRANSITIONS if t["name"] == action), None)
        if (not isinstance(capability, str) or expected is None or capability != expected
                or ("local", capability) not in self.capabilities):
            raise ValueError(f"capability {capability!r} does not match step {action!r}")
        return capability, {"snapshot": dict(answer["snapshot"])}

    def guided_operations(self, journal: JournalReading, operations: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Whether each open operation is told to be tracked is for the machine of this domain. Other commands stay as they are."""
        return [{**op, "commands": [c for c in op["commands"] if c != "operation track"
                                    or FOLLOW.decide(op["state"], "track", {}).kind == ADMITTED]} for op in operations]

    @staticmethod
    def _reading(folder: Path, target: str, now: Mapping[str, Any], journal, first, last) -> dict[str, Any]:
        """What the plan of one document rests on: its files, each read before and after, and the journal and the records of
        executions that told which operations were superseded, read again at the end."""
        (before, seen_before), (after, seen_after) = first, last
        scope = {"targets": [target], "unit": (DOMAIN, target)}
        rows = planning_basis.journal_rows(journal, **scope)
        settled = [r for r in rows if r["state"] not in ACTIVE]

        def revision(name: str) -> str | None:
            if name == "source":
                return after["source"] if (folder / "source.txt").exists() else "absent" if folder.is_dir() else None
            found, _, revision = seen_after[name]
            return revision if found else "absent" if found is False else None

        def current(name: str) -> bool:
            if name == "source":
                return before["source"] == after["source"] == now["snapshot"]["source"]
            return seen_before[name][0] == seen_after[name][0] and seen_before[name][2] == seen_after[name][2]

        files = ("source", "structure", "validation", "export")
        revisions = {name: revision(name) for name in files} | {"journal": planning_basis.journal_revision(journal, **scope)}
        sources = [{"id": name, "kind": "artifact", "revision": revisions[name], "scope": target,
                    "current": current(name)} for name in files]
        live = None
        if getattr(journal, "available", False) and getattr(journal, "path", None) is not None:
            with closing(JournalReading(journal.path)) as again:  # the file itself, read again, and only read
                live = planning_basis.journal_revision(again, **scope) == revisions["journal"] if again.available else None
        sources.append({"id": "journal", "kind": "journal", "revision": revisions["journal"], "scope": target,
                        "current": live})
        logs, looked = now["consulted"]
        for execution, (found, _, revised) in sorted(logs.items()):
            name, (again, _, last_revision) = f"execution:{execution}", _execution(folder, execution)
            revisions[name] = revised if found else "absent" if found is False else None
            sources.append({"id": name, "kind": "artifact", "revision": revisions[name], "scope": target,
                            "current": None if again is None and last_revision is None else (found, revised) == (again, last_revision)})
        # What could not be read tells nothing: the operation holds without it, and the journal says so.
        superseding = [name for name in (*sorted(looked), *(f"execution:{one}" for one in sorted(logs))) if revisions[name] is not None]

        def claim(value, *cited, origin="observed", effect=None):
            missing = [name for name in cited if revisions[name] is None]
            if value is None or missing:
                return [{"value": None, "origin": origin, "gap": f"unreadable: {', '.join(missing)}" if missing and value
                         is not None else "not established by what was read"}]
            return [{"value": value, "origin": origin, "evidence": [{"source": n, "revision": revisions[n]} for n in cited],
                     **({"effect": effect} if effect else {})}]

        facts = now["facts"]
        told = {"source_available": claim(facts["source_available"], "source"),
                "structure_available": claim(facts["structure_available"], "structure", "source"),
                "validated": claim(facts["validated"], "validation", "structure", "source"),
                "findings_open": claim(facts["findings_open"], "validation", "structure", "source"),
                "exported": claim(facts["exported"], "export", "structure", "source"),
                "conflicting_operation_pending": claim(facts["conflicting_operation_pending"], "journal"),
                OUTCOME: claim(facts[OUTCOME], "journal", *superseding)}
        by = {o["operation_id"]: o["superseded_by"] for o in now["operations"] if PLAN in o.get("releases", ())}
        # The goal is the export of this document, proven by its operation: being there is not enough.
        proof = next((r for r in reversed(settled) if r["capability"] == "export_document" and r["state"] == "committed"
                      and matches(json.loads(r["expectation"])["snapshot"], now["snapshot"])), None)
        if now["goal"]["proven"] and proof is not None:
            verdict = (json.loads(proof["observation"] or "{}").get("objective") or {}).get("status") or "none"
            told["export_proven"] = claim(True, "journal", "export", "structure", "source", origin="effect", effect={
                "operation": proof["operation_id"], "attempt": proof["attempt"], "verdict": verdict})
        else:
            told["export_proven"] = claim(False if facts["exported"] is False else None, "export", "structure", "source")
        return {"domain": DOMAIN, "work_unit": target, "snapshot": after, "sources": sources, "facts": told,
                "operations": [{"id": r["operation_id"], "attempt": r["attempt"], "state": r["state"],
                                **({"superseded_by": by[r["operation_id"]]} if r["operation_id"] in by else {})} for r in rows]}

    def context(self, journal: JournalReading, profile, target: str) -> dict[str, Any]:
        """What is known of one document: its folder is opened by its name, the library is not listed."""
        folder, asked = self._folder(profile, target), contexts.Span()
        with asked:
            now = self._state(journal, profile, target)
        executor, library = contexts.Lookup(OSError), contexts.Lookup(OSError)
        there = library(target, lambda: {} if folder.is_dir() else None)
        with asked:
            artifacts = _seen(folder)[1]
        unread = sorted(name for name, (found, _, _) in artifacts.items() if found is None)
        operations, told = [], {o["operation_id"]: {k: o[k] for k in supersession.FIELDS if k in o} for o in now["operations"]}
        for row in contexts.operations(journal, DOMAIN, [target]):
            view = {**contexts.recorded(journal, row), **told.get(row["operation_id"], {})}
            if row["state"] in ACTIVE:
                last = self._last(journal, row)["attempt_id"]
                view["observed_now"] = executor(last, lambda: self._logged(folder, last)) if last else None
            operations.append(view)
        fresh = now["facts"]["validated"]
        findings = [{"key": f"{target}:{artifacts['validation'][2]}:{f['id']}", "origin": "validation",
                     "state": "open" if fresh else "revalidate" if fresh is False else "unknown", "settled": False,
                     "quote": contexts.quoted(f["problem"])} for f in artifacts["validation"][1].get("findings", ())]
        return contexts.assemble(
            journal, domain=DOMAIN, work_unit=target, profile=profile.name, goal=now["goal"], snapshot=now["snapshot"],
            now={k: now[k] for k in ("next", "next_kind")},
            records=[{"ref": name, "by": content.get("producer"), "about": content.get("of"),
                      "current": matches(content.get("of") or {}, {k: now["snapshot"][k] for k in content.get("of") or {}})}
                     for name, (found, content, _) in artifacts.items() if found],
            findings={"counts": {state: sum(f["state"] == state for f in findings)
                                 for state in ("open", "revalidate", "unknown")}, "items": findings},
            resources=[{"kind": "document", "id": target, **there}], operations=operations,
            decisions=[{"decision": "export", "capability": "export_document", "ready": True}] if now["next"] == "decide_export" else [],
            needed=("library",), sources={
                "library": contexts.source(contexts.UNAVAILABLE, "the document is not there", asked=asked) if there["answer"] != contexts.FOUND
                else contexts.source(contexts.PARTIAL if unread else contexts.READ,
                                     f"unreadable: {', '.join(unread)}" if unread else None,
                                     asked=asked, scope="this document only"),
                "executor": executor.source("no execution is known of what is open" if any(
                    row["recorded_state"] in ACTIVE for row in operations) else "no operation is open")})

    @staticmethod
    def _logged(folder: Path, attempt_id: str) -> dict[str, Any] | None:
        found, log, _ = _execution(folder, attempt_id)
        if found is None:
            raise OSError(f"unreadable log of {attempt_id}")
        return {"claimed": log.get("outcome")} if found else None

    def inspect(self, profile, target: str) -> dict[str, Any]:
        """What is in the document now. It records nothing and needs no journal."""
        folder = self._folder(profile, target)
        _, structure, _ = _artifact(folder, "structure")
        _, validation, _ = _artifact(folder, "validation")
        facts = document_facts(folder)
        return {"document": target, "snapshot": _revisions(folder), "facts": facts,
                "outline": [b["text"] for b in structure.get("blocks", ()) if b["type"] == "heading"],
                # Of another revision, they would say nothing of this one.
                "findings": validation.get("findings", []) if facts["validated"] else None}

    # Who may do it.

    @staticmethod
    def _material(folder: Path, target: str) -> dict[str, Any]:
        return {"document": target, **_revisions(folder)}

    def _digest(self, folder: Path, target: str) -> str:
        return parameters_digest(self._material(folder, target))

    def _authorized(self, profile, target: str, capability: str, authorization: Mapping[str, Any]) -> bool:
        try:
            check_binding(authorization, profile=profile.name, target=target, capability=capability,
                          material=self._material(self._folder(profile, target), target))
            check_configuration(authorization, profile.configuration)
        except AuthorizationError:
            return False
        return valid_at(authorization, time.time())

    # Doing it.

    def capability(self, adapter: str, name: str, spec, *, profile, authorization, parameters, journal) -> Capability:
        if (adapter, name) not in self.capabilities:
            raise ValueError(f"unsupported capability: {adapter}/{name}")

        def observe(action: Action) -> dict[str, Any]:
            return self._observed(journal, profile, name, action.target, authorization)

        def execute(action: Action) -> dict[str, Any]:
            target, folder = action.target, self._folder(profile, action.target)
            start = _revisions(folder)
            if "snapshot" in action.parameters and start != action.parameters["snapshot"]:
                raise JournalError("another revision")
            journal.register_unit(self._unit(target, profile))
            key = operation_key(name, target, {"domain": DOMAIN, **start})
            return submit(journal, key=key, capability=name, target=target, parameters={"snapshot": start},
                          recheck=lambda: self._recheck(journal, profile, journal.by_key(key), authorization),
                          start=lambda attempt_id: self._start(name, folder, attempt_id, profile, authorization),
                          identify=lambda receipt: receipt.get("execution"), profile=profile.name, executor=EXECUTOR,
                          resource=ResourceRef(NAMESPACE, "document", target), unit=(DOMAIN, target),
                          authority_id=authorization.get("authority_id") if name == "export_document" else None,
                          expectation=self._expected(name, target, profile, start), basis=action.basis)
        return Capability(observe, execute)

    @staticmethod
    def _expected(name: str, target: str, profile, start: Mapping[str, Any]) -> dict[str, Any]:
        """Which attempt it will be is not known yet, and a retry is another one: what links them is the log."""
        if name not in CONTRACTS:
            return {"effects": [PRODUCES[name][1]], "snapshot": start}
        contract = bind(CONTRACTS[name], EFFECTS, {"domain": DOMAIN, "work_unit": target, "target": target, "profile": profile.name,
                                                   "attempt": None, "snapshot": start}, rules=RULES.versions)
        return {"effects": [leaf["id"] for leaf in requirements(contract["requires"])], "snapshot": start, "contract": contract}

    def _observed(self, journal: Journal, profile, name: str, target: str, authorization: Mapping[str, Any],
                  but: str | None = None) -> dict[str, Any]:
        evaluated = self._evaluated(journal, profile, target, but)[1]
        return {"eligible": any(t["eligible"] for t in evaluated if t["capability"] == name),
                "authorized": self._authorized(profile, target, name, authorization)}

    def _recheck(self, journal: Journal, profile, record: Mapping[str, Any],
                 authorization: Mapping[str, Any]) -> list[str]:
        """What no longer holds, right before any attempt."""
        name, target = record["capability"], record["target"]
        facts = self._observed(journal, profile, name, target, authorization, but=record["operation_id"])
        start = json.loads(record["expectation"])["snapshot"]
        return [problem for problem, wrong in (
            ("another revision", _revisions(self._folder(profile, target)) != start),
            ("preconditions not proven", not facts["eligible"]),
            ("not authorized", name == "export_document" and not facts["authorized"])) if wrong]

    def _start(self, name: str, folder: Path, attempt_id: str, profile, authorization: Mapping[str, Any]) -> dict[str, Any]:
        """The executor, unless the configuration of the grant changed since the last check: only what needs a grant asks it."""
        if name == "export_document":
            try:
                check_configuration(authorization, profile.configuration)
            except AuthorizationError as exc:
                raise NotStarted(str(exc), {"source": "sawe", "reason": "configuration_changed"}, recorded="configuration_changed") from None
        return self._run(name, folder, attempt_id)

    def _run(self, name: str, folder: Path, attempt_id: str) -> dict[str, Any]:
        """The executor: it keeps its own record of each execution, with when it began and ended, and claims an outcome."""
        log = folder / "executions" / f"{attempt_id}.json"
        log.parent.mkdir(exist_ok=True)
        began = {"started_at": time.time()}
        log.write_text(json.dumps({"execution": attempt_id, "outcome": None, **began}))
        outcome = "failed"
        try:
            wrote = self.tools[name](folder, attempt_id)
            outcome = "succeeded"
        finally:
            log.write_text(json.dumps({"execution": attempt_id, "outcome": outcome, **began, "ended_at": time.time(), **(
                {"wrote": wrote} if outcome == "succeeded" and _own(wrote, PRODUCES[name][0], attempt_id) else {})}))
        return {"execution": attempt_id, "outcome": outcome}

    def retry(self, journal: Journal, profile, operation_id: str, reason: str,
              authorization: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Another attempt of an operation known to have failed, under the same conditions."""
        record = journal.reopen(operation_id, reason)
        folder = self._folder(profile, record["target"])
        return attempt(journal, operation_id, recheck=lambda: self._recheck(journal, profile, record, authorization or {}),
                       start=lambda attempt_id: self._start(record["capability"], folder, attempt_id, profile, authorization or {}),
                       identify=lambda receipt: receipt.get("execution"), generation=record["generation"])

    def register(self, journal: Journal, profile, target: str, execution: str, purpose: str, *,
                 authorization: Mapping[str, Any] | None = None, mediated: bool = False) -> dict[str, Any]:
        """Record an execution of a tool that somebody else already made. Its receipt proves that there was one, and nothing else.

        ``purpose`` is what it was for, in the names of the capabilities. Nothing is written before all that can refuse it was looked at.
        ``mediated``: if the work has to be recorded first, that is all that is done, and is told with ``Prepared``.
        If what it was looked at on is not so when it is written, nothing is, and it is all looked at once more.
        """
        for last in (False, True):
            try:
                return self._register(journal, profile, target, execution, purpose, mediated)
            except StaleError:
                if last:
                    raise
        raise AssertionError("unreachable")

    def _register(self, journal: Journal, profile, target: str, execution: str, purpose: str, mediated: bool) -> dict[str, Any]:
        folder = self._folder(profile, target)
        if purpose not in PRODUCES:
            raise ValueError(f"unknown purpose: {purpose}")
        # Before the journal: whoever ran it by SAWE recorded the attempt before there was a receipt.
        try:
            start, wrong = self._told_by(folder, execution, purpose), None
        except ValueError as exc:
            start, wrong = {}, exc
        known = journal.by_dispatch(execution, EXECUTOR) or next(  # one of an operation of SAWE that was cut off has no receipt there yet
            (r for r in journal.every() if r["domain"] == DOMAIN and any(a["attempt_id"] == execution for a in journal.attempts(r["operation_id"]))), None)
        if known is None:
            if wrong is not None:
                raise wrong
            unit = journal.unit(DOMAIN, target)
            if not mediated or unit is None or unit["profile"] != profile.name:
                journal.register_unit(self._unit(target, profile), unless=(execution, EXECUTOR))
                if mediated:
                    raise Prepared
            known, created = journal.adopt(
                operation_key=f"external:{execution}", capability=purpose, target=target, dispatch_id=execution, profile=profile.name, executor=EXECUTOR,
                unit=(DOMAIN, target), kept=True, resource=ResourceRef(NAMESPACE, "document", target), expectation=self._expected(purpose, target, profile, start))
            if created:
                return {"created": True, "target": target, **self._shown(known)}
        if (known["origin"], known["capability"], known["target"], known["profile"]) != ("external", purpose, target, profile.name):
            raise RecordedOtherwise(f"{execution} is already recorded as {known['operation_id']} with other values", operation_id=known["operation_id"])
        return {"created": False, "target": target, **self._shown(known)}

    @staticmethod
    def _told_by(folder: Path, execution: str, purpose: str) -> dict[str, str | None]:
        """The revisions that an execution was about, or ``ValueError`` if nothing proves that there was one, for this purpose."""
        if not execution or Path(execution).name != execution or execution.startswith("."):
            raise ValueError("an execution is named by its record")
        there, log, _ = _execution(folder, execution)
        if not there:
            raise ValueError("there is no receipt of that execution")
        name, content = PRODUCES[purpose][0], {}
        if "wrote" in log and log["wrote"].get("artifact") != name:
            raise ValueError("its receipt is of something else")
        found, kept, _ = _artifact(folder, name)
        if found and kept.get("producer") == execution:
            content = kept
            if name == "structure" and ("corrects" in content) != (purpose == "correct_structure"):
                raise ValueError("what it made is of another purpose")
        if content.get("of"):  # what it made says of what
            return {"source": None, "structure": None, **content["of"]}
        # One that ended and whose work is not there now may have been about another structure: only the source is taken from now.
        return {**_revisions(folder), **({"structure": None} if log.get("outcome") else {})}

    # What came out of it.

    def own_target(self, profile, target: str) -> None:
        """A document of the library of this profile, or ``ValueError``."""
        self._folder(profile, target)

    reasons = frozenset({"the document is not there", "no operation is open", "no execution is known of what is open", "hash_mismatch", "another_text", "structure_not_available"})
    record_machine = TRACK  # what a record asked for by name is judged by (``sawe.mediation.Mediated``)

    @staticmethod
    def _last(journal: Journal, record: Mapping[str, Any]) -> dict[str, Any]:
        """The execution that is looked at: the last attempt, or the one that somebody else made and was registered."""
        return (journal.attempts(record["operation_id"]) or [{"attempt_id": record["dispatch_id"] or "", "state": None}])[-1]

    def record_facts(self, journal: Journal, profile, record: Mapping[str, Any], event: str) -> dict[str, Any]:
        """Whether the last execution told how it ended, and whether the source is still the one it was asked for."""
        folder = self._folder(profile, record["target"])
        last = self._last(journal, record)["attempt_id"]
        there, log, _ = _execution(folder, last)
        now, then = _revision(folder / "source.txt"), json.loads(record["expectation"])["snapshot"]["source"]
        return {"log": None if not there else "finished" if log.get("outcome") else "open",
                "source_same": None if now is None else now == then}

    def track(self, journal: Journal, profile, record: Mapping[str, Any], *, revision: int | None = None) -> dict[str, Any]:
        """Observe the last attempt: whether it ended, what it made and whether that is the effect.

        What was settled is not looked at again: ``next`` and ``context`` tell what there is now. It is judged on what is
        recorded of it now, and recorded only if that is still it: if it changed meanwhile, it is observed once more,
        and then left to whoever asks again (``StaleError``).

        ``revision``: the one that somebody judged (``sawe.mediation``). Then it is recorded on that one or not at all, and if a
        receipt had to be recorded first, that is all that is done, and is told with ``Prepared``.
        """
        if revision is not None:
            return self._track(journal, profile, record["operation_id"], judged=revision)
        try:
            return self._track(journal, profile, record["operation_id"])
        except StaleError:
            return self._track(journal, profile, record["operation_id"])

    @staticmethod
    def _shown(record: Mapping[str, Any]) -> dict[str, Any]:
        return {"operation_id": record["operation_id"], "state": record["state"], "observation": json.loads(record["observation"] or "null")}

    def _track(self, journal: Journal, profile, operation_id: str, prepared: str | None = None,
               judged: int | None = None) -> dict[str, Any]:
        """``prepared``: the attempt whose receipt this track recovered, before it read the operation again."""
        record, at = journal.current(operation_id)  # at: the revision of the operation it is judged on
        if judged is not None and at != judged:
            raise StaleError(f"{operation_id} changed since it was judged ({judged} -> {at})")
        if record["state"] not in ACTIVE:
            return self._shown(record)
        folder, expectation = self._folder(profile, record["target"]), json.loads(record["expectation"])
        last = self._last(journal, record)
        logged, log, _ = _execution(folder, last["attempt_id"])
        ended = True if log.get("outcome") else None
        if ended and record["state"] == "intended" and last["state"] == "started":
            if prepared is not None:
                # Another attempt was cut off since the one it recovered: what it prepared is not of now. It is
                # judged again from the start, by the one reading ``track`` allows, or told.
                raise StaleError(f"{operation_id} has another attempt to recover ({prepared} -> {last['attempt_id']})")
            # It was cut off before the receipt: that of this attempt, if nothing changed since; then judged on it.
            journal.record_receipt(record["operation_id"], last["attempt_id"], log, dispatch_id=log["execution"],
                                   revision=at)
            if judged is not None:
                raise Prepared
            return self._track(journal, profile, operation_id, prepared=last["attempt_id"])
        artifact, effect = PRODUCES[record["capability"]]
        seen = _seen(folder)
        there, content, revision = seen[1][artifact]
        mine = there and content.get("producer") == last["attempt_id"]
        about = all(expectation["snapshot"].get(k) == v for k, v in (content.get("of") or {"": ""}).items())
        # What somebody else made, or about another revision, proves nothing of this attempt.
        value = there if not there else True if mine and about else None
        if record["capability"] == "correct_structure" and revision == expectation["snapshot"]["structure"]:
            value = False  # it is still the one to be corrected
        evaluation = None
        if "contract" in expectation:
            before, traces = json.loads(record["observation"] or "{}").get("evaluation"), []
            evaluation = judge(expectation["contract"], EFFECTS, lambda leaf: look(
                folder, expectation["contract"]["binding"], leaf, log, traces, seen), before, rules=RULES.versions, baseline=BASELINE, traces=lambda: traces)
            # Its own word is not enough here: the executor has to have the receipt of this very content.
            mine = mine and log.get("wrote") == _receipt(artifact, last["attempt_id"], revision)
        assessment = assess(ended=ended, claimed=log.get("outcome"), effects={effect: value}, evaluation=evaluation,
                            confirmed=[revision] if mine else [], associated=[],
                            consistent=[revision] if there and value is None else [])
        checks = {"executor": SATISFIED if logged else UNKNOWN,
                  "authorization": SATISFIED if record["authority_id"] or record["capability"] != "export_document"
                  else CONDITIONAL}
        rules = profile.config.get("compliance") or {}
        delivered = content.get("of") if mine else None
        observation = {**assessment, "compliance": comply(checks), "snapshots": {
            "initial": expectation["snapshot"], "delivered": delivered, "current": seen[0]}}
        # What it made is kept with what was judged of it, in the same commit: neither without the other.
        produced = [{"domain": DOMAIN, "unit_id": record["target"], "ref": ResourceRef(NAMESPACE, artifact, revision or ""),
                     "basis": "produced", "source": record["operation_id"], "verified": True}] if mine else []
        state = next_state(record["state"], assessment, accepted=not any(
            unaccepted(rules, checks, name) for name in ("*", *rules)))
        return self._shown(journal.record_observation(
            record["operation_id"], observation, states=("worker_completed", state) if ended and state != record["state"] else (),
            revision=at, references=produced))

    def status(self, journal: Journal) -> dict[str, Any]:
        return {"executor": EXECUTOR}

    def doctor(self, layout) -> list[dict[str, Any]]:
        return [{"check": "tools", "ok": set(self.tools) == set(PRODUCES)}]


class DocumentCommands:
    """``sawe document``: what only documents have. Each command delegates; none decides."""

    namespace, help, domain = "document", "inspect and export documents", DOMAIN

    def register_commands(self, commands, parents) -> None:
        for name, handler, text in (
                ("inspect", lambda ctx: ctx.runtime.inspect(ctx.profile, ctx.args.document), "structure and findings"),
                ("export", lambda ctx: ctx.perform("export_document", ctx.args.document, live=ctx.args.live),
                 "evaluate an export and, with --live and an authorization, do it")):
            command = commands.add_parser(name, parents=parents, help=text)
            command.set_defaults(handler=handler)
            command.add_argument("document")
            command.add_argument("--profile", required=True, help="project profile name")
            if name == "export":
                command.add_argument("--live", action="store_true", help="operator-only; default is observe")


if __name__ == "__main__":
    raise SystemExit(main(runtimes=[DocumentsHost()], extensions=[DocumentCommands()]))
