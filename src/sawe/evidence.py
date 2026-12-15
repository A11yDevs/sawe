"""Structured evidence: report envelopes extracted from observable artifacts.

``collect_reports`` is the single pipeline: whatever it does not accept is
returned as rejected, with reasons, and must never support a fact. Steps:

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

# An envelope is a JSON object in an HTML comment, optionally announced by a
# ``<name>: json`` marker line. The marker name belongs to the protocol.
_ENVELOPE = re.compile(r"<!--\s*(?:(?P<marker>[A-Za-z][\w.-]*):[ \t]*json[ \t]*\r?\n)?(?P<text>.*?)-->", re.S)
_REPORT_FIELDS = ("protocol_version", "report_id", "report_type")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_VERSION = re.compile(r"^\d+\.\d+$")

# True/False is a verdict on the report; None means it could not be judged.
Validator = Callable[[Mapping[str, Any]], "bool | None"]


def known_versions() -> frozenset[str]:
    return frozenset({"1.0"})


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _constant(value: str) -> Any:
    raise ValueError(f"invalid constant: {value}")


def _extract(body: str) -> list[tuple[Mapping[str, Any] | None, str, bool]]:
    """(data, problem, marked): data is None when the JSON itself is invalid."""
    found: list[tuple[Mapping[str, Any] | None, str, bool]] = []
    for match in _ENVELOPE.finditer(body or ""):
        text, marked = match["text"].strip(), match["marker"] is not None
        if not marked and not (text.startswith("{") and text.endswith("}")):
            continue  # an ordinary HTML comment
        try:
            data = json.loads(text, object_pairs_hook=_unique, parse_constant=_constant)
        except (ValueError, RecursionError):
            found.append((None, "invalid_json", marked))
            continue
        if isinstance(data, dict):
            found.append((data, "", marked))
        else:
            found.append((None, "not_an_object", marked))
    if sum(1 for _, _, marked in found if marked) > 1:
        # One canonical message per artifact: which one counts is not ours to pick.
        return [(data, "multiple_envelopes", marked) for data, _, marked in found]
    return found


def _envelopes(body: str) -> Iterable[tuple[Mapping[str, Any] | None, str]]:
    for data, problem, _ in _extract(body):
        yield data, problem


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


def _base_sha(data: Mapping[str, Any]) -> str | None:
    base = data.get("base")
    if isinstance(base, dict):
        sha = base.get("sha")
        return sha if isinstance(sha, str) and sha else None
    return base if isinstance(base, str) and base else None


def _signature(data: Mapping[str, Any]) -> str:
    """Full normative content: same UUID with any different content is a conflict."""
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _summarize(data: Mapping[str, Any], artifact: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "report_type": data["report_type"],
        "role": data["role"],
        "report_id": data["report_id"],
        "protocol_version": data["protocol_version"],
        "repository": data["repository"],
        "pr": data["pr"],
        "head_sha": data["head_sha"],
        "base_sha": _base_sha(data),
        "channel": artifact.get("channel"),
        "url": artifact.get("url"),
        "snapshot": artifact.get("snapshot"),
        "decisions": _explicit_decisions(data),
    }


_DECISION_FIELDS = ("merge_readiness", "decision", "verdict", "outcome")
_KNOWN_DECISIONS = {"MERGE_RECOMMENDED", "MERGE_NOT_RECOMMENDED", "AWAITING_VALIDATION",
                    "NO_BLOCKERS", "BLOCKERS_FOUND", "READY", "NOT_READY", "NOT_VERIFIABLE"}


def _explicit_decisions(data: Mapping[str, Any]) -> dict[str, str]:
    """Only normative ACP decision fields, never arbitrary strings in the body."""
    found: dict[str, str] = {}
    sections = [data]
    if isinstance(data.get("assessment"), dict):
        sections.append(data["assessment"])
    for section in sections:
        for field in _DECISION_FIELDS:
            value = section.get(field)
            if isinstance(value, str) and value in _KNOWN_DECISIONS:
                found[field] = value
    return found


def collect_reports(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                    pr: int | None = None, validator: Validator | None = None,
                    role_types: Mapping[str, Iterable[str]] | None = None,
                    versions: frozenset[str] | None = None,
                    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(accepted, rejected) reports of one target, each with its provenance.

    Accepted reports keep the validated ``content`` and every ``artifacts`` entry
    that published it. A UUID published with different contents is a conflict:
    no version is accepted. The validator runs at most once per distinct report;
    one it could not judge is kept but marked ``unverified``, so that it can be
    observed without proving anything.
    """
    rejected: list[dict[str, Any]] = []
    groups: dict[str, list[tuple[Mapping[str, Any], Mapping[str, Any]]]] = {}

    def reject(data: Mapping[str, Any] | None, artifact: Mapping[str, Any], reasons: list[str]) -> None:
        data = data or {}
        rejected.append({"url": artifact.get("url"), "channel": artifact.get("channel"),
                         "report_id": data.get("report_id"), "report_type": data.get("report_type"),
                         "head_sha": data.get("head_sha"), "reasons": reasons, "artifact": artifact})

    for artifact in artifacts:
        for data, problem, marked in _extract(str(artifact.get("body", ""))):
            if not marked and not any(field in (data or {}) for field in _REPORT_FIELDS):
                continue  # JSON metadata of some other tool
            reasons = [problem] if problem else structural_reasons(
                data or {}, repository=repository, pr=pr, versions=versions)
            if reasons or data is None:
                reject(data, artifact, reasons)
            else:
                groups.setdefault(data["report_id"], []).append((data, artifact))

    accepted: list[dict[str, Any]] = []
    for published in groups.values():
        data, artifact = published[0]
        reasons, verdict = [], True
        if len({_signature(item) for item, _ in published}) > 1:
            reasons = ["conflicting_report_id"]
        elif role_types is not None and data["report_type"] not in set(role_types.get(data["role"], ())):
            reasons = ["role_mismatch"]
        elif validator is not None:
            verdict = validator(data)
            if verdict is False:
                reasons = ["validator_rejected"]
        if reasons:
            for item, source in published:
                reject(item, source, list(reasons))
        else:
            accepted.append({**_summarize(data, artifact), "content": data, "unverified": verdict is None,
                             "artifacts": [source for _, source in published]})
    return accepted, rejected


def acp_reports(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                pr: int | None = None, validator: Validator | None = None,
                role_types: Mapping[str, Iterable[str]] | None = None,
                versions: frozenset[str] | None = None) -> list[dict[str, Any]]:
    """Accepted reports only; see ``collect_reports`` for the rejected ones."""
    return collect_reports(artifacts, repository=repository, pr=pr, validator=validator,
                           role_types=role_types, versions=versions)[0]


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
