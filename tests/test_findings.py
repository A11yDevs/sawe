"""Kernel model: facts derived from generic records, without any protocol."""
import itertools

import pytest

from sawe_dev.findings import (Assessment, Correction, EvidenceGap, Finding, Observation, Snapshot,
                           derive_facts, evaluate_transitions)

BASE = 'b' * 40
H1, H2 = Snapshot('a' * 40, BASE), Snapshot('c' * 40, BASE)
A, B = Finding('demo/core', 100, 'review', 'F-1'), Finding('demo/core', 100, 'review', 'F-2')


def assessment(report, at, *conditions, considers=(), supersedes=(), **kw):
    """conditions: (finding, resolved, blocking)."""
    return Assessment(report, at, tuple(Observation(f, report, at, resolved, blocking)
                                        for f, resolved, blocking in conditions),
                      considers=frozenset(considers), supersedes=frozenset(supersedes), **kw)


def facts(assessments=(), corrections=(), snapshot=H1, **kw):
    return derive_facts(assessments=list(assessments), corrections=list(corrections), snapshot=snapshot, **kw)


REVIEW = assessment('review', H1, (A, False, True), (B, False, True))
FIX = Correction('fix', H2, fixed=frozenset({A.key, B.key}), responds_to=frozenset({'review'}))


def test_T01_T02_identity_includes_context():
    assert A.key == 'demo/core:pr100:review:F-1'
    others = [Finding('demo/core', 101, 'review', 'F-1'), Finding('demo/other', 100, 'review', 'F-1'),
              Finding('demo/core', 100, 'independent', 'F-1')]
    assert len({A.key, *(f.key for f in others)}) == 4


def test_T05_blocking_finding_requires_correction():
    result = facts([REVIEW])
    assert result['correctable_blocking_findings_present'] is True
    assert result['correction_in_progress'] is False  # a proven empty inventory
    assert result['all_required_findings_resolved'] is False


def test_T06_correction_does_not_resolve():
    result = facts([REVIEW], [FIX], H2)
    assert result['correction_delivery_verified'] is True
    assert result['reassessment_required'] is True
    assert result['all_required_findings_resolved'] is False
    assert result['correctable_blocking_findings_present'] is None  # unknown until assessed


def test_T07_resolution_keeps_history():
    final = assessment('final', H2, (A, True, False), (B, True, False),
                       considers={'review', 'fix'}, decisive=True, additional_review=False)
    result = facts([REVIEW, final], [FIX], H2)
    assert result['all_required_findings_resolved'] is True
    assert result['correctable_blocking_findings_present'] is False
    assert result['required_reviews_current'] is True
    assert [i['history'] for i in result['items']] == [['review'], ['review']]


def test_T08_partial_reassessment_is_explicit_per_finding():
    partial = assessment('partial', H2, (A, True, False), supersedes={'review'}, considers={'fix'})
    result = facts([REVIEW, partial], [FIX], H2)
    assert result['resolved_findings'] == [A.key]
    assert result['awaiting_reassessment_findings'] == [B.key]
    assert result['reassessment_required'] is True
    assert result['all_required_findings_resolved'] is False


def test_T12_unknown_snapshot_never_proves():
    result = facts([REVIEW], [FIX], Snapshot(None, None))
    for name in ('correctable_blocking_findings_present', 'all_required_findings_resolved',
                 'correction_delivery_verified', 'reassessment_required', 'required_reviews_current'):
        assert result[name] is None


def test_T13_active_or_unproven_operation_blocks_duplicate():
    transition = [{'name': 'request_correction', 'requires': {'correction_in_progress': False}}]
    for operations, expected in (((), True), (('op',), False), (None, False)):
        result = facts([REVIEW], correction_operations=operations)
        assert evaluate_transitions(result, transition)[0]['eligible'] is expected


def test_T15_order_independence():
    final = assessment('final', H2, (A, True, False), considers={'review', 'fix'}, decisive=True)
    late = assessment('late', H2, (B, False, True), supersedes={'review'})
    expected = facts([REVIEW, final, late], [FIX], H2)
    for order in itertools.permutations([REVIEW, final, late]):
        assert facts(order, [FIX], H2) == expected


def test_nothing_assessed_is_not_nothing_found():
    result = facts()
    assert result['correctable_blocking_findings_present'] is None
    assert result['all_required_findings_resolved'] is None


@pytest.mark.parametrize('resolved, blocking', [(None, True), (None, None), (False, None), (True, True)])
def test_unproven_condition_is_unknown(resolved, blocking):
    result = facts([assessment('review', H1, (A, resolved, blocking))])
    assert result['unknown_findings'] == [A.key]
    assert result['correctable_blocking_findings_present'] is None
    assert result['all_required_findings_resolved'] is None


def test_observation_at_unknown_base_is_not_a_negative():
    result = facts([assessment('review', Snapshot(H1.head, None), (A, False, True)),
                    assessment('other', H1)])
    assert result['correctable_blocking_findings_present'] is None


def test_unaccepted_evidence_prevents_absence_claims_until_acknowledged():
    clean = assessment('clean', H1, decisive=True)
    assert facts([clean])['all_required_findings_resolved'] is True
    assert facts([clean], gaps=[EvidenceGap('broken')])['all_required_findings_resolved'] is None
    seen = EvidenceGap('broken', acknowledged_by=frozenset({'clean'}))
    assert facts([clean], gaps=[seen])['all_required_findings_resolved'] is True


def test_mutual_succession_orders_nothing():
    a = assessment('a', H1, (A, True, False), (B, False, True), supersedes={'b'})
    b = assessment('b', H1, (A, False, True), supersedes={'a'})
    result = facts([a, b])
    assert result['unknown_findings'] == [A.key]
    assert result['reconciliation_required'] is True
