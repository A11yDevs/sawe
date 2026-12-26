"""SEP-0003, Q0. Runs TLC on Generation.tla and says approved, violated or inconclusive of each check.

    python tlc.py tla2tools.jar [OUT.json]

What TLC says decides, not only how it exits: approved needs the sentence of a complete search and an empty queue."""
import hashlib, json, re, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARDS = ("BeginGeneration", "ReleaseGeneration", "ReleaseAttempt")
SAFE = ("TypeOK", "IQ02_NoSecondEffect", "IQ03_BeginsInItsGeneration", "IQ03_ClosesItsGeneration", "IQ04_WhatBeganIsNotClosed")


def config(*, without=(), invariants=SAFE, properties=(), spec="Spec", generations=3, extra=""):
    lines = [f"SPECIFICATION {spec}", "CONSTANTS", "  Actors = {A, B}", "  A = A", "  B = B", f"  MaxGeneration = {generations}"]
    lines += [f"  {g} = {'FALSE' if g in without else 'TRUE'}" for g in GUARDS]
    return "\n".join([*lines, *(f"INVARIANT {i}" for i in invariants), *(f"PROPERTY {p}" for p in properties), extra, ""])


def run(jar, cfg, seconds=60):
    """(verdict, what was broken or why not, the trace, the numbers)"""
    began = time.time()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "Generation.tla").write_text((HERE / "Generation.tla").read_text())
        (work / "run.cfg").write_text(cfg)
        command = ["java", "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC", "-workers", "1", "-noGenerateSpecTE",
                   "-dumpTrace", "json", "trace.json", "-config", "run.cfg", "Generation.tla"]
        try:
            done = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            return "inconclusive", f"more than {seconds} s", None, {}
        out = done.stdout
        trace = json.loads((work / "trace.json").read_text()) if (work / "trace.json").exists() else None
    numbers = {"exit": done.returncode, "seconds": round(time.time() - began, 1)}
    if found := re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue", out):
        numbers |= dict(zip(("generated", "distinct", "queue"), (int(n.replace(",", "")) for n in found[-1])))
    if depth := re.search(r"depth of the complete state graph search is (\d+)", out):
        numbers["depth"] = int(depth[1])
    broken = re.search(r"Invariant (\w+) is violated|Temporal propert(?:y|ies) .*violated|Deadlock reached", out)
    if broken:
        return "violated", broken[1] or broken[0], trace, numbers
    if "Model checking completed. No error has been found." in out and numbers.get("queue") == 0 and done.returncode == 0:
        return "approved", None, None, numbers
    why = next((line for line in out.splitlines() if line.startswith("Error:")), "TLC did not say that it finished")
    return "inconclusive", why.strip(), None, numbers


CHECKS = {
    "all the guards": (config(), "approved"),
    "without BeginGeneration": (config(without=["BeginGeneration"]), "violated"),
    "without ReleaseGeneration": (config(without=["ReleaseGeneration"]), "violated"),
    "without ReleaseAttempt": (config(without=["ReleaseAttempt"]), "violated"),
    "the current one does begin": (config(invariants=["Never_TheCurrentOneBegins"]), "violated"),
    "it begins after a reopening": (config(invariants=["Never_ItBeginsAfterAReopening"]), "violated"),
    "a receipt is possible": (config(invariants=["Never_AReceipt"]), "violated"),
    "whoever was checked is answered": (config(properties=["IsAnswered"], spec="FairSpec"), "approved"),
    "the same without fairness": (config(properties=["IsAnswered"]), "violated"),
    "a configuration that names nothing": (config(invariants=["NoSuchInvariant"]), "inconclusive"),
}

if __name__ == "__main__":
    jar, results = Path(sys.argv[1]).resolve(), {}
    for name, (cfg, expected) in CHECKS.items():
        verdict, why, trace, numbers = run(jar, cfg)
        results[name] = {"verdict": verdict, "expected": expected, "why": why, **numbers, "trace": trace,
                         "config_sha256": hashlib.sha256(cfg.encode()).hexdigest()}
        print(f"{'ok ' if verdict == expected else 'BAD'} {name}: {verdict} {why or ''} {numbers}")
    verdict, why, *_ = run(jar, config(), seconds=0.2)
    results["out of time"] = {"verdict": verdict, "expected": "inconclusive", "why": why}
    print("out of time:", verdict, why)
    results["model_sha256"] = hashlib.sha256((HERE / "Generation.tla").read_bytes()).hexdigest()
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(results, indent=1))
    sys.exit(any(r["verdict"] != r["expected"] for r in results.values() if isinstance(r, dict)))
