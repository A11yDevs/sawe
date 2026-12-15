"""Narrow live pilot: launch an existing, operator-approved Orca task.

No inference from undocumented inventory output. Global capacity and worktree
exclusivity are human-attested in v0.1, not dynamically enforced.
"""
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from .local import Journal


def command(args):
    proc = subprocess.run(args, capture_output=True, text=True, check=True, timeout=90)
    result = json.loads(proc.stdout)
    if not isinstance(result, dict):
        raise ValueError("unexpected response")
    return result


def orca_result(response):
    if response.get("ok") is not True or not isinstance(response.get("result"), dict):
        raise ValueError("unconfirmed Orca response")
    return response["result"]


def load_config(path: Path):
    return validate_config(json.loads(path.read_text()))


def validate_config(cfg):
    for key in ("repository", "task_id", "worktree", "agent", "model", "expires_at"):
        if not isinstance(cfg.get(key), str) or not cfg[key] or cfg[key].startswith("-"):
            raise ValueError(f"invalid {key}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", cfg["repository"]):
        raise ValueError("invalid repository")
    if type(cfg.get("issue")) is not int or cfg["issue"] <= 0:
        raise ValueError("invalid issue")
    if not cfg["task_id"].startswith("task_") or not cfg["worktree"].startswith("identity:"):
        raise ValueError("require existing task and exact worktree identity")
    expires = datetime.fromisoformat(cfg["expires_at"])
    if expires.tzinfo is None:
        raise ValueError("expiry must contain timezone")
    return cfg


class OrcaDomain:
    def __init__(self, config, journal: Journal, runner=command):
        self.cfg, self.journal, self.runner = config, journal, runner
        self.target = f'{config["repository"]}#{config["issue"]}'

    def observe(self, action):
        cfg = self.cfg
        issue = self.runner(["gh", "issue", "view", str(cfg["issue"]), "--repo", cfg["repository"], "--json", "state,url"])
        orca_result(self.runner(["orca", "status", "--json"]))
        # Conservative: any previous submitted/uncertain attempt fences this pilot.
        unused = not self.journal.read()
        expires = datetime.fromisoformat(cfg["expires_at"])
        authorized = (cfg.get("approved") is True and action.target == self.target
                      and datetime.now(timezone.utc) < expires)
        return {"authorized": authorized, "issue_open": issue.get("state") == "OPEN",
                "orca_available": True, "unused": unused,
                "budget_attested": cfg.get("single_launch_within_global_limit") is True,
                "profile_attested": cfg.get("model_and_account_verified") is True,
                "prerequisites_attested": cfg.get("dependencies_and_exclusive_worktree_verified") is True}

    def execute(self, action):
        cfg = self.cfg
        if self.journal.read():
            raise RuntimeError("pilot already used")
        record = {"status": "uncertain", "target": action.target, "task_id": cfg["task_id"]}
        self.journal.write(record)  # durable intention BEFORE side effect
        receipt = orca_result(self.runner(["orca", "orchestration", "worker-start",
            "--task", cfg["task_id"], "--worktree", cfg["worktree"], "--agent", cfg["agent"],
            "--model", cfg["model"], "--full", "--json"]))
        # Record the raw receipt, do not infer completion, effective model or identity.
        self.journal.write({**record, "status": "receipt_received", "receipt": receipt})
        return receipt
