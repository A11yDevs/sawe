"""Pure verification and Markdown table generation for ``tests/fixtures/public_surface/surface-1.json`` (#91 / V1-01)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

TYPES = {"string": str, "boolean": bool, "object": dict, "array": list}
# What 1.4.0 took out of the surface of the 1.x (SEP-0006, D-CE-5 to D-CE-7). The file of that surface stays as it was: it is history.
WENT = ("operation close", "operation recover", "check", "dispatch", "step")
WENT_OPTIONS = ("--authorization", "--config", "--bindings")
# Every invocation of what went, with what it needed: each is a usage error now, wherever it is written.
REFUSED = (
    ["dispatch", "a/b#1", "--profile", "p", "--live"], ["check", "a/b#1", "--profile", "p"], ["step", "a/b#1", "--profile", "p"],
    ["operation", "close", "op_1", "--profile", "p", "--reason", "r"], ["operation", "recover", "op_1", "--profile", "p"],
    ["worker", "dispatch", "a/b#1"], ["worker", "permissions", "show"], ["review", "publish", "a/b#1"], ["permissions", "show"],
    ["--authorization", "grant.json", "status"], ["--config", "grant.json", "status"], ["status", "--authorization", "grant.json"],
    ["plan", "a/b#1", "--profile", "p", "--bindings"])
KIND = {"string": "texto", "boolean": "booleano", "integer": "inteiro", "number": "número", "object": "objeto", "array": "lista"}


def reach(value: Any, path: str) -> list[Any]:
    """Every value at ``path``; ``[]`` goes into each item of an array. ``KeyError`` when a step is missing."""
    head, _, rest = path.partition(".")
    each = head.endswith("[]")
    value = value[head.removesuffix("[]")]
    items = value if each else [value]
    return [found for item in items for found in (reach(item, rest) if rest else [item])]


def typed(value: Any, spec: str | Mapping[str, Any]) -> bool:
    spec = {"type": spec} if isinstance(spec, str) else spec
    if value is None:
        return bool(spec.get("null"))
    kind = spec["type"]
    if kind in ("integer", "number"):
        good = type(value) is int or (kind == "number" and type(value) is float)
    else:
        good = type(value) is TYPES[kind]
    return good and ("values" not in spec or value in spec["values"])


def missing(answer: Mapping[str, Any], fields: Mapping[str, Any]) -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    for path, spec in fields.items():
        optional = path.endswith("?")
        parts = path.removesuffix("?")
        try:
            if optional:
                head, _, last = parts.rpartition("[].")
                values = [i[last] for i in answer[head] if last in i]
            else:
                values = reach(answer, parts)
        except (KeyError, TypeError):
            found.append((path, "absent"))
            continue
        found += [(path, v) for v in values if not typed(v, spec)]
    return found


def applies(row: Mapping[str, Any], answer: Mapping[str, Any], argv: Sequence[str], code: int) -> bool:
    when = row.get("when") or {}
    codes = row["code"] if isinstance(row["code"], list) else [row["code"]]
    for key, wanted in when.items():
        if key == "has":
            if wanted not in answer:
                return False
        elif key.startswith("--"):
            if key not in argv:
                return False
        elif wanted == "*":
            if key not in answer or code not in codes:
                return False
        elif answer.get(key) not in (wanted if isinstance(wanted, list) else [wanted]):
            return False
    return True


def matching_rows(surface: Mapping[str, Any], command: str, answer: Mapping[str, Any], code: int,
                  argv: Sequence[str] = ()) -> list[Mapping[str, Any]]:
    return [r for r in surface["commands"][command]["answers"] if applies(r, answer, argv, code)]


def problems(surface: Mapping[str, Any], command: str, answer: Any, code: int,
             argv: Sequence[str] = (), software: bool = False) -> list[tuple[str, Any]]:
    """Everything in which one invocation is not what the table says."""
    if isinstance(answer, dict) and answer.get("status") == "error":
        bad = missing(answer, surface["error"]["fields"])
        return bad + ([("code", code)] if code != surface["error"]["code"] else [])
    rows = matching_rows(surface, command, answer, code, argv)
    if not rows:
        return [("no row", {k: answer.get(k) for k in ("status", "kind")})]
    found: list[tuple[str, Any]] = []
    for row in rows:
        if code not in (row["code"] if isinstance(row["code"], list) else [row["code"]]):
            found.append((row["name"], f"code {code}"))
        found += missing(answer, {**row["fields"], **(row.get("software", {}) if software else {})})
    return found


def left(table: Mapping[str, Any]) -> dict[str, Any]:
    """What of the surface of the 1.x is still there until ``surface-2`` (D-CE-12): it answers as it did, but for the capabilities of
    a domain, which are a list of names (D-CE-5)."""
    commands = json.loads(json.dumps({name: spec for name, spec in table["commands"].items() if name not in WENT}))
    for spec in commands.values():
        spec["options"] = [o for o in spec["options"] if o not in WENT_OPTIONS]
        spec["answers"] = [row for row in spec["answers"] if not set(row.get("when") or ()) & set(WENT_OPTIONS)]
    commands["domain show"]["answers"][0]["fields"]["capabilities"] = "array"
    return {"error": table["error"], "global_options": [o for o in table["global_options"] if o not in WENT_OPTIONS], "commands": commands}


# --- Markdown table rendering for docs/architecture/public-surface.md -------------------------------------------

def told(spec: str | Mapping[str, Any]) -> str:
    spec = {"type": spec} if isinstance(spec, str) else spec
    base = ", ".join(f"`{v}`" for v in spec["values"]) if "values" in spec else KIND[spec["type"]]
    return base + (" ou `null`" if spec.get("null") else "")


def when_label(row: Mapping[str, Any]) -> tuple[str, str]:
    codes = " ou ".join(f"`{c}`" for c in (row["code"] if isinstance(row["code"], list) else [row["code"]]))
    parts = []
    for key, value in (row.get("when") or {}).items():
        if key == "has":
            parts.append(f"traz `{value}`")
        elif key.startswith("--"):
            parts.append(f"com `{key}`")
        elif value != "*":
            vals = value if isinstance(value, list) else [value]
            parts.append(f"`{key}`: " + ", ".join(f"`{v}`" for v in vals))
        else:
            parts.append("nos outros casos")
    return codes, "; ".join(parts) or "sempre"


def commands_table(table: Mapping[str, Any]) -> Iterator[str]:
    yield "| Comando | Argumento | Opções | Opções do domínio de software |\n| --- | --- | --- | --- |"
    for name, c in table["commands"].items():
        cell = lambda items: ", ".join(f"`{i}`" for i in items) or "—"  # noqa: E731
        yield f"| `{name}` | {cell(c['positionals'])} | {cell(c['options'])} | {cell(c.get('software_options', ()))} |"


def fields_table(table: Mapping[str, Any]) -> Iterator[str]:
    yield "| Comando | Código | Quando | Campo | Valor |\n| --- | --- | --- | --- | --- |"
    for name, c in table["commands"].items():
        for row in c["answers"]:
            codes, cond = when_label(row)
            for group, mark in ((row["fields"], ""), (row.get("software", {}), " (software)")):
                for path, spec in group.items():
                    optional = " (se houver)" if path.endswith("?") else ""
                    yield f"| `{name}` | {codes} | {cond} | `{path.rstrip('?')}`{optional}{mark} | {told(spec)} |"


def render_commands(table: Mapping[str, Any]) -> str:
    return "\n".join(commands_table(table))


def render_fields(table: Mapping[str, Any]) -> str:
    return "\n".join(fields_table(table))


def render_tables(table: Mapping[str, Any]) -> str:
    return render_commands(table) + "\n\n\n" + render_fields(table)


if __name__ == "__main__":
    print(render_tables(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
