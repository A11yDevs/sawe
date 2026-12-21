"""Effect verification (F03): versioned contracts of expected effects, and how each effect is judged.

``contracts`` binds and checks a contract: its catalog, form, versions and digest. ``evaluate`` judges one against
what a domain saw, with the witnesses the domain gives it, and the rules of ``sawe.rules``. Nothing here knows a
domain: each one brings its catalog, its ``look`` and, if it has any, rules of its own.
"""
from .contracts import (
    BASELINE, CURRENT, DEPTH, HISTORICAL, LEAVES, NOT_APPLICABLE, OPERATORS, RULES, SCHEMA, STRENGTHS, UNDETERMINED, WITNESSES,
    Catalog, ContractError, bind, definition_unsupported, digest, label, requirements, semantics, unsupported)
from .evaluate import SHOWN, Contested, Refuted, against, brief, evaluate, witness, witnesses

__all__ = ['SCHEMA', 'DEPTH', 'LEAVES', 'OPERATORS', 'STRENGTHS', 'CURRENT', 'HISTORICAL', 'NOT_APPLICABLE', 'UNDETERMINED',
           'RULES', 'WITNESSES', 'BASELINE', 'Catalog', 'ContractError', 'requirements', 'digest', 'label', 'semantics', 'bind',
           'unsupported', 'definition_unsupported', 'Contested', 'Refuted', 'witness', 'SHOWN', 'witnesses', 'against', 'evaluate', 'brief']
