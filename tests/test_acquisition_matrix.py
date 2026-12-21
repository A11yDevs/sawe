"""The broad matrix of the review of sawe#19: what was read crossed with what it may change.

Each family (R1, M01 to M17) keeps its controls next to the cases that must not conclude.
Rebuilt from the description of the matrix; R0 is in test_acquisition.
"""
import json
from dataclasses import replace

import pytest

from acp_fixtures import BASE, H1, H2, H3, PR, REPO, PullRequest, considers, finding, proposal, responds_to, supersedes
from sawe.journal import Journal
from sawe_dev.findings import NO_PRIOR, PRIOR, PRIOR_UNKNOWN
from sawe_dev.published import COMMENT, REVIEW, Page, Published, gather
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.acp import classified
from sawe_orca.adapter import reconcile_operations
from sawe_orca.orca import Orca, OrcaError, observed
from sawe_orca.runtime import OrcaRuntime
from test_acquisition import (READ, SimulatedGitHub, SimulatedOrca, comment, confirmed_review, gaps, hall,  # noqa: F401
                              hall_profile, replaced_by, shift)
from test_managed import status


class Told(SimulatedGitHub):
    """The second adapter, whose answer ``change`` alters after it was put together, as a careless one would."""

    change = state = staticmethod(lambda found: found)

    def publications(self, repository, number):
        return self.change(super().publications(repository, number))

    def pull_request_state(self, repository, number):
        return self.state(super().pull_request_state(repository, number))


def by(hall, change=None, state=None):
    github = Told(hall)
    github.change, github.state = change or Told.change, state or Told.state
    hall.transports = lambda: {'orca': SimulatedOrca(hall), 'github': github}


def only(kind, how):
    """``how`` changes the list of one kind of publication, and leaves the other."""
    scope = {COMMENT: 'comments', REVIEW: 'reviews'}[kind]
    return lambda found: Published(tuple(x for x in (how(x) if x.coverage.scope == scope else x for x in found.lists) if x is not None))


def outcome(result):
    effects = result['observation']['objective']['effects']
    return result['state'], result['observation']['worker']['status'], effects.get('report_published')


def reviewer(hall, number=1):
    dispatch = hall.host.dispatch(number, 'reviewer')
    hall.register(dispatch, 'technical_review')
    return dispatch


def ends(hall, dispatch, *, session=True, how='succeeded'):
    hall.host.opencode_up = session
    hall.host.finish(dispatch, how)
    return hall.track(dispatch)


# R1 -----------------------------------------------------------------------------------

@pytest.mark.parametrize('edited, state', [(False, 'committed'), (True, 'worker_completed')])
def test_R1_a_kept_proof_is_not_of_an_edited_publication(hall, edited, state):
    dispatch = confirmed_review(hall)
    hall.pull.reviews[-1]['includesCreatedEdit'] = edited  # the text may be the same again
    assert ends(hall, dispatch, session=False)['state'] == state


def twin(item, **change):
    return {**item, 'id': f'{item["id"]}x', 'fullDatabaseId': item['id'].partition('_')[2], **change}


def test_R1_a_kept_proof_is_not_of_one_of_two_nodes_with_its_number(hall):
    dispatch = confirmed_review(hall)
    hall.pull.reviews.append(twin(hall.pull.reviews[-1]))
    assert ends(hall, dispatch, session=False)['state'] == 'worker_completed'


def test_R1_an_older_copy_does_not_take_the_delivery_away(hall):
    dispatch = confirmed_review(hall)
    shift(hall.pull, hall.pull.post(hall.pull.reviews[-1]['body']), -600)
    result = ends(hall, dispatch)
    assert outcome(result) == ('committed', 'ended', True)


@pytest.mark.parametrize('kind', [None, COMMENT, REVIEW])
def test_R1_a_channel_nobody_told_of_is_not_empty(hall, kind):
    mine = hall.pull.report('architectural-review')
    by(hall, kind and only(kind, lambda listed: None))
    if kind == COMMENT:  # its own report is in what was left out
        assert hall.next()['publications']['coverage']['comments']['complete'] is False
    else:
        assert hall.prior(mine)['prior'] == (PRIOR_UNKNOWN if kind else NO_PRIOR)


@pytest.mark.parametrize('kind', [COMMENT, REVIEW])
def test_R1_a_list_of_no_known_revision_is_not_whole(hall, kind):
    hall.pull.report('architectural-review')
    by(hall, only(kind, lambda listed: replace(listed, snapshots=frozenset())))
    assert hall.context()['sources']['github']['status'] == 'partial'


@pytest.mark.parametrize('end', ['earlier', 'later'])
def test_R1_an_edited_version_has_no_place_in_an_order(hall, end):
    first, last = opinions(hall)
    edit(hall, first if end == 'earlier' else last)
    assert replaced_by(hall, last) == set()


def opinions(hall, channel='comment'):
    hall.pull.report('implementation-report')
    first = hall.pull.report('architectural-review', [finding('AR-01')], channel=channel)
    last = hall.pull.report('architectural-reassessment', [finding('AR-01', 'RESOLVED')], [supersedes(first)])
    shift(hall.pull, first, -20)
    shift(hall.pull, last, -10)
    return first, last


def edit(hall, reference, edited=True):
    for item in (*hall.pull.comments, *hall.pull.reviews):
        if item['id'].endswith(f'_{reference[1]}'):
            item['includesCreatedEdit'] = edited


# M01: what the second adapter left out or contradicted -----------------------------------

def doubled(listed):
    """The same publication with two texts, one after the other, in a list that says that it is whole."""
    odd = replace(listed.items[0], body='another') if listed.items else comment(1)
    items = (*listed.items, odd)
    return replace(listed, items=items, coverage=replace(listed.coverage, read=len(items), total=len(items)))


@pytest.mark.parametrize('how', [
    None, lambda listed: None, lambda listed: replace(listed, snapshots=frozenset()),
    lambda listed: replace(listed, coverage=replace(listed.coverage, total=listed.coverage.read + 1)), doubled],
    ids=['whole', 'left_out', 'no_snapshot', 'another_total', 'in_conflict'])
def test_M01_an_absence_needs_a_competent_list(hall, how):
    mine = hall.pull.report('architectural-review')
    hall.pull.post('Ordinary.', channel='review')
    dispatch = reviewer(hall)
    by(hall, how and only(REVIEW, how))
    assert hall.prior(mine)['prior'] == (PRIOR_UNKNOWN if how else NO_PRIOR)
    assert ('reviews_not_read' in gaps(hall.next())) is bool(how)
    assert hall.context()['sources']['github']['status'] == ('partial' if how else 'read')
    assert outcome(ends(hall, dispatch, how='failed')) == (
        ('worker_completed', 'ended', None) if how else ('failed', 'ended', False))


# M02: the same by the reference adapter --------------------------------------------------

@pytest.mark.parametrize('what', [None, 'failure', 'another_pr', 'another_repository', 'no_sha', 'another_total'])
def test_M02_what_was_read_stays_and_what_was_not_is_not_absent(hall, what):
    mine = hall.pull.report('architectural-review', [finding('AR-01')])
    hall.pull.post('Ordinary.', channel='review')
    hall.pull.post('Ordinary.', channel='review')
    told = hall.pull.published

    def odd(asked, size=100):
        if ' reviews(' not in asked['query']:
            return told(asked, size)
        answer = json.loads(told(asked, 1))
        repository = answer['data']['repository']
        if 'after' in asked and what:
            if what == 'failure':
                raise GitHubError('HTTP 502')
            repository.update({'nameWithOwner': 'o/r'} if what == 'another_repository' else {})
            repository['pullRequest'].update({'another_pr': {'number': PR + 1}, 'no_sha': {'headRefOid': None}}.get(what, {}))
            repository['pullRequest']['reviews']['totalCount'] += what == 'another_total'
        return json.dumps(answer)
    hall.pull.published = odd
    assert hall.prior(mine)['prior'] == (PRIOR_UNKNOWN if what else NO_PRIOR)
    result = hall.next()
    assert gaps(result) == ({'reviews_not_read'} if what else set())
    assert [f['state'] for f in result['findings']['items']] == ['open']


# M03: which PR the state is of -----------------------------------------------------------

@pytest.mark.parametrize('change, good', [
    ({}, True), ({'number': PR + 1, 'url': f'https://github.com/{REPO}/pull/{PR + 1}'}, False),
    ({'url': f'https://github.com/o/r/pull/{PR}'}, False), ({'number': None}, False)])
def test_M03_the_end_of_another_pr_is_not_the_end_of_this_one(hall, change, good):
    """It has the same revisions."""
    by(hall, state=lambda pull: {**pull, 'state': 'MERGED', 'mergedAt': '2026-01-01T00:00:00Z', **change})
    if good:
        assert hall.next()['next'] == 'merged'
    else:
        assert 'not about' in hall.run('next', f'{REPO}#{PR}', '--profile', 'p', code=1)['message']
        seen = hall.context()
        assert seen['now']['next'] is None and seen['sources']['github']['status'] == 'unavailable'


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
# M04: nothing was published, or nobody can tell ---------------------------------------------

@pytest.mark.parametrize('what, expected', [
    ('nothing', ('failed', 'ended', False)), ('partial', ('worker_completed', 'ended', None)),
    ('no_date', ('worker_completed', 'ended', None)), ('bad_date', ('worker_completed', 'ended', None)),
    ('no_commit', ('worker_completed', 'ended', None))])
def test_M04_a_candidate_of_unknown_date_is_not_an_absence(hall, what, expected, simulated):
    hall.simulated = simulated
    dispatch = reviewer(hall)
    if what == 'partial' and simulated:
        hall.lost = {hall.pull.post('Ordinary.', 'review')}
    elif what == 'partial':
        hall.lose('reviews')
    elif what != 'nothing':
        hall.pull.report('technical-review', channel='review' if what == 'no_commit' else 'comment')
        if what == 'no_commit':
            hall.pull.reviews[-1]['commit'] = None
        else:
            hall.pull.comments[-1]['createdAt'] = None if what == 'no_date' else 'yesterday'
    assert outcome(ends(hall, dispatch, how='failed')) == expected


# M05 --------------------------------------------------------------------------------------

@pytest.mark.parametrize('what, whole', [('right', True), ('another_kind', False), ('another_pr', False), ('twice', True)])
def test_M05_a_list_has_only_what_is_of_its_channel_and_pr(what, whole):
    one = comment(1)
    odd = replace(one, number=2, node='n', kind=REVIEW) if what == 'another_kind' else one
    pages = [Page([one], False, 1 + (what == 'another_kind'), snapshot=READ, about=('o/r', 1)),
             Page([odd], True, 1 + (what == 'another_kind'), snapshot=READ, about=('o/r', 1 + (what == 'another_pr')))]
    listed = gather(COMMENT, pages, ('o/r', 1))
    assert listed.items == (one,) and listed.coverage.complete is whole


# M06: what a kept proof recognizes ------------------------------------------------------------

@pytest.mark.parametrize('what, state', [
    ('same', 'committed'), ('two_nodes', 'worker_completed'), ('two_numbers', 'worker_completed'),
    ('no_node', 'committed'), ('edition_unknown', 'worker_completed')])
def test_M06_a_kept_proof_needs_its_own_publication(hall, what, state):
    dispatch = confirmed_review(hall)
    review = hall.pull.reviews[-1]
    number = int(review['id'][4:])
    if what == 'two_nodes':
        hall.pull.reviews.append(twin(review, body='Ordinary.'))
    elif what == 'two_numbers':
        hall.pull.reviews.append({**review, 'fullDatabaseId': str(number + 1),
                                  'url': f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{number + 1}'})
    elif what == 'no_node':
        by(hall)  # this transport gives none
    elif what == 'edition_unknown':
        review['includesCreatedEdit'] = None
    assert ends(hall, dispatch, session=False)['state'] == state


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
# M07: a copy from before the attempt ------------------------------------------------------------

@pytest.mark.parametrize('when', ['before', 'after'])
@pytest.mark.parametrize('stands', [True, False])
def test_M07_a_copy_of_another_window_decides_nothing_of_this_one(hall, when, stands, simulated):
    """Found before the delivery was confirmed or after, with the commit of its report or another."""
    hall.simulated = simulated
    dispatch = reviewer(hall)
    hall.pull.report('technical-review')
    mine = hall.pull.reviews[-1]
    hall.host.publish(dispatch, hall.pull)

    def older():
        shift(hall.pull, hall.pull.post(mine['body'], 'review'), -600)
        if not stands:
            hall.pull.reviews[-1]['commit'] = {'oid': H3}
    if when == 'before':
        older()
    assert status(hall.track(dispatch))[2] == 'confirmed'
    if when == 'after':
        older()
    result = ends(hall, dispatch, session=when == 'before')
    assert outcome(result) == ('committed', 'ended', True)
    assert result['observation']['delivery']['proofs'][0]['publication']['number'] == int(mine['id'][4:])


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
# M08 -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('end, edited', [(None, False), (0, True), (1, True), (0, None)])
def test_M08_the_order_is_of_versions(hall, end, edited, simulated):
    hall.simulated = simulated
    references = opinions(hall)
    if end is not None:
        edit(hall, references[end], edited)
    prior, result = hall.prior(references[1]), hall.next()
    assert prior['prior'] == (PRIOR if end is None else PRIOR_UNKNOWN)
    assert gaps(result) == (set() if end is None else {'supersedes_not_earlier'})


# M09 and M16: what an answer answers -----------------------------------------------------------------

def answered_review(hall, good):
    """A review that does not stand and its copy that does: the correction names one of them."""
    review = hall.pull.report('technical-review', [finding('RV-01')])
    again = hall.pull.post(hall.pull.reviews[-1]['body'])
    hall.pull.reviews[-1]['commit'] = {'oid': H3}
    return again if good else review


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('good', [True, False])
def test_M09_an_answer_is_to_the_publication_it_names(hall, good, simulated):
    hall.simulated = simulated
    hall.pull.report('implementation-report')
    named = answered_review(hall, good)
    hall.pull.report('correction-report', [proposal('RV-01')], [responds_to(named)])
    result = hall.next()
    assert result['findings']['items'][0]['state'] == ('awaiting_reassessment' if good else 'open')
    assert gaps(result) == (set() if good else {'reference_without_force', 'correction_finding_not_linked'})


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('good', [True, False])
def test_M16_publishing_an_answer_is_not_answering(hall, good, simulated):
    hall.simulated = simulated
    hall.pull.report('implementation-report')
    named = answered_review(hall, good)
    key, = [f['key'] for f in hall.next()['findings']['items']]
    dispatch = hall.host.dispatch(1, 'developer')
    hall.register(dispatch, 'correction', '--finding', key)
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(named)])
    result = ends(hall, dispatch)
    effects = result['observation']['objective']['effects']
    assert status(result)[2] == 'confirmed' and effects['report_published'] is True
    assert effects['findings_answered'] is (True if good else None)
    assert result['state'] == ('committed' if good else 'worker_completed')


# M10, M11 and M15: whose end it is ---------------------------------------------------------------------

@pytest.mark.parametrize('what', ['same', 'another', 'no_projection', 'another_inside'])
def test_M10_the_end_of_another_dispatch_settles_nothing(hall, what):
    dispatch = confirmed_review(hall)
    hall.host.finish(dispatch)
    told = hall.host.workers[dispatch]
    if what == 'another':
        class Another(SimulatedOrca):
            def worker(self, asked):
                return {**super().worker(asked), 'dispatch': 'ctx_another'}
        hall.transports = lambda: {'orca': Another(hall), 'github': GitHub(runner=hall.gh)}
    elif what == 'no_projection':
        told['projection'] = None
    elif what == 'another_inside':
        told['worker']['dispatchId'] = 'ctx_another'
    assert outcome(hall.track(dispatch)) == (
        ('committed', 'ended', True) if what == 'same' else ('submitted', 'unknown', True))


@pytest.mark.parametrize('change', [None, 'launch', 'effective', 'host', 'projection', 'liveness', 'dispatch'])
def test_M11_an_odd_part_takes_only_what_depends_on_it(hall, change):
    """How it was launched says nothing of its end. Its projection and its identity do."""
    dispatch = confirmed_review(hall)
    hall.host.finish(dispatch)
    told = hall.host.workers[dispatch]
    options = told['worker']['startOptions']
    if change == 'launch':
        options['launch'] = ['x']
    elif change == 'effective':
        options['launch']['effective'] = ['x']
    elif change == 'host':
        told['dispatch']['hostScope'] = ['x']
    elif change == 'projection':
        told['projection'] = ['x']
    elif change == 'liveness':
        told['projection']['liveness'] = {'verdict': {'x': 'exited'}}
    elif change == 'dispatch':
        told['dispatch']['id'] = 'ctx_another'
    assert outcome(hall.track(dispatch)) == (
        ('submitted', 'unknown', True) if change in ('projection', 'liveness', 'dispatch') else ('committed', 'ended', True))


@pytest.mark.parametrize('then', ['ends_again', 'unavailable', 'another'])
def test_M15_an_end_before_it_resumed_is_not_its_end(hall, then):
    dispatch = reviewer(hall)
    assert ends(hall, dispatch)['state'] == 'worker_completed'  # nothing to settle it yet
    hall.host.finish(dispatch, 'ready', 'live')
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    assert outcome(hall.track(dispatch)) == ('worker_completed', 'running', True)
    good = hall.host.workers[dispatch]
    if then == 'unavailable':
        hall.orca = lambda args: (_ for _ in ()).throw(OrcaError('down'))
    elif then == 'another':
        hall.host.workers[dispatch] = {**good, 'dispatch': {**good['dispatch'], 'id': 'ctx_another'}}
    else:
        hall.host.finish(dispatch)
    for _ in range(2):
        result = hall.track(dispatch)
        assert outcome(result) == (('committed', 'ended', True) if then == 'ends_again' else ('worker_completed', 'unknown', True))
    hall.__dict__.pop('orca', None)
    hall.host.workers[dispatch] = good
    hall.host.finish(dispatch)
    assert hall.track(dispatch)['state'] == 'committed'


def test_L5_an_end_that_nothing_contradicts_is_still_its_end(hall):
    """Orca does not answer after it said so: what was published meanwhile is judged all the same."""
    dispatch = reviewer(hall)
    assert outcome(ends(hall, dispatch)) == ('worker_completed', 'ended', False)
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    hall.orca = lambda args: (_ for _ in ()).throw(OrcaError('down'))
    assert outcome(hall.track(dispatch)) == ('committed', 'ended', True)


# M12 -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('reverse', [False, True])
def test_M12_the_order_of_the_channels_changes_no_reference(hall, reverse):
    hall.pull.report('implementation-report', channel='review')
    hall.pull.post(hall.pull.reviews[-1]['body'])
    by(hall)
    was = hall.next()['publication']
    if reverse:
        by(hall, lambda found: Published(found.lists[::-1]))
    assert hall.next()['publication'] == was


# M13 and M14: what stays as it was ----------------------------------------------------------------------------

@pytest.mark.parametrize('what', ['context', 'settled', 'recovered', 'another_channel'])
def test_M13_reading_neither_writes_nor_takes_back(hall, what):
    dispatch = confirmed_review(hall)
    if what == 'context':
        before = hall.run('operation', 'show', dispatch)
        hall.context()
        assert hall.run('operation', 'show', dispatch) == before
    elif what == 'settled':
        settled = ends(hall, dispatch)
        assert settled['state'] == 'committed'
        hall.pull.reviews.clear()
        again = hall.track(dispatch)
        assert again['state'] == 'committed' and again['observation'] == settled['observation']
    elif what == 'recovered':
        hall.lose('reviews')
        assert outcome(ends(hall, dispatch)) == ('worker_completed', 'ended', None)
        hall.recover()
        assert outcome(hall.track(dispatch)) == ('committed', 'ended', True)
    else:
        hall.lose('comments')
        assert outcome(ends(hall, dispatch)) == ('committed', 'ended', True)


@pytest.mark.parametrize('what', ['whole', 'no_authority', 'partial'])
def test_M14_giving_up_needs_an_authority_and_the_whole_list(hall, what):
    dispatch = reviewer(hall)
    assert ends(hall, dispatch)['state'] == 'worker_completed'
    if what == 'partial':
        hall.lose('reviews')
    if what == 'whole':
        assert hall.close(dispatch, bound=('pr', PR))['state'] == 'abandoned'
    else:
        hall.close(dispatch, code=1, bound=('pr', PR), **({'authority_id': None} if what == 'no_authority' else {}))
        assert hall.run('operation', 'show', dispatch)['state'] == 'worker_completed'


# What a review that stands nowhere is worth ------------------------------------------------------------

BROKEN = {'another_commit': {'commit': {'oid': H3}}, 'no_commit': {'commit': None}, 'not_known_submitted': {'state': None}}


def answering(hall):
    """A dispatch that has to answer the only finding of a review published once."""
    hall.pull.report('implementation-report')
    cited = hall.pull.report('technical-review', [finding('RV-01')])
    key, = [f['key'] for f in hall.next()['findings']['items']]
    dispatch = hall.host.dispatch(1, 'developer')
    hall.register(dispatch, 'correction', '--finding', key)
    return dispatch, cited, hall.pull.reviews[-1]


def answered(hall, dispatch):
    found, = hall.next()['findings']['items']
    result = ends(hall, dispatch)
    return found['state'], result['observation']['objective']['effects']['findings_answered'], result['state']


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('broken', [None, 'edited', *BROKEN])
def test_P1_an_answer_to_what_stands_nowhere_answers_nothing(hall, broken, simulated):
    """What was found is still shown, and that it was discussed. An edited review still says which finding it is."""
    hall.simulated = simulated
    dispatch, cited, review = answering(hall)
    review.update({'includesCreatedEdit': True} if broken == 'edited' else BROKEN.get(broken, {}))
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(cited)])
    found = gaps(hall.next())
    assert ('reference_without_force' in found) is (broken in BROKEN)
    state, effect, operation = answered(hall, dispatch)
    assert hall.track(dispatch)['observation']['objective']['effects']['report_published'] is True
    assert (state, effect, operation) == (('revalidation_required', None, 'worker_completed') if broken in BROKEN else
                                          ('awaiting_reassessment', True, 'committed'))


@pytest.mark.parametrize('broken', [None, *BROKEN, 'first_edited', 'only_a_copy_stands'])
def test_P1_neither_does_what_continues_it(hall, broken):
    """The second correction names only the first one. If that was edited, nothing tells that it was the one continued."""
    dispatch, cited, review = answering(hall)
    if broken == 'only_a_copy_stands':
        hall.pull.post(review['body'])
        review['commit'] = None
    review.update(BROKEN.get(broken, {}))
    first = hall.pull.report('correction-report', [proposal('RV-01')], [responds_to(cited)])
    shift(hall.pull, first, -600)  # of an earlier attempt
    edit(hall, first, broken == 'first_edited')
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [supersedes(first)])
    seen = hall.reading().normalized({}).corrections
    assert bool(seen[-1].answers) is (broken is None)
    _, effect, operation = answered(hall, dispatch)
    assert (effect, operation) == ((True, 'committed') if broken is None else (None, 'worker_completed'))


@pytest.mark.parametrize('relation', ['responds_to', 'considers'])
def test_P1_the_maintainer_may_say_what_was_answered(hall, relation):
    _, cited, review = answering(hall)
    review['commit'] = None
    last = hall.pull.report('correction-report', [proposal('RV-01')], [{**responds_to(cited), 'relation': relation}])
    read = hall.reading()
    ids = {r['artifacts'][0]['number']: r['report_id'] for r in read.accepted}
    correction = lambda links: read.normalized({'report_links': links}).corrections[-1]  # noqa: E731
    assert not correction({}).answers and correction({}).unproven
    said = correction({ids[last[1]]: {relation: [ids[cited[1]]]}})
    assert said.answers and (ids[cited[1]] in said.responds_to) is (relation == 'responds_to') and not said.unproven


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('continued', [False, True])
@pytest.mark.parametrize('what', ['kept', 'deleted', 'rewritten'])
def test_P1_what_it_names_and_nobody_finds_may_be_what_it_answers(hall, what, continued, simulated):
    """That it was published is proven all the same. What it answered is not known, which is not that it answered nothing."""
    hall.simulated = simulated
    dispatch, cited, review = answering(hall)
    reference = responds_to(cited)
    if continued:
        first = hall.pull.report('correction-report', [proposal('RV-01')], [reference])
        shift(hall.pull, first, -600)
        reference = supersedes(first)
    if what == 'deleted':
        hall.pull.reviews.remove(review)
    elif what == 'rewritten':
        review.update(body='Ordinary.', includesCreatedEdit=True)
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [reference])
    kept = what == 'kept'
    assert ('correction_finding_not_linked' in gaps(hall.next())) is not kept
    result = ends(hall, dispatch)
    objective = result['observation']['objective']
    assert objective['effects'] == {**objective['effects'], 'report_published': True, 'findings_answered': True if kept else None}
    assert (result['state'], objective['status']) == (('committed', 'proven') if kept else ('worker_completed', 'unproven'))


def test_P1_an_answer_to_something_else_is_still_no_answer(hall):
    """Everything it names stands, and the finding is not there: that is known."""
    dispatch, *_ = answering(hall)
    other = hall.pull.report('technical-review', [finding('RV-02')])
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-02')], [responds_to(other)])
    effects = ends(hall, dispatch)['observation']['objective']['effects']
    assert (effects['report_published'], effects['findings_answered']) == (True, False)


# What is asked of Orca and of a fork in short -----------------------------------------------------------

@pytest.mark.parametrize('change, good', [({}, True), ({'state': None}, False), ({'liveness': None}, False),
                                          ({'liveness': {'x': 'exited'}}, False), ({'state': ['succeeded']}, False),
                                          ({'state': ''}, False), (None, False)])
def test_P2_a_summary_that_lacks_something_settles_nothing(hall, change, good):
    """The other sources still tell theirs. ``None``: an empty answer, which is not that there is no such dispatch."""
    dispatch = reviewer(hall)
    told = {} if change is None else {
        k: v for k, v in {'dispatchId': dispatch, 'state': 'succeeded', 'liveness': 'exited', **change}.items() if v is not None}

    class Short(Orca):
        def seen(self, asked):
            return told

        def worker(self, asked):  # the whole record of a registered execution, with what the summary lacks
            whole = {k: v for k, v in Orca.worker(self, asked).items() if k not in ('state', 'liveness')}
            return observed({**whole, **{k: told[k] for k in ('state', 'liveness') if k in told}} if told else {}, asked)
    hall.transports = lambda: {'orca': Short(runner=hall.orca), 'github': GitHub(runner=hall.gh)}
    seen = hall.context()
    assert (seen['sources']['orca']['status'], seen['sources']['github']['status']) == ('read' if good else 'partial', 'read')  # its worktree was told
    assert seen['now']['next'] and ('exited' in json.dumps(seen['operations'])) is good
    found, = reconcile_operations(Journal(hall.path / 'state/journal.db'), Short(runner=hall.orca))
    assert (found.get('reconciled'), found['orca'] == 'unavailable') == (('worker_completed', False) if good else (None, True))
    assert hall.run('operation', 'show', dispatch)['state'] == ('worker_completed' if good else 'submitted')


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('change, where', [
    ({}, 'me/fork'), ({'headRepositoryOwner': ['me']}, None), ({'headRepository': ['fork']}, None), ({'headRepository': 'fork'}, None),
    ({'headRepositoryOwner': {'login': 7}}, None), ({'headRepository': {'name': ''}}, None), ({'headRepository': None}, None),
    ({'isCrossRepository': None, 'headRepository': None}, None), ({'isCrossRepository': False}, REPO)])
def test_P2_where_the_branch_is_may_be_unknown_and_is_not_presumed(hall, change, where, simulated):
    """Orca is asked for the worktree of a branch only if the branch is known to be of this repository."""
    hall.simulated = simulated
    hall.pull.fork = {'isCrossRepository': True, 'headRepositoryOwner': {'login': 'me'}, 'headRepository': {'name': 'fork'}, **change}
    result = hall.next()
    assert result['pull_request']['head_repository'] == where and result['next']
    asked = []
    transports = hall.transports()
    transports['orca'].place = lambda selector, repository: asked.append(selector)
    hall.transports = lambda: transports
    assert hall.context()['sources']['github']['status'] == 'read'
    assert any(s.startswith('branch:') for s in asked) is (where == REPO)


# Around them ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('how, why', [
    (lambda found: replace(found, lists=(*found.lists, found.lists[0])), 'more than once'),
    (only(COMMENT, lambda x: replace(x, coverage=replace(x.coverage, read=5))), 'of 5 that were read'),
    (only(COMMENT, lambda x: replace(x, about=None)), 'not verified'),
    (only(COMMENT, lambda x: replace(x, items=(*x.items, replace(comment(5), kind=REVIEW)), coverage=replace(x.coverage, read=2, total=2))),
     'not of this list')], ids=['twice', 'count', 'about', 'kind'])
def test_L1_the_word_of_a_transport_is_not_its_proof(hall, how, why):
    hall.pull.post('Ordinary.')
    by(hall, how)
    coverage = hall.next()['publications']['coverage']
    assert why in coverage['comments']['why'] and coverage['reviews']['complete'] is True


def test_L1_a_list_is_whole_only_by_what_it_shows():
    whole = gather(COMMENT, [Page([comment(1)], True, 1, snapshot=READ, about=('o/r', 1))], ('o/r', 1))
    of = lambda **change: Published((replace(whole, **change),)).of('o/r', 1)  # noqa: E731
    assert 'comments' not in of().at(*READ).missing
    assert 'two ways' in of(items=(replace(whole.items[0], conflicting=True),)).missing['comments']
    assert 'of which revisions' in of(snapshots=frozenset()).missing['comments']
    for head, base in ((None, BASE), (H1, None)):  # nobody knows at which revisions the PR was
        assert 'comments' in of(snapshots=frozenset({(head, base)})).at(head, base).missing


def test_L1_two_objects_with_one_number_are_named_by_nothing(hall):
    """Neither of them lends what it says to a relation."""
    first, last = opinions(hall)
    (hall.pull.comments if first[0] == COMMENT else hall.pull.reviews).append(twin(next(
        i for i in (*hall.pull.comments, *hall.pull.reviews) if i['id'].endswith(f'_{first[1]}')), body='Ordinary.'))
    assert replaced_by(hall, last) == set()
    assert [r.get('unsustained') for r in hall.reading().accepted].count('publication_ambiguous') == 1


@pytest.mark.parametrize('what, why', [('edited', 'edited'), ('unknown', 'edition_unknown'), ('text', 'another_text'),
                                       ('gone', 'not_found'), ('commit', 'review_commit_unknown')])
def test_L2_why_a_proof_lapsed_is_told(hall, what, why):
    dispatch = confirmed_review(hall)
    review = hall.pull.reviews[-1]
    if what == 'gone':
        hall.pull.reviews.remove(review)
    else:
        review.update({'edited': {'includesCreatedEdit': True}, 'unknown': {'includesCreatedEdit': None},
                       'text': {'body': review['body'] + '\n\nMore.'}, 'commit': {'commit': None}}[what])
    delivery = ends(hall, dispatch, session=False)['observation']['delivery']
    assert [x['why'] for x in delivery['lapsed']] == [why] and len(delivery['proofs']) == 1 and not delivery['confirmed']


def test_L2_what_was_not_accepted_and_has_no_date_is_not_an_absence(hall):
    dispatch = reviewer(hall)
    hall.pull.report('technical-review', channel='comment')
    odd = hall.pull.comments[-1]
    odd.update(createdAt=None, body=odd['body'].replace('technical-review', 'unheard-of-review'))
    assert gaps(hall.next())
    assert outcome(ends(hall, dispatch, how='failed')) == ('worker_completed', 'ended', None)


@pytest.mark.parametrize('edited, linked, held', [(False, False, True), (True, False, False), (None, False, False), (True, True, True)])
def test_L4_what_was_considered_is_the_text_there_was(hall, edited, linked, held):
    """The maintainer may say that it was this one."""
    hall.pull.report('implementation-report')
    review = hall.pull.report('technical-review', [finding('RV-01')])
    last = hall.pull.report('architectural-review', [], [considers(review)])
    shift(hall.pull, review, -20)
    edit(hall, review, edited)
    read = hall.reading()
    ids = {r['artifacts'][0]['number']: r['report_id'] for r in read.accepted}
    found = read.normalized({'report_links': {ids[last[1]]: {'considers': [ids[review[1]]]}}} if linked else {})
    mine = next(a for a in found.assessments if a.report_id == ids[last[1]])
    assert (ids[review[1]] in mine.considers) is held
    assert {g.reason for g in found.gaps} == (set() if held else {'reference_without_force'})


@pytest.mark.parametrize('linked', [False, True])
def test_L4_the_maintainer_may_order_what_was_edited(hall, linked):
    first, last = opinions(hall)
    edit(hall, first)
    read = hall.reading()
    ids = {r['artifacts'][0]['number']: r['report_id'] for r in read.accepted}
    found = read.normalized({'report_links': {ids[last[1]]: {'supersedes': [ids[first[1]]]}}} if linked else {})
    assert next(a for a in found.assessments if a.report_id == ids[last[1]]).supersedes == ({ids[first[1]]} if linked else set())


@pytest.mark.parametrize('good', [True, False])
def test_L4_a_correction_inherits_only_answers_that_stand(hall, good):
    """The second one names only the correction it replaces."""
    hall.pull.report('implementation-report')
    named = answered_review(hall, good)
    first = hall.pull.report('correction-report', [proposal('RV-01')], [responds_to(named)])
    shift(hall.pull, first, -20)
    hall.pull.report('correction-report', [proposal('RV-01')], [supersedes(first)])
    found = hall.reading().normalized({})
    assert [bool(c.answers) for c in found.corrections] == [False, good, good]
    assert [bool(c.responds_to - {first}) for c in found.corrections][1] is good


@pytest.mark.parametrize('told', [None, [], 'x', {}, {'dispatch': 'other'}, {'dispatch': 'd', 'liveness': 7}])
def test_L5_an_answer_that_is_not_a_worker_is_an_error_of_the_adapter(told):
    with pytest.raises(OrcaError):
        observed(told, 'd')


def test_L5_what_is_independent_of_an_odd_part_is_kept():
    good = dict(dispatch='d', run='r', task='t', state='s', liveness='live', worktree='w', started_at='2026-01-01T00:00:00Z')
    assert observed({**good, 'host': 1, 'runtime': [], 'model': {'launched': 'm', 'requested': {}}}, 'd') == {
        **good, 'host': None, 'runtime': {'requested': None, 'launched': None}, 'model': {'requested': None, 'launched': 'm'}}


def test_L5_context_and_reconciliation_do_not_take_another_dispatch_for_this_one(hall):
    dispatch = reviewer(hall)

    class Another(Orca):
        def seen(self, asked):
            return {'dispatchId': 'ctx_another', 'state': 'succeeded', 'liveness': 'exited'}
    hall.transports = lambda: {'orca': Another(runner=hall.orca), 'github': GitHub(runner=hall.gh)}
    seen = hall.context()
    assert seen['sources']['orca']['status'] != 'read' and 'exited' not in json.dumps(seen['operations'])
    reconcile_operations(Journal(hall.path / 'state/journal.db'), Another())
    assert hall.run('operation', 'show', dispatch)['state'] == 'submitted'


@pytest.mark.parametrize('edited', [False, True])
def test_L4_one_that_stands_nowhere_was_seen_only_as_it_was(hall, edited):
    """Its successor took it into account, unless it says something else now."""
    first, last = opinions(hall, 'review')
    hall.pull.reviews[0].update(commit=None)
    edit(hall, first, edited)
    read = hall.reading()
    assert [r['unsustained'] for r in read.accepted if r.get('unsustained')] == ['review_commit_unknown']
    ids = {r['artifacts'][0]['number']: r['report_id'] for r in read.accepted}
    mine = next(a for a in read.normalized({}).assessments if a.report_id == ids[last[1]])
    assert (ids[first[1]] in mine.considers) is not edited


def test_L6_the_first_that_stands_is_the_one_shown():
    at = lambda kind, number, second, **more: {  # noqa: E731
        'kind': kind, 'number': number, 'channel': 'comment', 'url': f'u{number}', 'snapshot': f'2026-01-01T00:00:0{second}Z', **more}
    copies = [at(REVIEW, 3, 2), at(COMMENT, 9, 2), at(COMMENT, 8, 5), at(COMMENT, 1, 1, ambiguous=True), at(COMMENT, 2, 2)]
    for order in (copies, copies[::-1]):
        found = classified({'content': {}, 'artifacts': order})
        assert found['url'] == 'u2' and [a['number'] for a in found['artifacts']] == [1, 2, 9, 3, 8]


def test_L6_the_reading_is_the_same_by_any_way(hall):
    """Both adapters, one item a page, with the lists and what is in them in any order."""
    first, last = opinions(hall)
    for reference in (first, last):
        hall.pull.post(next(i['body'] for i in (*hall.pull.comments, *hall.pull.reviews) if i['id'].endswith(f'_{reference[1]}')))
    seen = []
    for change in (None, Told.change, lambda f: Published(tuple(replace(x, items=x.items[::-1]) for x in f.lists[::-1]))):
        if change is not None:
            by(hall, change)
        result = hall.next()
        seen.append({k: result[k] for k in ('next', 'publication', 'findings', 'publications')})
    assert seen[0] == seen[1] == seen[2]


# M17 --------------------------------------------------------------------------------------------------------------

def test_M17_a_settled_operation_is_not_observed_again(hall):
    dispatch = confirmed_review(hall)
    settled = ends(hall, dispatch)
    assert outcome(settled) == ('committed', 'ended', True)
    assert hall.track(dispatch)['observation'] == settled['observation']


def test_M17_a_stale_reading_does_not_overwrite_what_settled_it(hall):
    """Another ``track`` settles the operation between what this one read and what it writes."""
    dispatch = confirmed_review(hall)
    journal = Journal(hall.path / 'state/journal.db')
    runtime = OrcaRuntime(**hall.transports(), validator=hall.validate, runtimes={})
    write, settled, written = journal.record_observation, [], []

    def meanwhile(*args, **known):
        if not settled:
            assert ends(hall, dispatch)['state'] == 'committed'
            settled.append(kept(journal, args[0]))
        written.append(known.get('states'))
        return write(*args, **known)
    journal.record_observation = meanwhile
    result = runtime.track(journal, hall_profile(hall), journal.by_dispatch(dispatch, 'orca'))
    found = hall.run('operation', 'show', dispatch)
    assert found['state'] == 'committed' and found['observation']['worker']['status'] == 'ended'
    # What it read said ``running``, and it wrote nothing of it: not the observation, not one event.
    assert written == [()] and kept(journal, settled[0]['operation_id']) == settled[0]
    assert result['state'] == 'committed' and result['observation'] == found['observation'] == json.loads(settled[0]['observation'])


def kept(journal, operation_id):
    """What the journal keeps of an operation: its row and each of its events."""
    record, revision = journal.current(operation_id)
    with journal.transaction() as connection:
        events = [tuple(r) for r in connection.execute('select id, kind, detail from events where operation_id=? order by id', (operation_id,))]
    return {**record, 'revision': revision, 'events': events}
