"""The script of the pilot of a review (docs/specs/sep-0004/piloto-parecer.py): M-4 and what 1.2.0 still has to prove.

Orca, GitHub, the clock and the person are simulated. The hosts, the grants, the policy and the journal are the real ones.
"""
from __future__ import annotations

import importlib.util
import json
import os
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
WHEEL = "ab" * 32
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
        self.text, self.no, self.word, self.outside, self.refuses, self.later = "", (), "AUTHORIZE\n", True, False, 0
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
        self.installed = "1.2.0rc1", WHEEL, []
        monkeypatch.setattr(self.script.e3b, "instalado", lambda: self.installed)
        monkeypatch.setattr(self.script.e3b, "rodar", lambda args, folder: (0, f"{args[0]} 2.6.7"))
        monkeypatch.setattr(self.script.e3b, "pastas", lambda: (self.path, self.state))
        monkeypatch.setattr(self.script, "agora", lambda: time.time() + self.later)
        monkeypatch.setattr(self.script.e3b, "perguntar", self.person)
        monkeypatch.setenv("ORCA_TERMINAL_HANDLE", "t")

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
        if text.startswith("Type"):
            effect = said[said.rindex("EFFECT"):]
            return "no" if any(word in effect for word in self.no) else "yes"
        if "id of the task" in text:
            return self.task
        if self.outside:  # the other terminal, while this one waits
            self.bound = OUTSIDE
            assert self.play("outside") == 0
            self.bound = RUN
        return ""

    def play(self, action="continue", *more):
        code = self.script.main([action, "--folder", str(self.folder), *more])
        self.text += self.capsys.readouterr().out
        return code

    def begin(self):
        return self.play("prepare", "--repo", REPO, "--profile", "p", "--target", TARGET, "--purpose", "technical_review", "--agent", self.agent,
                         "--model", MODEL, "--worktree", self.selector, "--body-file", str(self.body), "--wheel-sha256", WHEEL)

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
    assert pilot.dado["relato"]["modelo"].startswith("DIFFERENT") and pilot.dado["relato"]["modelo"].endswith("journal: 1")


def ready(scene):
    """Until there is a review to publish, and its authorization expired."""
    assert scene.begin() == 0, scene.text
    ready_from_here(scene)


def ready_from_here(scene):
    assert scene.play() == 0 and "has not ended yet" in scene.text, scene.text
    grant = json.loads(Path(scene.said()["autorizacao"]).read_text())
    assert 0 < datetime.fromisoformat(grant["expires_at"]).timestamp() - time.time() <= 3600
    scene.finishes()
    assert scene.play() == 0 and "It is still valid for" in scene.text and scene.posted == [], scene.text
    scene.expires()


def test_the_whole_pilot_publishes_once_and_leaves_nothing(scene):
    ready(scene)
    assert scene.play() == 0, scene.text
    assert [p["body"] for _, p in scene.posted] == [scene.body.read_text()] and len(scene.started) == 1
    assert scene.effects == ["review", "apply", "publish", "remove"] and not scene.hooks.exists()
    assert [state for _, state in scene.operations()] == ["worker_completed"] and "DIFFERENT" not in scene.report, scene.report
    for proved in ("#115 connection", "#116 terminal", "#117 tracking", "#117 the review", "#118 text", "M-4 with the authorization expired", "M-4 the review is published"):
        assert re.search(f"^OK +{proved}", scene.report, re.M), proved
    assert re.search("^NO PROOF +#114", scene.report, re.M) and "to paste in #125" in scene.text and "has not ended yet.\n---" not in scene.text
    for private in (str(scene.path), REPO, MODEL, "op_", scene.body.read_text()[:40]):
        assert private not in scene.report
    assert scene.play() == 0 and len(scene.posted) == 1 and len(scene.started) == 1  # again: nothing is repeated


def test_the_authorizations_are_what_a_person_typed(scene):
    ready(scene)
    assert scene.play() == 0
    assert scene.files() == ["piloto.json", "publish-1.json", "review-1.json"] and scene.folder.stat().st_mode & 0o777 == 0o700
    assert not re.search(r"\bAUTHORIZE\b", FILE.read_text().split('"""', 2)[2].replace("which reads AUTHORIZE from", ""))


def test_the_preparation_starts_and_records_nothing(scene):
    assert scene.begin() == 0 and scene.effects == [] and scene.operations() == [] and scene.started == [] and "Type" not in scene.text
    assert "  | " in scene.text and scene.files() == ["piloto.json"]


def test_without_a_connection_nothing_begins(scene):
    scene.tls = False
    assert scene.begin() == 1 and "the review is not published" in scene.text


@pytest.mark.parametrize("no, started, posted", [(("write in the worktree",), 0, 0), (("start ONE",), 0, 0), (("publish the text",), 1, 0)])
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
    assert scene.play() == 1 and "Nothing was published" in scene.text and (len(scene.started), len(scene.posted)) == (started, posted)
    scene.no = ()
    assert scene.play() == 0 and len(scene.posted) == 1


def test_without_the_word_nothing_is_authorized(scene):
    scene.word = "yes\n"
    assert scene.begin() == 0 and scene.play() == 1 and scene.files() == ["piloto.json"] and scene.operations() == []


def test_the_review_waits_until_its_authorization_really_expired(scene):
    ready(scene)
    path = Path(scene.said()["autorizacao"])
    path.write_text(json.dumps({**json.loads(path.read_text()), "expires_at": datetime.fromtimestamp(time.time() + 1800).astimezone().isoformat()}))
    assert scene.play() == 0 and "It is still valid for 30 min" in scene.text and scene.posted == [] and "outra" not in scene.said()


def test_what_orca_refuses_is_closed_and_superseded(scene):
    scene.refuses = True
    assert scene.begin() == 0 and scene.play() == 0 and "It cannot be closed yet" in scene.text, scene.text
    (first, state), = scene.operations()
    assert state == "uncertain" and scene.play() == 0 and len(scene.started) == 1
    with scene.journal.transaction() as connection:
        connection.execute("update events set at = at - 1000")
    assert scene.play() == 0 and scene.operations() == [(first, "not_committed")], scene.text
    scene.refuses = False
    assert scene.play() == 0 and scene.said()["substitui"] == first, scene.text
    assert re.search("^OK +#114 dispatch refused by Orca: closed", scene.report, re.M) and re.search("^OK +#114 the target accepts", scene.report, re.M)
    assert len(scene.started) == 2


def test_an_interruption_never_dispatches_twice(scene, monkeypatch):
    assert scene.begin() == 0
    real = scene.script.Piloto.nova_operacao

    def stopped(pilot, *_):
        raise KeyboardInterrupt
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", stopped)
    assert scene.play() == 1 and len(scene.started) == 1
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", real)
    assert scene.play() == 0 and len(scene.started) == 1 and scene.said()["dispatch"]


def test_an_interruption_never_publishes_twice(scene, monkeypatch):
    ready(scene)
    real = scene.script.Piloto.acompanhar  # no session of agy is read here, so the operation does not end committed
    monkeypatch.setattr(scene.script.Piloto, "acompanhar", lambda pilot: {"state": "worker_completed"})
    assert scene.play() == 0 and "does not try to publish again" in scene.text and len(scene.posted) == 1
    monkeypatch.setattr(scene.script.Piloto, "acompanhar", real)
    assert scene.play() == 0 and len(scene.posted) == 1 and "DIFFERENT" not in scene.report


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


def test_a_pilot_that_stops_for_good_can_be_cleaned(scene):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1 and scene.hooks.exists() and 'run "clean"' in scene.text
    scene.no = ("take out of the worktree",)
    assert scene.play("clean") == 0 and scene.hooks.exists()
    scene.no = ()
    assert scene.play("clean") == 0 and not scene.hooks.exists()
    assert scene.play("clean") == 0 and "There are no permissions" in scene.text and scene.effects.count("remove") == 1
    assert scene.play() == 0 and scene.hooks.exists() and len(scene.started) == 1  # and it can still go on: they are asked for again


# R157-03: whose the permissions are, and who may still need them ------------------------------------------------------------------

@pytest.mark.parametrize("liveness, says", [("live", "has not ended"), ("unverifiable", "does not say"), (None, "does not say")])
def test_the_permissions_stay_unless_the_worker_is_known_to_have_ended(scene, monkeypatch, liveness, says):
    assert scene.begin() == 0 and scene.play() == 0
    dispatch = scene.said()["dispatch"]
    seen = {"dispatchId": dispatch, "state": "running", "liveness": liveness} if liveness else None
    monkeypatch.setattr(Orca, "seen", lambda orca, asked: seen)
    assert scene.play("clean") == 0 and says in scene.text and scene.hooks.exists() and "remove" not in scene.effects
    monkeypatch.undo()


def test_the_permissions_go_when_the_worker_ended(scene):
    assert scene.begin() == 0 and scene.play() == 0
    scene.finishes()
    assert scene.play("clean") == 0 and not scene.hooks.exists() and scene.effects.count("remove") == 1, scene.text


def test_the_worker_of_somebody_else_in_the_worktree_is_also_waited_for(scene):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1
    scene.journal.reserve(operation_key="other", capability="dispatch_reviewer", target="A11yDevs/acessilia#1", parameters={"worktree": scene.selector},
                          profile="another", authority_id="x", executor="orca")
    assert scene.play("clean") == 0 and "has no receipt" in scene.text and scene.hooks.exists()


def begins(scene, worktree, state, monkeypatch):
    """Somebody sends a worker to this worktree. ``state``: what can be known of it."""
    made, _ = scene.journal.reserve(operation_key="meanwhile", capability="dispatch_reviewer", target="A11yDevs/acessilia#1", parameters={"worktree": worktree},
                                    profile="another", authority_id="x", executor="orca")
    if state != "without a receipt":
        attempt = scene.journal.begin_attempt(made["operation_id"])
        scene.journal.record_receipt(made["operation_id"], attempt, {}, dispatch_id="ctx_meanwhile")
        real = Orca.seen
        found = {"dispatchId": "ctx_meanwhile", "state": "running", "liveness": "live"} if state == "live" else None
        monkeypatch.setattr(Orca, "seen", lambda orca, asked: found if asked == "ctx_meanwhile" else real(orca, asked))


BEGINS = [("live", "has not ended"), ("not known by Orca", "does not say"), ("without a receipt", "has no receipt")]


@pytest.mark.parametrize("state, says", BEGINS)
def test_a_worker_that_begins_while_the_person_answers_stops_the_cleaning(scene, monkeypatch, state, says):
    """The rest of R157-03: what was true before the question may not be true after the answer."""
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1
    before, asked = scene.hooks.read_bytes(), []

    def person(text):
        said = scene.person(text)
        if text.startswith("Type"):
            asked.append(text)
            begins(scene, scene.selector, state, monkeypatch)
        return said
    monkeypatch.setattr(scene.script.e3b, "perguntar", person)
    assert scene.play("clean") == 0 and len(asked) == 1 and says in scene.text and "send no worker to this worktree" in scene.text, scene.text
    assert scene.hooks.read_bytes() == before and "remove" not in scene.effects and scene.said()["regras"]["state"] == "applied"


def test_permissions_that_changed_while_the_person_answered_are_left(scene, monkeypatch):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1

    def person(text):
        scene.hooks.write_text(scene.hooks.read_text() + "\n")
        return scene.person(text)
    monkeypatch.setattr(scene.script.e3b, "perguntar", person)
    assert scene.play("clean") == 0 and "changed after this pilot" in scene.text and scene.hooks.exists() and "remove" not in scene.effects


def test_permissions_that_were_there_are_used_and_stay(scene):
    assert scene.begin() == 0
    scene.script.Casa(scene.said()).permissoes(["apply", "--purpose", "technical_review", "--agent", scene.agent, "--worktree", scene.selector])
    before = scene.hooks.read_bytes()
    ready_from_here(scene)
    assert scene.play() == 0 and scene.posted and scene.hooks.read_bytes() == before and "remove" not in scene.effects
    assert scene.play("clean") == 0 and scene.hooks.read_bytes() == before and "before this pilot" in scene.text


def test_a_file_of_another_set_is_neither_written_over_nor_taken_out(scene):
    """The reproduction of R157-03: SAWE would restore it after a refused ``apply``, and "clean" took it for its own."""
    assert scene.begin() == 0
    scene.hooks.parent.mkdir(exist_ok=True)
    scene.hooks.write_text(json.dumps({"sawe-permissions": {"PreToolUse": []}}))
    before = scene.hooks.read_bytes()
    assert scene.play() == 1 and "Nothing was written" in scene.text and "apply" not in scene.effects
    assert scene.play("clean") == 0 and scene.hooks.read_bytes() == before and "remove" not in scene.effects


@pytest.mark.parametrize("stops", ["refused", "before", "after", "another"])
def test_an_apply_that_did_not_end_leaves_only_what_is_of_others(scene, monkeypatch, stops):
    real = scene.script.Casa.permissoes

    def broken(house, args):
        if args[0] != "apply":
            return real(house, args)
        if stops == "refused":
            print(json.dumps({"status": "error", "message": "no"}))
            return 1
        if stops != "before":
            real(house, args)
        if stops == "another":
            scene.hooks.write_text(json.dumps({"sawe-permissions": {"PreToolUse": []}}))
        raise KeyboardInterrupt
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "permissoes", broken)
    assert scene.play() == 1
    monkeypatch.setattr(scene.script.Casa, "permissoes", real)
    assert (scene.said()["regras"] is None) is (stops == "refused")
    assert scene.play("clean") == 0 and scene.hooks.exists() is (stops == "another"), scene.text
    assert (stops != "another") or "It stays" in scene.text


def test_permissions_that_changed_since_are_left(scene):
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1
    scene.hooks.write_text(scene.hooks.read_text() + "\n")
    assert scene.play("clean") == 0 and scene.hooks.exists() and "changed after this pilot" in scene.text and "remove" not in scene.effects


# R157-02: which operation is of the pilot --------------------------------------------------------------------------------------------

EXPECTED = {"antes": ["op_old"], "autoridade": "review-a", "capacidade": "dispatch_reviewer", "parametros": {"purpose": "technical_review", "head": "h"}}


def row(**change):
    return {"operation_id": "op_1", "authority_id": "review-a", "capability": "dispatch_reviewer", "target": TARGET, "profile": "p", "dispatch_id": "ctx_1",
            "parameters": json.dumps(EXPECTED["parametros"]), "state": "submitted", **change}


@pytest.mark.parametrize("rows, said, found", [
    ([], None, None), ([row()], None, "op_1"), ([row(operation_id="op_old")], None, None),
    ([row()], {"operation_id": "op_1", "receipt": {"dispatchId": "ctx_1"}}, "op_1"),
    ([row(authority_id="somebody", capability="dispatch_developer")], None, None), ([row(authority_id=None)], None, None),
    ([row(operation_id="op_2", authority_id="somebody"), row()], None, "op_1"),
    ([row(authority_id="somebody")], {"receipt": {"dispatchId": "ctx_1"}}, "does not have with this authorization"),
    ([row(), row(operation_id="op_2")], None, "more than one"), ([row(capability="dispatch_developer")], None, "the capability"),
    ([row(target="A11yDevs/acessilia#1")], None, "the target"), ([row(profile="q")], None, "the profile"),
    ([row(parameters=json.dumps({"purpose": "correction", "head": "h"}))], None, "the parameters"),
    ([row()], {"operation_id": "op_9"}, "the operation that was answered"), ([row()], {"receipt": {"dispatchId": "ctx_9"}}, "the receipt")])
def test_only_the_operation_of_this_authorization_and_request_is_of_the_pilot(scene, monkeypatch, rows, said, found):
    monkeypatch.setattr(scene.script.Casa, "operacoes", lambda house: rows)
    pilot = scene.script.Piloto(scene.folder, {"alvo": TARGET, "profile": "p"})
    if found is None or found.startswith("op_"):
        assert (pilot.nova_operacao(EXPECTED, said) or {}).get("operation_id") == found
    else:
        with pytest.raises(scene.script.Parar, match=found):
            pilot.nova_operacao(EXPECTED, said)


def test_a_concurrent_operation_is_not_the_reviewer_of_the_pilot(scene, monkeypatch):
    """The reproduction of R157-02, through the script: the dispatch reserves nothing, and another one appears on the PR."""
    real = scene.script.Casa.despacho

    def dispatch(house, args, authorization):
        if "--live" not in args:
            return real(house, args, authorization)
        scene.journal.reserve(operation_key="other", capability="dispatch_reviewer", target=TARGET, parameters={}, profile="p",
                              authority_id="somebody-else", executor="orca")
        return 1
    assert scene.begin() == 0
    monkeypatch.setattr(scene.script.Casa, "despacho", dispatch)
    assert scene.play() == 1 and "It is not of this pilot" in scene.text and "Nothing was reserved" in scene.text and "operacao" not in scene.said()


def test_an_authorization_that_expired_as_it_was_interrupted_is_not_replaced(scene, monkeypatch):
    """The one of the dispatch is what tells its operation: another one, given in between, would hide it."""
    real = scene.script.Piloto.nova_operacao
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    assert scene.begin() == 0 and scene.play() == 1 and len(scene.started) == 1
    monkeypatch.setattr(scene.script.Piloto, "nova_operacao", real)
    scene.expires()
    assert scene.play() == 0 and len(scene.started) == 1 and scene.effects.count("review") == 1 and scene.said()["dispatch"], scene.text


# R157-05: a publication that stopped ------------------------------------------------------------------------------------------------

def test_a_publication_that_stopped_before_the_call_is_asked_for_again(scene, monkeypatch):
    ready(scene)
    real = scene.script.Casa.publicacao

    def stopped(house, args, authorization):
        if "--live" in args:
            raise KeyboardInterrupt
        return real(house, args, authorization)
    monkeypatch.setattr(scene.script.Casa, "publicacao", stopped)
    assert scene.play() == 1 and scene.posted == [] and scene.said()["publicando"]
    monkeypatch.setattr(scene.script.Casa, "publicacao", real)
    scene.no = ("publish the text",)
    assert scene.play() == 1 and "Nothing was sent" in scene.text and scene.posted == []  # not without another yes
    scene.no = ()
    assert scene.play() == 0 and len(scene.posted) == 1 and re.search("^OK +M-4 the review is published", scene.report, re.M), scene.text


@pytest.mark.parametrize("recorded", ["begun", "in doubt"])
def test_a_call_that_may_have_been_sent_is_never_repeated(scene, monkeypatch, recorded):
    ready(scene)
    real = scene.script.Casa.publicacao

    def lost(house, args, authorization):
        if "--live" not in args:
            return real(house, args, authorization)
        said = scene.said()
        call, _ = scene.journal.begin_call(said["operacao"], execution=f"orca:{said['dispatch']}", effect="report_published", intent={})
        if recorded == "in doubt":
            scene.journal.record_call(said["operacao"], call["call_id"], doubt="timeout")
        raise KeyboardInterrupt
    monkeypatch.setattr(scene.script.Casa, "publicacao", lost)
    assert scene.play() == 1
    monkeypatch.setattr(scene.script.Casa, "publicacao", real)
    for _ in range(2):
        assert scene.play() == 0 and "does not try to publish again" in scene.text and scene.posted == [] and scene.effects.count("publish") == 1
    assert re.search("^NO PROOF +M-4 the review is published.*may have been sent", scene.report, re.M)


def test_what_is_known_of_a_call_without_an_answer_is_shown(scene, monkeypatch):
    ready(scene)
    real = scene.script.Casa.publicacao

    def refused(house, args, authorization):
        if "--live" not in args:
            return real(house, args, authorization)
        said = scene.said()
        call, _ = scene.journal.begin_call(said["operacao"], execution=f"orca:{said['dispatch']}", effect="report_published", intent={})
        doubts = ["TransportFailed: HTTP 403 (permission refused)"]
        scene.journal.record_call(said["operacao"], call["call_id"], doubt=doubts[0])
        print(json.dumps({"allowed": True, "receipt": {"outcome": "unresolved", "doubts": doubts}}))
        return 0
    monkeypatch.setattr(scene.script.Casa, "publicacao", refused)
    assert scene.play() == 0 and "did not answer as expected: TransportFailed: HTTP 403 (permission refused)\n" in scene.text and scene.posted == []


def test_a_call_recorded_as_not_sent_can_be_asked_for_again(scene, monkeypatch):
    ready(scene)
    real = scene.script.Casa.publicacao

    def unsent(house, args, authorization):
        if "--live" not in args:
            return real(house, args, authorization)
        said = scene.said()
        call, _ = scene.journal.begin_call(said["operacao"], execution=f"orca:{said['dispatch']}", effect="report_published", intent={})
        scene.journal.record_call(said["operacao"], call["call_id"], unsent="no_credential")
        return 1
    monkeypatch.setattr(scene.script.Casa, "publicacao", unsent)
    assert scene.play() == 0 and "The review was not published" in scene.text and not scene.said()["publicando"]
    monkeypatch.setattr(scene.script.Casa, "publicacao", real)
    assert scene.play() == 0 and len(scene.posted) == 1, scene.text


def test_a_review_on_the_pr_that_sawe_did_not_send_is_no_proof_of_its_publication(scene, monkeypatch):
    ready(scene)
    assert scene.play() == 0
    said = scene.said()
    (scene.folder / "piloto.json").write_text(json.dumps({**said, "publicada": False, "provada": False}))
    monkeypatch.setattr(scene.script.Casa, "chamadas", lambda *_: [])
    assert scene.play() == 0 and len(scene.posted) == 1 and re.search("^DIFFERENT M-4 the review is published.*by no call of SAWE", scene.report, re.M)


def test_the_log_without_a_set_has_its_line_at_the_end(scene):
    """R157-04: a profile without permissions leaves #119 without a line."""
    scene.with_config(operations=CONTRACTED)
    ready(scene)
    assert scene.play() == 0
    last = scene.text.rsplit("to paste in", 1)[1]
    assert "NO PROOF  #119 permissions in force: it was not done" in last and "NO PROOF  #119 log of permissions: it was not done" in last


@pytest.mark.parametrize("broken", ["connection", "permissions"])
def test_a_preparation_that_did_not_end_is_not_followed(scene, broken, monkeypatch):
    if broken == "connection":
        scene.tls = False
    else:
        monkeypatch.setattr(scene.script.Casa, "permissoes", lambda *_: 1)
    assert scene.begin() == 1 and scene.play() == 1 and "The preparation did not end" in scene.text and scene.effects == []


@pytest.mark.parametrize("action", ["prepare", "continue", "clean", "report"])
def test_a_python_without_sawe_is_told_without_a_traceback(tmp_path, action):
    (tmp_path / "piloto.json").write_text("{}")
    given = [x for name in ("profile", "purpose", "agent", "model", "worktree", "body-file") for x in (f"--{name}", "x")] + ["--wheel-sha256", WHEEL]
    done = subprocess.run([sys.executable, "-I", "-S", str(FILE), action, "--folder", str(tmp_path), "--repo", REPO, "--target", TARGET, *given],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 1 and "this Python does not have SAWE" in done.stdout and done.stderr == ""


def test_a_pr_that_moved_publishes_nothing(scene):
    ready(scene)
    scene.pull.push(H2) if hasattr(scene.pull, "push") else setattr(scene.pull, "head", H2)
    assert scene.play() == 1 and "Nothing was authorized" in scene.text and scene.posted == []


def test_a_terminal_that_nobody_used_proves_nothing(scene):
    scene.outside = False
    assert scene.begin() == 0 and scene.play() == 0 and re.search("^NO PROOF +#116 terminal", scene.report, re.M)


def test_from_a_terminal_of_the_run_it_is_told_as_it_was(scene, monkeypatch):
    monkeypatch.setitem(globals(), "OUTSIDE", RUN)
    assert scene.begin() == 0 and scene.play() == 0 and re.search("^DIFFERENT #116 terminal.*observed", scene.report, re.M), scene.report


def test_what_orca_does_not_know_cannot_be_outside(scene, monkeypatch):
    """The pilot of 1.2.0rc2: of a terminal of the system, SAWE cannot say that it is of no Run."""
    assert scene.begin() == 0 and scene.play("outside") == 1 and 'only for when "continue" asks for it' in scene.text
    scene.outside = False
    assert scene.play() == 0 and re.search("^NO PROOF +#116 terminal", scene.report, re.M)
    monkeypatch.delenv("ORCA_TERMINAL_HANDLE")
    assert scene.play("outside") == 1 and "This terminal is not of Orca" in scene.text
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", "new")
    monkeypatch.setattr(scene, "bound", OUTSIDE)
    before = scene.operations()
    scene.expires()  # later than the authorization, and with the reviewer at work
    assert scene.play("outside") == 0 and re.search("^OK +#116 terminal", scene.report, re.M), scene.report
    assert scene.operations() == before and len(scene.started) == 1


# The candidate replaced on the way ----------------------------------------------------------------------------------------------------

NEXT = "ef" * 32


def test_the_review_at_work_goes_on_with_the_next_candidate_and_the_report_tells_them_apart(scene):
    assert scene.begin() == 0 and scene.play() == 0 and "has not ended yet" in scene.text
    seen = set(scene.said()["relato"])
    scene.installed = "1.2.0rc3", NEXT, []
    assert scene.play() == 1 and "from another wheel" in scene.text
    assert scene.play("adopt", "--wheel-sha256", NEXT) == 0, scene.text
    scene.finishes()
    assert scene.play() == 0
    scene.expires()
    assert scene.play() == 0 and len(scene.posted) == len(scene.started) == 1, scene.text
    said = scene.text.rsplit("to paste in", 1)[1]
    assert f"SAWE: 1.2.0rc3, wheel {NEXT}" in said
    [before] = re.findall(f"^Seen with SAWE 1.2.0rc1, wheel {WHEEL}, before this one: (.*)$", said, re.M)
    assert "#116 terminal outside the Run" in before and "#117" not in before and "M-4" not in before and set(before.split("; ")) <= seen


def test_what_is_seen_again_is_of_the_candidate_that_saw_it(scene, monkeypatch):
    assert scene.begin() == 0 and scene.play() == 0
    scene.installed = "1.2.0rc3", NEXT, []
    assert scene.play("adopt", "--wheel-sha256", NEXT) == 0
    monkeypatch.setattr(scene, "bound", OUTSIDE)
    assert scene.play("outside") == 0
    [[_, before]] = scene.said()["anteriores"]
    assert "#116 terminal outside the Run" not in before and "#118 text of the task" in before


def test_another_candidate_is_adopted_only_for_a_review_at_work_and_with_all_else_equal(scene):
    good = scene.installed
    assert scene.begin() == 0 and scene.play("adopt", "--wheel-sha256", NEXT) == 1 and "dispatched and not published" in scene.text
    assert scene.play() == 0
    for wrong, why in ((("--wheel-sha256", "x"), "expected form"), ((), "expected form"), (("--wheel-sha256", WHEEL), "already of this wheel"),
                       (("--wheel-sha256", NEXT), "from another wheel")):
        assert scene.play("adopt", *wrong) == 1 and why in scene.text
    scene.installed = "1.2.0rc3", NEXT, []
    scene.with_config(worker_limit=3)
    assert scene.play("adopt", "--wheel-sha256", NEXT) == 1 and "More than the wheel changed: profile" in scene.text
    assert scene.said()["sha"] == WHEEL and "anteriores" not in scene.said() and good[1] == WHEEL


def test_a_model_that_opencode_does_not_list_is_refused(scene):
    scene.agent = OPENCODE
    scene.with_config(operations=CONTRACTED)
    assert scene.begin() == 0 and scene.play() == 0, scene.text
    assert re.search("^OK +#116 model not listed: .*MODEL_NOT_LISTED", scene.report, re.M), scene.report
    assert re.search("^NO PROOF +#118", scene.report, re.M) and scene.effects == ["review"]


def test_the_folder_is_out_of_every_repository_and_of_another_pilot(scene, capsys):
    outside, scene.folder = scene.folder, scene.tree / "pasta"
    assert scene.begin() == 1 and "inside a repository" in scene.text and not scene.folder.exists()
    scene.folder = outside
    assert scene.play() == 1 and 'Begin with "prepare"' in scene.text
    assert scene.begin() == 0 and scene.play() == 0 and scene.begin() == 1 and "in progress" in scene.text


def test_the_report_tells_a_delivery_from_a_proven_objective(scene, monkeypatch):
    """RC-Q06: no session of agy is read here, so the review is seen on the PR and the operation does not end committed."""
    ready(scene)
    assert scene.play() == 0
    assert re.search("^OK +M-4 the review is published.*: delivery confirmed$", scene.report, re.M)
    assert re.search("^NO PROOF +M-4 the operation ended with its objective proven: the operation is worker_completed", scene.report, re.M), scene.report
    assert "CONCLUSION: not everything was proven: 0 DIFFERENT" in scene.text and "seen as expected" not in scene.text
    for state, objective, sign in (("worker_completed", "unmet", "DIFFERENT"), ("committed", "unproven", "NO PROOF"), ("committed", "proven", "OK")):
        monkeypatch.setattr(scene.script.Piloto, "acompanhar", lambda pilot: {"state": state, "observation": {"objective": {"status": objective}}})  # noqa: B023
        assert scene.play() == 0 and re.search(f"^{sign} +M-4 the operation ended", scene.report, re.M), (state, objective)
    assert len(scene.posted) == 1


def test_an_answer_that_cannot_be_read_proves_nothing(scene, monkeypatch):
    ready(scene)
    monkeypatch.setattr(scene.script.Piloto, "acompanhar", lambda pilot: {})
    assert scene.play() == 0 and "publicada" not in scene.said() and re.search("^NO PROOF +M-4 the review is published", scene.report, re.M)
    assert "the pilot has not ended yet" in scene.text.rsplit("Publish the review", 1)[1] or scene.play("report") == 0 and "has not ended yet" in scene.text


def test_the_log_of_permissions_that_was_not_read_is_no_ok(scene, monkeypatch):
    real = scene.script.Casa.permissoes
    monkeypatch.setattr(scene.script.Casa, "permissoes", lambda house, args: 0 if args[0] == "log" else real(house, args))
    ready(scene)
    assert re.search("^NO PROOF +#119 log of permissions: it was not read whole", scene.report, re.M)


@pytest.mark.parametrize("installed, why", [
    (("1.1.0", None, []), "not installed by pip from a wheel file"), (("1.2.0rc1", "cd" * 32, []), "from another wheel"),
    (("1.2.0rc1", WHEEL, ["the sawe of the PATH is not the one of this Python"]), "not only the qualified wheel")])
def test_only_the_qualified_wheel_is_piloted(scene, installed, why):
    """RC-Q04, PQ-1: an installation of main has no wheel to show."""
    good, scene.installed = scene.installed, installed
    assert scene.begin() == 1 and why in scene.text and scene.effects == []
    scene.installed = good
    assert scene.begin() == 0
    scene.installed = installed
    assert scene.play() == 1 and scene.effects == [] and scene.started == []


def test_the_report_says_what_it_ran_on_and_a_change_of_it_stops(scene):
    assert scene.begin() == 0 and scene.play("report") == 0
    said = scene.text.rsplit("to paste in", 1)[1]
    for name in (f"SAWE: 1.2.0rc1, wheel {WHEEL}", "orca: 2.6.7", "gh: 2.6.7", "opa: 2.6.7", "Python: 3.", "catalog: "):
        assert name in said, name
    for name in ("profile", "domain and policies", "rules"):
        assert re.search(f"^{name}: [0-9a-f]{{16}}$", said, re.M), name
    assert str(scene.path) not in said and REPO not in said
    scene.with_config(worker_limit=3)
    assert scene.play() == 1 and "no longer what the pilot began with: profile" in scene.text and scene.effects == []


@pytest.mark.parametrize("action", ["outside", "clean", "report"])
def test_every_action_is_only_of_the_qualified_wheel(scene, action):
    """R157-01: also what is asked for by itself."""
    scene.no = ("start ONE",)
    assert scene.begin() == 0 and scene.play() == 1 and scene.hooks.exists()
    scene.installed = ("1.2.0rc1", WHEEL, ["this Python imports sawe_orca from another place"])
    before = scene.report
    assert scene.play(action) == 1 and "not only the qualified wheel" in scene.text and scene.hooks.exists() and scene.report == before


class Installed:
    """A package that pip would have installed, with its commands, read by the script in a Python of its own."""

    def __init__(self, path):
        self.site, self.bin = path / "lib/site", path / "bin"
        self.info = self.site / "sawe_engine-9.dist-info"
        for name in ("sawe", "sawe_dev", "sawe_orca"):
            (self.site / name).mkdir(parents=True)
            (self.site / name / "__init__.py").write_text(f"name = '{name}'\n")
        (self.site / "sawe_orca/cli.py").write_text("x = 1\n")
        self.info.mkdir()
        self.bin.mkdir()
        for program in ("sawe", "sawe-role"):
            self.command(program)
        (self.info / "METADATA").write_text("Metadata-Version: 2.1\nName: sawe-engine\nVersion: 9\n")
        self.origin({"archive_info": {"hashes": {"sha256": WHEEL}}})
        self.record()

    def command(self, program, first=None, more=""):
        (self.bin / program).write_text(f"{first or f'#!{self.bin}/python3'}\nfrom sawe_orca.cli import main\n{more}")
        (self.bin / program).chmod(0o755)

    def origin(self, told):
        (self.info / "direct_url.json").write_text(json.dumps({"url": "file:///x.whl", **told}))

    def record(self):
        import base64
        import hashlib
        files = [*self.site.glob("sawe*/*.py"), *self.bin.iterdir()]
        (self.info / "RECORD").write_text("".join(
            f"{os.path.relpath(f, self.site)},sha256={base64.urlsafe_b64encode(hashlib.sha256(f.read_bytes()).digest()).rstrip(b'=').decode()},1\n" for f in files))

    def read(self, before=""):
        code = f"""import sys; sys.path[:0] = [{str(self.site)!r}]
import importlib.util as u, json
s = u.spec_from_file_location("e3b", {str(FILE.with_name("piloto-e3b.py"))!r}); m = u.module_from_spec(s); sys.modules["e3b"] = m; s.loader.exec_module(m)
m.sysconfig.get_path = lambda name: {str(self.bin)!r}
{before}
print(json.dumps(m.instalado()))"""
        done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True, env={"PATH": str(self.bin)})
        return json.loads(done.stdout)


@pytest.fixture
def installed(tmp_path):
    return Installed(tmp_path / "a place")


def test_the_wheel_is_told_by_what_pip_recorded(installed):
    """The real reading, of a package that is not this one."""
    assert installed.read() == ["9", WHEEL, []]
    installed.origin({"dir_info": {"editable": True}})
    assert installed.read()[1] is None
    (installed.info / "direct_url.json").unlink()  # from an index: nobody can say which wheel
    assert installed.read() == ["9", None, []]


@pytest.mark.parametrize("name", ["sawe", "sawe_dev", "sawe_orca"])
@pytest.mark.parametrize("how", ["shadowed", "changed", "added", "gone", "in use"])
def test_no_package_of_another_place_passes_for_the_candidate(installed, tmp_path, name, how):
    other, before = tmp_path / "other", ""
    if how in ("shadowed", "in use"):
        (other / name).mkdir(parents=True)
        (other / name / "__init__.py").write_text("")
        before = f"sys.path.insert(0, {str(other)!r})" + (f"; import {name}; sys.path.pop(0)" if how == "in use" else "")
    elif how == "gone":
        (installed.site / name / "__init__.py").unlink()
    else:
        (installed.site / name / ("__init__.py" if how == "changed" else "new.py")).write_text("x = 2\n")
    found = installed.read(before)
    assert found[:2] == ["9", WHEEL] and any(name in why for why in found[2]), found


@pytest.mark.parametrize("program", ["sawe", "sawe-role"])
@pytest.mark.parametrize("how, why", [("replaced", "not the one that was installed"), ("gone", "not the one of this Python"), ("link", "not the one of this Python"),
                                      ("elsewhere", "not the one of this Python"), ("another python", "runs with another Python"), ("beside", "in place of SAWE")])
def test_no_other_command_passes_for_the_one_of_the_candidate(installed, tmp_path, program, how, why):
    command, before = installed.bin / program, ""
    if how == "replaced":
        installed.command(program, more="print('another')\n")
    elif how == "gone":
        command.unlink()
    elif how == "link":
        command.rename(tmp_path / "real")
        command.symlink_to(tmp_path / "real")
    elif how == "elsewhere":
        (tmp_path / "first").mkdir()
        (tmp_path / "first" / program).write_text("#!/bin/sh\n")
        (tmp_path / "first" / program).chmod(0o755)
        before = f"import os; os.environ['PATH'] = {str(tmp_path / 'first')!r} + os.pathsep + os.environ['PATH']"
    elif how == "another python":
        installed.command(program, first="#!/usr/bin/python3")
        installed.record()
    else:
        (installed.bin / "sawe_orca").mkdir()
    found = installed.read(before)
    assert any(why in x for x in found[2]), found


def test_a_long_path_of_python_is_read_from_the_second_line(installed):
    for program in ("sawe", "sawe-role"):
        installed.command(program, first=f"#!/bin/sh\n{3 * chr(39)}exec' \"{installed.bin}/python3\" \"$0\" \"$@\"\n' {3 * chr(39)}")
    installed.record()
    assert installed.read() == ["9", WHEEL, []]
