"""The rules of a host for an agent that asks ``sawe`` by name (SEP-0005, C3a part 1, 8): what they open, what goes round them, the same
work by a command and by its name, and the recipe. The rules are matched as the documents of OpenCode say; none ran in it."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
from ctk.schema import problem

from sawe import capabilities, context
from sawe.mediation import ACTIONS, LOCAL, NAMES, SENSITIVE
from sawe_orca import caller
from sawe_orca.opencode import OpenCode
from sawe_orca.permissions import rules
from sawe_orca.runtime import OrcaRuntime
from test_authority import MAY, MAY_NOT
from test_capabilities import AGENT, EVERY, Desk, codes, session
from test_capabilities_software import Asked
from test_documents import needs_opa
from test_managed import ISSUE, PR, REPO, TARGET
from test_role_software import ROLE

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "integration/opencode/coordinator-sawe.json"
RECIPE = (ROOT / "docs/architecture/papel-por-nome.md").read_text(encoding="utf-8")
SET = {"schema": "sawe.permissions@1", "other": "deny", "groups": ["inspect"]}
LOCALS = [n for n, a in NAMES.items() if ACTIONS[a].kind == LOCAL]
QUERIES = [n for n in NAMES if n not in LOCALS]


def base(effect):
    return {"action": "*", "resource": "*", "effect": effect}


@pytest.fixture(autouse=True)
def one_moment(monkeypatch):
    """``Desk.ask`` compares two answers, which may be of two seconds."""
    monkeypatch.setattr(context, "moment", lambda at: "now")


@pytest.fixture(params=[(which, other) for which in ("file", "role") for other in ("ask", "deny")], ids="-".join)
def shell(request, tmp_path):
    """The rules of the file over a base of the operator, and the ones that are generated for a role with every action."""
    which, other = request.param
    found = ([base(other), *rules.by_name("p")] if which == "file" else
             rules.of_role({**SET, "other": other}, tmp_path, "coordinator", "p", (), EVERY))

    def tell(command):
        return rules.effect(found, "shell", command)
    tell.other, tell.found = other, found
    return tell


# --- 8.1 · the rules --------------------------------------------------------------------------------------------------------------

def test_c3a_19_the_file_of_the_package_is_the_one_that_is_generated():
    assert json.loads(FILE.read_text(encoding="utf-8")) == rules.by_name("PROFILE") == rules.by_name("PROFILE")
    filled = json.loads(FILE.read_text(encoding="utf-8").replace("PROFILE", "a.b-1"))  # as the recipe says to do it
    assert filled == rules.by_name("a.b-1")


def test_c3a_19_the_neutral_ones_are_the_ones_of_the_catalog(tmp_path, capsys):
    shown = Desk(tmp_path, capsys).ask("reflect.list@1", profile=None)["result"]["capabilities"]
    assert {c["id"] for c in shown} <= set(rules._NEUTRAL) and set(rules._NEUTRAL) - {c["id"] for c in shown} == set()


def test_each_name_is_open_whole_and_a_record_only_with_its_intention(shell):
    for name in (*QUERIES, *rules._NEUTRAL):
        for value in ("'{}'", """'{"target": "a/sawe#1", "ir": true}'""", r'''"{\"operation\": \"op_1\"}"''', "--format human '{}'", "--help", ""):
            assert shell(f"sawe --profile p {name} {value}".strip()) == "allow", (name, value)
        assert shell(f"sawe --profile p --mode execute {name} '{{}}'") == "deny"
    for name in LOCALS:
        assert shell(f"sawe --profile p --mode execute {name} '{{}}'") == "allow"
        for before in ("--profile p", "--profile p --mode observe", "--mode execute --profile p", "--mode execute"):
            assert shell(f"sawe {before} {name} '{{}}'") == "deny", (name, before)
    for name in ("workflow.plan@2", "workflow.plan@11", "workflow.plan", "new.name@1", "reflect.other@1"):
        assert shell(f"sawe --profile p {name} '{{}}'") == "deny", name


def test_a_role_has_only_the_names_of_its_actions(tmp_path):
    found = rules.of_role(SET, tmp_path, "coordinator", "p", (), ["status", "operation track"])
    opened = {n for n in NAMES if "allow" in (rules.effect(found, "shell", f"sawe --profile p {n} '{{}}'"),
                                              rules.effect(found, "shell", f"sawe --profile p --mode execute {n} '{{}}'"))}
    assert opened == {"workflow.status@1", "workflow.track@1", "planning.verify@1"}
    assert rules.effect(found, "shell", "sawe-role --role coordinator --profile p status") == "allow"  # as it was


@pytest.mark.parametrize("wrong", ["*", "a*", "a b", "../a", "", "a'b", "a/b", ".a", "-a", "a\n", "a?", "$a"])
def test_c3a_30_a_name_that_a_rule_cannot_say_generates_nothing(wrong):
    with pytest.raises(ValueError, match="cannot name it exactly"):
        rules.by_name(wrong)
    with pytest.raises(ValueError, match="before the name|no name of a profile"):
        capabilities._front(["--profile", wrong, "reflect.list@1", "{}"])


@pytest.mark.parametrize("after, good", [
    ([], True), ([{"action": "shell", "resource": "x *", "effect": "deny"}], True),
    ([{"action": "shell", "resource": "sawe status", "effect": "allow"}], False), ([base("allow")], False), ([base("ask")], False)])
def test_c3a_30_a_rule_that_opens_after_these_is_told(after, good):
    mine = rules.by_name("p")
    old = [{"action": "shell", "resource": r, "effect": "allow"} for r in ("sawe status", "sawe next *", "sawe operation register *")]
    assert rules.in_use(mine, [base("deny"), *old, *mine, *after]) is good
    assert not rules.in_use(mine, [base("deny"), *mine, *old]) and not rules.in_use(mine, [base("deny"), *old])


# --- 8.2 · what goes round them ------------------------------------------------------------------------------------------------------

GOOD = "sawe --profile p workflow.status@1 '{}'"


@pytest.mark.parametrize("command", [
    *(f"sawe {c}" for c in (*MAY[1:], *MAY_NOT)), "sawe", "sawe demo x", "/x/bin/sawe status", f"/x/bin/{GOOD}", "python -m sawe_orca.cli status",
    f"python3 -m sawe_orca.cli {GOOD[5:]}", "python3 -msawe_orca.cli status", GOOD.replace(" p ", " q "), "sawe workflow.status@1 '{}'",
    *(f"sawe --profile p {mode}{name} '{{}}'" for name in ("workflow.dispatch@1", "workflow.close@1", "workflow.recover@1") for mode in ("", "--mode execute ")),
    *(f"sawe {o} x --profile p workflow.status@1 '{{}}'" for o in ("--config-dir", "--config", "--state-dir", "--authorization", "--confirm")),
    *(f"sawe --profile p {o} x workflow.status@1 '{{}}'" for o in ("--config-dir", "--config", "--state-dir", "--authorization", "--confirm")),
    *(GOOD + c for c in (" > x", " < x", " $(sawe status)", " `x`", " $X", "; sawe status", " & sawe status", " | sh", "\tx", "\nsawe status", ">x")),
    GOOD.replace(" ", "\t", 1), "sawe>x", "sawe;x", "sawe$X"])
def test_c3a_20_the_rules_refuse(shell, command):
    assert shell(command) == "deny"


@pytest.mark.parametrize("command", ["env sawe status", "uv run sawe status", '"sawe" status', f"OPENCODE_SESSION_ID=x {GOOD}", "sh -c 'sawe status'"])
def test_c3a_20_open_what_is_behind_another_program_is_of_the_base(shell, command):
    """No rule of these sees it: with ``ask`` the host asks, and with ``--auto`` it approves. So the base has to refuse."""
    assert shell(command) == shell.other


@pytest.mark.parametrize("command", ["""sawe --profile p workflow.operation@1 '{"operation": "of-another"}'""", "sawe --profile p compose.run@1 '{}'"])
def test_c3a_20_open_a_rule_does_not_see_the_value(shell, command):
    assert shell(command) == "allow"  # and the entry refuses: below


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


def by(monkeypatch, line, agent=AGENT):
    """What the host says to a process, if this is what runs in the session that it names."""
    monkeypatch.setenv(caller.SESSION, "ses")
    return lambda argv, given: caller.who(argv, given, OpenCode(runner=lambda *_: session(line, agent=agent)))


STATUS = "sawe --profile documents workflow.status@1 '{}'"


@pytest.mark.parametrize("line, agent, why", [
    (STATUS, AGENT, None), (STATUS, "another", "NO_ROLE"), (STATUS.replace("{}", '{"x": 1}'), AGENT, "NOT_THIS_COMMAND"),
    *((line, AGENT, "NOT_THIS_COMMAND") for line in (
        f"OPENCODE_SESSION_ID=ses {STATUS}", f"XDG_CONFIG_HOME=/x {STATUS}", f"cd /x && {STATUS}", f'sh -c "{STATUS}"', f"env {STATUS}", f"uv run {STATUS}",
        f"echo '{{}}' | {STATUS}", f"{STATUS} < x", "sawe status"))])
@needs_opa
def test_c3a_20_the_entry_recognizes_only_the_command_itself(desk, monkeypatch, line, agent, why):
    argv = ["--profile", "documents", "workflow.status@1", "{}"]
    host = desk.serve(who=by(monkeypatch, line, agent), argv=argv)
    assert host.context.caller.why == why
    assert codes(host.service.invoke("workflow.status@1", {})) == ([] if why is None else ["UNKNOWN_CAPABILITY"])


@needs_opa
def test_c3a_20_the_entry_refuses_without_any_rule(desk):
    operation = desk.submitted()
    before = desk.recorded
    for field in ("mode", "role", "profile", "authorization"):
        assert codes(desk.ask("workflow.status@1", {field: "x"})) == ["INVALID_INPUT"]
    assert desk.ask("workflow.track@1", {"operation": operation}, execute=False)["status"] == "refused"
    for name in ("workflow.dispatch@1", "workflow.close@1"):
        assert codes(desk.ask(name)) == ["UNKNOWN_CAPABILITY"]
    desk.roles({"coordinator": EVERY}, "other", agent="another")
    told = [desk.ask("host.whoami@1", profile=name)["result"] for name in ("other", "nowhere")]
    assert told[0] == told[1] and told[0]["why"] == "NO_ROLE"
    desk.roles({"coordinator": ["status"]})
    for name, value in (("reflect.describe@1", {}), ("reflect.validate@1", {"input": {}})):
        assert (codes(desk.ask(name, {**value, "capability": "workflow.next@1"})) == codes(desk.ask(name, {**value, "capability": "no.such@1"}))
                == ["UNKNOWN_CAPABILITY"])

    def checked(name):
        made = {"compositionVersion": 1, "inputType": "workflow.next.input@1", "outputType": "workflow.next.output@1", "output": "a",
                "steps": [{"id": "a", "capability": name, "from": "$input"}], "limits": {"maxCalls": 1, "timeoutMs": 1000}}
        return json.dumps(desk.ask("compose.check@1", {"composition": made})).replace(name, "NAME")
    assert checked("workflow.next@1") == checked("no.such@1") and desk.recorded == before


# --- 8.3 · the same work, by a command and by its name ----------------------------------------------------------------------------------

SAID = {"detail", "error", "notes", "unread", "why"}  # what somebody else wrote does not go out by name (7.5)


def plain(value):
    """An answer without the words of others, and without what is new each time: the ids of operations and the times."""
    if isinstance(value, dict):
        return {plain(k): plain(v) for k, v in value.items() if k not in SAID and not re.search(r"(_at|^at|revision|asked|read_at|as_of|observed_at|elapsed)$", k)}
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+(Z|\+00:00)", "TIME", re.sub(r"\b(op|at)_[0-9a-f]{32}", r"\1_ID", value))
    return value


def kept(path):
    """The journal, without the same."""
    with sqlite3.connect(path / "state/journal.db") as db:
        db.row_factory = sqlite3.Row
        found = {table: [dict(r) for r in db.execute(f"select * from {table} order by rowid")] for table in ("operations", "events", "units", "unit_references")}
    for rows in found.values():
        for row in rows:
            row.update({k: json.loads(v) for k, v in row.items() if isinstance(v, str) and v[:1] in "{["})
    return plain(found)


@needs_opa
def test_c3a_20_in_software_a_name_does_what_its_command_did(tmp_path, capsys):
    issue = f"{REPO}#{ISSUE}"
    desks = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        desks.append(Asked(tmp_path / name, capsys))
    one, two = desks
    two.allowed([a for a in ACTIONS if ACTIONS[a].kind != SENSITIVE])
    one.allowed([a for a in ACTIONS if ACTIONS[a].kind != SENSITIVE])
    dispatch, = {d.host.dispatch(1, "developer") for d in desks}
    second, = {d.host.dispatch(2, "reviewer") for d in desks}
    P = ("--profile", "p")

    def same(words, name, value, told=lambda old: old):
        old = one.run(*words)
        code, new = two.named(name, value)
        assert (code, new["status"]) == (0, "ok"), (name, new)
        assert plain(new["result"]) == plain(told(old)), name
        assert kept(one.path) == kept(two.path), name
        return old, new["result"]
    first = same(("operation", "register", issue, *P, "--dispatch", dispatch, "--purpose", "implementation"),
                 "workflow.register@1", {"target": issue, "dispatch": dispatch, "purpose": "implementation"})
    same(("operation", "register", TARGET, *P, "--dispatch", second, "--purpose", "technical_review"),
         "workflow.register@1", {"target": TARGET, "dispatch": second, "purpose": "technical_review"})
    same(("operation", "associate", dispatch, *P, "--pr", str(PR)), "workflow.associate@1", {"operation": dispatch, "pr": PR})
    for d in desks:
        d.host.finish(dispatch)
    same(("operation", "track", dispatch, *P), "workflow.track@1", {"operation": dispatch})
    same(("next", TARGET, *P, "--compact"), "workflow.next@1", {"target": TARGET, "compact": True})
    same(("next", TARGET, *P), "workflow.next@1", {"target": TARGET})
    same(("context", TARGET, *P), "workflow.context@1", {"target": TARGET})
    same(("operation", "show", dispatch), "workflow.operation@1", {"operation": dispatch})
    with sqlite3.connect(one.path / "state/journal.db") as a, sqlite3.connect(two.path / "state/journal.db") as b:
        keys = [db.execute("select operation_key from operations order by rowid").fetchall() for db in (a, b)]
    assert keys[0] == keys[1] and len(keys[0]) == 2 and first[0]["operation_id"] != first[1]["operation_id"]
    # The differences that are accepted: one operation, and not every one.
    for d in desks:
        d.host.finish(second)
    same(("reconcile", "--dry-run"), "workflow.reconcile.preview@1", {"operation": second},
         lambda old: {**old, "observations": [o for o in old["observations"] if o["dispatch"] == second]} if "dispatch" in old["observations"][0] else
         {**old, "observations": old["observations"][-1:]})


@needs_opa
def test_c3a_20_in_documents_a_name_does_what_its_command_did(tmp_path, capsys):
    one, two = (Desk(tmp_path / name, capsys) for name in ("a", "b"))
    ids = one.submitted(), two.submitted()
    P = ("--profile", "documents")
    for words, name, value in ((("next", "report", *P), "workflow.next@1", {"target": "report"}),
                               (("operation", "track", ids[0], *P), "workflow.track@1", {"operation": ids[1]}),
                               (("plan", "report", *P, "--ir"), "workflow.plan@1", {"target": "report", "ir": True}),
                               (("context", "report", *P), "workflow.context@1", {"target": "report"}),
                               (("operation", "show", ids[0]), "workflow.operation@1", {"operation": ids[1]})):
        old, new = one.run(*words), two.ask(name, value)
        said = new["result"] if new["status"] == "ok" else new["details"]
        executions = [json.dumps(plain(x)) for x in (old, said)]
        assert re.sub(r"[0-9a-f]{64}", "DIGEST", executions[0]) == re.sub(r"[0-9a-f]{64}", "DIGEST", executions[1]), name


def test_c3a_20_a_query_by_name_makes_no_journal(desk):
    for name, value in (("workflow.status@1", {}), ("workflow.context@1", {"target": "report"}), ("workflow.plan@1", {"target": "report"})):
        desk.ask(name, value)
    assert not (desk.path / "state").exists()


# --- 8.4 · the recipe -------------------------------------------------------------------------------------------------------------------

def recipe(name):
    return re.search(rf"<!-- recipe:{name} -->\n```\w+\n(.*?)```", RECIPE, re.S)[1]


def policy_answers(folder, role="coordinator"):
    """The very commands of the document. None: ``opa check`` refuses the file, or there is no answer."""
    script = "set -eo pipefail\n" + recipe("policy").replace("POLITICAS", str(folder)).replace('"role":"coordinator"', f'"role":"{role}"')
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    return json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else None


class Software(Asked):
    folder, profile_, target = "domains/d/policies", "p", TARGET

    def ask_(self, name, value, execute=None):
        code = capabilities.main(["--profile", "p", *(["--mode", "execute"] if execute else []), name, json.dumps(value)], runtimes=[self.composed()],
                                 who=lambda *_: (AGENT, None), config_dir=self.path, state_dir=self.path / "state")
        return code, json.loads(self.capsys.readouterr().out)


class Documents(Desk):
    folder, profile_, target = "domains/documents-demo/policies", "documents", "report"

    def ask_(self, name, value, execute=None):
        answer = self.ask(name, value, execute=execute or False)
        return self.code, answer


@needs_opa
@pytest.mark.parametrize("kind", [Software, Documents])
def test_c3a_31_the_recipe_from_a_profile_without_a_role(tmp_path, capsys, kind):
    place = kind(tmp_path, capsys)
    file, folder = place.path / f"profiles/{place.profile_}.json", place.path / place.folder
    told = json.loads(file.read_text(encoding="utf-8"))
    roles = (told["config"].get("operations") or {}).get("roles") or {}
    roles.pop("coordinator", None)
    file.write_text(json.dumps(told), encoding="utf-8")
    reference = ROLE if kind is Software else ROOT / "examples/documents/domains/documents-demo/policies/role.rego"
    folder.mkdir(exist_ok=True)
    (folder / "role.rego").unlink(missing_ok=True)

    def who():
        return place.ask_("host.whoami@1", {})[1]["result"]
    assert who()["why"] == "NO_ROLE"
    added = json.loads(recipe("role").replace("NOME-DO-AGENTE-NO-OPENCODE", AGENT))["operations"]["roles"]
    told["config"].setdefault("operations", {}).setdefault("roles", {}).update(added)
    file.write_text(json.dumps(told), encoding="utf-8")
    assert (who()["recognized"], who()["role"]) == (True, "coordinator")

    # The policy: absent, wrong, one that refuses everything, and the reference of the same domain.
    def status():
        return codes(place.ask_("workflow.status@1", {})[1])
    assert policy_answers(folder) is None and status() == ["POLICY_UNAVAILABLE"]
    (folder / "role.rego").write_text("no rego")
    assert policy_answers(folder) is None and status() == ["POLICY_UNAVAILABLE"]
    (folder / "role.rego").write_text('package sawe.role\ndecision := {"allow": false, "reasons": ["NOTHING"]}\n')
    assert policy_answers(folder) == {"allow": False, "reasons": ["NOTHING"]} and status() == ["NOTHING"]
    shutil.copy(reference, folder / "role.rego")
    assert policy_answers(folder) == {"allow": True, "reasons": []} and status() == []
    refused = policy_answers(folder, "another")
    assert refused["allow"] is False and refused["reasons"]

    # What the agent proves, with the rules over a base that refuses. Nothing of it changes a file of the person.
    before = {p: p.read_bytes() for p in place.path.rglob("*") if p.is_file()}
    found = [base("deny"), *rules.by_name(place.profile_)]
    steps = re.findall(r"^\| `(sawe [^`]*)` \| (.*) \|$", RECIPE.split("**7. Provar")[1].split("**8. Voltar")[0], re.M)
    assert len(steps) == 4
    for line, expected in steps:
        line = line.replace("--profile P", f"--profile {place.profile_}")
        assert rules.effect(found, "shell", line) == ("deny" if expected.startswith("Negado") else "allow"), line
    assert rules.effect(found, "shell", f"""sawe --profile {place.profile_} workflow.track@1 '{{"operation":"nao-existe"}}'""") == "deny"
    code, answer = place.ask_("workflow.track@1", {"operation": "nao-existe"}, execute=True)
    assert (code, answer["status"], codes(answer)) == (1, "error", ["UNKNOWN_OPERATION"])
    assert {p: p.read_bytes() for p in place.path.rglob("*") if p.is_file()} == before
    # Going back: the rules open nothing in a version without the names, which has only the commands.
    assert all("@1 " in r["resource"] or "-h" in r["resource"] for r in rules.by_name("p") if r["effect"] == "allow")


def test_the_runtime_that_is_installed_has_a_name_for_each_rule_but_the_one_that_guides():
    names = {r["resource"].split()[-2] for r in rules.by_name("p") if r["effect"] == "allow" and "@" in r["resource"]}
    assert names == {*NAMES, *rules._NEUTRAL} and not getattr(OrcaRuntime, "supports_guided", False)


def test_what_the_skill_says_to_write_is_open_and_is_of_its_type():
    """Each command by name of ``integration/SKILL.md``: the rules open it, and its JSON is valid in the domain of software."""
    text = (ROOT / "integration/SKILL.md").read_text(encoding="utf-8").replace('"pr":N', '"pr":1')
    found = re.findall(r"(--mode execute )?([a-z]+\.[a-z.]+@1) '(\{[^']*\})'", text)
    assert len(found) >= 10
    for mode, name, value in found:
        assert rules.effect([base("deny"), *rules.by_name("P")], "shell", f"sawe --profile P {mode}{name} '{value}'") == "allow", name
        if name in capabilities.CARDS:
            card, added = capabilities.CARDS[name], OrcaRuntime.role_inputs.get(NAMES[name], {}) if capabilities.CARDS[name].extended else {}
            schema = {**card.takes, "properties": {**card.takes["properties"], **added.get("properties", {})}}
            assert problem(json.loads(value), schema) is None, name


def test_c3a_22_each_document_tells_mediation_from_isolation():
    for name in ("docs/architecture/current.md", "docs/architecture/public-surface.md", "docs/architecture/papel-por-nome.md", "README.md", "integration/SKILL.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert re.search(r"mediação, e não isolamento|Não é isolamento|mediation and not isolation|not a sandbox", text), name
