"""#29, characterization: what ``findings_answered`` says today, before anything of it may move to rules.

Each expected value is written here by hand, from what the code is meant to do, and not computed by the code under test.
Two levels: the table of ``operations.effects`` with the facts it is given (``proven``, ``published``, ``doubtful`` and
the normalized corrections), and the public path of ``track`` for the cases whose facts come from normalization and from
the transcript. Where what is observed is not what a contract would ask for, the test says so, and keeps what is.
"""
import pytest

from acp_fixtures import H1, H2, H3, considers, finding, proposal, responds_to, supersedes
from sawe_dev.findings import AWAITING_REASSESSMENT, Correction, Finding, Normalized, Snapshot
from sawe_dev.operations import effects
from test_managed import desk, status  # noqa: F401 (desk is a fixture)

A, B, C = (Finding('o/r', 1, 'review:10', f'RV-0{n}').key for n in (1, 2, 3))
AT, ELSEWHERE = Snapshot(H2, H1), Snapshot(H3, H1)


def correction(report, *, fixed=(), disputed=(), unproven=False, at=AT):
    return Correction(report, at, fixed=frozenset(fixed), disputed=frozenset(disputed), unproven=unproven)


def judged(*corrections, findings=(A, B), proven=(), published=None, doubtful=False):
    """``findings_answered`` as ``effects`` says it. ``published``: the reports this operation may have published."""
    published = set(proven) if published is None else set(published) | set(proven)
    expectation = {'snapshot': {'head': H1}, 'findings': list(findings), 'effects': ['findings_answered']}
    return effects(expectation, current=None, delivered=None, published={r: {} for r in published}, proven=set(proven),
                   doubtful=doubtful, normalized=Normalized((), tuple(corrections), ()))['findings_answered']


# (case, corrections, the facts of the operation, findings_answered)
TABLE = [
    # Coverage, by proven publications only
    ('one_proven_answers_all', [correction('c1', fixed=[A, B])], {'proven': ['c1']}, True),
    ('two_proven_answer_complementary_parts', [correction('c1', fixed=[A]), correction('c2', fixed=[B])], {'proven': ['c1', 'c2']}, True),
    ('a_dispute_is_an_answer', [correction('c1', fixed=[A], disputed=[B])], {'proven': ['c1']}, True),
    ('only_disputed', [correction('c1', disputed=[A, B])], {'proven': ['c1']}, True),
    ('proven_answers_part_and_nothing_is_in_doubt', [correction('c1', fixed=[A])], {'proven': ['c1']}, False),
    ('proven_report_answers_none_of_them', [correction('c1', fixed=[C])], {'proven': ['c1']}, False),
    ('proven_report_with_no_answer', [correction('c1')], {'proven': ['c1']}, False),
    ('nothing_published', [], {}, False),
    # Candidates: published, and not shown to be of this operation
    ('all_only_in_a_candidate', [correction('c1', fixed=[A, B])], {'published': ['c1']}, None),
    ('the_rest_only_in_a_candidate', [correction('c1', fixed=[A]), correction('c2', fixed=[B])], {'proven': ['c1'], 'published': ['c2']}, None),
    ('the_rest_in_a_report_of_another_attempt', [correction('c1', fixed=[A]), correction('c2', fixed=[B])], {'proven': ['c1']}, False),
    # Doubt: of the reading, or of what a published correction names
    ('proof_holds_although_something_else_is_in_doubt', [correction('c1', fixed=[A, B])], {'proven': ['c1'], 'doubtful': True}, True),
    ('part_and_something_is_in_doubt', [correction('c1', fixed=[A])], {'proven': ['c1'], 'doubtful': True}, None),
    ('nothing_and_something_is_in_doubt', [], {'doubtful': True}, None),
    ('part_and_a_published_correction_names_what_does_not_stand', [correction('c1', fixed=[A], unproven=True)], {'proven': ['c1']}, None),
    ('one_of_another_attempt_names_what_does_not_stand', [correction('c1', fixed=[A]), correction('c9', unproven=True)], {'proven': ['c1']}, False),
    ('all_proven_although_one_names_what_does_not_stand', [correction('c1', fixed=[A, B], unproven=True)], {'proven': ['c1']}, True),
    # Revisions: no part of this judgment compares the snapshot of a correction
    ('answered_at_another_revision', [correction('c1', fixed=[A, B], at=ELSEWHERE)], {'proven': ['c1']}, True),
    ('answered_at_an_unknown_revision', [correction('c1', fixed=[A, B], at=Snapshot(None, None))], {'proven': ['c1']}, True),
]


@pytest.mark.parametrize('name, corrections, facts, expected', TABLE, ids=[c[0] for c in TABLE])
def test_baseline_of_findings_answered(name, corrections, facts, expected):
    assert judged(*corrections, **facts) is expected


def test_with_no_finding_to_answer_it_would_be_answered_and_registration_refuses_it():
    """The table says True of nothing to answer; ``register`` never lets an operation have no finding (see below)."""
    assert judged(findings=()) is True


def test_identity_is_of_the_report_that_originated_a_finding():
    same_id = {Finding('o/r', 1, 'review:10', 'RV-01').key, Finding('o/r', 1, 'review:11', 'RV-01').key,
               Finding('o/r', 2, 'review:10', 'RV-01').key, Finding('x/r', 1, 'review:10', 'RV-01').key}
    assert len(same_id) == 4  # the same local id in another report, PR or repository is another finding
    other = Finding('o/r', 1, 'review:11', 'RV-01').key
    assert judged(correction('c1', fixed=[other, B]), proven=['c1']) is False  # answering the same local id elsewhere is no answer


# The public path: facts made by normalization and the transcript --------------------------------------

def reviewed(desk, *ids):
    """A delivery with a review of ``ids`` and the Architect's consolidation: what a correction answers."""
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding(i) for i in ids])
    architect = desk.pull.report('architectural-review', [finding(i) for i in ids], [considers(review)])
    keys = {i['local_id']: i['key'] for i in desk.next()['findings']['items'] for i in [{**i, 'local_id': i['observations'][0]['local_id']}]}
    return architect, keys


def correcting(desk, *keys):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', *[a for k in keys for a in ('--finding', k)])
    return dispatch


def states(desk):
    return {i['observations'][0]['local_id']: i['state'] for i in desk.next()['findings']['items']}


def objective(result):
    return result['observation']['objective']


def test_registration_needs_findings_of_the_target(desk):
    reviewed(desk, 'RV-01')
    dispatch = desk.host.dispatch(1, 'developer')
    assert 'finding keys' in desk.register(dispatch, 'correction', code=1)['message']
    assert 'not stated' in desk.register(dispatch, 'correction', '--finding', 'o/r:pr1:review:1:RV-01', code=1)['message']


@pytest.mark.parametrize('answer', ['FIX_REPORTED', 'DISPUTED'])
def test_an_answer_is_proven_and_the_finding_still_awaits_its_reassessment(desk, answer):
    """The operation did what it had to: the finding is not resolved for that, and only a new assessment says if it is."""
    architect, keys = reviewed(desk, 'RV-01', 'RV-02')
    dispatch = correcting(desk, *keys.values())
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01', answer), proposal('RV-02', answer)], [responds_to(architect)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert objective(result)['effects'] == {'report_published': True, 'findings_answered': True}
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven')
    assert states(desk) == {'RV-01': AWAITING_REASSESSMENT, 'RV-02': AWAITING_REASSESSMENT}


def test_a_partial_answer_is_known_not_to_be_all_and_the_rest_by_somebody_else_leaves_it_unknown(desk):
    architect, keys = reviewed(desk, 'RV-01', 'RV-02')
    dispatch = correcting(desk, *keys.values())
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert objective(result)['effects']['findings_answered'] is False and status(result)[3] == 'unmet'
    assert states(desk) == {'RV-01': AWAITING_REASSESSMENT, 'RV-02': 'revalidation_required'}  # observed at H1, the PR is at H2
    desk.pull.report('correction-report', [proposal('RV-02')], [responds_to(architect)])  # nothing ties it to this operation
    assert objective(desk.track(dispatch))['effects']['findings_answered'] is None


def test_an_answer_nobody_ties_to_the_attempt_proves_nothing(desk):
    """Published in the PR, and not in the session of the worker: a candidate, never a proof."""
    architect, keys = reviewed(desk, 'RV-01')
    dispatch = correcting(desk, *keys.values())
    desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert objective(result)['effects'] == {'report_published': None, 'findings_answered': None}
    assert result['state'] != 'committed' and states(desk) == {'RV-01': AWAITING_REASSESSMENT}  # the finding sees the answer anyway


def test_a_reassessment_that_considers_the_answer_settles_the_finding_and_not_the_operation(desk):
    architect, keys = reviewed(desk, 'RV-01')
    dispatch = correcting(desk, *keys.values())
    desk.pull.head = H2
    desk.commits.append(H2)
    desk.host.push(dispatch, H2)
    fix = desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    assert desk.track(dispatch)['state'] == 'committed'
    desk.pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')], [considers(architect)])
    assert states(desk)['RV-01'] == AWAITING_REASSESSMENT  # one that does not consider the answer does not reassess it
    desk.pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')], [supersedes(architect), considers(fix)])
    assert states(desk)['RV-01'] == 'resolved'
    assert desk.track(dispatch)['state'] == 'committed'  # the operation was settled by its answer, and is kept


def test_an_answer_to_an_id_nobody_stated_is_no_answer_and_the_gap_does_not_make_it_unknown(desk):
    """Observed: the correction item is not linked (a gap of normalization); the judgment does not see that gap."""
    architect, keys = reviewed(desk, 'RV-01')
    dispatch = correcting(desk, *keys.values())
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-09')], [responds_to(architect)])
    desk.host.finish(dispatch)
    assert 'correction_finding_not_linked' in [g['reason'] for g in desk.next()['findings']['gaps']]
    assert objective(desk.track(dispatch))['effects']['findings_answered'] is False


@pytest.mark.parametrize('continues', [True, False], ids=['supersedes_the_first', 'no_relation'])
def test_a_continuation_by_supersession_answers_with_what_it_continues(desk, continues):
    """Only ``supersedes`` ties the new report to the first one, which answers the review: without it, nothing does."""
    architect, keys = reviewed(desk, 'RV-01', 'RV-02')
    dispatch = correcting(desk, *keys.values())
    first = desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01'), proposal('RV-02')], [supersedes(first)] if continues else [])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert result['observation']['delivery']['status'] == 'confirmed'  # the report of this attempt is published and attributed alike
    assert objective(result)['effects']['findings_answered'] is continues


def test_a_doubt_of_the_pr_leaves_a_partial_answer_unknown_whatever_it_is_about(desk):
    """Observed: ``doubtful`` is of the whole PR. A report nobody can read, about none of these findings, makes False None."""
    architect, keys = reviewed(desk, 'RV-01', 'RV-02')
    dispatch = correcting(desk, *keys.values())
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.finish(dispatch)
    assert objective(desk.track(dispatch))['effects']['findings_answered'] is False
    desk.pull.post('<!-- acessilia-agent-report: json\n{"report_type": "technical-review",\n-->\n', 'comment')  # since the attempt
    assert objective(desk.track(dispatch))['effects']['findings_answered'] is None
