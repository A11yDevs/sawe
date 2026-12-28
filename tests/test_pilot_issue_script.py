"""The script that takes an issue to a delivered PR (docs/specs/sep-0004/piloto-implementacao.py): D-120-22 of 1.2.0.

Orca, OpenCode, GitHub, the clock and the person are simulated. The hosts, the grant, the policy and the journal are the real ones.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from acp_fixtures import H1, PR
from sawe.authorization import parameters_digest
from test_dispatch_contracts_and_pilot import AGENT, ISSUE_TARGET, REPO, material
from test_documents import needs_opa
from test_grants import unflushed  # noqa: F401 - a fixture that is used by all
from test_managed import ISSUE, MODEL, TARGET
from test_permissions_opencode import waited  # noqa: F401 - the wait of every test here
from test_pilot_guided_script import WHEEL, Scene
from test_pilot_review_script import BEGINS, begins

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-implementacao.py"
pytestmark = needs_opa


class IssueScene(Scene):
    """An open issue, the worktree of a developer, and somebody who answers the script."""

    file, lives = FILE, True

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys, monkeypatch)
        config = json.loads((path / "profiles/p.json").read_text())["config"]
        config["operations"]["purposes"]["implementation"]["permissions"] = "code"
        self.with_config(operations=config["operations"])
        self.grant.unlink()
        self.trees = [{**tree, "branch": "refs/heads/topic", "head": H1, "linkedIssue": None, "linkedPR": None} for tree in self.trees]
        self.state_of_issue, self.closes, self.decision = "OPEN", [], str(PR)
        self.rules = self.folders["correction"] / ".opencode/opencode.json"

    def gh(self, args):
        if args[1:3] == ["issue", "view"]:
            return json.dumps({"number": int(args[3]), "state": self.state_of_issue, "title": "An issue", "url": "u", "milestone": None,
                               "closedByPullRequestsReferences": [{"number": n} for n in self.closes]})
        if args[1] == "api" and "/timeline" in args[2]:
            return "[[]]"
        answer = super().gh(args)
        if args[1:3] == ["pr", "view"] and "headRefName" in args[-1] and "milestone" in args[-1]:
            return json.dumps({**json.loads(answer), "headRefName": "topic", "milestone": None})
        return answer

    def begin(self, **change):
        given = {"repo": REPO, "profile": "p", "target": ISSUE_TARGET, "agent": AGENT, "model": MODEL, "worktree": self.selector("correction"),
                 "wheel-sha256": WHEEL}
        return self.play("prepare", *(x for k, v in {**given, **change}.items() for x in (f"--{k}", v)))

    def develops(self, opens=True):
        dispatch = self.said()["dispatch"]
        if opens:
            self.open_pull(dispatch)
        self.deliver(dispatch)
        self.host.finish(dispatch)

    @property
    def report(self):
        return self.text[self.text.rindex("--- report"):]


@pytest.fixture
def scene(tmp_path, capsys, monkeypatch):
    return IssueScene(tmp_path, capsys, monkeypatch)


def test_from_the_issue_to_a_delivery_that_is_proven(scene):
    assert scene.begin() == 0 and "Put this text in the task" in scene.text and scene.effects == [], scene.text
    assert scene.play() == 0 and "has not ended yet" in scene.text and scene.effects == ["apply", "authorize"] and len(scene.started) == 1, scene.text
    grant = json.loads(Path(scene.said()["autorizacao"]).read_text())
    assert (grant["target"], grant["capabilities"]) == (ISSUE_TARGET, ["dispatch_developer"])
    ref = scene.expected(scene.said()["dispatch"])["permissions"]["ref"]
    assert grant["parameters_digest"] == parameters_digest(material("implementation", kind="issue", number=ISSUE, worktree=scene.selector("correction"), permissions=ref))
    scene.develops()
    assert scene.play() == 0 and "seen as expected" in scene.report and "it counts for no criterion of pilots A and B" in scene.report, scene.text
    assert "opened by this operation" in scene.report and "committed; its objective is proven" in scene.report and "technical_review" in scene.report
    assert TARGET in scene.text and "its eligibility for pilot A is decided now" in scene.text
    assert scene.effects == ["apply", "authorize", "remove"] and not scene.rules.exists() and len(scene.started) == 1 and scene.posted == []
    assert not any(x in scene.report for x in (REPO, MODEL, str(scene.path), str(PR)))


@pytest.mark.parametrize("body, closing, says", [
    ("Part of the work", [], "said by the maintainer"), (f"Fixes #{ISSUE}", [], "its text says that it closes the issue"), ("", [ISSUE], "GitHub links it to the issue")])
def test_a_pr_that_sawe_did_not_see_being_opened_is_told_by_how_it_is_known(scene, body, closing, says):
    assert scene.begin() == 0 and scene.play() == 0
    scene.pull.body, scene.pull.closing = body, closing
    scene.develops(opens=False)
    scene.decision = ""
    assert scene.play() == 0 and "There is no PR yet" in scene.text and "3. PR" not in str(scene.said()["relato"])
    scene.decision, scene.no = str(PR), ("record in the journal",)
    assert scene.play() == 0 and "cannot be verified" in scene.text
    scene.no = ()
    assert scene.play() == 0 and "STATED" in scene.report and says in scene.report and "objective is proven" in scene.report, scene.text
    assert "did not prove who opened it" in scene.report and "opened by this operation" not in scene.report


@pytest.mark.parametrize("state, closes, says", [("CLOSED", [], "has to be an open issue"), ("OPEN", [PR], "already knows a PR")])
def test_an_issue_that_is_closed_or_has_a_pr_does_not_begin(scene, state, closes, says):
    scene.state_of_issue, scene.closes = state, closes
    assert scene.begin() == 1 and says in scene.text and scene.effects == []


def test_a_pr_is_not_an_issue(scene):
    assert scene.begin(target=TARGET) == 1 and "has to be an open issue" in scene.text


def test_it_does_not_begin_without_what_only_a_person_knows(scene):
    scene.legitimate = "no"
    assert scene.begin() == 1 and scene.play() == 1 and "The preparation did not end" in scene.text and scene.effects == []


@pytest.mark.parametrize("no", ["write in the worktree", "start ONE"])
def test_every_effect_has_a_no_and_can_be_asked_again(scene, no):
    scene.no = (no,)
    assert scene.begin() == 0 and scene.play() == 1 and scene.started == []
    scene.no = ()
    assert scene.play() == 0 and len(scene.started) == 1 and scene.effects.count("authorize") == 1


def test_another_word_authorizes_nothing(scene):
    scene.word = "yes\n"
    assert scene.begin() == 0 and scene.play() == 1 and "Nothing was authorized" in scene.text and scene.started == []


def test_the_issue_is_looked_at_again_before_the_developer_starts(scene):
    assert scene.begin() == 0
    scene.closes = [PR]
    assert scene.play() == 1 and "already knows a PR" in scene.text and scene.started == []
    assert scene.effects == [] and not scene.rules.exists() and "autorizacao" not in scene.said()


def test_the_issue_is_looked_at_once_more_after_the_authorization(scene, monkeypatch):
    real = scene.script.Casa.exata

    def slow(house, *given):
        made = real(house, *given)
        scene.state_of_issue = "CLOSED"
        return made
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "exata", slow)
    assert scene.play() == 1 and "has to be an open issue" in scene.text and scene.started == [] and scene.effects == ["apply", "authorize"]


@pytest.mark.parametrize("cleaned", [False, True])
def test_beginning_again_does_not_forget_whose_the_permissions_are(scene, cleaned):
    """R157-03: they were written, and the person did not authorize. Another "prepare" is refused, and "clean" still takes them out."""
    scene.word = "no\n"
    assert scene.begin() == 0 and scene.play() == 1 and scene.rules.exists() and scene.said()["regras"]["state"] == "applied"
    if cleaned:
        assert scene.play("clean") == 0 and not scene.rules.exists()
    before = scene.said()
    assert scene.begin() == 1 and "already a pilot in progress" in scene.text and scene.said() == before
    assert scene.play("clean") == 0 and not scene.rules.exists() and scene.effects.count("remove") == 1


def test_an_authorization_about_to_expire_is_given_again(scene):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1
    scene.no, scene.later = (), 2 * 3600
    assert scene.play() == 0 and scene.effects.count("authorize") == 2 and len(scene.started) == 1


def test_a_dispatch_without_an_answer_is_never_repeated(scene):
    scene.lost = True
    assert scene.begin() == 0
    for _ in range(2):
        assert scene.play() == 0 and "is not started again" in scene.text and len(scene.started) == 1
    assert "DIFFERENT" in scene.said()["relato"]["2. developer dispatched from the issue"]


def test_an_interruption_never_dispatches_twice(scene, monkeypatch):
    real = scene.script.Casa.despacho

    def cut(house, args, authorization):
        real(house, args, authorization)
        if "--live" in args:
            raise KeyboardInterrupt
        return 0
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "despacho", lambda h, a, g: cut(h, a, g) if "--live" in a else real(h, a, g))
    assert scene.play() == 1 and len(scene.started) == 1 and "dispatch" not in scene.said()
    monkeypatch.setattr(scene.script.Casa, "despacho", real)
    assert scene.play() == 0 and scene.said()["dispatch"] and len(scene.started) == 1


def test_an_operation_that_a_person_closed_takes_another_task_and_authorization(scene):
    assert scene.begin() == 0 and scene.play() == 0
    first = scene.said()["operacao"]
    scene.host.finish(scene.said()["dispatch"], "failed", "exited")
    scene.journal.mark(first, "failed")
    assert scene.play() == 0 and "another attempt supersedes it" in scene.text and len(scene.started) == 1
    assert "DIFFERENT" in scene.said()["relato"]["4. implementation ended with its objective proven"]
    assert scene.play() == 0 and len(scene.started) == 2 and scene.effects.count("authorize") == 2, scene.text
    assert next(o for o in scene.journal.every() if o["operation_id"] == scene.said()["operacao"])["parameters"].count(first) == 1


def test_a_failure_that_tracking_sees_is_in_the_report(scene, monkeypatch):
    assert scene.begin() == 0 and scene.play() == 0
    monkeypatch.setattr(scene.entry.Implementacao, "acompanhar", lambda pilot: {
        "state": "failed", "observation": {"worker": {"status": "ended"}, "objective": {"status": "unmet"}}})
    assert scene.play() == 0 and "ended failed" in scene.text and scene.play("report") == 0
    assert "DIFFERENT" in scene.report and "the operation is failed; its objective is unmet" in scene.report


def test_a_developer_that_delivered_nothing_does_not_go_on(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.open_pull(scene.said()["dispatch"])
    scene.host.finish(scene.said()["dispatch"])
    assert scene.play() == 0 and "no review begins from it" in scene.text and "seguinte" not in scene.said() and scene.rules.exists(), scene.text


@pytest.mark.parametrize("state, says", BEGINS)
def test_a_worker_that_begins_while_the_person_answers_stops_the_cleaning(scene, monkeypatch, state, says):
    assert scene.begin() == 0 and scene.play() == 0
    scene.develops()

    def meanwhile(effect):
        if "take out" in effect:
            begins(scene, scene.selector("correction"), state, monkeypatch)
    scene.before_yes = meanwhile
    assert scene.play() == 0 and says in scene.text and scene.rules.exists() and "remove" not in scene.effects, scene.text


def test_another_wheel_and_the_folder_of_another_pilot_are_refused(scene):
    assert scene.begin() == 0
    scene.installed = ("1.2.0rc1", "cd" * 32, [])
    assert scene.play() == 1 and scene.effects == []
    (scene.folder / "piloto.json").write_text(json.dumps({"repo": REPO, "developer_agent": "x"}))
    assert scene.play() == 1 and "of another pilot" in scene.text


def test_a_python_without_sawe_is_told_without_a_traceback(tmp_path):
    given = {"repo": REPO, "alvo": ISSUE_TARGET, "agent": "a", "model": "m", "worktree": "id:x", "preparado": True, "sha": WHEEL, "profile": "p"}
    (tmp_path / "piloto.json").write_text(json.dumps(given))
    done = subprocess.run([sys.executable, "-I", "-S", str(FILE), "continue", "--folder", str(tmp_path)], capture_output=True, text=True, check=False)
    assert done.returncode == 1 and "this Python does not have SAWE" in done.stdout and done.stderr == ""
