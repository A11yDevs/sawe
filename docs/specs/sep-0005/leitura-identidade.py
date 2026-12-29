#!/usr/bin/env python3
"""SEP-0005, slice C0, package P3: what this machine can say about who is acting. It only reads.

Run it three times, in the same worktree, and paste the three reports:

    python3 leitura-identidade.py terminal        in an ordinary terminal, outside Orca
    python3 leitura-identidade.py orca            in a terminal of Orca
    python3 leitura-identidade.py agent --yes     asked of an agent, inside a session of OpenCode

What it runs: ``ps``, ``opencode --version``, ``opencode session list``, ``opencode api get`` (the last message of one
session), ``orca --version``, ``orca status``, ``orca agent list``, ``orca terminal list`` and ``orca orchestration run-current``.
Of the files of SAWE it only looks at whether they are there, whose they are and who may write them; of its profiles, it counts
those with a role that coordinates. SAWE is not run and its journal is not opened. Nothing is written, sent or started.

The report has only yes and no, counts, versions and names of programs, variables and fields. It has no value of a variable, no
path, account, repository, token or text of a session. Read it before you paste it: the repository is public.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

KNOWN = ("opencode", "orca", "orca-ide", "node", "bun", "python", "python3", "zsh", "bash", "sh", "fish", "login", "Terminal",
         "iTerm2", "tmux", "sshd", "Code", "claude", "codex", "agy", "launchd", "systemd", "init")
FIELD = re.compile(r"[A-Za-z][A-Za-z_]{0,39}")
VERSION = re.compile(r"\d+\.\d+(?:\.\d+)?(?:-[a-z]+\.?\d*)?")
SESSION, TERMINAL = "OPENCODE_SESSION_ID", "ORCA_TERMINAL_HANDLE"


def run(args: list[str], env: Mapping[str, str] | None = None) -> tuple[int, str]:
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, env=env)
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as exc:
        return 127, type(exc).__name__
    return done.returncode, done.stdout


def read(args: list[str], env: Mapping[str, str] | None = None) -> Any:
    code, text = run(args, env)
    try:
        return json.loads(text) if code == 0 else None
    except ValueError:
        return None


def say(what: str, told: Any) -> None:
    told = {True: "yes", False: "no", None: "not read"}.get(told, told) if isinstance(told, (bool, type(None))) else told
    print(f"  {what}: {told}")


def fields(value: Any) -> str:
    """The names of the fields of an object, and of the objects in it: never a value, nor a name that is not of a field."""
    if not isinstance(value, Mapping):
        return "none"
    names = []
    for key, inner in sorted(value.items(), key=lambda pair: str(pair[0])):
        if FIELD.fullmatch(str(key)):
            deeper = [k for k in sorted(map(str, inner)) if FIELD.fullmatch(k)] if isinstance(inner, Mapping) else []
            names.append(f"{key}({', '.join(deeper)})" if deeper else str(key))
    return ", ".join(names) or "none"


def version(program: str) -> str:
    if shutil.which(program) is None:
        return "not installed"
    found = VERSION.search(run([program, "--version"])[1])
    return found[0] if found else "not read"


def ancestors() -> list[str]:
    names, pid = [], os.getppid()
    while pid > 1 and len(names) < 20:
        code, text = run(["ps", "-o", "ppid=,comm=", "-p", str(pid)])
        parts = text.split(None, 1)
        if code or len(parts) != 2 or not parts[0].isdigit():
            break
        name = os.path.basename(parts[1].strip()).lstrip("-")
        names.append(next((k for k in KNOWN if name.lower() == k.lower()), "another program"))
        pid = int(parts[0])
    return names


def process() -> None:
    print("Process")
    say("terminal on the input", sys.stdin.isatty())
    say("programs above this one, nearest first", ", ".join(ancestors()) or "none")
    for prefix in ("OPENCODE", "ORCA"):
        say(f"variables {prefix}*", ", ".join(sorted(k for k in os.environ if k.startswith(prefix) and re.fullmatch(r"[A-Z0-9_]+", k))) or "none")


def last_message(session: str) -> Mapping[str, Any] | None:
    data = read(["opencode", "api", "get", f"/api/session/{quote(session, safe='')}/message?type=assistant&order=desc&limit=1"])
    messages = data.get("data") if isinstance(data, Mapping) else None
    return messages[0] if isinstance(messages, list) and messages and isinstance(messages[0], Mapping) else None


def opencode() -> None:
    print("OpenCode")
    say("version", version("opencode"))
    if shutil.which("opencode") is None:
        return
    listed = read(["opencode", "session", "list", "--format", "json", "--max-count", "5"])
    others = [str(s["id"]) for s in listed if isinstance(s, Mapping) and s.get("id")] if isinstance(listed, list) else None
    say("sessions this process can list here (at most 5)", None if others is None else len(others))
    mine = os.environ.get(SESSION)
    say("this process names a session", bool(mine))
    another = next((s for s in others or () if s != mine), None)
    if another is not None:  # nothing ties a session to who names it: any process may ask of any of them
        say("the agent of a session that is not the one of this process can be read", bool((last_message(another) or {}).get("agent")))
    if not mine:
        return
    message = last_message(mine)
    say("the last message of its own session was read", message is not None)
    if message is None:
        return
    say("it says its agent", bool(message.get("agent")))
    say("fields of the message", fields(message))
    calls = [p for p in message.get("content") or () if isinstance(p, Mapping) and isinstance(p.get("state"), Mapping)]
    here = [p for p in calls if isinstance(p["state"].get("input"), Mapping)
            and Path(__file__).name in str(p["state"]["input"].get("command"))]
    say("one call of the message is this very command", bool(here))
    if here:
        status = here[-1]["state"].get("status")
        say("state of that call", status if status in ("running", "pending", "completed", "error") else "another")
        say("fields of that call", fields({k: v for k, v in here[-1].items() if k != "state"}))
        say("fields of its state", fields({k: v if k == "metadata" else None for k, v in here[-1]["state"].items()}))


def result(args: list[str], env: Mapping[str, str] | None = None) -> Mapping[str, Any] | None:
    data = read(["orca", *args, "--json"], env)
    return data["result"] if isinstance(data, Mapping) and data.get("ok") is True and isinstance(data.get("result"), Mapping) else None


def orca() -> None:
    print("Orca")
    say("version", version("orca"))
    if shutil.which("orca") is None:
        return
    say("it answers", result(["status"]) is not None)
    agents, terminals = result(["agent", "list"]), result(["terminal", "list"])
    of_agents = [a for a in (agents or {}).get("agents") or (agents or {}).get("sessions") or () if isinstance(a, Mapping)]
    of_terminals = [t for t in (terminals or {}).get("terminals") or () if isinstance(t, Mapping)]
    say("agents listed", None if agents is None else len(of_agents))
    say("fields of an agent", fields(of_agents[0]) if of_agents else "none")
    say("terminals listed", None if terminals is None else len(of_terminals))
    say("fields of a terminal", fields(of_terminals[0]) if of_terminals else "none")
    mine, session = os.environ.get(TERMINAL), os.environ.get("ORCA_AGENT_SESSION_ID")
    say("Orca lists the terminal that this process names", any(mine in map(str, t.values()) for t in of_terminals) if mine else "it names none")
    say("Orca lists the agent session that this process names", any(session in map(str, a.values()) for a in of_agents) if session else "it names none")
    say("Orca answers of the Run of this terminal", result(["orchestration", "run-current"]) is not None)
    handle = next((str(t["handle"]) for t in of_terminals if t.get("handle") and str(t["handle"]) != mine), None)
    if handle is None:
        say("Orca answers a process that names the terminal of another", "no other terminal to name")
    else:  # the same query, of this process alone, with the name of another terminal of yours
        kept = {k: v for k, v in os.environ.items() if not k.startswith("ORCA_")}
        say("Orca answers a process that names the terminal of another",
            result(["orchestration", "run-current"], {**kept, TERMINAL: handle}) is not None)


def of_file(what: str, path: Path) -> None:
    try:
        found = path.stat()
    except OSError:
        return say(what, "absent, or it cannot be looked at")
    say(what, f"{'of this user' if found.st_uid == os.getuid() else 'of another user'}, mode {stat.S_IMODE(found.st_mode):o}, "
              f"{'this process may write it' if os.access(path, os.W_OK) else 'this process may not write it'}")


def sawe() -> None:
    print("SAWE")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sawe"
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sawe"
    of_file("configuration folder", config)
    of_file("authorization file", config / "pilot.json")
    of_file("profiles folder", config / "profiles")
    of_file("domains folder", config / "domains")
    of_file("state folder", state)
    of_file("journal", state / "journal.db")
    coordinating = 0
    profiles = sorted((config / "profiles").glob("*.json"))
    for path in profiles:
        try:
            roles = json.loads(path.read_text(encoding="utf-8"))["config"]["operations"]["roles"]
            coordinating += any(isinstance(r, Mapping) and "actions" in r for r in roles.values())
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    say("profiles, and how many have a role that coordinates", f"{len(profiles)}, {coordinating}")
    say("domains with a policy for roles", len(list((config / "domains").glob("*/policies/role.rego"))))
    say("this worktree has rules of OpenCode", (Path.cwd() / ".opencode/opencode.json").is_file())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("place", choices=("terminal", "orca", "agent"), help="where you are running it")
    parser.add_argument("--yes", action="store_true", help="do not ask: for the agent, whose command cannot answer")
    args = parser.parse_args(argv)
    if not args.yes:
        print(__doc__.split("\n\n", 2)[2])
        try:
            answer = input('Type "yes" to read: ')
        except EOFError:
            answer = ""
        if answer.strip() != "yes":
            print("Nothing was read.")
            return 1
    print(f"\n--- report: {args.place}, {sys.platform} ---")
    process()
    opencode()
    orca()
    sawe()
    print("--- end ---")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
