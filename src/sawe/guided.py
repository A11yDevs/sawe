"""Generic guided step (G-1): guards, proposal, canonical digest and recorded basis.

Pure and domain-independent: no I/O, no execution, no authorization decision.
"""
from __future__ import annotations

import hashlib
import json
from importlib import metadata
from typing import Any, Mapping

PROPOSAL_SCHEMA = "sawe.guided-proposal@1"
BASIS_SCHEMA = "sawe.guided-basis@1"
BASIS_EVENT = "guided_basis"
MAX_BASIS_BYTES = 256 * 1024  # 256 KiB


def canonical(data: Any) -> str:
    """Canonical JSON used for digests and recorded basis."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def proposal_sha256(prop: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of a guided proposal."""
    return hashlib.sha256(canonical(prop).encode("utf-8")).hexdigest()


def guards(answer: Mapping[str, Any], *, confirm: str | None = None,
           proposal_digest: str | None = None) -> list[dict[str, Any]]:
    """Evaluate guided-step guards in fixed order (D-G1-3).

    ``goal_satisfied`` is not a failure: returns an empty list. Otherwise returns every failing guard
    in precedence order so ``reasons[0]["code"]`` is always the decided code of Table G.
    """
    status = answer.get("status")
    if status == "goal_satisfied":
        return []
    steps = answer.get("steps") or ()
    first = steps[0] if steps else {}
    comparison = (answer.get("comparison") or {}).get("result")
    reasons: list[dict[str, Any]] = []
    if status != "plan_found" or not steps:
        reasons.append({"code": "not_planned", "status": status})
    if answer.get("reasons"):
        reasons.append({"code": "abstention", "reasons": list(answer.get("reasons") or ())})
    if answer.get("bindings_status") != "complete":
        reasons.append({"code": "bindings_incomplete", "bindings_status": answer.get("bindings_status")})
    if comparison != "agree":
        reasons.append({"code": "disagrees_with_propose", "comparison": comparison})
    if bool(first.get("human_only")):
        reasons.append({"code": "human_only", "action": first.get("action")})
    if bool(first.get("predicted_only")):
        reasons.append({"code": "predicted", "action": first.get("action")})
    if confirm is not None and (proposal_digest is None or confirm != proposal_digest):
        reasons.append({"code": "proposal_changed", "confirmed": confirm, "proposal_sha256": proposal_digest})
    return reasons


def decide(answer: Mapping[str, Any], *, confirm: str | None = None,
           proposal_digest: str | None = None) -> str:
    """Single decision code of Table G for one planning answer and optional confirmation."""
    if answer.get("status") == "goal_satisfied":
        return "goal_satisfied"
    failed = guards(answer, confirm=confirm, proposal_digest=proposal_digest)
    if failed:
        return failed[0]["code"]
    return "proposed" if confirm is None else "dispatch"


def _basis_projection(answer: Mapping[str, Any]) -> dict[str, Any]:
    """Conservative projection of the qualified reading from ``observation_basis``, without ``current`` or timestamps."""
    observed = answer.get("observation_basis")
    if not isinstance(observed, Mapping):
        raise ValueError("planning answer has no observation_basis")
    raw_sources = observed.get("sources")
    raw_facts = observed.get("facts")
    if not isinstance(raw_sources, list) or not isinstance(raw_facts, Mapping):
        raise ValueError("observation_basis must carry sources and facts")
    unit = observed.get("work_unit", answer.get("work_unit"))
    by_id = {s["id"]: s for s in raw_sources}
    sources = [
        {"id": s["id"], "kind": s["kind"], "revision": s.get("revision"), "scope": s.get("scope", unit)}
        for s in sorted(raw_sources, key=lambda item: item["id"])
    ]
    facts: dict[str, list[dict[str, Any]]] = {}
    for name, entry in sorted(raw_facts.items()):
        if isinstance(entry, list):
            facts[name] = [
                {
                    "value": item.get("value"),
                    "origin": item.get("origin", "observed"),
                    "evidence": sorted(
                        [{"source": ev["source"], "revision": ev.get("revision")} for ev in item.get("evidence", ())],
                        key=lambda ev: (ev["source"], "" if ev.get("revision") is None else str(ev["revision"])),
                    ),
                }
                for item in entry
            ]
        elif isinstance(entry, Mapping):
            cited = entry.get("sources") or ()
            facts[name] = [{
                "value": entry.get("value"),
                "origin": entry.get("origin", "observed"),
                "evidence": [{"source": sid, "revision": by_id[sid].get("revision")}
                             for sid in sorted(cited) if sid in by_id],
            }]
        else:
            raise ValueError(f"malformed observation_basis fact: {name}")
    return {"facts": facts, "sources": sources, "snapshot": answer.get("snapshot")}


def proposal(answer: Mapping[str, Any], capability: str, parameters: Mapping[str, Any], *,
             target: str | None = None, purpose: str | None = None) -> dict[str, Any]:
    """Build the versioned proposal ``sawe.guided-proposal@1`` from a passing planning answer (D-G1-2)."""
    steps = answer.get("steps") or ()
    if not steps:
        raise ValueError("cannot build a guided proposal without a planned step")
    first = steps[0]
    if capability != first.get("capability"):
        raise ValueError(f"capability {capability!r} does not match planned step {first.get('capability')!r}")
    cat = answer.get("catalog")
    catalog_ref = f"{cat['id']}@{cat['version']}" if isinstance(cat, Mapping) else cat
    goal = answer.get("goal")
    goal_name = goal["name"] if isinstance(goal, Mapping) else goal
    bindings_digest = answer.get("action_bindings_sha256")
    if not isinstance(bindings_digest, str) or not bindings_digest:
        raise ValueError("guided proposal requires action_bindings_sha256")
    resolved_purpose = first.get("purpose") if purpose is None else purpose
    resolved_target = answer.get("target") or answer.get("work_unit") if target is None else target
    return {
        "schema": PROPOSAL_SCHEMA,
        "work_unit": {"domain": answer["domain"], "id": answer["work_unit"]},
        "goal": goal_name,
        "catalog": catalog_ref,
        "action_bindings_sha256": bindings_digest,
        "action": first["action"],
        "capability": capability,
        "purpose": resolved_purpose,
        "target": resolved_target,
        "parameters": dict(parameters),
        "basis": _basis_projection(answer),
    }


def _package_version() -> str:
    try:
        return metadata.version("sawe-engine")
    except metadata.PackageNotFoundError:
        return "unknown"


def _authorization_ref(authorization: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(authorization, Mapping) or not authorization.get("authority_id"):
        return None
    ref: dict[str, Any] = {"authority_id": authorization["authority_id"]}
    if "parameters_digest" in authorization:
        ref["parameters_digest"] = authorization["parameters_digest"]
    elif "scope_digest" in authorization:
        ref["scope_digest"] = authorization["scope_digest"]
    return ref


def basis(*, prop: Mapping[str, Any], answer: Mapping[str, Any], proposal_digest: str | None = None,
          authorization: Mapping[str, Any] | None = None, package_version: str | None = None) -> dict[str, Any]:
    """Build the versioned basis ``sawe.guided-basis@1`` recorded with the reservation (D-G1-7)."""
    computed = proposal_sha256(prop)
    if proposal_digest is not None and proposal_digest != computed:
        raise ValueError("proposal_digest does not match proposal")
    ir_model = answer.get("model")
    if not isinstance(ir_model, Mapping) or not all(
        k in ir_model for k in ("ir", "domain_sha256", "problem_sha256", "domain", "problem")
    ):
        raise ValueError("guided basis requires the complete IR v1 model")
    action_bindings = answer.get("action_bindings")
    binding_rules = answer.get("binding_rules")
    if not isinstance(action_bindings, list) or not isinstance(binding_rules, Mapping):
        raise ValueError("guided basis requires action_bindings and binding_rules")
    record = {
        "schema": BASIS_SCHEMA,
        "package_version": _package_version() if package_version is None else package_version,
        "proposal": dict(prop),
        "proposal_sha256": computed,
        "model": dict(ir_model),
        "action_bindings": [dict(entry) for entry in action_bindings],
        "binding_rules": dict(binding_rules),
        "authorization": _authorization_ref(authorization),
    }
    encoded = canonical(record).encode("utf-8")
    if len(encoded) > MAX_BASIS_BYTES:
        raise ValueError(f"guided basis exceeds {MAX_BASIS_BYTES} bytes ({len(encoded)})")
    return record
