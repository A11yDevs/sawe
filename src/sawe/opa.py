"""Generic OPA CLI backend, replaceable with a PDDL validator later."""
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping
from .engine import Action, Decision


class OPA:
    def __init__(self, policy: Path, query: str, executable: str = "opa"):
        self.policy, self.query, self.executable = policy, query, executable

    def evaluate(self, action: Action, facts: Mapping[str, Any]) -> Decision:
        proc = subprocess.run(
            [self.executable, "eval", "--format", "json", "--data", str(self.policy),
             "--stdin-input", self.query],
            input=json.dumps({"action": {"name": action.name, "target": action.target,
                                         "parameters": dict(action.parameters)}, "facts": facts}, allow_nan=False),
            text=True, capture_output=True, check=True, timeout=15,
        )
        result = json.loads(proc.stdout)["result"]
        if len(result) != 1 or len(result[0]["expressions"]) != 1:
            raise ValueError("OPA decision not unique")
        value = result[0]["expressions"][0]["value"]
        allowed, reasons = value["allow"], value["reasons"]
        if type(allowed) is not bool or not isinstance(reasons, list) or not all(isinstance(r, str) for r in reasons):
            raise ValueError("invalid OPA decision")
        if allowed and reasons or not allowed and not reasons:
            raise ValueError("inconsistent OPA decision")
        return Decision(allowed, tuple(reasons))
