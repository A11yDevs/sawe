"""The capabilities that SAWE has by name, and the consumers that a profile declares for them (SEP-0006, D-CG-1).

A consumer is a scope: which capabilities whoever says its name may ask for. The name proves nothing of who says it, and gives no
authority: each request goes by the mediation (``sawe.mediation``) as well, and what is sensitive is not here to be listed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

QUERY, LOCAL, SENSITIVE = "query", "local", "sensitive"  # it only reads; it records here; anything else, which nobody asks by name
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")  # of a profile, or of a consumer
CONSUMERS, ROLE_ACTIONS = "CONSUMERS_INVALID", "ROLE_ACTIONS"


@dataclass(frozen=True)
class Capability:
    """``kind``: its class, and here is the only place that says it. ``command``: what answers it, by its words in the command line.
    ``operation``: it is about one that exists, of the profile that is asked with."""
    kind: str
    command: str = ""
    operation: bool = False


CAPABILITIES: Mapping[str, Capability] = {
    "domain.list@1": Capability(QUERY, "domain list"), "domain.show@1": Capability(QUERY, "domain show"),
    "profile.list@1": Capability(QUERY, "profile list"), "profile.show@1": Capability(QUERY, "profile show"),
    "workflow.context@1": Capability(QUERY, "context"), "workflow.operation@1": Capability(QUERY, "operation show", True),
    "workflow.status@1": Capability(QUERY, "status"), "host.doctor@1": Capability(QUERY, "doctor"),
    "workflow.reconcile.preview@1": Capability(QUERY, "reconcile --dry-run", True),
    "workflow.plan@1": Capability(QUERY, "plan"), "planning.verify@1": Capability(QUERY, "model verify"),
    "workflow.next@1": Capability(LOCAL, "next"),
    "workflow.register@1": Capability(LOCAL, "operation register"), "workflow.track@1": Capability(LOCAL, "operation track", True),
    "workflow.associate@1": Capability(LOCAL, "operation associate", True), "workflow.reconcile@1": Capability(LOCAL, "reconcile", True),
    # They are not offered. Their names are kept, so that a profile that lists one is told why it is wrong.
    "workflow.dispatch@1": Capability(SENSITIVE, "dispatch"), "workflow.close@1": Capability(SENSITIVE, "operation close"),
    "workflow.recover@1": Capability(SENSITIVE, "operation recover")}
# What judged and prepared a dispatch, before SAWE left it to who coordinates (SEP-0006, E1-c), and what tells the same now.
GONE: Mapping[str, str] = {"workflow.check@1": "workflow.plan@1", "workflow.propose@1": "workflow.plan@1"}


class Invalid(ValueError):
    """What a profile says of its consumers is wrong, and none of them is taken. ``code``: which way it is."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def declared(config: Mapping[str, Any]) -> dict[str, frozenset[str]]:
    """What each consumer of the profile may ask for. One that is wrong makes all of them wrong."""
    operations = config.get("operations")
    if not isinstance(operations, Mapping):
        return {}
    roles = operations.get("roles")
    for name, role in roles.items() if isinstance(roles, Mapping) else ():
        if isinstance(role, Mapping) and "actions" in role:
            raise Invalid(ROLE_ACTIONS, f"role {name}: a role has no actions. What may be asked for is now listed in"
                          " operations.consumers.NAME.capabilities, by names as workflow.context@1")
    told = operations.get("consumers", {})
    if not isinstance(told, Mapping):
        raise Invalid(CONSUMERS, "consumers must be an object")
    for name, given in told.items():
        if not NAME.fullmatch(name):
            raise Invalid(CONSUMERS, f"not a name for a consumer: {name!r}")
        if not isinstance(given, Mapping) or set(given) != {"capabilities"}:
            raise Invalid(CONSUMERS, f"consumer {name}: it has capabilities, and nothing else")
        listed = given["capabilities"]
        if not isinstance(listed, list) or not listed or not all(isinstance(c, str) for c in listed) or len(set(listed)) != len(listed):
            raise Invalid(CONSUMERS, f"consumer {name}: capabilities must list different names")
        if wrong := sorted(c for c in listed if c in GONE):
            raise Invalid(CONSUMERS, f"consumer {name}: SAWE dispatches nothing any more, so it does not have"
                          f" {', '.join(f'{c} (see {GONE[c]})' for c in wrong)}")
        if wrong := sorted(c for c in listed if c not in CAPABILITIES):
            raise Invalid(CONSUMERS, f"consumer {name}: no such capability, with its version: {', '.join(wrong)}")
        if wrong := sorted(c for c in listed if CAPABILITIES[c].kind == SENSITIVE):
            raise Invalid(CONSUMERS, f"consumer {name}: not offered by name: {', '.join(wrong)}")
    return {name: frozenset(given["capabilities"]) for name, given in told.items()}
