"""The script of the pilot of a review (docs/specs/sep-0004/piloto-parecer.py): M-4 and what 1.2.0 still has to prove.

Orca, GitHub, the clock and the person are simulated. The hosts, the grants, the policy and the journal are the real ones.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from acp_fixtures import H2
from sawe import cli
from sawe.journal import JournalReading
from sawe_orca import grants, review_pilot
from sawe_orca.dispatch_pilot import permissions_main
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.permissions import OPENCODE
from test_dispatch_contracts_and_pilot import AGENT, REPO, TASK, TOKEN, Knows, Wire
from test_documents import needs_opa
from test_grants import Reached, Typed, unflushed  # noqa: F401 - a fixture that is used by all
from test_managed import MODEL, TARGET
from test_permissions import SET, Ruled
from test_review_receipt import CONTRACTED, written

FILE = Path(__file__).parents[1] / "docs/specs/sep-0004/piloto-parecer.py"
RUN, OUTSIDE = "run_1", None
pytestmark = needs_opa


class Scene(Ruled):
    """A worktree, a profile that gives the review a set, and somebody who answers the script."""

    agent = "antigravity"

    def __init__(self, path, capsys, monkeypatch):
        super().__init__(path, capsys)
        self.gives({**SET, "write": ["parecer.md", ".scratch"], "run": [], "must": []})
        spec = importlib.util.spec_from_file_location("piloto_parecer", FILE)
        self.script = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, "piloto_e3b", None)
        spec.loader.exec_module(self.script)
        self.folder, self.body = path / "pasta", self.tree / "parecer.md"
        self.text, self.no, self.word, self.outside, self.refuses, self.later = "", (), "AUTORIZO\n", True, False, 0
        self.task = TASK
        self.tls, self.effects = True, []
        scene = self

        class House(self.script.Casa):
            def __init__(self, given):
                self.dado, self.config, self.estado = given, scene.path, scene.state

            def runtime(self):
                found = scene.runtime()
                found.model_readers = dict.fromkeys((AGENT, "antigravity", OPENCODE), Knows(MODEL))
                found.reach = scene.reached
                return found

            def permissoes(self, args):
                scene.effects += [args[0]] if args[0] in ("apply", "remove") else []
                return permissions_main(args, **self.fixo, runtime=self.runtime())

            def publicacao(self, args, autorizacao):
                runtime = review_pilot.pilot_runtime(REPO, lambda: TOKEN, **scene.transports(), validator=scene.validate, runtimes={}, send=Wire(scene))
                return review_pilot.pilot_main(args, **self.fixo, authorization=autorizacao, credential=lambda: TOKEN, runtime=runtime)

            def autorizar(self, args):
                screen = Typed()
                state = [] if args[0] == "review" else ["--state-dir", str(self.estado)]
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(sys, "stdin", Typed(scene.word))
                    patch.setattr(sys, "stderr", screen)
                    code = grants.main([*args, "--profile", "p", "--config-dir", str(self.config), *state], orca=Orca(runner=scene.orca),
                                       github=GitHub(runner=scene.gh), reach=Reached, validator=scene.validate,
                                       model_readers=dict.fromkeys((AGENT, "antigravity", OPENCODE), Knows(MODEL)))
                scene.effects += [args[0]] if code == 0 else []
                return code

            def sawe(self, args):
                return cli.main(["--config-dir", str(self.config), "--state-dir", str(self.estado), *args], runtimes=[self.runtime()])

        monkeypatch.setattr(self.script, "Casa", House)
        monkeypatch.setattr(self.script, "agora", lambda: time.time() + self.later)
        monkeypatch.setattr(self.script.e3b, "perguntar", self.person)
        monkeypatch.delenv("ORCA_TERMINAL_HANDLE", raising=False)

    def reached(self):
        if not self.tls:
            raise OSError("no route")
        return Reached()

    def gh(self, args):
        return "" if args[1:3] == ["auth", "status"] else super().gh(args)

    def orca(self, args):
        if args[1] == "status":
            return {"ok": True, "result": {"app": {"running": True}}}
        if self.refuses and args[1:3] == ["orchestration", "dispatch-show"]:
            return {"ok": True, "result": {"dispatch": None}}
        if self.refuses and args[1:3] == ["orchestration", "worker-start"]:
            self.started.append(args)
            raise OrcaError("orca orchestration worker-start exited 1 (consumer_fenced)", "consumer_fenced")
        return super().orca(args)

    def person(self, text):
        said = self.capsys.readouterr().out
        self.text += said
        if text.startswith("Digite"):
            effect = said[said.rindex("EFEITO"):]
            return "não" if any(word in effect for word in self.no) else "sim"
        if "tarefa" in text:
            return self.task
        if self.outside:  # the other terminal, while this one waits
            self.bound = OUTSIDE
            assert self.play("fora") == 0
            self.bound = RUN
        return ""

    def play(self, action="seguir", *more):
        code = self.script.main([action, "--pasta", str(self.folder), *more])
        self.text += self.capsys.readouterr().out
        return code

    def begin(self):
        return self.play("preparo", "--repo", REPO, "--profile", "p", "--alvo", TARGET, "--purpose", "technical_review", "--agent", self.agent,
                         "--model", MODEL, "--worktree", self.selector, "--texto", str(self.body))

    def said(self):
        """The progress that is kept, and the report."""
        return json.loads((self.folder / "piloto.json").read_text())

    @property
    def report(self):
        return "\n".join(self.said()["relato"].values())

    def finishes(self):
        """The reviewer leaves its text and ends."""
        self.body.write_text(written())
        self.host.finish(self.said()["dispatch"], "succeeded", "exited")

    def expires(self):
        path = Path(self.said()["autorizacao"])
        path.write_text(json.dumps({**json.loads(path.read_text()), "expires_at": "2000-01-01T00:00:00+00:00"}))

    def operations(self):
        return [(o["operation_id"], o["state"]) for o in JournalReading(self.state / "journal.db").every()]

    def files(self):
        return sorted(p.name for p in self.folder.iterdir())


@pytest.fixture
def scene(tmp_path, capsys, monkeypatch):
    return Scene(tmp_path, capsys, monkeypatch)


def test_a_refusal_that_reserved_something_is_not_the_expected_one(scene, monkeypatch):
    counts = iter(range(100))
    monkeypatch.setattr(scene.script.Casa, "operacoes", lambda house: [None] * next(counts))
    pilot = scene.script.Piloto(scene.folder, {"alvo": TARGET, "autorizacao": "x"})
    scene.folder.mkdir()
    monkeypatch.setattr(pilot, "argumentos", list)
    monkeypatch.setattr(pilot, "resposta", lambda *_: (2, {"status": "denied", "reasons": ["MODEL_NOT_LISTED"]}))
    pilot.recusado("modelo", "MODEL_NOT_LISTED")
    assert pilot.dado["relato"]["modelo"].startswith("DIFERENTE") and pilot.dado["relato"]["modelo"].endswith("journal: 1")


def ready(scene):
    """Until there is a review to publish, and its authorization expired."""
    assert scene.begin() == 0, scene.text
    assert scene.play() == 0 and "ainda não terminou" in scene.text, scene.text
    grant = json.loads(Path(scene.said()["autorizacao"]).read_text())
    assert 0 < datetime.fromisoformat(grant["expires_at"]).timestamp() - time.time() <= 3600
    scene.finishes()
    assert scene.play() == 0 and "Ela ainda vale" in scene.text and scene.posted == [], scene.text
    scene.expires()


def test_the_whole_pilot_publishes_once_and_leaves_nothing(scene):
    ready(scene)
    assert scene.play() == 0, scene.text
    assert [p["body"] for _, p in scene.posted] == [scene.body.read_text()] and len(scene.started) == 1
    assert scene.effects == ["review", "apply", "publish", "remove"] and not scene.hooks.exists()
    assert [state for _, state in scene.operations()] == ["worker_completed"] and "DIFERENTE" not in scene.report, scene.report
    for proved in ("#115 conexão", "#116 terminal", "#117 acompanhar", "#117 o parecer", "#118 texto", "M-4 com a autorização vencida", "M-4 o parecer sai"):
        assert re.search(f"^OK +{proved}", scene.report, re.M), proved
    assert re.search("^SEM PROVA #114", scene.report, re.M) and "para colar na #125" in scene.text and "ainda não terminou.\n---" not in scene.text
    for private in (str(scene.path), REPO, MODEL, "op_", scene.body.read_text()[:40]):
        assert private not in scene.report
    assert scene.play() == 0 and len(scene.posted) == 1 and len(scene.started) == 1  # again: nothing is repeated


def test_the_authorizations_are_what_a_person_typed(scene):
    ready(scene)
    assert scene.play() == 0
    assert scene.files() == ["parecer-1.json", "piloto.json", "publicar-1.json"] and scene.folder.stat().st_mode & 0o777 == 0o700
    assert "AUTORIZO" not in FILE.read_text().split('"""', 2)[2].replace("lê o AUTORIZO do próprio", "")


def test_the_preparation_starts_and_records_nothing(scene):
    assert scene.begin() == 0 and scene.effects == [] and scene.operations() == [] and scene.started == [] and "Digite" not in scene.text
    assert "  | " in scene.text and scene.files() == ["piloto.json"]


def test_without_a_connection_nothing_begins(scene):
    scene.tls = False
    assert scene.begin() == 1 and "o parecer não sai" in scene.text


@pytest.mark.parametrize("no, started, posted", [(("gravar na worktree",), 0, 0), (("iniciar UM",), 0, 0), (("publicar o texto",), 1, 0)])
def test_every_effect_has_a_no_and_can_be_asked_again(scene, no, started, posted):
    scene.no = no
    assert scene.begin() == 0
    if not started:
        assert scene.play() == 1 and scene.operations() == [] and scene.started == []
        scene.no = ()
        assert scene.play() == 0 and len(scene.started) == 1
        return
    assert scene.play() == 0
    scene.finishes()
    scene.play()
    scene.expires()
    assert scene.play() == 1 and "Nada foi publicado" in scene.text and (len(scene.started), len(scene.posted)) == (started, posted)
    scene.no = ()
    assert scene.play() == 0 and len(scene.posted) == 1


def test_without_the_word_nothing_is_authorized(scene):
    scene.word = "sim\n"
    assert scene.begin() == 0 and scene.play() == 1 and scene.files() == ["piloto.json"] and scene.operations() == []


def test_the_review_waits_until_its_authorization_really_expired(scene):
    ready(scene)
    path = Path(scene.said()["autorizacao"])
    path.write_text(json.dumps({**json.loads(path.read_text()), "expires_at": datetime.fromtimestamp(time.time() + 1800).astimezone().isoformat()}))
    assert scene.play() == 0 and "Ela ainda vale 30 min" in scene.text and scene.posted == [] and "outra" not in scene.said()


def test_what_orca_refuses_is_closed_and_superseded(scene):
    scene.refuses = True
    assert scene.begin() == 0 and scene.play() == 0 and "Ainda não dá para encerrar" in scene.text, scene.text
    (first, state), = scene.operations()
    assert state == "uncertain" and scene.play() == 0 and len(scene.started) == 1
    with scene.journal.transaction() as connection:
        connection.execute("update events set at = at - 1000")
    assert scene.play() == 0 and scene.operations() == [(first, "not_committed")], scene.text
    scene.refuses = False
    assert scene.play() == 0 and scene.said()["substitui"] == first, scene.text
    assert re.search("^OK +#114 despacho recusado pelo Orca: encerrado", scene.report, re.M) and re.search("^OK +#114 o alvo aceita", scene.report, re.M)
    assert len(scene.started) == 2


def test_an_interruption_never_dispatches_twice(scene, monkeypatch):
    assert scene.begin() == 0
    real = scene.script.Piloto.nova_operacao

    def stopped(pilot):
        raise KeyboardInterrupt
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", stopped)
    assert scene.play() == 1 and len(scene.started) == 1
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", real)
    assert scene.play() == 0 and len(scene.started) == 1 and scene.said()["dispatch"]


def test_an_interruption_never_publishes_twice(scene, monkeypatch):
    ready(scene)
    real = scene.script.Piloto.acompanhar  # no session of agy is read here, so the operation does not end committed
    monkeypatch.setattr(scene.script.Piloto, "acompanhar", lambda pilot: {"state": "worker_completed"})
    assert scene.play() == 0 and "não tenta publicar outra vez" in scene.text and len(scene.posted) == 1
    monkeypatch.setattr(scene.script.Piloto, "acompanhar", real)
    assert scene.play() == 0 and len(scene.posted) == 1 and "DIFERENTE" not in scene.report


def test_an_interruption_as_the_permissions_are_applied_asks_for_them_again(scene, monkeypatch):
    real = scene.script.Casa.permissoes

    def stopped(house, args):
        if args[0] == "apply":
            raise KeyboardInterrupt  # ``permissions.apply`` leaves no file then
        return real(house, args)
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "permissoes", stopped)
    assert scene.play() == 1 and not scene.hooks.exists() and scene.started == []
    monkeypatch.setattr(scene.script.Casa, "permissoes", real)
    assert scene.play() == 0 and scene.hooks.exists() and len(scene.started) == 1, scene.text


@pytest.mark.parametrize("dispatched", [False, True])
def test_a_pilot_that_stops_for_good_can_be_cleaned(scene, dispatched):
    scene.no = () if dispatched else ("iniciar UM",)
    assert scene.begin() == 0 and scene.play() == (0 if dispatched else 1) and scene.hooks.exists()
    assert dispatched or 'rode "limpar"' in scene.text
    scene.no = ("tirar da worktree",)
    assert scene.play("limpar") == 0 and scene.hooks.exists()
    scene.no = ()
    assert scene.play("limpar") == 0 and not scene.hooks.exists() and ("ainda estar trabalhando" in scene.text) is dispatched
    assert scene.play("limpar") == 0 and "Não há permissões" in scene.text and scene.effects.count("remove") == 1
    if not dispatched:  # and it can still go on: they are asked for again
        assert scene.play() == 0 and scene.hooks.exists() and len(scene.started) == 1


@pytest.mark.parametrize("broken", ["connection", "permissions"])
def test_a_preparation_that_did_not_end_is_not_followed(scene, broken, monkeypatch):
    if broken == "connection":
        scene.tls = False
    else:
        monkeypatch.setattr(scene.script.Casa, "permissoes", lambda *_: 1)
    assert scene.begin() == 1 and scene.play() == 1 and "O preparo não terminou" in scene.text and scene.effects == []


@pytest.mark.parametrize("action", ["preparo", "seguir", "limpar", "relatorio"])
def test_a_python_without_sawe_is_told_without_a_traceback(tmp_path, action):
    (tmp_path / "piloto.json").write_text("{}")
    given = [x for name in ("profile", "purpose", "agent", "model", "worktree", "texto") for x in (f"--{name}", "x")]
    done = subprocess.run([sys.executable, "-I", "-S", str(FILE), action, "--pasta", str(tmp_path), "--repo", REPO, "--alvo", TARGET, *given],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 1 and "este Python não tem o SAWE" in done.stdout and done.stderr == ""


def test_a_pr_that_moved_publishes_nothing(scene):
    ready(scene)
    scene.pull.push(H2) if hasattr(scene.pull, "push") else setattr(scene.pull, "head", H2)
    assert scene.play() == 1 and "Nada foi autorizado" in scene.text and scene.posted == []


def test_a_terminal_that_nobody_used_proves_nothing(scene):
    scene.outside = False
    assert scene.begin() == 0 and scene.play() == 0 and re.search("^SEM PROVA #116 terminal", scene.report, re.M)


def test_from_a_terminal_of_the_run_it_is_told_as_it_was(scene, monkeypatch):
    monkeypatch.setitem(globals(), "OUTSIDE", RUN)
    assert scene.begin() == 0 and scene.play() == 0 and re.search("^DIFERENTE #116 terminal.*observed", scene.report, re.M), scene.report


def test_a_terminal_of_orca_is_not_outside(scene, monkeypatch):
    assert scene.begin() == 0 and scene.play("fora") == 1
    monkeypatch.setattr(scene.script.e3b, "perguntar", lambda text: (_ for _ in ()).throw(KeyboardInterrupt) if "Enter" in text else scene.person(text))
    assert scene.play() == 1
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", "t")
    assert scene.play("fora") == 1 and "é do Orca" in scene.text


def test_a_model_that_opencode_does_not_list_is_refused(scene):
    scene.agent = OPENCODE
    scene.with_config(operations=CONTRACTED)
    assert scene.begin() == 0 and scene.play() == 0, scene.text
    assert re.search("^OK +#116 modelo não listado: .*MODEL_NOT_LISTED", scene.report, re.M), scene.report
    assert re.search("^SEM PROVA #118", scene.report, re.M) and scene.effects == ["review"]


def test_the_folder_is_out_of_every_repository_and_of_another_pilot(scene, capsys):
    outside, scene.folder = scene.folder, scene.tree / "pasta"
    assert scene.begin() == 1 and "dentro de um repositório" in scene.text and not scene.folder.exists()
    scene.folder = outside
    assert scene.play() == 1 and 'Comece com "preparo"' in scene.text
    assert scene.begin() == 0 and scene.play() == 0 and scene.begin() == 1 and "em andamento" in scene.text
