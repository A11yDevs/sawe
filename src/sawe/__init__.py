"""Domain-independent execution kernel. No Orca, GitHub or LLM dependency."""
from .domain import Domain, DomainError, Policy, load_domain
from .engine import Action, Decision, Engine, Capability, DecisionEngine
from .layout import ConfigLayout
from .work_unit import ResourceRef, WorkUnit
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain

__all__ = [
    "Action", "Decision", "Engine", "Capability", "DecisionEngine",
    "Domain", "DomainError", "Policy", "load_domain",
    "ConfigLayout",
    "ProfileError", "ProjectProfile", "load_profile", "resolve_domain",
    "ResourceRef", "WorkUnit",
]
