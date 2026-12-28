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


@pytest.mark.parametrize("path", TRANSLATIONS, ids=lambda p: p.name)
def test_sep_02_a_translation_says_the_state_and_the_decisions_of_its_original(path):
    states = {"draft": "rascunho", "proposed": "proposta", "accepted": "aceita", "completed": "concluída", "superseded": "substituída"}
    original = path.with_name(path.name.replace(".pt-br.md", ".md")).read_text(encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    state = re.search(r"^\*\*Status:\*\* (\w+)", original, re.M)
    translated = re.search(r"^\*\*Estado:\*\* (\w+)", text, re.M)
    assert state and translated and translated.group(1).lower() == states[state.group(1).lower()]
    decisions = re.compile(r"^\| (D-SEP\d+-\d+) \|", re.M)
    assert decisions.findall(original) and decisions.findall(text) == decisions.findall(original)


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
