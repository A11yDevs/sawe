"""Effect verification of software development: what proves that an operation published its technical review.

``reviews`` holds what a review means here: the contract of ``technical_review``, the catalog of software effects,
which judge a recorded contract chose, the facts of attribution and realization each candidate gives the rules, how
their conclusions are read back, and when a review read again refutes what was proven. It reads nothing itself: what
was published comes from the integration, already normalized.
"""
from .reviews import (ATTRIBUTION, CATALOG, CONTRACTS, IDENTITY, JUDGMENT, RULES, Attributed, Candidate, Judge, Read, Shown, admitted,
                      contract, contracted, delivered, evaluated, locate, made_with, publications, reference, requirement, unresolved,
                      unsupported)

__all__ = ['CATALOG', 'CONTRACTS', 'ATTRIBUTION', 'JUDGMENT', 'RULES', 'IDENTITY', 'contracted', 'contract', 'admitted',
           'made_with', 'unsupported', 'requirement', 'locate', 'Candidate', 'Attributed', 'Shown', 'Read', 'Judge', 'reference',
           'publications', 'unresolved', 'evaluated', 'delivered']
