"""Verify the enumerated 1.0.0 public surface against an installed wheel (#91 / SP-15).

    python -I tests/wheel_surface.py tests/fixtures/public_surface/surface-1.json examples/documents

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
from sawe_orca import dispatch_pilot  # noqa: E402

for _pkg in (sawe, sawe.qualification, sawe_dev, sawe_orca):
    assert "site-packages" in _pkg.__file__, _pkg.__file__

TABLE = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
assert "qualification" not in json.dumps(TABLE)
# The machine is in the wheel, and is read from it (SEP-0004, E2-10).
assert (pathlib.Path(sawe_orca.__file__).parent / "machines" / "follow.jsonc").is_file()
assert dispatch_pilot.FOLLOW.decide("uncertain", "recover", {}).kind == "admitted"
work = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(sys.argv[2], work / "documents", ignore=shutil.ignore_patterns("__pycache__"))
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
# Its default would open, and close, a connection to GitHub (1.2.0, #115): here, to where nobody listens.
OFFLINE = [sys.executable, "-I", "-c", "import sys; from sawe_orca import cli, review_transport as t; t.HOST = '127.0.0.1:1';"
           " sys.exit(cli.main(sys.argv[1:]))"]
run("doctor", host=OFFLINE, code=1)
run("next", "a/b#1", code=1, error=True)  # usage error: missing --profile
run("status", "--bogus", code=1, error=True)  # usage error: unknown option
for command in ("next", "context", "plan", "step", "check", "dispatch"):
    run(command, "a/b#1", "--profile", "absent", code=1, error=True)
for command in ("operation register", "operation track", "operation show", "operation close", "operation recover", "operation associate"):
    more = {
        "operation register": ("--profile", "p", "--dispatch", "d", "--purpose", "correction"),
        "operation show": (),
        "operation close": ("--profile", "p", "--reason", "r"),
        "operation associate": ("--profile", "p", "--pr", "1"),
    }
    target = "a/b#1" if command == "operation register" else "op_absent"
    run(command, target, *more.get(command, ("--profile", "p")), code=1, error=True)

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
shutil.copytree(sys.argv[2], work / "named", ignore=shutil.ignore_patterns("__pycache__"))
SERVER = """import sys
from pathlib import Path
room = Path({room!r})
sys.path.insert(0, str(room))
sys.modules["sawe_orca"] = sys.modules["sawe_dev"] = None
from documents_demo import DocumentsHost
from sawe import capabilities
if sys.argv[1] == "tool":
    DocumentsHost()._run(sys.argv[2], room / "library/report", sys.argv[3])
else:
    sys.exit(capabilities.main(sys.argv[1:], runtimes=[DocumentsHost()], config_dir=room, state_dir=room / "state"))
""".format(room=str(work / "named"))
NAMED = [sys.executable, "-I", "-c", SERVER]
done = subprocess.run([sys.executable, "-I", str(HERE / "consumer_client.py"), json.dumps(NAMED), json.dumps([*NAMED, "tool"])],
                      capture_output=True, text=True, env=ENV, cwd=work)
if done.returncode:
    bad.append(("a client of the example", done.returncode, done.stderr[-300:]))

# A host of the minimal contract: main(runtimes=, extensions=), over the wheel kernel.
P = ("report", "--profile", "documents")
run("domain show", "documents-demo", host=DOCS)
run("profile show", "documents", host=DOCS)
run("next", *P, host=DOCS)
run("next", *P, "--compact", host=DOCS)
run("context", *P, host=DOCS)
run("check", *P, "--capability", "extract_structure", host=DOCS)
run("check", *P, "--capability", "export_document", host=DOCS, code=2)
plan = run("plan", *P, "--goal", "validated", "--ir", "--bindings", host=DOCS)
(work / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
run("model verify", str(work / "plan.json"))
(work / "none.json").write_text("{}", encoding="utf-8")
run("model verify", str(work / "none.json"), code=1)
step = run("step", *P, "--goal", "validated", host=DOCS)
run("step", *P, "--goal", "validated", "--confirm", "0" * 64, "--live", host=DOCS, code=2)
done = run("step", *P, "--goal", "validated", "--confirm", step.get("proposal_sha256") or "", "--live", host=DOCS)
operation = done.get("operation_id") or ""
run("step", *P, "--goal", "validated", host=DOCS)
run("operation track", operation, "--profile", "documents", host=DOCS)
run("operation show", operation, host=DOCS)
run("dispatch", *P, "--capability", "validate_structure", host=DOCS)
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
