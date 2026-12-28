"""The script of a review of the normal flow (docs/specs/sep-0004/parecer-fluxo.py). What is simulated is what test_pilot_review_script.py says."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

import test_pilot_review_script as pilot
from test_documents import needs_opa
from test_grants import unflushed  # noqa: F401 - a fixture that is used by all

FILE = Path(pilot.FILE).with_name("parecer-fluxo.py")
pytestmark = needs_opa


class FlowScene(pilot.Scene):
    """The scene of the pilot, with its machine and its person, answering the script that is beside it."""

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys, monkeypatch)
        spec = importlib.util.spec_from_file_location("parecer_fluxo", FILE)
        self.flow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.flow)
        for name in ("Casa", "agora", "e3b", "Parar", "autoriza", "titulo"):
            setattr(self.flow.base, name, getattr(self.script, name))

    def play(self, action="continue", *more):
        code = self.flow.main([action, "--folder", str(self.folder), *more])
        self.text += self.capsys.readouterr().out
        return code


@pytest.fixture
def scene(tmp_path, capsys, monkeypatch):
    return FlowScene(tmp_path, capsys, monkeypatch)


def test_one_authorization_dispatches_and_publishes_and_nothing_is_left(scene):
    assert scene.begin() == 0, scene.text
    assert scene.play() == 0 and "has not ended yet" in scene.text and len(scene.started) == 1 and scene.effects == ["review", "apply"], scene.text
    scene.finishes()
    assert scene.play() == 0 and "Read the review before you publish it" in scene.text, scene.text
    assert [p["body"] for _, p in scene.posted] == [scene.body.read_text()] and scene.effects == ["review", "apply", "remove"]
    assert not scene.hooks.exists() and "to paste in #103" in scene.text and "OUTSIDE" not in scene.text and "without creating a Run" not in scene.text
    assert re.search("^OK +the review is published by SAWE", scene.report, re.M) and not re.search("M-4|#116|DIFFERENT", scene.report)
    assert "was not done" not in scene.report and not re.search(r"^NO PROOF +\(", scene.report, re.M)
    assert scene.play() == 0 and len(scene.posted) == len(scene.started) == 1  # again: nothing is repeated


def test_only_an_authorization_that_expired_asks_for_another(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.finishes()
    scene.expires()
    assert scene.play() == 0 and scene.effects == ["review", "apply", "publish", "remove"] and len(scene.posted) == 1, scene.text


def test_nothing_is_published_without_a_yes_or_a_text(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.finishes()
    text = scene.body.read_text()
    scene.body.unlink()
    assert scene.play() == 0 and "is not in the worktree" in scene.text and scene.posted == []
    scene.body.write_text(text)
    scene.no = ("publish the text",)
    assert scene.play() == 1 and "Nothing was published" in scene.text and scene.posted == []
