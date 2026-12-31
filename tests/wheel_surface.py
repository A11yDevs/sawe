"""Ask an installed wheel for what is left of the surface, and for what went (SEP-0006, D-CE-12, CE-12; SP-15 of #91).

    python -I tests/wheel_surface.py examples/documents

It is what the wheel offers until ``surface-2`` (E1-d): the commands that remain, with the fields they had, the capabilities by name,
the domain chosen by its name, and each command that went as a usage error.

Run with the Python of a clean environment that has only the installed wheel.
Needs ``opa`` in PATH; uses no Orca, ``gh``, network or XDG state.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import public_surface as S  # noqa: E402
import sawe  # noqa: E402
import sawe.qualification  # noqa: E402  (in the wheel, and not in the surface: SEP-0003, Q1-11)
import sawe_dev  # noqa: E402
import sawe_orca  # noqa: E402
from sawe.machine import Machine  # noqa: E402

for _pkg in (sawe, sawe.qualification, sawe_dev, sawe_orca):
    assert "site-packages" in _pkg.__file__, _pkg.__file__

TABLE = S.left(json.loads((HERE / "fixtures/public_surface/surface-1.json").read_text(encoding="utf-8")))
assert "qualification" not in json.dumps(TABLE)
# The machine is in the wheel, and is read from it (SEP-0004, E2-10).
follow = Machine.load(pathlib.Path(sawe_orca.__file__).parent / "machines" / "follow.jsonc")
assert follow.decide("submitted", "track", {}).kind == "admitted" and set(follow.events) == {"track", "reconcile", "associate"}
work = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(sys.argv[1], work / "documents", ignore=shutil.ignore_patterns("__pycache__"))
profile = work / "documents/profiles/documents.json"
told = json.loads(profile.read_text(encoding="utf-8"))
told["config"]["planning"] = "documents.planning@1"
profile.write_text(json.dumps(told), encoding="utf-8")

SAWE = [str(pathlib.Path(sys.executable).parent / "sawe")]
DOCS = [
    sys.executable,
    str(work / "documents/documents_demo.py"),
    "--config-dir",
    str(work / "documents"),
    "--state-dir",
    str(work / "state"),
]
ENV = {"HOME": str(work / "home"), "PATH": os.environ["PATH"]}
bad: list[tuple] = []
answered: set[str] = set()


def run(command: str, *argv: str, host=SAWE, code: int | tuple[int, ...] = 0,
        error: bool = False, software: bool = False) -> dict:
    done = subprocess.run([*host, *command.split(), *argv], capture_output=True, text=True, env=ENV, cwd=work)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        bad.append((command, argv, "stdout is not one JSON", done.stdout[:80], done.stderr[-200:]))
        return {}
    expected = code if isinstance(code, tuple) else (code,)
    if done.returncode not in expected or (answer.get("status") == "error") != error:
        bad.append((command, argv, done.returncode, answer))
    bad.extend((command, argv, p) for p in S.problems(TABLE, command, answer, done.returncode, argv, software))
    if not error:
        answered.add(command)
    return answer


for command, spec in TABLE["commands"].items():
    shown = subprocess.run([*SAWE, *command.split(), "--help"], capture_output=True, text=True, env=ENV, cwd=work)
    words = set(shown.stdout.replace(",", " ").replace("[", " ").replace("]", " ").split())
    lost = [o for o in [*spec["options"], *spec.get("software_options", ())] if o not in words]
    if shown.returncode or lost:
        bad.append((command, "--help", shown.returncode, lost))

# Installed default command line, with nothing configured (no Orca/gh/network).
for command in ("domain list", "profile list", "status", "reconcile"):
    run(command)
run("reconcile", "--dry-run")
run("doctor", code=1)  # there is no configuration, and neither Orca nor gh
run("next", "a/b#1", code=1, error=True)  # usage error: missing --profile
run("status", "--bogus", code=1, error=True)  # usage error: unknown option
for command in ("next", "context", "plan"):
    run(command, "a/b#1", "--profile", "absent", code=1, error=True)
for command in ("operation register", "operation track", "operation show", "operation associate"):
    more = {
        "operation register": ("--profile", "p", "--dispatch", "d", "--purpose", "correction"),
        "operation show": (),
        "operation associate": ("--profile", "p", "--pr", "1"),
    }
    target = "a/b#1" if command == "operation register" else "op_absent"
    run(command, target, *more.get(command, ("--profile", "p")), code=1, error=True)

# What went is a usage error, that opens no journal (D-CE-7), and nothing of it is installed.
before = {str(f): f.read_bytes() for f in work.rglob("*") if f.is_file()}
for words in S.REFUSED:
    done = subprocess.run([*SAWE, "--state-dir", str(work / "refused"), *words], capture_output=True, text=True, env=ENV, cwd=work)
    if done.returncode != 1 or json.loads(done.stdout or "{}").get("type") != "UsageError":
        bad.append(("it is still offered", words, done.returncode, done.stdout, done.stderr[-200:]))
if {str(f): f.read_bytes() for f in work.rglob("*") if f.is_file()} != before:
    bad.append(("what is refused wrote something",))
bad.extend((name, "it is still installed") for name in (
    "sawe.authorization", "sawe.effective", "sawe.guided", "sawe.recovery", "sawe.planning_binding", "sawe_orca.dispatch_pilot",
    "sawe_orca.preflight", "sawe_orca.publishing", "sawe_orca.review_transport", "sawe_orca.review_pilot", "sawe_orca.grants",
    "sawe_orca.recovery", "sawe_orca.unanswered", "sawe_orca.antigravity", "sawe_orca.permissions")
    if importlib.util.find_spec(name))

# The entry of a role left in 1.4.0 (D-CG-8), and what recognized a session with it.
if (pathlib.Path(sys.executable).parent / "sawe-role").exists() or any(
        importlib.util.find_spec(name) for name in ("sawe.role", "sawe_orca.role_cli", "sawe_orca.caller")):
    bad.append(("sawe-role", "it is still installed"))

# The names with a version, over the CTK that the wheel brings (SEP-0005, C3a part 1). They are experimental, and not in the table.
assert "@" not in "".join(TABLE["commands"])
for words, code, told in ((("reflect.list@1", "{}"), 0, "ok"), (("host.whoami@1", "{}"), 0, "ok"), (("workflow.status@1", "{}"), 1, "error"),
                          (("--profile", "absent", "--consumer", "c", "--mode", "execute", "workflow.track@1", '{"operation": "x"}'), 1, "error")):
    done = subprocess.run([*SAWE, *words], capture_output=True, text=True, env=ENV, cwd=work, stdin=subprocess.DEVNULL)
    if done.returncode != code or json.loads(done.stdout or "{}").get("status") != told:
        bad.append(("by name", words, done.returncode, done.stdout, done.stderr[-200:]))

# And the whole path by name in the example, for a client that has only a command line and JSON (SEP-0006, CG-09).
shutil.copytree(sys.argv[1], work / "named", ignore=shutil.ignore_patterns("__pycache__"))
SERVER = """import sys
from pathlib import Path
room = Path({room!r})
sys.path.insert(0, str(room))
sys.modules["sawe_orca"] = sys.modules["sawe_dev"] = None
import documents_demo
from documents_demo import DocumentsHost
from sawe import capabilities
if sys.argv[1] == "tool":
    documents_demo.run(room / "library/report", sys.argv[2], sys.argv[3])
else:
    sys.exit(capabilities.main(sys.argv[1:], runtimes=[DocumentsHost()], config_dir=room, state_dir=room / "state"))
""".format(room=str(work / "named"))
NAMED = [sys.executable, "-I", "-c", SERVER]
done = subprocess.run([sys.executable, "-I", str(HERE / "consumer_client.py"), json.dumps(NAMED), json.dumps([*NAMED, "tool"])],
                      capture_output=True, text=True, env=ENV, cwd=work)
if done.returncode:
    bad.append(("a client of the example", done.returncode, done.stderr[-300:]))

# By name, for a consumer that lists everything: what is offered is this, whoever is the domain (D-CE-6).
OFFERED = {"reflect.list@1", "reflect.describe@1", "reflect.help@1", "reflect.validate@1", "compose.check@1", "compose.run@1", "host.whoami@1", "domain.list@1", "domain.show@1", "profile.list@1", "profile.show@1",
           "workflow.context@1", "workflow.operation@1", "workflow.status@1", "host.doctor@1", "workflow.plan@1", "planning.verify@1",
           "workflow.next@1", "workflow.register@1", "workflow.track@1"}
done = subprocess.run([*NAMED, "--profile", "documents", "--consumer", "coordinator", "reflect.list@1", "{}"], capture_output=True, text=True,
                      env=ENV, cwd=work, stdin=subprocess.DEVNULL)
listed = {one["id"] for one in json.loads(done.stdout or "{}").get("result", {}).get("capabilities", ())}
if listed != OFFERED:
    bad.append(("offered by name", sorted(listed ^ OFFERED)))

# A domain that nobody here serves is refused, whatever it declares (D-CE-5), and one of before 1.4.0 says what to change.
other = work / "other"
(other / "domains/acessilia-orca").mkdir(parents=True)
(other / "profiles").mkdir()
(other / "profiles/p.json").write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "acessilia-orca", "config": {}}))
for domain, says in (({"schema_version": 2, "name": "acessilia-orca", "capabilities": ["dispatch_developer"]}, "is not served here"),
                     ({"schema_version": 1, "name": "acessilia-orca", "policy": {}, "capabilities": {}}, "write 2, leave out policy")):
    (other / "domains/acessilia-orca/domain.json").write_text(json.dumps(domain))
    told = run("next", "a/b#1", "--profile", "p", "--config-dir", str(other), code=1, error=True)
    if says not in told.get("message", ""):
        bad.append(("a domain", domain["schema_version"], told))

# A host of the minimal contract: main(runtimes=, extensions=), over the wheel kernel.
P = ("report", "--profile", "documents")
run("domain show", "documents-demo", host=DOCS)
run("profile show", "documents", host=DOCS)
run("next", *P, host=DOCS)
run("next", *P, "--compact", host=DOCS)
run("context", *P, host=DOCS)
plan = run("plan", *P, "--goal", "validated", "--ir", host=DOCS)
(work / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
run("model verify", str(work / "plan.json"))
(work / "none.json").write_text("{}", encoding="utf-8")
run("model verify", str(work / "none.json"), code=1)
subprocess.run([*NAMED, "tool", "extract_structure", "run-x"], check=True, env=ENV, cwd=work)
shutil.copytree(work / "named/library", work / "documents/library", dirs_exist_ok=True)
made = run("operation register", *P, "--dispatch", "run-x", "--purpose", "extract_structure", host=DOCS)
operation = made.get("operation_id") or ""
run("operation track", operation, "--profile", "documents", host=DOCS)
run("operation show", operation, host=DOCS)
run("status", host=DOCS)

shutil.rmtree(work)
for b in bad:
    print("BAD", b)
print(
    len(TABLE["commands"]),
    "commands with --help;",
    len(answered),
    "answered; only as an error:",
    sorted(set(TABLE["commands"]) - answered),
)
sys.exit(bool(bad))
