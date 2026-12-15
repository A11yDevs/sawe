"""Structured evidence: ACP envelopes extracted from observable artifacts.

Three separate steps:

1. extraction   -- find a JSON envelope in an artifact body (any channel);
2. syntax       -- required fields, types, protocol version, UUID, SHA;
3. semantics    -- PR/repository binding, role coherence and duplicate UUIDs.

The normative schema stays external (ACP ``agent-report.schema.json`` /
``validate_report.py``); an optional validator can be supplied by the caller.
No GitHub field or ACP rule is hardcoded in the kernel beyond these shapes.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Iterable, Mapping

_ENVELOPE = re.compile(r"<!--\s*(\{.*?\})\s*-->", re.S)
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_VERSION = re.compile(r"^\d+\.\d+$")

Validator = Callable[[Mapping[str, Any]], bool]


def known_versions() -> frozenset[str]:
    return frozenset({"1.0"})


def _envelopes(body: str) -> Iterable[tuple[Mapping[str, Any] | None, str]]:
    """(data, problem): data is None when the JSON itself is invalid."""
    for match in _ENVELOPE.finditer(body or ""):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            yield None, "invalid_json"
            continue
        if not isinstance(data, dict):
            yield None, "not_an_object"
            continue
        yield data, ""


def structural_reasons(data: Mapping[str, Any], *, repository: str | None = None,
                       pr: int | None = None, versions: frozenset[str] | None = None) -> list[str]:
    """Syntactic and binding problems; empty means structurally valid."""
    versions = versions or known_versions()
    problems = []
    version = data.get("protocol_version")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        problems.append("protocol_version")
    elif version not in versions:
        problems.append("unknown_version")
    if not isinstance(data.get("report_id"), str) or not _UUID.fullmatch(data["report_id"]):
        problems.append("report_id")
    for key in ("report_type", "role"):
        if not isinstance(data.get(key), str) or not data[key]:
            problems.append(key)
    if not isinstance(data.get("repository"), str) or "/" not in data["repository"]:
        problems.append("repository")
    if type(data.get("pr")) is not int or data["pr"] <= 0:
        problems.append("pr")
    if not isinstance(data.get("head_sha"), str) or not _SHA.fullmatch(data["head_sha"]):
        problems.append("head_sha")
    if repository is not None and data.get("repository") != repository:
        problems.append("repository_mismatch")
    if pr is not None and data.get("pr") != pr:
        problems.append("pr_mismatch")
    return problems


def _signature(data: Mapping[str, Any]) -> tuple:
    return (data.get("report_type"), data.get("role"), data.get("pr"), data.get("head_sha"))


def _summarize(data: Mapping[str, Any], artifact: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "report_type": data["report_type"],
        "role": data["role"],
        "report_id": data["report_id"],
        "protocol_version": data["protocol_version"],
        "repository": data["repository"],
        "pr": data["pr"],
        "head_sha": data["head_sha"],
        "channel": artifact.get("channel"),
        "url": artifact.get("url"),
        "snapshot": artifact.get("snapshot"),
        "decisions": list(_decisions(data)),
    }


def _decisions(data: Mapping[str, Any]) -> Iterable[str]:
    known = {"MERGE_RECOMMENDED", "MERGE_NOT_RECOMMENDED", "AWAITING_VALIDATION",
             "NO_BLOCKERS", "BLOCKERS_FOUND", "READY", "NOT_READY", "NOT_VERIFIABLE"}
    stack = [data]
    while stack:
        value = stack.pop()
        if isinstance(value, str) and value in known:
            yield value
        elif isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


def acp_reports(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                pr: int | None = None, validator: Validator | None = None,
                role_types: Mapping[str, Iterable[str]] | None = None,
                versions: frozenset[str] | None = None) -> list[dict[str, Any]]:
    """Reports that pass extraction, syntax and semantics, with provenance."""
    reports = []
    seen: dict[str, tuple] = {}
    for artifact in artifacts:
        for data, problem in _envelopes(str(artifact.get("body", ""))):
            if problem or data is None:
                continue
            if structural_reasons(data, repository=repository, pr=pr, versions=versions):
                continue
            if role_types is not None:
                allowed = set(role_types.get(data["role"], ()))
                if data["report_type"] not in allowed:
                    continue
            if validator is not None and not validator(data):
                continue
            report_id = data["report_id"]
            signature = _signature(data)
            if report_id in seen and seen[report_id] != signature:
                # A conflicting duplicate UUID cannot prove anything.
                reports = [r for r in reports if r["report_id"] != report_id]
                continue
            seen[report_id] = signature
            reports.append(_summarize(data, artifact))
    return reports


def invalid_envelopes(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                      pr: int | None = None, versions: frozenset[str] | None = None) -> list[dict[str, Any]]:
    """Envelopes that fail extraction or syntax, with their reasons."""
    invalid = []
    for artifact in artifacts:
        for data, problem in _envelopes(str(artifact.get("body", ""))):
            reasons = [problem] if problem else structural_reasons(
                data, repository=repository, pr=pr, versions=versions)
            if reasons:
                invalid.append({"url": artifact.get("url"), "channel": artifact.get("channel"),
                                "report_type": (data or {}).get("report_type"), "reasons": reasons})
    return invalid
