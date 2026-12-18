"""#29, baseline: what ``publications`` says today of realization, reference and applicability of ``report_published``.

Each expected value is written here by hand, from what the contract means, and not computed by the code under test:
the same table has to hold when these three dimensions move to rules. Attribution (#26) is kept out of it: every
review here is the one its receipt names, and agrees with it.
"""
import pytest

from acp_fixtures import BASE, H1, H2
from sawe.contracts import CURRENT, HISTORICAL, UNDETERMINED
from sawe_dev import effects
from test_clips_attribution import BINDING, LEAF, call, review

H3 = '3' * 40
LATE = '2999-01-01T00:00:00Z'


def look(artifact=None, *, report=None, now=None, unread=None, gaps=(), rejected=(), observed=None, started=0.0):
    artifact = {**review(), 'snapshot': LATE, 'edited': False, 'url': None, **(artifact or {})}
    report = {'report_type': 'technical-review', 'report_id': 'r1', 'content': {'head_sha': H1, 'base': {'sha': BASE}},
              'artifacts': [artifact], **(report or {})}
    return {'calls': [call()], 'accepted': [report], 'rejected': list(rejected), 'unread': unread or {}, 'gaps': list(gaps),
            'now': now or {'head': H1, 'base': BASE},
            'observed': observed if observed is not None else [{'number': 7, 'node': 'PRR_7', 'state': 'COMMENTED', 'at': LATE, 'version': 'v1'}],
            'started': started}


def judged(**inputs):
    found, complete, why_not = effects.publications({'id': LEAF, 'with': {'report': 'technical-review'}}, BINDING, **look(**inputs))
    return found, complete, why_not


# (case, inputs, (realization, reference, applicability, why, differs), (complete, why not complete))
CASES = [
    ('valid', {}, (True, True, CURRENT, [], []), (True, None)),
    ('edited', {'artifact': {'edited': True}}, (None, True, CURRENT, ['edited'], []), (True, None)),
    ('edition_not_known', {'artifact': {'edited': None}}, (None, True, CURRENT, ['edition_not_known'], []), (True, None)),
    ('no_date', {'artifact': {'snapshot': None}}, (None, True, CURRENT, ['date_not_known'], []), (True, None)),
    ('acp_not_verified', {'report': {'unverified': True}}, (None, True, CURRENT, ['not_normatively_verified'], []), (True, None)),
    ('inadmissible', {'artifact': {'inadmissible': 'superseded'}}, (None, True, CURRENT, ['superseded'], []), (True, None)),
    ('about_another_head', {'report': {'content': {'head_sha': H2, 'base': {'sha': BASE}}}}, (True, False, CURRENT, [], ['head']), (True, None)),
    ('about_another_base', {'report': {'content': {'head_sha': H1, 'base': {'sha': H3}}}}, (True, False, CURRENT, [], ['base']), (True, None)),
    ('base_not_said', {'report': {'content': {'head_sha': H1}}}, (True, None, CURRENT, [], []), (True, None)),
    ('nothing_said_of_revisions', {'report': {'content': {}}}, (True, None, CURRENT, [], []), (True, None)),
    ('pr_moved_since', {'now': {'head': H2, 'base': BASE}}, (True, True, HISTORICAL, [], []), (True, None)),
    ('pr_revisions_not_known', {'now': {'head': None, 'base': BASE}}, (True, True, UNDETERMINED, [], []), (True, None)),
    ('reviews_not_all_read', {'unread': {'reviews': 'HTTP 502'}}, (True, True, CURRENT, [], []), (False, 'reviews_not_read')),
    ('conflicting_versions', {'gaps': [('conflicting_versions', None)]}, (True, True, CURRENT, [], []), (False, 'conflicting_versions')),
    ('edited_about_another_head_pr_moved', {'artifact': {'edited': True}, 'report': {'content': {'head_sha': H2, 'base': {'sha': BASE}}},
                                            'now': {'head': H3, 'base': BASE}}, (None, False, HISTORICAL, ['edited'], ['head']), (True, None)),
]


@pytest.mark.parametrize('name, inputs, expected, completeness', CASES, ids=[c[0] for c in CASES])
def test_baseline_of_realization_reference_and_applicability(name, inputs, expected, completeness):
    (seen,), complete, why_not = judged(**inputs)
    realization, reference, applicability, why, differs = expected
    assert (seen['realization'], seen['reference'], seen['applicability']) == (realization, reference, applicability)
    assert sorted(seen['why']) == sorted(why) and sorted(seen['differs']) == sorted(differs)
    assert (complete, why_not) == completeness
    assert seen['attribution'] == 'confirmed'  # attribution is not what this table is about


# (case, inputs, how many are candidates)
SELECTION = [
    ('another_channel', {'artifact': {'kind': 'comment'}}, 0),
    ('before_the_attempt', {'artifact': {'snapshot': '2000-01-01T00:00:00Z'}, 'started': 1e9}, 0),
    ('another_report_type', {'report': {'report_type': 'implementation-report'}}, 0),
    ('rejected_review_of_this_attempt', {'rejected': [{'artifact': {'kind': 'review', 'snapshot': LATE}}]}, 1)]


@pytest.mark.parametrize('name, inputs, kept', SELECTION, ids=[c[0] for c in SELECTION])
def test_baseline_of_what_is_a_candidate(name, inputs, kept):
    found, complete, why_not = judged(**inputs)
    assert len(found) == kept
    if name == 'rejected_review_of_this_attempt':  # an absence cannot be told while a report of this attempt was refused
        assert (complete, why_not) == (False, 'report_not_accepted')
