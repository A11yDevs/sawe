"""Ask an installed wheel for what it offers, and for what went (SEP-0006, UG-08; SP-15 of #91).

    python -I tests/wheel_surface.py examples/documents

What each name takes and gives is ``surface-2.json``, in the two domains and without a profile; each command of before 1.4.0 is an
error of use; and a client that knows only the command line and JSON takes a document through the whole path.

Run with the Python of a clean environment that has only the installed wheel. Needs ``opa`` in PATH; uses no Orca, ``gh`` or network,
and the folders of XDG are temporary.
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
from sawe.consumers import CAPABILITIES, SENSITIVE  # noqa: E402
from sawe.machine import Machine  # noqa: E402
from sawe_orca.runtime import OrcaRuntime  # noqa: E402

for _pkg in (sawe, sawe.qualification, sawe_dev, sawe_orca):
    assert "site-packages" in _pkg.__file__, _pkg.__file__

TABLE = json.loads(S.FILE.read_text(encoding="utf-8"))
# The machine is in the wheel, and is read from it (SEP-0004, E2-10).
follow = Machine.load(pathlib.Path(sawe_orca.__file__).parent / "machines" / "follow.jsonc")
assert follow.decide("submitted", "track", {}).kind == "admitted" and set(follow.events) == {"track", "reconcile", "associate"}
# The presets go in the wheel and are read from it (P1, PR-13).
assert set(OrcaRuntime().presets) == {"dev.full-review@1", "dev.review-by-impact@1"}

bad: list[tuple] = []
bin_dir = pathlib.Path(sys.executable).parent
SAWE = [str(bin_dir / "sawe")]
work = pathlib.Path(tempfile.mkdtemp())
config, room = work / "config/sawe", work / "named"
ENV = {"HOME": str(work / "home"), "PATH": os.environ["PATH"], "XDG_CONFIG_HOME": str(work / "config"), "XDG_STATE_HOME": str(work / "state")}
EVERY = {"consumers": {"c": {"capabilities": [name for name, of in CAPABILITIES.items() if of.kind != SENSITIVE]}}}


def run(*words: str, host=SAWE) -> subprocess.CompletedProcess:
    return subprocess.run([*host, *words], capture_output=True, text=True, env=ENV, cwd=work, stdin=subprocess.DEVNULL)


def ask(name: str, value, *front: str, host=SAWE, code: int = 0, status: str = "ok") -> dict:
    done = run(*front, name, json.dumps(value), host=host)
    answer = json.loads(done.stdout or "{}")
    if (done.returncode, answer.get("status")) != (code, status):
        bad.append((front, name, done.returncode, done.stdout[-300:], done.stderr[-300:]))
    return answer.get("result" if status == "ok" else "details") or {}


def checks(**wanted) -> dict:
    return {one["check"]: one for one in ask("host.diagnose@1", {}, **wanted).get("checks", ())}


def profile(name: str, domain: str, **more) -> None:
    (config / "profiles" / f"{name}.json").write_text(json.dumps({"schema_version": 1, "name": name, "domain": domain, "config": more}))


# --- with nothing configured, and then with a profile of software ---
if checks(code=1, status="blocked").get("config-dir", {}).get("path") != str(config):
    bad.append(("host.diagnose@1 does not say where it looked",))
shown = run("--help")
if shown.returncode or "host.diagnose@1" not in shown.stdout:
    bad.append(("--help", shown.returncode, shown.stderr[-300:]))

(config / "domains/software-development").mkdir(parents=True)
(config / "profiles").mkdir()
software = config / "domains/software-development/domain.json"
software.write_text(json.dumps({"schema_version": 2, "name": "software-development", "version": "1", "description": "d", "capabilities": ["d"]}))
profile("p", "software-development", repository="a/b", operations=EVERY)

# A host of the minimal contract over the wheel, with the packages of the other domain blocked (SEP-0006, CG-09).
shutil.copytree(sys.argv[1], room, ignore=shutil.ignore_patterns("__pycache__", "state"))
SERVER = f"""import sys
from pathlib import Path
room = Path({str(room)!r})
sys.path.insert(0, str(room))
sys.modules["sawe_orca"] = sys.modules["sawe_dev"] = None
import documents_demo
from sawe import capabilities
if sys.argv[1] == "tool":
    documents_demo.run(room / "library/report", sys.argv[2], sys.argv[3])
else:
    sys.exit(capabilities.main(sys.argv[1:], runtimes=[documents_demo.DocumentsHost()], config_dir=room, state_dir=room / "state"))
"""
NAMED = [sys.executable, "-I", "-c", SERVER]
told = json.loads((room / "profiles/documents.json").read_text(encoding="utf-8"))
told["name"], told["config"]["operations"] = "every", EVERY
told["config"]["planning"] = "documents.planning@1"
(room / "profiles/every.json").write_text(json.dumps(told), encoding="utf-8")

# --- what is offered is what the surface says ---
for host, front, domain in ((SAWE, (), None), (SAWE, ("--profile", "p", "--consumer", "c"), "software-development"),
                            (NAMED, ("--profile", "every", "--consumer", "c"), "documents-demo")):
    found, wanted = S.portrait(lambda name, value: ask(name, value, *front, host=host)), S.expected(TABLE, domain)
    for name in sorted({*found["capabilities"], *wanted["capabilities"]}):
        if found["capabilities"].get(name) != wanted["capabilities"].get(name):
            bad.append((domain, name, found["capabilities"].get(name), wanted["capabilities"].get(name)))
    if found["of_the_ctk"] != wanted["of_the_ctk"]:
        bad.append((domain, found["of_the_ctk"]))

# --- what went is an error of use, that writes nothing, and nothing of it is installed ---
before = {str(f) for f in work.rglob("*")}
for words in S.REFUSED:
    done = run(*words)
    if done.returncode != 1 or done.stdout or "NAME@VERSION" not in done.stderr:
        bad.append(("it is still offered", words, done.returncode, done.stdout, done.stderr[-200:]))
if {str(f) for f in work.rglob("*")} != before:
    bad.append(("what is refused wrote something",))
bad.extend((name, "it is still installed") for name in (
    "sawe.cli", "sawe.authorization", "sawe.effective", "sawe.guided", "sawe.recovery", "sawe.planning_binding", "sawe.role",
    "sawe_orca.dispatch_pilot", "sawe_orca.preflight", "sawe_orca.publishing", "sawe_orca.review_transport", "sawe_orca.review_pilot",
    "sawe_orca.grants", "sawe_orca.recovery", "sawe_orca.unanswered", "sawe_orca.antigravity", "sawe_orca.permissions",
    "sawe_orca.role_cli", "sawe_orca.caller") if importlib.util.find_spec(name))
if (bin_dir / "sawe-role").exists():
    bad.append(("sawe-role", "it is still installed"))

# --- a configuration that is refused is told why, and a domain that nobody here serves is no error of it ---
profile("old", "software-development", repository="a/b", operations={"contracts": {}})
(config / "domains/other").mkdir()
(config / "domains/other/domain.json").write_text(json.dumps({"schema_version": 1, "name": "other", "policy": {}, "capabilities": {}}))
found = checks(code=1, status="blocked")
if "contracts" not in found["profile:old"].get("detail", "") or not found["profile:p"]["ok"]:
    bad.append(("host.diagnose@1", found))
if "write 2, leave out policy" not in found["domain:other"].get("detail", ""):
    bad.append(("host.diagnose@1", found["domain:other"]))

# --- a plan that is verified without a profile; and the whole path, for a client that has only a command line and JSON ---
plan = ask("workflow.plan@1", {"target": "report", "goal": "validated", "ir": True}, "--profile", "every", "--consumer", "c", host=NAMED)
if ask("planning.verify@1", plan).get("status") != "verified":
    bad.append(("planning.verify@1",))
done = subprocess.run([sys.executable, "-I", str(HERE / "consumer_client.py"), json.dumps(NAMED), json.dumps([*NAMED, "tool"])],
                      capture_output=True, text=True, env=ENV, cwd=work)
if done.returncode:
    bad.append(("a client of the example", done.returncode, done.stderr[-300:]))

shutil.rmtree(work)
for b in bad:
    print("BAD", b)
print(len(TABLE["capabilities"]), "names asked;", len(S.REFUSED), "commands refused;", len(bad), "wrong")
sys.exit(bool(bad))
