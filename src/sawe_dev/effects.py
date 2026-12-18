"""What proves that an operation published its report: kept where it always was, now in ``sawe_dev.effect_verification``.

Every name that this module had and that is used out of it is the same object there; nothing is defined here. The
private ones are those the tests compare across the judges of the contracts already recorded.
"""
from .effect_verification.reviews import (
    ATTRIBUTION, CATALOG, CONTRACTS, IDENTITY, JUDGMENT, RULES, Attributed, Candidate, Judge, Read, Shown, admitted, contract,
    contracted, delivered, evaluated, locate, made_with, publications, reference, requirement, unresolved, unsupported)
from .effect_verification.reviews import _EVALUATORS, _attributed, _before, _decoded, _evaluator, _judged, _mine, _shown  # noqa: F401

__all__ = ['CATALOG', 'CONTRACTS', 'ATTRIBUTION', 'JUDGMENT', 'RULES', 'IDENTITY', 'contracted', 'contract', 'admitted',
           'made_with', 'unsupported', 'requirement', 'locate', 'Candidate', 'Attributed', 'Shown', 'Read', 'Judge', 'reference',
           'publications', 'unresolved', 'evaluated', 'delivered']
