"""Default configuration layout for SAWE (XDG aware).

    <config>/sawe/domains/<name>/domain.json   domain definitions and policies
    <config>/sawe/profiles/<name>.json         project profiles
    <config>/sawe/pilot.json                   authorization (human-owned)
    <state>/sawe/journal.db                    durable operation journal

Loading this layout reads nothing and grants nothing.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

AUTHORIZATION_FILE = "pilot.json"


def default_config_root() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "sawe"


def default_state_root() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "sawe"


@dataclass(frozen=True)
class ConfigLayout:
    root: Path = field(default_factory=default_config_root)

    @property
    def domains_dir(self) -> Path:
        return self.root / "domains"

    @property
    def profiles_dir(self) -> Path:
        return self.root / "profiles"

    @property
    def authorization_file(self) -> Path:
        return self.root / AUTHORIZATION_FILE

    def domain(self, name: str) -> Path:
        return self.domains_dir / name

    def profile(self, name: str) -> Path:
        return self.profiles_dir / f"{name}.json"

    def list_domains(self) -> list[str]:
        if not self.domains_dir.is_dir():
            return []
        return sorted(p.name for p in self.domains_dir.iterdir() if (p / "domain.json").is_file())

    def list_profiles(self) -> list[str]:
        if not self.profiles_dir.is_dir():
            return []
        return sorted(p.stem for p in self.profiles_dir.glob("*.json") if p.is_file())
