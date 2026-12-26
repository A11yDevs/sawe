"""SEP-0003, Q0. Runs TLC on Generation.tla and says approved, violated or inconclusive of each check.

    python tlc.py tla2tools.jar [OUT.json]

What TLC says decides, not only how it exits: approved needs the sentence of a complete search and an empty queue, and
violated, the name of what was broken. That it is what was expected to break is looked at too: a mutation that breaks
something else shows nothing. OUT.json says of what tool, model and configuration each answer is."""
import hashlib, json, re, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARDS = ("BeginGeneration", "ReleaseGeneration", "ReleaseAttempt")
SAFE = ("TypeOK", "IQ02_NoSecondEffect", "IQ03_BeginsInItsGeneration", "IQ03_ClosesItsGeneration", "IQ04_WhatBeganIsNotClosed")
OPTIONS = ["-workers", "1", "-noGenerateSpecTE", "-dumpTrace", "json", "trace.json", "-config", "run.cfg", "Generation.tla"]
BASE = "main@92912f36fd6860cedb68ef8726bac250794ff87a"  # the code that the model is of


def config(*, without=(), invariants=SAFE, properties=(), spec="Spec", generations=3):
    lines = [f"SPECIFICATION {spec}", "CONSTANTS", "  Actors = {A, B}", "  A = A", "  B = B", f"  MaxGeneration = {generations}"]
    lines += [f"  {g} = {'FALSE' if g in without else 'TRUE'}" for g in GUARDS]
    return "\n".join([*lines, *(f"INVARIANT {i}" for i in invariants), *(f"PROPERTY {p}" for p in properties), ""])


def digest(content):
    return hashlib.sha256(content).hexdigest()


def run(jar, cfg, seconds=60, java="java"):
    """{"verdict", "broken" or "why", "trace", "said": the lines of TLC that decide, and the numbers}"""
    began, answer = time.time(), {"config": cfg, "config_sha256": digest(cfg.encode()), "limit_seconds": seconds}

    def undecided(why):
        return {**answer, "verdict": "inconclusive", "why": why}
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "Generation.tla").write_bytes((HERE / "Generation.tla").read_bytes())
        (work / "run.cfg").write_text(cfg)
        try:
            done = subprocess.run([java, "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC", *OPTIONS], cwd=work,
                                  capture_output=True, text=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            return undecided(f"more than {seconds} s")
        except OSError as exc:
            return undecided(f"TLC could not be run: {type(exc).__name__}")
        try:
            trace = json.loads((work / "trace.json").read_text()) if (work / "trace.json").exists() else None
        except ValueError:
            return undecided("the trace of TLC could not be read")
    out = done.stdout
    answer |= {"exit": done.returncode, "seconds": round(time.time() - began, 1), "said": [
        line for line in out.splitlines() if re.match(r"TLC2 Version|Error:|Model checking completed|[\d,]+ states generated|The depth", line)]}
    if found := re.findall(r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue", out):
        answer |= dict(zip(("generated", "distinct", "queue"), (int(n.replace(",", "")) for n in found[-1])))
    broken = re.search(r"Error: (?:Invariant (\w+) is violated|Temporal property (\w+) was violated|(Deadlock) reached)", out)
    if broken:
        if not trace or not trace.get("counterexample", {}).get("state"):
            return undecided(f"TLC says that {next(filter(None, broken.groups()))} is broken, and gives no sequence")
        return {**answer, "verdict": "violated", "broken": next(filter(None, broken.groups())), "trace": trace}
    if "Model checking completed. No error has been found." in out and answer.get("queue") == 0 and done.returncode == 0:
        return {**answer, "verdict": "approved"}
    return undecided(next((line for line in answer["said"] if line.startswith("Error:")), "TLC did not say that it finished"))


FAIR = "each actor that was checked is given its turn (weak fairness)"
CHECKS = {  # name: (configuration, verdict, what breaks, under what hypothesis)
    "all the guards": (config(), "approved", None, None),
    "without BeginGeneration": (config(without=["BeginGeneration"]), "violated", "IQ03_BeginsInItsGeneration", None),
    "without ReleaseGeneration": (config(without=["ReleaseGeneration"]), "violated", "IQ03_ClosesItsGeneration", None),
    "without ReleaseAttempt": (config(without=["ReleaseAttempt"]), "violated", "IQ04_WhatBeganIsNotClosed", None),
    "the current one does begin": (config(invariants=["Never_TheCurrentOneBegins"]), "violated", "Never_TheCurrentOneBegins", None),
    "it begins after a reopening": (config(invariants=["Never_ItBeginsAfterAReopening"]), "violated", "Never_ItBeginsAfterAReopening", None),
    "a receipt is possible": (config(invariants=["Never_AReceipt"]), "violated", "Never_AReceipt", None),
    "whoever was checked is answered": (config(properties=["IsAnswered"], spec="FairSpec"), "approved", None, FAIR),
    "the same without fairness": (config(properties=["IsAnswered"]), "violated", "IsAnswered", None),
    "a configuration that names nothing": (config(invariants=["NoSuchInvariant"]), "inconclusive", None, None),
}

if __name__ == "__main__":
    jar, checks, bad = Path(sys.argv[1]).resolve(), {}, 0
    every = [(name, verdict, broken, hypothesis, run(jar, cfg)) for name, (cfg, verdict, broken, hypothesis) in CHECKS.items()]
    every += [("out of time", "inconclusive", None, None, run(jar, config(), seconds=0.2)),
              ("no java", "inconclusive", None, None, run(jar, config(), java="no-such-java")),
              ("no TLC", "inconclusive", None, None, run(HERE / "no-such.jar", config()))]
    for name, verdict, broken, hypothesis, answer in every:
        ok = (answer["verdict"], answer.get("broken")) == (verdict, broken)
        bad += not ok
        checks[name] = {**answer, "expected": [verdict, broken], "hypothesis": hypothesis}
        print("ok " if ok else "BAD", name + ":", answer["verdict"], answer.get("broken") or answer.get("why") or "",
              {k: answer[k] for k in ("exit", "seconds", "generated", "distinct", "queue") if k in answer})
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps({
            "base": BASE, "tool": checks["all the guards"].get("said", [None])[0], "tool_sha256": digest(jar.read_bytes()),
            "model_sha256": digest((HERE / "Generation.tla").read_bytes()), "options": OPTIONS,
            "scope": "2 actors, 3 generations", "checks": checks}, indent=1))
    sys.exit(bool(bad))
