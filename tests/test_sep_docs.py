"""SEP-01 to SEP-04: the SEPs are indexed, numbered, say their state, and their relative links resolve."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SEPS = ROOT / "docs/architecture/sep"
FILES = sorted(SEPS.glob("sep-*.md"))
TRANSLATIONS = [path for path in FILES if path.name.endswith(".pt-br.md")]
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _slug(heading: str) -> str:
    """The anchor GitHub gives a heading: lower case, punctuation dropped, spaces as hyphens."""
    text = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return text.replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    found = {_slug(line.lstrip("#")) for line in text.splitlines() if line.startswith("#")}
    return found | set(re.findall(r'<a id="([^"]+)"></a>', text))


def test_sep_01_every_sep_is_indexed_and_numbered():
    assert FILES, "no SEP in docs/architecture/sep"
    index = (SEPS / "README.md").read_text(encoding="utf-8")
    numbers = []
    for path in FILES:
        number = re.fullmatch(r"sep-(\d{4})-[a-z0-9.\-]+\.md", path.name)
        assert number, path.name
        if path not in TRANSLATIONS:
            numbers.append(int(number.group(1)))
        assert f"]({path.name})" in index, f"{path.name} is not in the index"
        title = path.read_text(encoding="utf-8").splitlines()[0]
        assert title.startswith(f"# SEP-{number.group(1)} — "), title
    assert numbers == list(range(1, len(numbers) + 1))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_sep_02_every_sep_says_its_state_and_decisions(path):
    text = path.read_text(encoding="utf-8")
    state = r"^\*\*(Estado:\*\* (rascunho|proposta|aceita|concluída|substituída)|Status:\*\* (draft|proposed|accepted|completed|superseded))"
    assert re.search(state, text, re.M | re.I)
    assert "| ID |" in text, "a SEP has a table of decisions"


STATES = {"draft": "rascunho", "proposed": "proposta", "accepted": "aceita", "completed": "concluída", "superseded": "substituída"}
MERGED = "[#160](https://github.com/A11yDevs/sawe/pull/160)"
RATIFIED = f"Ratificada pelo mantenedor, 28/12/2026, no merge da {MERGED}"
ROWS = {"Proposed after C0": "Proposta para depois da C0",
        "Proposed in this amendment": "Proposta neste adendo",
        "Ratified by the maintainer, 2026-12-29, with the authorization of C2": "Ratificada pelo mantenedor, 29/12/2026, com a autorização da C2",
        "Ratified in part by the maintainer, 2026-12-29, with the authorization of C2":
            "Ratificada em parte pelo mantenedor, 29/12/2026, com a autorização da C2"}  # the states of one decision, apart from a ratification in a merge
RATIFICATION = re.compile(r"Ratified by the maintainer, (\d{4})-(\d\d)-(\d\d), in the merge of (\[#(\d+)\]\(https://github\.com/A11yDevs/sawe/pull/\5\))")


def _row(state: str) -> str | None:
    """How the translation says the state of a decision; None if the state is not one of the known."""
    ratified = RATIFICATION.fullmatch(state)
    if not ratified:
        return ROWS.get(state)
    year, month, day, merged, _ = ratified.groups()
    return f"Ratificada pelo mantenedor, {day}/{month}/{year}, no merge da {merged}"


def _told(text: str, state: str) -> dict[str, object]:
    """What a translation may not change: the state, each decision with its own, the other ids of tables, and the code."""
    found = re.search(rf"^\*\*{state}:\*\* (\w+)", text, re.M)
    return {"state": found and found.group(1).lower(),
            "decisions": re.findall(r"^\| (D-SEP\d+-\d+) \|.*\| ([^|]+) \|$", text, re.M),
            "ids": re.findall(r"^\| (RC-\d+|C\d[a-z]?|D-C\d-\d+) \|", text, re.M),
            "code": re.findall(r"^```(?!text)\w+\n.*?^```$", text, re.M | re.S)}  # a diagram, in ``text``, is translated


def _differs(original: str, translation: str) -> list[str]:
    one, other = _told(original, "Status"), _told(translation, "Estado")
    one["state"] = STATES.get(one["state"])
    one["decisions"] = [(name, _row(state)) for name, state in one["decisions"]]
    return [k for k in one if not one[k] or one[k] != other[k]]


def _pair(path: Path) -> tuple[str, str]:
    return path.with_name(path.name.replace(".pt-br.md", ".md")).read_text(encoding="utf-8"), path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", TRANSLATIONS, ids=lambda p: p.name)
def test_sep_02_a_translation_says_what_its_original_decides(path):
    assert _differs(*_pair(path)) == []


@pytest.mark.parametrize("was, becomes, found", [
    (f"{RATIFIED} |", "Proposta para depois da C0 |", "decisions"), ("| RC-14 |", "| RC-15 |", "ids"),
    ("| D-SEP5-18 |", "| D-SEP5-20 |", "decisions"), ("| RC-18 |", "| RC-19 |", "ids"), ("| D-C0-13 |", "| D-C0-14 |", "ids"),
    ('step("trim", "text.trim@1")', 'step("trim", "text.trim@2")', "code"), ("--format human '", "--format table '", "code"),
    ("| C3g |", "| C3 |", "ids"), ('"id": "r3"', '"id": "r2"', "code"), ("**Estado:** Aceita", "**Estado:** Proposta", "state")])
def test_sep_02_a_translation_that_differs_is_found(was, becomes, found):
    original, translation = _pair(SEPS / "sep-0005-reflective-composable-capabilities.pt-br.md")
    assert was in translation
    assert _differs(original, translation.replace(was, becomes, 1)) == [found]


def _decided(text: str, decision: str, state: str) -> str:
    """The text with another state in the row of one decision, whatever the state it has now."""
    changed, rows = re.subn(rf"^(\| {decision} \|.*\| )[^|\n]+ \|$", lambda row: f"{row[1]}{state} |", text, flags=re.M)
    assert rows == 1, decision
    return changed


@pytest.mark.parametrize("one, other, found", [
    ("Proposed in this amendment", "Proposta neste adendo", []), ("Proposed after C0", "Proposta para depois da C0", []),
    ("Proposed in this amendment", "Proposta para depois da C0", ["decisions"]), ("Proposed in this amendment", RATIFIED, ["decisions"]),
    (f"Ratified by the maintainer, 2026-12-28, in the merge of {MERGED}", "Proposta neste adendo", ["decisions"]),
    ("Decided", "Decidida", ["decisions"]),
    (f"Ratified by the maintainer, in the merge of {MERGED}", f"Ratificada pelo mantenedor, no merge da {MERGED}", ["decisions"])])
def test_sep_02_the_state_of_one_decision_is_known_and_the_same_in_both(one, other, found):
    original, translation = _pair(SEPS / "sep-0005-reflective-composable-capabilities.pt-br.md")
    assert _differs(_decided(original, "D-SEP5-17", one), _decided(translation, "D-SEP5-17", other)) == found


def test_sep_02_a_later_ratification_keeps_its_date_and_its_merge():
    was = "Ratified by the maintainer, 2027-01-02, in the merge of [#999](https://github.com/A11yDevs/sawe/pull/999)"
    assert _row(was) == "Ratificada pelo mantenedor, 02/01/2027, no merge da [#999](https://github.com/A11yDevs/sawe/pull/999)"
    assert _row(was.replace("pull/999", "pull/998")) is None


def test_sep_02_what_160_ratified_of_sep_0005_stays_ratified():
    translation = _pair(SEPS / "sep-0005-reflective-composable-capabilities.pt-br.md")[1]
    ratified = [name for name, state in _told(translation, "Estado")["decisions"] if state == RATIFIED]
    assert ratified == [f"D-SEP5-{n}" for n in ("01", "03", "07", "08", "11", "15")]


@pytest.mark.parametrize("path", [*FILES, SEPS / "README.md"], ids=lambda p: p.name)
def test_sep_03_relative_links_resolve(path):
    for target in LINK.findall(path.read_text(encoding="utf-8")):
        if re.match(r"[a-z]+:", target):
            continue
        file, _, anchor = target.partition("#")
        resolved = (path.parent / file).resolve() if file else path
        assert resolved.exists(), f"{path.name}: {target}"
        if anchor and resolved.suffix == ".md":
            assert anchor in _anchors(resolved), f"{path.name}: no anchor {anchor} in {resolved.name}"


def test_sep_04_the_scope_is_decided_and_the_release_is_declared_done():
    scope = (SEPS / "sep-0001-escopo-1.0.0.md").read_text(encoding="utf-8")
    assert "**Estado:** concluída" in scope and "issues/88#issuecomment-7979875426" in scope
    for decision in ("V1-D1", "V1-D2", "V1-D3", "V1-D4", "V1-D5", "V1-D6", "V1-D7", "V1-D9"):
        assert f"| {decision} |" in scope
    for goal in ("V1-01", "V1-02", "V1-03", "V1-04", "V1-05a", "V1-05b", "V1-06"):
        assert f"| {goal} |" in scope
    assert (ROOT / "docs/architecture/README.md").read_text(encoding="utf-8").count("sep/README.md") == 1
