"""Default configuration layout for SAWE.

    <root>/domains/<name>/domain.json     domain definitions (and their policy)
    <root>/profiles/<name>.json          project profiles
    <root>/pilot.json                    authorization (human-owned, separate)

The journal lives in the state directory, not here. Loading this layout reads
nothing and grants nothing.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path.home() / ".config" / "sawe"
AUTHORIZATION_FILE = "pilot.json"


@dataclass(frozen=True)
class ConfigLayout:
    root: Path = DEFAULT_ROOT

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
