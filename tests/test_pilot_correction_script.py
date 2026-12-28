"""The script that corrects the findings of a review that did not block (docs/specs/sep-0004/piloto-correcao.py).

Orca, OpenCode, GitHub, the clock and the person are simulated. The hosts, the grant, the policy and the journal are the real ones.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from acp_fixtures import H2, PR, finding, proposal, responds_to
from sawe.authorization import parameters_digest
from test_dispatch_contracts_and_pilot import REPO, material
from test_documents import needs_opa
from test_grants import unflushed  # noqa: F401 - a fixture that is used by all
from test_managed import MODEL, TARGET
from test_permissions_opencode import waited  # noqa: F401 - the wait of every test here
from test_pilot_issue_script import IssueScene

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-correcao.py"
pytestmark = needs_opa


class CorrectionScene(IssueScene):
    """A PR with a technical review that did not block, and somebody who answers the script."""

    file = FILE

    def reviewed(self, blocking=False):
        self.pull.report("implementation-report")
        found = [finding(i, blocking=blocking) for i in ("RV-01", "RV-02")]
        self.first = self.pull.report("technical-review", found, channel="comment")

    def begin(self, **change):
        return super().begin(**{"target": TARGET, **change})

    def corrects_now(self, *answered):
        dispatch = self.said()["dispatch"]
        self.older()
        self.deliver(dispatch, H2, "correction-report", [proposal(i) for i in answered], [responds_to(self.first)])
        self.host.finish(dispatch)


@pytest.fixture
def scene(tmp_path, capsys, monkeypatch):
    made = CorrectionScene(tmp_path, capsys, monkeypatch)
    made.reviewed()
    return made


def test_the_findings_that_do_not_block_are_corrected_and_proven(scene):
    assert scene.begin() == 0 and "RV-01" in scene.text and "RV-02" in scene.text and "`correction-report`" in scene.text and scene.effects == [], scene.text
    assert scene.play() == 0 and "has not ended yet" in scene.text and scene.effects == ["apply", "authorize"] and len(scene.started) == 1, scene.text
    grant, said = json.loads(Path(scene.said()["autorizacao"]).read_text()), scene.said()
    assert (grant["target"], grant["capabilities"]) == (TARGET, ["dispatch_developer"]) and len(said["findings"]) == 2
    ref = scene.expected(said["dispatch"])["permissions"]["ref"]
    assert grant["parameters_digest"] == parameters_digest(material("correction", worktree=scene.selector("correction"), permissions=ref,
                                                                    findings=said["findings"], head=said["head"], base=said["base"]))
    scene.corrects_now("RV-01", "RV-02")
    assert scene.play() == 0 and "committed; its objective is proven" in scene.report and "it counts for no criterion of pilots A and B" in scene.text, scene.text
    assert scene.effects == ["apply", "authorize", "remove"] and not scene.rules.exists() and scene.posted == [] and "seen as expected" in scene.report, scene.text
    assert not any(x in scene.report for x in (REPO, MODEL, str(scene.path), str(PR)))


def test_a_finding_that_was_not_answered_proves_nothing(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.corrects_now("RV-01")
    assert scene.play() == 0 and "delivery is not proven" in scene.text and "provada" not in scene.said() and len(scene.started) == 1


def test_a_finding_that_blocks_is_of_the_guided_cycle(tmp_path, capsys, monkeypatch):
    scene = CorrectionScene(tmp_path, capsys, monkeypatch)
    assert scene.begin() == 1 and "no open finding" in scene.text
    scene.reviewed(blocking=True)
    assert scene.begin() == 1 and "piloto-guiado.py" in scene.text and scene.effects == []


def test_a_pr_that_moved_does_not_get_a_developer(scene):
    assert scene.begin() == 0
    scene.pull.head = H2
    assert scene.play() == 1 and scene.started == [] and scene.effects == [] and not scene.rules.exists()


def test_a_dispatch_without_an_answer_is_never_repeated(scene):
    scene.lost = True
    assert scene.begin() == 0
    for _ in range(2):
        assert scene.play() == 0 and "is not started again" in scene.text and len(scene.started) == 1
