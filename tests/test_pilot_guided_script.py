"""The script of pilot B of 1.2.0 (docs/specs/sep-0004/piloto-guiado.py): V1-05b, with RC-Q03, RC-Q05 and RC-Q06.

Orca, OpenCode, GitHub, the clock and the person are simulated. The hosts, the plan, the grants, the policy and the journal are the real ones.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from acp_fixtures import H3
from sawe import cli
from sawe_orca import grants, review_pilot
from sawe_orca.dispatch_pilot import guided_main, permissions_main, pilot_main
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca, OrcaError
from test_dispatch_contracts_and_pilot import AGENT, REPO, TASK, TOKEN, Knows, Wire
from test_documents import needs_opa
from test_grants import Reached, Typed, unflushed  # noqa: F401 - a fixture that is used by all
from test_guided_permissions import Workshop
from test_managed import MODEL, TARGET
from test_pilot_review_script import BEGINS, begins
from test_permissions_opencode import waited  # noqa: F401 - the wait of every test here
from test_software_guided_step import blocking, verdict

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-guiado.py"
WHEEL = "ab" * 32
pytestmark = needs_opa


class Scene(Workshop):
    """A blocked PR, two worktrees, and somebody who answers the script."""

    file, lives = FILE, False  # the script, and whether it dispatches by the host that is not guided

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys)
        for name in ("piloto_e3b", "piloto_parecer", "piloto_guiado"):
            monkeypatch.setitem(sys.modules, name, None)
        spec = importlib.util.spec_from_file_location("piloto", self.file)
        self.entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.entry)
        self.script = getattr(self.entry, "guiado", self.entry)
        self.folder, self.body = path / "folder", self.folders["reassessment"] / "review.md"
        self.text, self.no, self.word, self.decision, self.legitimate, self.later = "", (), "AUTHORIZE\n", "merged", "yes", 0
        self.effects, self.before_yes, self.lost, self.installed = [], lambda effect: None, False, ("1.2.0rc1", WHEEL, [])
        self.serves, self.given = "developer", 0
        scene = self

        class House(self.script.Casa):
            def __init__(self, given):
                self.dado, self.config, self.estado = given, scene.path, scene.state

            def runtime(self):
                found = scene.hosted()
                found.model_readers, found.reach = {AGENT: Knows(MODEL)}, Reached
                return found

            def permissoes(self, args):
                scene.effects += [args[0]] if args[0] in ("apply", "remove") else []
                return permissions_main(args, **self.fixo, runtime=self.runtime())

            def despacho(self, args, autorizacao):
                assert scene.lives or "--live" not in args, "this script dispatches only by the guided step"
                return pilot_main(args, **self.fixo, authorization=autorizacao, runtime=self.runtime())

            def passo(self, args, autorizacao):
                return guided_main(args, **self.fixo, authorization=autorizacao, runtime=self.runtime())

            def publicacao(self, args, autorizacao):
                runtime = review_pilot.pilot_runtime(REPO, lambda: TOKEN, **scene.transports(), validator=scene.validate, runtimes={}, send=Wire(scene))
                return review_pilot.pilot_main(args, **self.fixo, authorization=autorizacao, credential=lambda: TOKEN, runtime=runtime)

            def exata(self, proposta, saida, *kind):
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(sys, "stdin", Typed(scene.word))
                    patch.setattr(sys, "stderr", scene.screen)
                    made = super().exata(proposta, saida, *kind)
                scene.effects.append("authorize")
                return made

            def autorizar(self, args):
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(sys, "stdin", Typed(scene.word))
                    patch.setattr(sys, "stderr", scene.screen)
                    code = grants.main([*args, "--profile", "p", "--config-dir", str(self.config), "--state-dir", str(self.estado)],
                                       orca=Orca(runner=scene.orca), github=GitHub(runner=scene.gh), reach=Reached, validator=scene.validate)
                scene.effects += [args[0]] if code == 0 else []
                return code

            def sawe(self, args):
                return cli.main(["--config-dir", str(self.config), "--state-dir", str(self.estado), *args], runtimes=[self.runtime()])

        self.screen = Typed()
        monkeypatch.setattr(self.script, "Casa", House)
        monkeypatch.setattr(self.script.parecer, "agora", lambda: time.time() + self.later)
        for name, value in (("perguntar", self.person), ("instalado", lambda: self.installed), ("pastas", lambda: (self.path, self.state)),
                            ("rodar", lambda args, folder: (0, f"{args[0]} 2.6.7"))):
            monkeypatch.setattr(self.script.e3b, name, value)

    def gh(self, args):
        return "" if args[1:3] == ["auth", "status"] else super().gh(args)

    def orca(self, args):
        if args[1] == "status":
            return {"ok": True, "result": {"app": {"running": True}}}
        if self.lost and args[1:3] == ["orchestration", "worker-start"]:
            self.started.append(args)
            raise OrcaError("orca orchestration worker-start timed out")
        return super().orca(args)

    def person(self, text):
        said = self.capsys.readouterr().out
        self.text += said
        if "state it" in text:
            return self.legitimate
        if text.startswith("Type"):
            effect = said[said.rindex("EFFECT"):]
            if any(word in effect for word in self.no):
                return "no"
            self.before_yes(effect)
            return "yes"
        return self.names(text) if "id of the task" in text else self.decision

    def names(self, text):
        """A new task for each worker, as Orca asks for."""
        self.given += 1
        name = TASK if self.given == 1 else f"{TASK}_{self.given}"
        self.tasks += [] if name in self.tasks else [name]  # of the Run of the terminal
        return name

    def play(self, action="continue", *more):
        code = self.entry.main([action, "--folder", str(self.folder), *more])
        self.text += self.capsys.readouterr().out
        return code

    def begin(self, **change):
        given = {"repo": REPO, "profile": "p", "target": TARGET, "body-file": str(self.body), "wheel-sha256": WHEEL}
        for who, purpose in (("developer", "correction"), ("architect", "reassessment")):
            given.update({f"{who}-agent": AGENT, f"{who}-model": MODEL, f"{who}-worktree": self.selector(purpose)})
        return self.play("prepare", *(x for k, v in {**given, **change}.items() for x in (f"--{k}", v)))

    def said(self):
        return json.loads((self.folder / "piloto.json").read_text())

    @property
    def report(self):
        return "\n".join(self.said().get("relato", {}).values())

    def developer_corrects(self):
        self.corrects(self.said()["correction"]["dispatch"])
        self.serves = "architect"

    def architect_writes(self):
        self.older()  # after the correction was tracked: its report is of its own time
        self.body.write_text(verdict(self))
        self.host.finish(self.said()["reassessment"]["dispatch"])

    def operations(self):
        return self.counts()[0]


@pytest.fixture
def scene(tmp_path, capsys, monkeypatch):
    made = Scene(tmp_path, capsys, monkeypatch)
    blocking(made)
    return made


def reassessing(scene):
    assert scene.begin() == 0 and scene.play() == 0, scene.text
    assert len(scene.started) == 1, scene.text
    scene.developer_corrects()
    assert scene.play() == 0 and len(scene.started) == 2, scene.text


def test_the_whole_cycle_has_three_effects_each_with_its_authorization(scene):
    reassessing(scene)
    assert "nothing to publish yet (worker: running)" in scene.text and scene.posted == []
    scene.architect_writes()
    assert scene.play() == 0, scene.text
    assert [p["body"] for _, p in scene.posted] == [scene.body.read_text()] and len(scene.started) == 2
    assert scene.effects == ["apply", "authorize", "apply", "authorize", "publish", "remove", "remove"]
    ids = [json.loads(Path(scene.said()[x]["autorizacao"]).read_text())["authority_id"] for x in ("correction", "reassessment")]
    assert len({*ids, json.loads(Path(scene.said()["outra"]).read_text())["authority_id"]}) == 3
    lines = scene.report.splitlines()
    assert [re.split(r"\s{2,}| (?=\d\.)", line)[0] for line in lines] == ["OK", "STATED", *["OK"] * 7, "STATED"], scene.report
    assert "goal_satisfied" in scene.report and "to paste in #103" in scene.text and "seen as expected" in scene.text
    for private in (str(scene.path), REPO, MODEL, "op_", "RV-01"):
        assert private not in scene.report
    assert scene.play() == 0 and len(scene.posted) == 1 and len(scene.started) == 2  # again: nothing is repeated


def test_the_first_thing_is_a_refusal_that_records_nothing(scene):
    seen = []
    scene.before_yes = lambda effect: seen.append((effect.split("\n")[0], scene.operations(), "0. confirmation" in scene.text))
    assert scene.begin() == 0 and scene.play() == 0
    assert re.search("^OK +0. confirmation of another proposal refused: proposal_changed; new operations in the journal: 0", scene.report, re.M)
    assert [(n, refused) for effect, n, refused in seen if "start ONE" in effect] == [(0, True)]


def test_the_screen_shows_what_is_authorized_and_the_word_is_needed(scene):
    scene.word = "yes\n"
    assert scene.begin() == 0 and scene.play() == 1 and "Nothing was authorized" in scene.text and scene.operations() == 0
    for shown in (TARGET, "RV-01", scene.selector("correction"), MODEL, "may, without asking", "exclusive use of the worktree"):
        assert shown in scene.screen.shown, shown
    assert not re.search(r"\bAUTHORIZE\b", FILE.read_text().split('"""', 2)[2])


@pytest.mark.parametrize("legitimate", ["", "no", "maybe"])
def test_without_a_legitimate_occasion_there_is_no_pilot(scene, legitimate):
    scene.legitimate = legitimate
    assert scene.begin() == 1 and scene.play() == 1 and "The preparation did not end" in scene.text and scene.effects == []


def test_a_pr_without_a_block_is_no_occasion(tmp_path, capsys, monkeypatch):
    scene = Scene(tmp_path, capsys, monkeypatch)
    assert scene.begin() == 1 and "There is no occasion here" in scene.text and scene.effects == []


def test_one_worktree_for_both_is_refused(scene):
    assert scene.begin(**{"architect-worktree": scene.selector("correction")}) == 1 and "different worktrees" in scene.text


def test_rc_q03_a_next_before_the_yes_stops_it_and_the_next_run_proposes_again(scene):
    """What piloto-e3b.py would do to a proposal that is on the screen."""
    def interferes(effect):
        if "start ONE" in effect:
            scene.next()
            scene.before_yes = lambda effect: None
    scene.before_yes = interferes
    assert scene.begin() == 0 and scene.play() == 0 and "proposal_changed" in scene.text and "Nothing was reserved" in scene.text
    assert scene.started == [] and scene.operations() == 0
    assert scene.play() == 0 and len(scene.started) == 1 and scene.effects.count("authorize") == 1  # the same authorization covers it


def test_a_head_that_moved_before_the_yes_starts_nothing(scene):
    scene.before_yes = lambda effect: setattr(scene.pull, "head", H3) if "start ONE" in effect else None
    assert scene.begin() == 0 and scene.play() == 0 and scene.started == [] and scene.operations() == 0


@pytest.mark.parametrize("no", ["write in the worktree", "start ONE developer"])
def test_every_effect_has_a_no_and_can_be_asked_again(scene, no):
    scene.no = (no,)
    assert scene.begin() == 0 and scene.play() == 1 and scene.started == [] and scene.operations() == 0
    scene.no = ()
    assert scene.play() == 0 and len(scene.started) == 1


def test_the_publication_has_a_no(scene):
    reassessing(scene)
    scene.architect_writes()
    scene.no = ("publish the text",)
    assert scene.play() == 1 and scene.posted == []
    scene.no = ()
    assert scene.play() == 0 and len(scene.posted) == 1


def test_a_call_that_may_have_been_made_is_never_repeated(scene):
    scene.lost = True
    assert scene.begin() == 0 and scene.play() == 0 and "it is not started again" in scene.text, scene.text
    scene.lost = False
    assert scene.play() == 0 and len(scene.started) == 1 and scene.operations() == 1
    assert re.search("^DIFFERENT 1. correction dispatched: the operation is uncertain", scene.report, re.M)
    assert "has not ended yet" in scene.text or scene.play("report") == 0 and "has not ended yet" in scene.text


def test_an_interruption_never_dispatches_twice(scene, monkeypatch):
    real = scene.script.Guiado.nova_operacao

    def stopped(pilot, *_):
        raise KeyboardInterrupt
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Guiado, "nova_operacao", stopped)
    assert scene.play() == 1 and len(scene.started) == 1
    monkeypatch.setattr(scene.script.Guiado, "nova_operacao", real)
    assert scene.play() == 0 and len(scene.started) == 1 and scene.said()["correction"]["dispatch"]


def test_an_interruption_never_publishes_twice(scene, monkeypatch):
    reassessing(scene)
    scene.architect_writes()
    real = scene.script.Guiado.acompanhar
    monkeypatch.setattr(scene.script.Guiado, "acompanhar", lambda pilot: {})
    assert scene.play() == 0 and len(scene.posted) == 1 and "publicada" not in scene.said()
    monkeypatch.setattr(scene.script.Guiado, "acompanhar", real)
    assert scene.play() == 0 and len(scene.posted) == 1 and re.search("^OK +3. reassessment ended", scene.report, re.M), scene.report


def test_a_worker_that_failed_is_superseded_by_another_authorized_attempt(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.host.finish(scene.said()["correction"]["dispatch"], "failed", "exited")
    assert scene.play() == 0 and "ended failed" in scene.text and len(scene.started) == 1, scene.text
    assert scene.play() == 0 and len(scene.started) == 2 and scene.effects.count("authorize") == 2, scene.text
    scene.developer_corrects()
    assert scene.play() == 0 and re.search("^OK +1. correction ended", scene.report, re.M), scene.report


def test_an_operation_that_a_human_gave_up_is_superseded(scene):
    reassessing(scene)
    scene.host.finish(scene.said()["reassessment"]["dispatch"], "cancelled", "exited")
    assert scene.play() == 0 and "ended without success" in scene.text and len(scene.started) == 2, scene.text
    scene.journal.abandon(scene.said()["reassessment"]["operacao"], "given up", authority={"id": "human-1"})
    assert scene.play() == 0 and "ended abandoned" in scene.text and len(scene.started) == 2, scene.text
    assert scene.play() == 0 and len(scene.started) == 3, scene.text
    scene.architect_writes()
    assert scene.play() == 0 and len(scene.posted) == 1 and scene.said()["provada"], scene.text


def test_a_correction_that_delivered_nothing_does_not_go_on(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.host.finish(scene.said()["correction"]["dispatch"])
    assert scene.play() == 0 and len(scene.started) == 1 and "the reassessment does not begin" in scene.text, scene.text
    assert not re.search("^OK +1. correction ended", scene.report, re.M) and "seen as expected" not in scene.text


def test_the_merge_is_only_asked_about(scene):
    reassessing(scene)
    scene.architect_writes()
    scene.decision = ""
    assert scene.play() == 0 and re.search("^NO PROOF +5. human decision on the merge: not taken yet", scene.report, re.M)
    assert "has not ended yet" in scene.text.rsplit("to paste in", 1)[1]
    scene.decision = "not-merged"
    assert scene.play() == 0 and re.search("^STATED +5. human decision on the merge: not-merged", scene.report, re.M)


def test_a_pilot_that_stops_for_good_can_be_cleaned(scene):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1 and 'run "clean"' in scene.text
    file = scene.folders["correction"] / ".opencode/opencode.json"
    assert file.exists() and scene.play("clean") == 0 and not file.exists() and scene.effects.count("remove") == 1


def test_another_wheel_in_the_middle_stops_the_cycle(scene):
    """The three operations use the same wheel (V1-D10, D-120-19)."""
    assert scene.begin() == 0 and scene.play() == 0
    scene.developer_corrects()
    scene.installed = ("1.2.0rc2", "cd" * 32, [])
    assert scene.play() == 1 and "from another wheel" in scene.text and len(scene.started) == 1


def test_the_folder_of_the_other_pilot_is_not_used(scene):
    scene.folder.mkdir()
    (scene.folder / "piloto.json").write_text(json.dumps({"repo": REPO, "autorizacao": "x"}))
    assert scene.begin() == 1 and "already a pilot in progress" in scene.text and scene.play() == 1 and "of another pilot" in scene.text


def test_a_python_without_sawe_is_told_without_a_traceback(tmp_path):
    (tmp_path / "piloto.json").write_text(json.dumps({"developer_agent": "x", "preparado": True, "sha": WHEEL, "profile": "p"}))
    done = subprocess.run([sys.executable, "-I", "-S", str(FILE), "continue", "--folder", str(tmp_path)], capture_output=True, text=True, check=False)
    assert done.returncode == 1 and "this Python does not have SAWE" in done.stdout and done.stderr == ""


def test_a_concurrent_operation_is_never_taken_for_the_one_of_the_pilot(scene, monkeypatch):
    """R157-02: the step reserves nothing, and somebody else's correction of the same PR and profile appears meanwhile."""
    real = scene.script.Casa.passo

    def step(house, args, authorization):
        if "--live" not in args or scene.effects.count("authorize") == 0:
            return real(house, args, authorization)
        scene.journal.reserve(operation_key="other", capability="dispatch_developer", target=TARGET, parameters={"purpose": "correction"},
                              profile="p", authority_id="somebody-else", executor="orca")
        print(json.dumps({"status": "refused", "reasons": [{"code": "busy"}]}))
        return 2
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "passo", step)
    assert scene.play() == 0 and "Nothing was reserved or started" in scene.text and "It is not of this pilot" in scene.text, scene.text
    assert "operacao" not in scene.said()["correction"] and "1. correction dispatched" not in scene.report and scene.started == []


def test_permissions_stay_while_a_worker_may_need_them(scene):
    """R157-03: "clean" in the middle takes nothing from the developer that is working, and takes it when it ended."""
    file = scene.folders["correction"] / ".opencode/opencode.json"
    assert scene.begin() == 0 and scene.play() == 0
    assert scene.play("clean") == 0 and "a worker of this worktree has not ended" in scene.text and file.exists() and "remove" not in scene.effects
    scene.host.finish(scene.said()["correction"]["dispatch"], "failed", "exited")
    assert scene.play("clean") == 0 and not file.exists() and scene.effects.count("remove") == 1, scene.text


@pytest.mark.parametrize("state, says", BEGINS)
def test_a_worker_that_begins_while_the_person_answers_stops_the_cleaning(scene, monkeypatch, state, says):
    """The rest of R157-03 is inherited, for each worktree by itself."""
    reassessing(scene)
    scene.architect_writes()
    files = {name: folder / ".opencode/opencode.json" for name, folder in scene.folders.items()}

    def meanwhile(effect):
        if "take out" in effect:
            scene.before_yes = lambda effect: None
            begins(scene, scene.selector("correction"), state, monkeypatch)
    scene.before_yes = meanwhile
    assert scene.play() == 0 and says in scene.text and files["correction"].exists() and not files["reassessment"].exists(), scene.text
    assert scene.effects.count("remove") == 1 and scene.said()["regras_correction"]["state"] == "applied"


def test_a_publication_that_stopped_before_the_call_is_asked_for_again(scene, monkeypatch):
    """R157-05, in the guided pilot."""
    reassessing(scene)
    scene.architect_writes()
    real = scene.script.Casa.publicacao

    def stopped(house, args, authorization):
        if "--live" in args:
            raise KeyboardInterrupt
        return real(house, args, authorization)
    monkeypatch.setattr(scene.script.Casa, "publicacao", stopped)
    assert scene.play() == 1 and scene.posted == [] and scene.said()["publicando"]
    monkeypatch.setattr(scene.script.Casa, "publicacao", real)
    assert scene.play() == 0 and "Nothing was sent" in scene.text and len(scene.posted) == 1 and "seen as expected" in scene.text, scene.text


def test_a_criterion_without_a_line_is_told(scene):
    """R157-04: whatever the reason, what is not in the report is in its end."""
    reassessing(scene)
    scene.architect_writes()
    assert scene.play() == 0 and "seen as expected" in scene.text
    said = scene.said()
    del said["relato"]["0. confirmation of another proposal refused"]
    (scene.folder / "piloto.json").write_text(json.dumps(said))
    assert scene.play("report") == 0
    last = scene.text.rsplit("to paste in", 1)[1]
    assert "NO PROOF  0. confirmation of another proposal refused: it was not done" in last and "0 DIFFERENT, 1 NO PROOF" in last and "seen as expected" not in last


def test_a_task_that_already_had_a_worker_is_not_taken_again(scene):
    """The task of the correction, given for the reassessment: Orca would refuse it after the operation was reserved."""
    assert scene.begin() == 0 and scene.play() == 0, scene.text
    data = scene.said()
    used = data.pop("tarefas")[0]  # a folder of before this list, too
    (scene.folder / "piloto.json").write_text(json.dumps(data))
    scene.names = lambda text: used
    scene.developer_corrects()
    assert scene.play() == 0 and f"{used} already had a worker" in scene.text, scene.text
    assert len(scene.started) == 1 and scene.effects.count("authorize") == 1 and scene.operations() == 1


def test_a_start_that_orca_refused_goes_on_with_another_task_once_settled(scene, monkeypatch):
    assert scene.begin() == 0 and scene.play() == 0, scene.text
    scene.developer_corrects()
    data, real = scene.said(), scene.orca
    first, worked = data["correction"]["tarefa"], data["correction"]["dispatch"]
    data["reassessment"] = {"tarefa": first}  # as the script of before left it
    (scene.folder / "piloto.json").write_text(json.dumps(data))

    def refuses(args):
        if args[1:3] == ["orchestration", "worker-start"]:
            raise OrcaError(f"orca orchestration worker-start exited 1 (task_not_startable): Task {first} is completed")
        if args[1:3] == ["orchestration", "dispatch-show"]:
            return {"ok": True, "result": {"dispatch": {"id": worked, "task_id": first, "status": "completed"}}}
        return real(args)
    monkeypatch.setattr(scene, "orca", refuses)
    assert scene.play() == 0 and "without a receipt" in scene.report and "it is not started again" in scene.text, scene.text
    data = scene.said()
    operation = next(o for o in scene.script.Casa(data).operacoes() if o["state"] == "uncertain")
    later = time.time() + 600
    monkeypatch.setattr(time, "time", lambda: later)
    given = scene.path / "settle.json"
    assert scene.script.Casa(data).autorizar(["settle", operation["operation_id"], "--output", str(given)]) == 0, scene.capsys.readouterr()
    code = scene.script.Casa(data).sawe(["operation", "recover", operation["operation_id"], "--profile", "p", "--not-started",
                                         "--reason", "Orca refused the task", "--authorization", str(given)])
    assert code == 0, scene.capsys.readouterr()
    monkeypatch.setattr(scene, "orca", real)
    assert scene.play() == 0 and "ended not_committed" in scene.text and len(scene.started) == 1, scene.text
    assert scene.play() == 0 and len(scene.started) == 2, scene.text
    assert scene.said()["reassessment"]["tarefa"] != first
    assert re.search("^OK +2. reassessment dispatched", scene.report, re.M), scene.report
