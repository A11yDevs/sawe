"""What ``surface-2.json`` says of the names of 1.4.0, against what a host answers of itself, and its tables (SEP-0006, E1-d, D-UG-6).

``surface-1.json`` is the surface of the 1.x. It is history, and nothing here reads it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

FILE = Path(__file__).resolve().parent / "fixtures/public_surface/surface-2.json"
KIND = {"string": "texto", "boolean": "booleano", "integer": "inteiro", "number": "número", "object": "objeto", "array": "lista"}
OWN = ("reflect.", "compose.")  # of the CTK, which says what they are

# Every command of before 1.4.0, with what it needed: each is an error of use now.
REFUSED = (
    ["domain", "list"], ["domain", "show", "d"], ["profile", "list"], ["profile", "show", "p"], ["next", "a/b#1", "--profile", "p"],
    ["context", "a/b#1", "--profile", "p"], ["plan", "a/b#1", "--profile", "p"], ["operation", "register", "a/b#1", "--profile", "p"],
    ["operation", "track", "op_1", "--profile", "p"], ["operation", "associate", "op_1", "--profile", "p"], ["operation", "show", "op_1"],
    ["status"], ["doctor"], ["reconcile"], ["reconcile", "--dry-run"], ["model", "verify", "plan.json"], ["demo", "README.md"],
    ["document", "inspect", "report", "--profile", "p"], ["--profile", "p", "next", "a/b#1"], ["--mode", "execute", "status"],
    ["--config-dir", ".", "status"], ["--state-dir", ".", "host.whoami@1", "{}"], ["--config-dir", ".", "host.whoami@1", "{}"],
    ["dispatch", "a/b#1", "--profile", "p", "--live"], ["check", "a/b#1", "--profile", "p"], ["step", "a/b#1", "--profile", "p"],
    ["operation", "close", "op_1", "--profile", "p", "--reason", "r"], ["operation", "recover", "op_1", "--profile", "p"],
    ["worker", "dispatch", "a/b#1"], ["review", "publish", "a/b#1"], ["permissions", "show"],
    ["--authorization", "grant.json", "status"], ["--config", "grant.json", "status"], [])


def fields(schema: Mapping[str, Any], at: str = "") -> dict[str, str]:
    """Each field of a type, by its path, with what it is; ``?`` after one that may be left out, or be null."""
    found: dict[str, str] = {}
    for name, inner in schema.get("properties", {}).items():
        path = f"{at}{name}" + ("" if name in schema.get("required", ()) else "?")
        kinds = inner["type"] if isinstance(inner.get("type"), list) else [inner.get("type", "string")]
        of = inner.get("items", {}) if "array" in kinds else inner
        if "properties" in of:
            if "null" in kinds:  # what is inside does not say that all of it may be null
                found[path] = " or ".join(kinds)
            found |= fields(of, f"{path}{'[]' if of is not inner else ''}.")
        else:
            found[path] = "string" if "enum" in inner else " or ".join(kinds)
    return found


def portrait(ask: Callable[[str, Mapping[str, Any]], Mapping[str, Any]]) -> dict[str, Any]:
    """What a host offers, as it says it itself. ``ask(name, value)`` gives the result of a query of the CTK."""
    listed = [one["id"] for one in ask("reflect.list@1", {})["capabilities"]]
    found: dict[str, Any] = {"of_the_ctk": sorted(n for n in listed if n.startswith(OWN)), "capabilities": {}}
    for name in sorted(n for n in listed if not n.startswith(OWN)):
        told = ask("reflect.describe@1", {"capability": name})
        takes = told["input"]
        found["capabilities"][name] = {
            "class": told["capability"]["effects"]["class"],
            "takes": fields(takes["schema"]) if ".input@" in takes["id"] else takes["id"], "gives": fields(told["output"]["schema"])}
    return found


def expected(table: Mapping[str, Any], domain: str | None) -> dict[str, Any]:
    """What the file says that a host of ``domain`` has; without one, only what is neutral."""
    found: dict[str, Any] = {"of_the_ctk": table["of_the_ctk"], "capabilities": {}}
    for name, of in table["capabilities"].items():
        if of["neutral"] or domain is not None and domain in of.get("domains", (domain,)):
            added = of.get("added", {}).get(domain, {})
            takes = of["takes"] if isinstance(of["takes"], str) else {**of["takes"], **added}
            found["capabilities"][name] = {"class": of["class"], "takes": takes, "gives": of["gives"]}
    return found


# --- the tables of docs/architecture/public-surface.md ---

def _kind(told: str) -> str:
    return " ou ".join("`null`" if one == "null" else KIND[one] for one in told.split(" or "))


def _takes(of: Mapping[str, Any]) -> str:
    if isinstance(of["takes"], str):
        return f"`{of['takes']}`"
    own = [f"`{name}`" for name in of["takes"]]
    return ", ".join([*own, *(f"`{name}` ({domain})" for domain, more in of.get("added", {}).items() for name in more)]) or "vazia"


def render(table: Mapping[str, Any]) -> str:
    lines = ["| Nome | Classe | Entrada | Só no domínio |", "| --- | --- | --- | --- |"]
    for name, of in table["capabilities"].items():
        kind = f"`{of['class']}`" + (", neutra" if of["neutral"] else "")
        lines.append(f"| `{name}` | {kind} | {_takes(of)} | {', '.join(f'`{d}`' for d in of.get('domains', ())) or '—'} |")
    lines += ["", "| Nome | Campo exigido em `ok` | Valor |", "| --- | --- | --- |"]
    for name, of in table["capabilities"].items():
        lines += [f"| `{name}` | `{path}` | {_kind(kind)} |" for path, kind in of["gives"].items()]
    return "\n".join(lines)


if __name__ == "__main__":
    print(render(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
