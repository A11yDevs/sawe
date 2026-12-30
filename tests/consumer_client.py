"""A consumer that knows nothing of SAWE but its command line and JSON (SEP-0006, CG-09).

    python -I tests/consumer_client.py SAWE TOOL

Each of the two is a command, as a JSON list of words: the ``sawe`` of a host, and a program that runs a tool of the library, which is
not SAWE. It takes a document through extracting and validating, tells SAWE what was done, and stops at the first answer it did not
expect. It imports only what comes with Python."""
import json
import subprocess
import sys

SAWE, TOOL = map(json.loads, sys.argv[1:3])


def ask(name, value, *, consumer="coordinator", execute=False, code=0):
    words = ["--profile", "documents", "--consumer", consumer, *(["--mode", "execute"] if execute else []), name, json.dumps(value)]
    done = subprocess.run([*SAWE, *words], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode != code:
        sys.exit(f"{name} {value}: {done.returncode}, not {code}\n{done.stdout}{done.stderr}")
    answer = json.loads(done.stdout)
    return answer["result"] if answer["status"] == "ok" else [one["code"] for one in (answer.get("reasons") or [answer["error"]])]


def same(found, expected):
    if found != expected:
        sys.exit(f"{found!r}, and not {expected!r}")


who = ask("host.whoami@1", {})
same((who["recognized"], who["consumer"], who["assurance"]), (True, "coordinator", "declared"))
listed = {one["id"] for one in ask("reflect.list@1", {})["capabilities"]}
same({"workflow.next@1", "workflow.register@1", "workflow.track@1"} <= listed, True)
same("workflow.dispatch@1" in listed, False)
work = {"target": "report"}
operations = []
for capability, transition in (("extract_structure", "extract"), ("validate_structure", "validate")):
    same(ask("workflow.context@1", work)["now"]["next"], transition)
    execution = f"run-{capability}"
    given = {**work, "dispatch": execution, "purpose": capability}
    same(ask("workflow.register@1", given, execute=True, code=1), ["REQUEST_FAILED"])  # nobody ran it yet
    subprocess.run([*TOOL, capability, execution], check=True)
    same(ask("workflow.register@1", given, code=2), ["EXECUTE_REQUIRED"])
    same(ask("workflow.register@1", given, consumer="panel", execute=True, code=1), ["UNKNOWN_CAPABILITY"])
    made = ask("workflow.register@1", given, execute=True)
    same(made["created"], True)
    same(ask("workflow.register@1", given, execute=True), {**made, "created": False})
    operation = {"operation": made["operation_id"]}
    tracked = ask("workflow.track@1", operation, execute=True)
    same((tracked["state"], tracked["observation"]["objective"]["status"]), ("committed", "proven"))
    told = ask("workflow.operation@1", operation, consumer="panel")  # who only looks sees who asked for each record
    same([(e["by"] or {}).get("consumer") for e in told["events"] if e["kind"] == "requested"], ["coordinator", "coordinator"])
    operations.append(made["operation_id"])
same(ask("workflow.next@1", work, execute=True)["next"], "correct")
same(ask("workflow.next@1", work, consumer="panel", execute=True, code=1), ["UNKNOWN_CAPABILITY"])
print(json.dumps(operations))
