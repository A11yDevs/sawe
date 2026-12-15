"""Structured evidence: ACP envelopes extracted from GitHub comments.

Reads the canonical ACP shape (an HTML comment carrying a JSON envelope) without
changing the ACP schema. Invalid or incomplete envelopes are reported, not
trusted.
"""
from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping

_ENVELOPE = re.compile(r"<!--\s*(\{.*?\})\s*-->", re.S)
_REQUIRED = ("protocol_version", "report_id", "report_type", "role", "repository", "pr", "head_sha")


def _envelopes(body: str) -> Iterable[Mapping[str, Any]]:
    for match in _ENVELOPE.finditer(body or ""):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            yield data


def acp_reports(comments: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Valid minimal ACP reports found in comments, with their source URL."""
    reports = []
    for comment in comments:
        for data in _envelopes(str(comment.get("body", ""))):
            if all(data.get(key) not in (None, "") for key in _REQUIRED):
                reports.append({
                    "report_type": data["report_type"],
                    "role": data["role"],
                    "report_id": data["report_id"],
                    "protocol_version": data["protocol_version"],
                    "head_sha": data["head_sha"],
                    "url": comment.get("url"),
                })
    return reports


def invalid_envelopes(comments: Iterable[Mapping[str, Any]]) -> int:
    """Count JSON envelopes that do not satisfy the minimal ACP shape."""
    total = 0
    for comment in comments:
        for data in _envelopes(str(comment.get("body", ""))):
            if not all(data.get(key) not in (None, "") for key in _REQUIRED):
                total += 1
    return total
