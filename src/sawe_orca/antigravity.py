"""Read-only CLI adapter of agy (Antigravity): the models it says it has. Nothing is read of its sessions."""
from __future__ import annotations

import subprocess
from typing import Any, Callable

from .transcript import RuntimeEvidenceError

Runner = Callable[[list[str]], Any]


class Antigravity:
    def __init__(self, executable: str = "agy", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as exc:
            raise RuntimeEvidenceError(f"agy unavailable: {type(exc).__name__}", ours=True) from None
        if proc.returncode != 0:
            raise RuntimeEvidenceError(f"agy models exited {proc.returncode}", ours=True)
        return proc.stdout

    def models(self, directory: str) -> list[str]:
        """The first column of ``agy models``: a line is an identifier, a tab and a name. It is the same in every directory."""
        lines = [line for line in str(self.runner([self.executable, "models"])).splitlines() if line.strip()]
        found = [line.partition("\t")[0].strip() for line in lines]
        if not found or not all("\t" in line and name.isprintable() and name for line, name in zip(lines, found)):
            raise RuntimeEvidenceError("agy listed its models in a form that is not known, or listed none", ours=True)
        return found
