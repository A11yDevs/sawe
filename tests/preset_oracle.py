"""Independent oracle for the table T2 of docs/specs/1.6.0/especificacao-p1.md.

It knows only the table, and imports nothing of SAWE.
"""
from __future__ import annotations

PRESET_CONFIG = {"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}}
OPEN = ("b", "m.x", "m.y")
REQUIRED = ("b",)

# (row, profile config, ("ok", config) or ("error", code, at))
T2 = [
    (1, {"b": 2}, ("ok", {"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}, "b": 2})),
    (2, {}, ("error", "PARAMETER_MISSING", "config.b")),
    (3, {"b": 2, "a": 1}, ("error", "OVERRIDE_NOT_OPEN", "config.a")),
    (4, {"b": 2, "m": {"x": [3]}}, ("ok", {"a": 1, "m": {"x": [3], "y": {"k": 1}}, "b": 2})),
    (5, {"b": 2, "m": {"y": {}}}, ("ok", {"a": 1, "m": {"x": [1, 2], "y": {}}, "b": 2})),
    (6, {"b": 2, "m": {"z": 1}}, ("error", "OVERRIDE_NOT_OPEN", "config.m.z")),
    (7, {"b": 2, "m": None}, ("error", "OVERRIDE_NOT_OPEN", "config.m")),
    (7, {"b": 2, "m": [1]}, ("error", "OVERRIDE_NOT_OPEN", "config.m")),
    (8, {"b": 2, "m": {}}, ("ok", {"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}, "b": 2})),
    (9, {"b": None}, ("ok", {"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}, "b": None})),
    (10, {"c": 1}, ("error", "OVERRIDE_NOT_OPEN", "config.c")),
]
