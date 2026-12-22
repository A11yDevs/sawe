"""FC-01 to FC-05: the docs say what main has of F06 after the #84 (S-3b in main, its decisions ratified)."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
F06 = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text()


def _section(anchor: str) -> str:
    return F06.split(f'<a id="{anchor}"></a>', 1)[1].split("<a id=", 1)[0]


def _slice_line() -> str:
    return next(line for line in F06.splitlines() if line.startswith("- **S-3b ("))


@pytest.mark.parametrize("check", ["FC-01", "FC-02", "FC-03", "FC-04", "FC-05"])
def test_fc_the_docs_say_what_main_has(check):
    if check == "FC-01":
        section = _section("s3b")
        assert "Em `main` desde [#84](https://github.com/A11yDevs/sawe/pull/84), na tag `v0.9.0`." in section
        assert "pendente de ratificação" not in section
        assert section.count("ratificada pelo mantenedor no merge da #84 (21/12/2026)") == 5
        assert "em `main` desde [#84]" in _slice_line() and "em revisão" not in _slice_line()
        assert "[D-S3b-1](#s3b) (ratificada)" in _section("s3a")
        assert "S-3a e S-3b estão em `main`" in F06
    elif check == "FC-02":
        line = next(l for l in (ROOT / "docs/architecture/roadmap.md").read_text().splitlines() if "S-3b" in l)
        tail = line.split("S-3b", 1)[1]
        assert "S-3b, em `main` desde [#84](https://github.com/A11yDevs/sawe/pull/84)" in line
        assert "em revisão" not in tail.lower().split("depois:", 1)[0]
        assert "a S-3c (parâmetros tipados, IR v2 e PDDL novo), aberta só quando um catálogo tiver um caso real e um oráculo" in line
    elif check == "FC-03":
        current = (ROOT / "docs/architecture/current.md").read_text()
        assert "`sawe model verify` verifica um modelo emitido (S-3b" in current
        assert "a forma conferida e `sawe model verify` (S-3b)" in current
        assert current.count("as fatias S-1b2 a S-3b estão em `main`, na tag `v0.9.0`") == 1
    elif check == "FC-04":
        readme = (ROOT / "README.md").read_text()
        assert "| `sawe plan TARGET --profile NAME [--goal G] [--pddl] [--ir] [--bindings]` |" in readme
        assert "| `sawe model verify FILE` |" in readme and "exits 0 only for `verified`" in readme
        assert readme.count("docs/architecture/f06-planning-shadow.md") >= 2
    else:
        agents = (ROOT / "AGENTS.md").read_text()
        assert "Supervised single-step guided execution (`sawe step`, G-1 in `examples/documents` and G-2 in software via `dispatch_pilot.guided_main` in fixtures) is in `main`" in agents
        assert "software guided dispatch (G-2), persistent workflow state" not in agents
        assert "Plan-guided execution (beyond the shadow `sawe plan`), persistent workflow state" not in agents
        assert "PDDL planning, persistent workflow state" not in agents
