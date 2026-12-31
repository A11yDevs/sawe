"""The inventory of SEP-0005 (slice C0) leaves out nothing of the public surface of its time, and says of what is still there what the code says.

It is a portrait of 1.2.0, and 1.4.0 took out what executes (SEP-0006, E1-c): what went is told here by name, and the rest has to be there."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from commands import NAMES
from sawe.consumers import CAPABILITIES, SENSITIVE
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs/specs/sep-0005/inventario.md").read_text(encoding="utf-8")
COMMANDS = json.loads((ROOT / "tests/fixtures/public_surface/surface-1.json").read_text(encoding="utf-8"))["commands"]
WENT = ("check", "dispatch", "step", "operation close", "operation recover")  # in 1.4.0
NOT_DONE = {"operation close": ("abstain", "refused"), "operation recover": ("abstain", "refused", "not_recoverable")}  # the surface says ``*``
CLASSES = {command: CAPABILITIES[name].kind for command, name in NAMES.items()}
OUTCOMES = {"ok", "observed", "denied", "refused", "unknown", "blocked", "pending", "uncertain", "error"}


def rows(name: str, page: str = PAGE) -> list[list[str]]:
    table = page.split(f"<!-- c0:{name}:start -->\n")[1].split(f"<!-- c0:{name}:end -->")[0]
    return [[cell.strip() for cell in line.strip("|\n").split("|")] for line in table.splitlines()[2:]]


def forms(page: str = PAGE) -> list[tuple[str, ...]]:
    return [tuple(cell.strip("`") for cell in row[:4]) + (row[4],) for row in rows("forms", page)]


def wrong(page: str = PAGE) -> list[str]:
    """What the table of forms says and the code does not."""
    found, classes = [], {}
    told = forms(page)
    for form, identity, today, own, _ in told:
        command, _, option = form.partition(" --")
        spec = COMMANDS.get(command)
        if spec is None or option and f"--{option}" not in spec["options"]:
            found.append(f"not of the surface: {form}")
            continue
        if command in WENT:
            if command in CLASSES or identity in CAPABILITIES and CAPABILITIES[identity].kind != SENSITIVE:
                found.append(f"it is still there: {form}")
        elif today != (CLASSES.get(form) or CLASSES.get(command)):
            found.append(f"another class: {form}")
        if own != today and form != "dispatch":  # without --live it is ``check``
            found.append(f"the class of the ID is not the one of today: {form}")
        if classes.setdefault(identity, own) != own:
            found.append(f"two classes: {identity}")
        if not re.fullmatch(r"[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*)+@[1-9][0-9]*", identity):
            found.append(f"not an ID: {identity}")
    of_table = {form for form, *_ in told}
    found += [f"left out: {name}" for name in (*COMMANDS, *CLASSES) if name not in of_table]
    return found


def test_every_command_has_a_capability_of_its_class():
    assert wrong() == []
    assert (len(forms()), len({identity for _, identity, *_ in forms()})) == (27, 26)


@pytest.mark.parametrize("was, becomes, found", [
    ("| `status` | `workflow.status@1` | `query` | `query` |", "| `estado` | `workflow.status@1` | `query` | `query` |", "left out: status"),
    ("| `next` | `workflow.next@1` | `local` | `local` |", "| `next` | `workflow.next@1` | `query` | `query` |", "another class: next"),
    ("| `workflow.propose@1` | `query` | `query` |", "| `workflow.step@1` | `query` | `query` |", "two classes: workflow.step@1")])
def test_what_is_wrong_in_the_table_is_found(was, becomes, found):
    assert PAGE.count(was) == 1
    assert found in wrong(PAGE.replace(was, becomes))


def test_every_binding_is_in_the_code_and_none_of_what_went_is():
    kept = {name for form, *_, binding in forms() if not form.startswith(WENT) for name in re.findall(r"`([^`]+)`", binding)}
    for form, *_, binding in forms():
        names = re.findall(r"`([^`]+)`", binding)
        assert names, form
        for name in {*names} - (kept if form.startswith(WENT) else set()):
            # Of the parser of the commands, and the list of the workers that ``sawe status`` told: 1.4.0 took them out (E1-d, D-UG-7).
            if not name.startswith("Runtime.") or name == "Runtime.status":
                continue
            there = getattr(OrcaRuntime, name.removeprefix("Runtime."), None)
            assert (there is None) if form.startswith(WENT) else callable(there), (form, name)


def answers() -> dict[tuple[str, str], set[int]]:
    """Every answer that the surface tells apart by ``status`` or ``kind``, with the codes it ends with.

    ``step`` with ``operations`` is not one more: it is ``blocked`` or ``refused``, which are here, and lists what is pending.
    """
    found: dict[tuple[str, str], set[int]] = {}
    for command, spec in COMMANDS.items():
        if command.startswith("operation ") and command not in ("operation close", "operation recover"):
            continue
        for answer in spec["answers"]:
            for field in ("status", "kind"):
                values = answer["fields"].get(field)
                asked = (answer.get("when") or {}).get(field)
                given = values["values"] if isinstance(values, dict) else NOT_DONE[command] if field == "kind" and asked == "*" else ()
                for value in given:
                    codes = answer["code"] if isinstance(answer["code"], list) else [answer["code"]]
                    found.setdefault((command, value), set()).update(codes)
    return {**found, ("operation close", "abandoned"): {0}}  # the surface tells it by ``operation_id``


def test_every_answer_has_an_outcome_and_none_that_fails_today_is_ok():
    told = {(command.strip("`"), value.strip("`")): (int(code), outcome.strip("`")) for command, value, code, outcome in rows("outcomes")}
    assert len(told) == len(rows("outcomes")) and set(told) == set(answers())
    for answer, (code, outcome) in told.items():
        assert answers()[answer] == {code} and outcome in OUTCOMES, answer
        assert code == 0 or outcome != "ok", answer


def test_every_refusal_of_the_mediation_has_an_outcome():
    """Those of the entry of a role, which 1.4.0 took out, stay there as what they were."""
    section = PAGE.split("### 3.3 ")[1].split("\n## ")[0]
    of_code = set(re.findall(r'refused\("([A-Z_]+)"', (ROOT / "src/sawe/mediation.py").read_text(encoding="utf-8"))) | {"STATE_UNKNOWN", "NOT_ADMITTED"}
    assert {"UNKNOWN_CAPABILITY", "CHANGED_MEANWHILE", "NOT_MEDIATED", "POLICY_UNAVAILABLE", "UNKNOWN_OPERATION"} <= of_code  # read where they are
    assert of_code <= set(re.findall(r"`([A-Z_]+)`", section))
