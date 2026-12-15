"""Structured evidence: ACP envelopes extracted from observable artifacts.

An artifact is a comment or a review with a body, a source URL and a channel.
Extraction is separate from validation: a report is only usable when its
protocol version, UUID, types and PR binding are coherent. The full normative
schema is the ACP's, validated externally by its ``validate_report.py``.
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


def _envelopes(body: str) -> Iterable[Mapping[str, Any]]:
    for match in _ENVELOPE.finditer(body or ""):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            yield data


def structural_reasons(data: Mapping[str, Any], *, repository: str | None = None,
                       pr: int | None = None) -> list[str]:
    """Syntactic and binding problems; empty means structurally valid."""
    problems = []
    if not isinstance(data.get("protocol_version"), str) or not _VERSION.fullmatch(data["protocol_version"]):
        problems.append("protocol_version")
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
    }


def acp_reports(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                pr: int | None = None, validator: Validator | None = None) -> list[dict[str, Any]]:
    """Structurally valid ACP reports, keeping channel and provenance."""
    reports = []
    for artifact in artifacts:
        for data in _envelopes(str(artifact.get("body", ""))):
            if structural_reasons(data, repository=repository, pr=pr):
                continue
            if validator is not None and not validator(data):
                continue
            reports.append(_summarize(data, artifact))
    return reports


def invalid_envelopes(artifacts: Iterable[Mapping[str, Any]], *, repository: str | None = None,
                      pr: int | None = None) -> list[dict[str, Any]]:
    """Envelopes that fail structural validation, with their reasons."""
    invalid = []
    for artifact in artifacts:
        for data in _envelopes(str(artifact.get("body", ""))):
            reasons = structural_reasons(data, repository=repository, pr=pr)
            if reasons:
                invalid.append({"url": artifact.get("url"), "channel": artifact.get("channel"),
                                "report_type": data.get("report_type"), "reasons": reasons})
    return invalid
