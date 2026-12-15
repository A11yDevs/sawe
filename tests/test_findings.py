import json

from sawe.findings import Correction, Finding, Reassessment, Snapshot, derive_facts, evaluate_transitions
from sawe_orca.acp import normalize_reports

H1, H2, BASE = 'a' * 40, 'c' * 40, 'b' * 40


def envelope(report_type, findings, *, report_id='11111111-1111-4111-8111-111111111111',
             head=H1, base=BASE, pr=100, repository='demo/core', references=()):
    data = {'protocol_version': '1.0', 'report_id': report_id, 'report_type': report_type,
            'role': 'reviewer', 'repository': repository, 'pr': pr, 'head_sha': head,
            'base': {'ref': 'develop', 'sha': base}, 'references': list(references),
            'findings': findings}
    return {'channel': 'review', 'url': f'https://x/{report_id}', 'body': f'<!-- {json.dumps(data)} -->'}


def finding(fid='RV-01', *, status='OPEN', blocking=True, origin='reviewer'):
    return {'id': fid, 'origin': origin, 'original_severity': 'P1', 'assessed_severity': 'P1',
            'status': status, 'blocking': blocking, 'reason': 'x', 'evidence_ids': ['e1']}


def normalized(*artifacts):
    return normalize_reports(artifacts)


def test_T01_T02_identity_includes_context():
    first = normalized(envelope('technical-review', [finding()], report_id='11111111-1111-4111-8111-111111111111'))[0]['findings'][0]
    other_pr = normalized(envelope('technical-review', [finding()], pr=101,
                                   report_id='11111111-1111-4111-8111-111111111111'))[0]['findings'][0]
    other_report = normalized(envelope('technical-review', [finding()],
                                       report_id='22222222-2222-4222-8222-222222222222'))[0]['findings'][0]
    assert first.key != other_pr.key
    assert first.key != other_report.key
    assert first.key == 'demo/core:pr100:11111111-1111-4111-8111-111111111111:RV-01'


def _facts(findings=(), corrections=(), reassessments=(), snapshot=None, operations=0):
    return derive_facts(findings=list(findings), corrections=list(corrections),
                        reassessments=list(reassessments),
                        snapshot=snapshot or Snapshot(H1, BASE), active_operations=operations)


def test_T05_blocking_finding_requires_correction():
    report = normalized(envelope('technical-review', [finding()]))[0]
    facts = _facts(report['findings'])
    assert facts['correctable_blocking_findings_present'] is True
    transitions = [{'name': 'request_correction', 'capability': 'dispatch_correction',
                    'requires': {'correctable_blocking_findings_present': True}}]
    assert 'unmet' not in evaluate_transitions(facts, transitions)[0]


def test_T06_correction_does_not_resolve():
    origin = normalized(envelope('technical-review', [finding()]))[0]
    correction = normalized(envelope('correction-report', [finding(status='OPEN')], head=H2,
                                     report_id='22222222-2222-4222-8222-222222222222'))[0]
    facts = _facts(origin['findings'],
                   corrections=[Correction(correction['report_id'], Snapshot(H2, BASE),
                                           finding_keys=(origin['findings'][0].key,))],
                   snapshot=Snapshot(H2, BASE))
    assert facts['correction_delivery_verified'] is True
    assert facts['reassessment_required'] is True
    assert facts['all_required_findings_resolved'] is False  # never auto-resolved


def test_T07_vertical_resolution_and_history():
    origin = normalized(envelope('technical-review', [finding()]))[0]
    correction = normalized(envelope('correction-report', [], head=H2,
                                     report_id='22222222-2222-4222-8222-222222222222'))[0]
    reassessment = normalized(envelope('architectural-reassessment', [], head=H2,
                                       report_id='33333333-3333-4333-8333-333333333333'))[0]
    key = origin['findings'][0].key
    snapshot = Snapshot(H2, BASE)
    facts = _facts(origin['findings'],
                   corrections=[Correction(correction['report_id'], snapshot, finding_keys=(key,))],
                   reassessments=[Reassessment(reassessment['report_id'], snapshot, resolved={key: True})],
                   snapshot=snapshot)
    assert facts['all_required_findings_resolved'] is True
    assert facts['corrections'] == ['correction:22222222-2222-4222-8222-222222222222']
    assert facts['reassessments'] == ['reassessment:33333333-3333-4333-8333-333333333333']
    # Historical H1 finding remains available and unverifiable at H2.
    assert origin['findings'][0].key in facts['historical_findings']
    merge = [{'name': 'request_merge_decision', 'human_only': True,
              'requires': {'all_required_findings_resolved': True,
                           'correctable_blocking_findings_present': False}}]
    # The H1 observation is historical, so no current blocking finding remains.
    assert 'unmet' not in evaluate_transitions(facts, merge)[0]
    again = _facts(origin['findings'],
                   corrections=[Correction(correction['report_id'], snapshot, finding_keys=(key,))],
                   reassessments=[Reassessment(reassessment['report_id'], snapshot, resolved={key: True})],
                   snapshot=snapshot)
    assert again == facts  # deterministic on restart


def test_partial_correction_keeps_other_finding():
    origin = normalized(envelope('technical-review', [finding('RV-01'), finding('RV-02')]))[0]
    keys = [f.key for f in origin['findings']]
    snapshot = Snapshot(H2, BASE)
    facts = _facts(origin['findings'],
                   corrections=[Correction('c', snapshot, finding_keys=tuple(keys))],
                   reassessments=[Reassessment('r', snapshot, resolved={keys[0]: True})],
                   snapshot=snapshot)
    assert facts['all_required_findings_resolved'] is False


def test_T12_unknown_snapshot_never_proves():
    origin = normalized(envelope('technical-review', [finding()]))[0]
    facts = _facts(origin['findings'], snapshot=Snapshot(None, None))
    assert facts['correctable_blocking_findings_present'] is None
    assert facts['all_required_findings_resolved'] is None
    assert facts['correction_delivery_verified'] is None


def test_T13_active_operation_blocks_duplicate():
    origin = normalized(envelope('technical-review', [finding()]))[0]
    facts = _facts(origin['findings'], operations=1)
    assert facts['correction_in_progress'] is True
    transition = [{'name': 'request_correction', 'requires': {'correction_in_progress': False}}]
    assert evaluate_transitions(facts, transition)[0]['unmet'] == ['correction_in_progress']


def test_T15_order_independence():
    artifacts = [envelope('technical-review', [finding()]),
                 envelope('correction-report', [], head=H2, report_id='22222222-2222-4222-8222-222222222222')]
    snapshots = Snapshot(H2, BASE)
    def facts(order):
        reports = normalized(*order)
        origin = reports[[r['report_type'] for r in reports].index('technical-review')]
        correction = reports[[r['report_type'] for r in reports].index('correction-report')]
        return _facts(origin['findings'],
                      corrections=[Correction(correction['report_id'], snapshots,
                                              finding_keys=(origin['findings'][0].key,))],
                      snapshot=snapshots)
    assert facts(artifacts) == facts(list(reversed(artifacts)))
