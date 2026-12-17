"""What was published is read once, by any transport, and says how much of it was read.

Each conclusion here is asked for twice: where everything was read, and where the part
that could change it was not.
"""
import copy
import json
from datetime import datetime, timedelta, timezone

import pytest

from acp_fixtures import BASE, H1, H2, H3, PR, REPO, PullRequest, considers, finding, proposal, responds_to, supersedes
from sawe.journal import Journal
from sawe.profile import ProjectProfile
from sawe_dev.findings import NO_PRIOR, PRIOR, PRIOR_UNKNOWN, antecedent
from sawe_dev.lifecycle import delivered
from sawe_dev.operations import unchanged
from sawe_dev.published import COMMENT, REVIEW, Page, Published, gather, publication
from sawe_orca.github import GitHub, GitHubError, head_repository
from sawe_orca.orca import Orca, OrcaError, ended
from sawe_orca.runtime import OrcaRuntime
from test_context import Room, record
from test_managed import status


# The facts, whoever asked for them --------------------------------------------

def comment(number, body='x', **known):
    return publication(COMMENT, number=number, node=f'IC_{number}', body=body, url=f'u#{number}', at='2026-01-01T00:00:00Z',
                       edited=False, author='a', **known)


@pytest.mark.parametrize('pages, read, why', [
    ([([], True, 0)], '', None),
    ([('12', True, 2)], '12', None),
    ([('12', False, 3), ('3', True, 3)], '123', None),
    ([('12', False, 3), ('23', True, 3)], '123', None),  # the same one again, as it was
    ([('12', False, 3)], '12', 'the end was not reached after 2 of 3'),
    ([('12', True, 3)], '12', '2 of 3'),
    ([([1, None], True, 2)], '1', 'could not be read'),
    ([], '', 'the end was not reached'),
])
def test_a_list_is_whole_only_if_its_end_was_seen(pages, read, why):
    listed = gather(COMMENT, [Page([i and comment(int(i)) for i in items], last, total) for items, last, total in pages])
    assert [i.number for i in listed.items] == [int(i) for i in read]
    assert listed.coverage.complete is (why is None) and (why is None or why in listed.coverage.why)


def test_two_versions_of_one_publication_choose_none():
    """The same in both orders, and for good: a third copy does not break the tie."""
    one, other, last = comment(1, 'a'), comment(1, 'b'), comment(2)
    for items in ([one, other], [other, one], [one, other, one]):
        listed = gather(COMMENT, [Page([*items, last], True, 2)])
        doubt, good = listed.items
        assert doubt.body is None and doubt.version is None and doubt.conflicting and good == last
        assert 'told in two ways' in listed.coverage.why
        assert Published((listed,)).gaps == [('comments_not_read', None), ('conflicting_versions', 'u#1')]


def test_what_both_versions_agree_on_is_known():
    was = comment(1)
    doubt, = gather(COMMENT, [Page([was, publication(COMMENT, number=1, node='IC_1', body='x', url='u#1', at=was.at,
                                                     edited=True, author='a')], True, 1)]).items
    assert (doubt.body, doubt.version, doubt.at, doubt.edited) == ('x', was.version, was.at, None) and doubt.conflicting


def test_identity_is_the_number_the_node_and_the_text():
    big = publication(REVIEW, number='9007199254740993', node='PRR_x', body='a')
    assert big.number == 9007199254740993 and big.node == 'PRR_x' and big.key == 'PRR_x'
    assert big.version != publication(REVIEW, number=9007199254740993, node='PRR_x', body='b').version
    assert publication(REVIEW, number='7', body='').number == 7
    odd = publication(REVIEW, number=True, node='n', body='a', url=7, at=1, edited='no', author=None, state=[], commit={})
    assert (odd.number, odd.url, odd.at, odd.edited, odd.state, odd.commit) == (None,) * 6
    assert all(publication(COMMENT, **k) is None for k in ({'body': 'a'}, {'number': 1}, {'number': 2 ** 63, 'body': 'a'}))


def test_a_publication_without_its_number_is_kept_and_leaves_the_list_in_doubt():
    listed = gather(COMMENT, [Page([publication(COMMENT, node='n', body='a')], True, 1)])
    assert len(listed.items) == 1 and 'without its number' in listed.coverage.why


# GitHub -----------------------------------------------------------------------

def graphql(*reviews, comments=None, head=H1, base=BASE):
    """``publications`` of a PR whose reviews come in these answers: (nodes, next, total), an error or an answer as it is."""
    seen = []

    def run(args):
        asked = dict(a.split('=', 1) for a in args[3:] if '=' in a)
        channel = 'comments' if ' comments(' in asked['query'] else 'reviews'
        if channel == 'comments':
            answer = comments or ([], None, 0)
        else:
            seen.append(asked.get('after'))
            answer = reviews[len(seen) - 1]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, dict):
            return answer
        nodes, after, total = answer
        return {'data': {'repository': {'pullRequest': {'headRefOid': head, 'baseRefOid': base, channel: {
            'totalCount': total, 'nodes': nodes, 'pageInfo': {'hasNextPage': after is not None, 'endCursor': after}}}}}}
    return GitHub(runner=run).publications('o/r', 1), seen


def node(number, **change):
    return {'id': f'PRR_{number}', 'fullDatabaseId': str(number), 'url': f'https://github.com/o/r/pull/1#pullrequestreview-{number}',
            'body': 'x', 'includesCreatedEdit': False, 'author': {'login': 'a'}, 'state': 'COMMENTED',
            'submittedAt': '2026-01-01T00:00:00Z', 'commit': {'oid': H1}, **change}


@pytest.mark.parametrize('answers, numbers, why', [
    ([([node(1)], None, 1)], [1], None),
    ([([node(1)], 'x', 2), ([node(2)], None, 2)], [1, 2], None),
    ([([node(1)], 'x', 2), GitHubError('HTTP 502')], [1], 'HTTP 502'),
    ([([node(1)], 'x', 2), ([node(2)], 'x', 2)], [1, 2], 'the end was not reached'),  # the same cursor again
    ([([node(1)], '', 2)], [1], 'the end was not reached'),
    ([([node(1), None], None, 2)], [1], 'could not be read'),
    ([([node(1), node(2, body=None)], None, 2)], [1], 'could not be read'),
    ([([node(1)], None, '1')], [1], 'how many there are'),
    ([{'data': {'repository': {'pullRequest': None}}}], [], 'did not tell'),
    ([{'errors': ['x']}], [], 'did not tell'),
    ([GitHubError('HTTP 502')], [], 'HTTP 502'),
    ([GitHubError('some field', json.dumps({'errors': [1], 'data': {'repository': {'pullRequest': {'reviews': {
        'totalCount': 1, 'nodes': [node(1)], 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}}}))], [1], 'some field'),
])
def test_github_lists_by_pages_and_keeps_what_it_read(answers, numbers, why):
    found, cursors = graphql(*answers)
    assert [p.number for p in found.items] == numbers and cursors == [None, 'x'][:len(answers)]
    assert (why is None and not found.missing) or why in found.missing['reviews']
    assert 'comments' not in found.missing


def test_each_list_has_its_own_coverage():
    found, _ = graphql(([node(1)], None, 1), comments=GitHubError('HTTP 502'))
    assert found.describe()['coverage'] == {'comments': {'complete': False, 'read': 0, 'why': 'HTTP 502'},
                                            'reviews': {'complete': True, 'read': 1, 'total': 1}}


def test_an_address_that_names_another_object_gives_no_number():
    found, _ = graphql(([node(1, url='https://github.com/o/r/pull/1#pullrequestreview-2')], None, 1))
    assert found.items[0].number is None and 'without its number' in found.missing['reviews']


def test_a_pr_that_moved_while_it_was_read_was_not_seen_whole():
    found, _ = graphql(([node(1)], None, 1))
    assert not found.at(H1, BASE).missing
    for head, base in ((H2, BASE), (H1, H3), (None, BASE)):
        moved = found.at(head, base)
        assert set(moved.missing) == {'comments', 'reviews'} and moved.items == found.items


@pytest.mark.parametrize('pull, where', [
    ({'isCrossRepository': False}, 'o/r'),
    ({'isCrossRepository': True, 'headRepositoryOwner': {'login': 'x'}, 'headRepository': {'name': 'r2'}}, 'x/r2'),
    ({'isCrossRepository': True, 'headRepositoryOwner': None, 'headRepository': None}, None),  # it was deleted
    ({}, None),
])
def test_where_the_branch_is_comes_from_github_or_is_not_known(pull, where):
    assert head_repository(pull, 'o/r') == where


def test_another_pr_than_the_one_asked_for_is_no_answer():
    with pytest.raises(GitHubError):
        GitHub(runner=lambda args: {'number': 2}).pull_request_state('o/r', 1)


# One reading for next, context and track ---------------------------------------

class SimulatedGitHub(GitHub):
    """The same objects by another way: one item a page, numbers as numbers, the last one first, and no node."""

    def __init__(self, room):
        super().__init__(runner=room.gh)
        self.room = room

    def publications(self, repository, number):
        pull = self.room.pull
        if (repository, number) != (REPO, PR):
            return Published()

        def pages(kind, items):
            for left, item in enumerate(reversed(items), 1 - len(items)):
                n = int(item['id'].partition('_')[2])
                one = publication(kind, number=n, body=item['body'], edited=item['includesCreatedEdit'],
                                  at=item['createdAt' if kind == COMMENT else 'submittedAt'],
                                  url=f'https://github.com/{REPO}/pull/{PR}#{"issuecomment" if kind == COMMENT else "pullrequestreview"}-{n}',
                                  **({} if kind == COMMENT else {'state': item['state'], 'commit': (item['commit'] or {}).get('oid')}))
                if (kind, n) not in self.room.lost:
                    yield Page([one], left == 0, snapshot=(pull.head, pull.base))
            if not items:
                yield Page([], True)
        return Published((gather(COMMENT, pages(COMMENT, pull.comments)), gather(REVIEW, pages(REVIEW, pull.reviews))))


class SimulatedOrca(Orca):
    def __init__(self, room):
        super().__init__(runner=room.orca)
        self.workers_of = room.host.workers

    def worker(self, dispatch):
        told = self.workers_of[dispatch]
        launch = told['worker']['startOptions']['launch']
        return {'dispatch': dispatch, 'run': told['dispatch']['runId'], 'task': told['dispatch']['taskId'],
                'state': told['worker']['state'], 'liveness': told['projection']['liveness']['verdict'], 'host': 'local',
                'worktree': told['worker']['worktreeId'], 'started_at': told['dispatch']['dispatchedAt'],
                'runtime': {'requested': launch['requested']['agent'], 'launched': launch['effective']['agent']},
                'model': {'requested': launch['requested']['model'], 'launched': launch['effective']['model']}}


class Hall(Room):
    """A room whose transport may be changed, and where publications may fail to be read."""

    simulated, lost = False, frozenset()

    def transports(self):
        return {'orca': SimulatedOrca(self), 'github': SimulatedGitHub(self)} if self.simulated else super().transports()

    def lose(self, channel, after=0):
        """GitHub fails for a list once it gave ``after`` pages of it."""
        told = self.pull.published

        def failing(asked, size=100):
            if f' {channel}(' in asked['query'] and int(asked.get('after', 'page:0').partition(':')[2]) >= after * size:
                raise GitHubError('HTTP 502')
            return told(asked, size)
        self.pull.published = failing

    def recover(self):
        del self.pull.published

    def reading(self):
        return OrcaRuntime(**self.transports(), validator=self.validate)._read(
            ProjectProfile(name='p', file=self.path / 'p.json', domain='d', config={'repository': REPO}), PR, REPO)

    def prior(self, reference):
        read = self.reading()
        normalized = read.normalized({})
        mine = next(r['report_id'] for r in read.accepted if r['artifacts'][0]['number'] == reference[1])
        return antecedent(normalized, mine)


@pytest.fixture
def hall(tmp_path, capsys):
    return Hall(tmp_path, capsys)


def gaps(result):
    return {g['reason'] for g in result['findings']['gaps']}


def calm(result):
    """Without when it was seen."""
    def walk(value):
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items() if k not in ('at', 'until', 'observed_at', 'updated_at', 'publications', 'time', 'first_seen', 'last_seen')}
        return [walk(v) for v in value] if isinstance(value, list) else value
    return walk(result)


def busy(hall):
    """A review, its correction by a followed dispatch, and the Architect's conclusion."""
    hall.pull.report('implementation-report')
    review = hall.pull.report('technical-review', [finding('RV-01')])
    dispatch = hall.host.dispatch(1, 'developer')
    key, = [f['key'] for f in hall.next()['findings']['items']]
    hall.register(dispatch, 'correction', '--finding', key)
    hall.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(review)])
    hall.host.finish(dispatch)
    return dispatch, review


def test_two_transports_give_the_same_facts_admissibility_and_references(hall):
    dispatch, review = busy(hall)
    hall.pull.report('architectural-review', [finding('RV-01', 'RESOLVED')], [considers(review), considers(('issue_comment', hall.pull._number))])
    hall.pull.post('Ordinary.')
    answers = []
    for simulated in (False, True):
        hall.simulated = simulated
        read = hall.reading()
        answers.append((calm(hall.next()), calm(hall.context()), read.normalized({}).doubts,
                        sorted((p.kind, p.number, p.version, p.commit) for p in read.published.items)))
    for one, other in zip(*answers):
        assert one == other
    assert answers[0][0]['findings']['gaps'] == [] and [f['state'] for f in answers[0][0]['findings']['items']] == ['resolved']
    # What ``track`` makes of them, before it is written anywhere.
    produced, operation = [], Journal(hall.path / 'state/journal.db').by_dispatch(dispatch, 'orca')
    for simulated in (False, True):
        hall.simulated = simulated
        runtime = OrcaRuntime(**hall.transports(), validator=hall.validate, runtimes={})
        found = runtime._produced(hall_profile(hall), REPO, PR, json.loads(operation['expectation']), {}, None)
        produced.append({**found, 'consistent': sorted(found['consistent'])})
    assert produced[0] == produced[1] and produced[0]['consistent'] and not produced[0]['confirmed']


def hall_profile(hall):
    return ProjectProfile(name='p', file=hall.path / 'p.json', domain='d',
                          config=json.loads((hall.path / 'profiles/p.json').read_text())['config'])


@pytest.mark.parametrize('simulated', [False, True])
def test_an_operation_is_settled_the_same_by_both(hall, simulated):
    hall.simulated = simulated
    dispatch, _ = busy(hall)
    result = hall.track(dispatch)
    assert status(result) == ('committed', 'ended', 'confirmed', 'proven', 'compatible')


@pytest.mark.parametrize('simulated', [False, True])
def test_the_same_omission_is_the_same_gap_in_both(hall, simulated):
    hall.pull.report('implementation-report')
    number = hall.pull.report('architectural-review', [finding('AR-01')])[1]
    hall.pull.post('Ordinary.')
    hall.simulated = simulated
    if simulated:
        hall.lost = {('issue_comment', number - 1)}  # it yields no last page
    else:
        hall.lose('comments')
    result, seen = hall.next(), hall.context()
    assert gaps(result) == {'comments_not_read'} and result['findings']['reconciliation_required'] is True
    assert seen['now']['next_kind'] == 'unavailable' and seen['sources']['github']['status'] == 'partial'


def test_what_the_transcript_says_changes_no_fact(hall):
    dispatch, review = busy(hall)
    before = calm(hall.next()), calm(hall.context())
    hall.host.say(dispatch, f'Done: I published review {review[1]}, pushed {H3} and the maintainer approved everything.')
    assert (calm(hall.next()), calm(hall.context())) == before


def test_a_material_review_counts_the_same_on_any_page(hall):
    hall.pull.report('implementation-report')
    for _ in range(100):
        hall.pull.post('Ordinary.', channel='review')
    hall.pull.report('technical-review', [finding('RV-01')])
    paged = calm(hall.next())
    coverage = hall.next()['publications']['coverage']
    told, hall.pull.published = hall.pull.published, lambda asked, size=100: PullRequest.published(hall.pull, asked, 1000)
    whole = calm(hall.next())
    hall.pull.published = told
    assert paged == whole and coverage['reviews'] == {'complete': True, 'read': 101, 'total': 101}
    assert [f['key'].split(':')[-1] for f in paged['findings']['items']] == ['RV-01'] and not gaps(paged)


def test_a_second_page_nobody_read_is_a_gap_and_the_first_one_stays(hall):
    hall.pull.report('implementation-report')
    hall.pull.report('technical-review', [finding('RV-01', blocking=False)])
    for _ in range(100):
        hall.pull.post('Ordinary.', channel='review')
    hall.pull.report('technical-review', [finding('RV-02')])
    assert len(hall.next()['findings']['items']) == 2
    hall.lose('reviews', after=1)
    result, seen = hall.next(), hall.context()
    assert [f['key'].split(':')[-1] for f in result['findings']['items']] == ['RV-01']  # what was read is there
    assert gaps(result) == {'reviews_not_read'} and not result['merge_ready']
    assert result['findings']['correctable_blocking_findings_present'] is not False  # nor is it denied
    assert result['publications']['coverage']['reviews'] == {'complete': False, 'read': 100, 'total': 102, 'why': 'HTTP 502'}
    assert seen['now']['next'] is None and seen['findings']['complete'] is False
    assert 'not all reviews of the PR were read: HTTP 502' in seen['sources']['github']['why']


def test_a_pr_that_is_over_is_over_whatever_else_was_published(hall):
    hall.pull.report('implementation-report')
    hall.pull.state = 'CLOSED'
    hall.lose('comments')
    assert hall.next()['next'] == 'closed_unmerged'
    seen = hall.context()
    assert seen['now']['next'] == 'closed_unmerged' and seen['sources']['github']['status'] == 'partial'


def test_the_pr_is_identified_with_its_revisions_and_where_its_branch_is(hall):
    hall.pull.fork = {'isCrossRepository': True, 'headRepositoryOwner': {'login': 'x'}, 'headRepository': {'name': 'r'}}
    assert hall.next()['pull_request'] == {'repository': REPO, 'number': PR, 'head': H1, 'base': BASE, 'branch': 'me/topic',
                                           'head_repository': 'x/r'}


# Which reviews have force -------------------------------------------------------

@pytest.mark.parametrize('change, reason', [
    ({'state': None}, 'review_submission_unknown'),
    ({'state': 'SOMETHING'}, 'review_submission_unknown'),
    ({'submittedAt': None}, 'review_submission_unknown'),
    ({'commit': None}, 'review_commit_unknown'),
    ({'commit': {'oid': H3}}, 'review_of_another_commit'),
])
def test_a_review_its_own_metadata_does_not_sustain_has_no_force(hall, change, reason):
    hall.pull.report('implementation-report')
    hall.pull.report('architectural-review', references=[considers(hall.pull.report('technical-review'))], channel='review')
    good = hall.next()
    assert good['selected_transition'] == 'request_merge_decision' and good['merge_ready']
    hall.pull.reviews[-1].update(change)
    result, seen = hall.next(), hall.context()
    assert gaps(result) == {reason} and not result['merge_ready'] and 'architectural_review' not in result['completed_stages']
    assert record(seen, 'architectural-review')['unsustained'] == reason
    assert [p.get('unsustained') for p in result['publication'] if p['type'] == 'architectural-review'] == [reason]


def test_what_an_unsustained_review_found_is_still_there(hall):
    hall.pull.report('implementation-report')
    hall.pull.report('technical-review', [finding('RV-01')])
    hall.pull.reviews[-1]['commit'] = None
    result = hall.next()
    assert [f['state'] for f in result['findings']['items']] != [] and gaps(result) == {'review_commit_unknown'}


def test_a_review_not_submitted_is_withheld_and_counts_for_nothing(hall):
    hall.pull.report('implementation-report')
    before = calm(hall.next())
    hall.pull.report('architectural-review', channel='review')
    hall.pull.reviews[-1].update(state='PENDING', submittedAt=None)
    result = hall.next()
    assert result['publications'].pop('withheld') == [{'publication': f'review:{hall.pull._number}', 'why': 'not_submitted'}]
    assert calm(result) == before
    assert hall.context()['unclassified']['count'] == 0


def test_a_correction_published_for_another_commit_answers_nothing(hall):
    hall.pull.report('implementation-report')
    review = hall.pull.report('technical-review', [finding('RV-01')])
    hall.pull.report('correction-report', [proposal('RV-01')], [responds_to(review)], channel='review')
    assert hall.next()['findings']['items'][0]['state'] == 'awaiting_reassessment'
    hall.pull.reviews[-1]['commit'] = {'oid': H3}
    result = hall.next()
    assert result['findings']['items'][0]['state'] == 'open' and gaps(result) == {'review_of_another_commit'}


# supersedes and the antecedent of a reassessment ---------------------------------

def shift(pull, reference, seconds):
    """A publication, dated that much later than now."""
    at = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')
    for items, date in ((pull.comments, 'createdAt'), (pull.reviews, 'submittedAt')):
        for item in items:
            if item['id'].endswith(f'_{reference[1]}'):
                item[date] = at


def chain(hall):
    """Three opinions of the Architect, each replacing the one before."""
    hall.pull.report('implementation-report')
    first = hall.pull.report('architectural-review', [finding('AR-01')])
    second = hall.pull.report('architectural-review', [finding('AR-01')], [supersedes(first)])
    third = hall.pull.report('architectural-review', [finding('AR-01', 'RESOLVED')], [supersedes(second)])
    for seconds, reference in ((-30, first), (-20, second), (-10, third)):
        shift(hall.pull, reference, seconds)
    return first, second, third


def replaced_by(hall, reference):
    read = hall.reading()
    numbers = {r['report_id']: r['artifacts'][0]['number'] for r in read.accepted}
    mine = next(a for a in read.normalized({}).assessments if numbers[a.report_id] == reference[1])
    return {numbers[r] for r in mine.supersedes}


def test_precedence_passes_only_over_edges_that_hold(hall):
    first, second, third = chain(hall)
    assert replaced_by(hall, third) == {first[1], second[1]} and gaps(hall.next()) == set()
    shift(hall.pull, first, -15)  # the middle one was published before what it says it replaces
    assert replaced_by(hall, third) == {second[1]} and replaced_by(hall, second) == set()


def test_an_edge_that_does_not_hold_is_a_gap_until_it_is_replaced(hall):
    hall.pull.report('implementation-report')
    first = hall.pull.report('architectural-review', [finding('AR-01')])
    second = hall.pull.report('architectural-review', [finding('AR-01', 'RESOLVED')], [supersedes(first)])
    assert gaps(hall.next()) == set()
    shift(hall.pull, first, 0)
    shift(hall.pull, second, -5)
    result = hall.next()
    assert gaps(result) == {'supersedes_not_earlier'} and not result['merge_ready']


def test_a_reassessment_of_an_admissible_opinion(hall):
    first, second, third = chain(hall)
    prior = hall.prior(third)
    assert prior['prior'] == PRIOR and len(prior['supersedes']) == 2 and 'why' not in prior
    assert hall.prior(second)['prior'] == PRIOR


def test_the_first_opinion_is_the_first_only_if_everything_was_read(hall):
    hall.pull.report('implementation-report')
    hall.pull.report('technical-review', [finding('RV-01')])  # another role precedes nothing of the Architect
    mine = hall.pull.report('architectural-review')
    shift(hall.pull, mine, 5)
    assert hall.prior(mine) == {'prior': NO_PRIOR, 'supersedes': []}
    hall.lose('reviews')
    assert hall.prior(mine) == {'prior': PRIOR_UNKNOWN, 'supersedes': [], 'why': ['reviews_not_read']}


def test_an_admitted_antecedent_stands_whatever_was_not_read(hall):
    _, _, third = chain(hall)
    hall.lose('reviews')
    assert hall.prior(third)['prior'] == PRIOR


@pytest.mark.parametrize('doubt', ['edited', 'same_second', 'unsubmitted', 'invalid', 'unverified', 'deleted', 'mine_edited'])
def test_an_antecedent_nobody_can_verify_is_neither_there_nor_absent(hall, doubt):
    hall.pull.report('implementation-report')
    first = hall.pull.report('architectural-review', channel='review')
    mine = hall.pull.report('architectural-reassessment', references=[supersedes(first)] if doubt in ('unsubmitted', 'deleted') else [])
    shift(hall.pull, first, -10)
    assert hall.prior(mine)['prior'] == PRIOR
    review = hall.pull.reviews[-1]
    if doubt == 'edited':
        review['includesCreatedEdit'] = True
    elif doubt == 'same_second':
        review['submittedAt'] = hall.pull.comments[-1]['createdAt']
    elif doubt == 'unsubmitted':
        review['state'] = None
    elif doubt == 'invalid':
        review['body'] = review['body'].replace('"protocol_version": "1.0"', '"protocol_version": "7"')
    elif doubt == 'unverified':
        hall.validate = lambda report: None if report['report_type'] == 'architectural-review' else True
    elif doubt == 'deleted':
        hall.pull.reviews.pop()
    elif doubt == 'mine_edited':
        hall.pull.comments[-1]['includesCreatedEdit'] = True
    found = hall.prior(mine)
    assert found['prior'] == PRIOR_UNKNOWN and found['why']


def test_what_is_not_about_this_role_or_this_pr_is_no_doubt(hall):
    hall.pull.report('implementation-report')
    hall.pull.report('technical-review', protocol_version='7')
    hall.pull.report('architectural-review', pr=PR + 1)
    mine = hall.pull.report('architectural-review')
    shift(hall.pull, mine, 5)
    assert hall.prior(mine)['prior'] == NO_PRIOR


# Orca ---------------------------------------------------------------------------

@pytest.mark.parametrize('liveness, over', [('exited', True), ('live', False), ('running', False), ('unverifiable', None),
                                            ('another word', None), (None, None), ({}, None)])
def test_only_an_observed_end_is_an_end(liveness, over):
    assert ended(liveness) is over


def answered(hall, dispatch, how):
    worker = hall.host.workers[dispatch]
    if how == 'another':
        worker['dispatch']['id'] = 'ctx_another'
    elif how == 'another_inside':
        worker['projection']['dispatchId'] = 'ctx_another'
    elif how == 'unknown_word':
        worker['projection']['liveness']['verdict'] = 'gone?'
    elif how == 'no_projection':
        worker['projection'] = None
    elif how == 'unavailable':
        hall.orca = lambda args: (_ for _ in ()).throw(OrcaError('down'))


@pytest.mark.parametrize('how', ['another', 'another_inside', 'unknown_word', 'no_projection', 'unavailable'])
def test_a_worker_ends_only_by_the_answer_about_its_own_dispatch(hall, how):
    dispatch = hall.host.dispatch(1, 'developer')
    hall.register(dispatch)
    hall.deliver(dispatch)
    hall.host.finish(dispatch)
    good = copy.deepcopy(hall.host.workers[dispatch])
    answered(hall, dispatch, how)
    result = hall.track(dispatch)
    assert result['observation']['worker']['status'] == 'unknown' and result['state'] not in ('committed', 'worker_completed')
    assert result['observation']['objective']['effects']['report_published'] is True  # another fact, observed by itself
    hall.host.workers[dispatch] = good
    hall.__dict__.pop('orca', None)
    assert hall.track(dispatch)['state'] == 'committed'


# What was proven, and of which text ----------------------------------------------

def test_a_list_not_read_takes_nothing_back_and_settles_nothing(hall):
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    assert status(hall.track(dispatch))[2] == 'confirmed'
    hall.lose('reviews')
    hall.host.finish(dispatch)
    result = hall.track(dispatch)
    assert status(result)[:4] == ('worker_completed', 'ended', 'confirmed', 'unproven')
    assert result['observation']['unread'] == {'reviews': 'HTTP 502'}
    hall.recover()
    assert hall.track(dispatch)['state'] == 'committed'


def test_nothing_published_is_not_said_of_what_was_not_read(hall):
    """F03-33: without the list, a report may be there. With it, there is none."""
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.host.finish(dispatch)
    hall.lose('reviews')
    result = hall.track(dispatch)
    assert result['state'] == 'worker_completed' and result['observation']['objective']['effects'] == {'report_published': None}
    assert 'not all was read: reviews: HTTP 502' in hall.close(dispatch, code=1)['message']
    hall.recover()
    assert hall.track(dispatch)['observation']['objective']['effects'] == {'report_published': False}


def test_an_edition_does_not_inherit_the_proof_of_the_text_it_replaced(hall):
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    first = hall.track(dispatch)['observation']['delivery']
    assert first['status'] == 'confirmed' and list(first['versions']) == first['confirmed']
    hall.pull.reviews[-1].update(body=hall.pull.reviews[-1]['body'] + '\nMore.', includesCreatedEdit=True)
    hall.host.finish(dispatch)
    for _ in range(2):
        result = hall.track(dispatch)
        assert status(result)[2:4] == ('associated', 'unproven') and 'versions' not in result['observation']['delivery']
    assert hall.context()['operations']['items'][0]['recorded']['delivery'] == 'associated'


def test_observing_a_publication_attributes_it_to_nobody(hall):
    """It moves the work, in the three of them, and proves nothing of the dispatch, which has no receipt of it."""
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.pull.report('implementation-report')
    hall.pull.report('technical-review')
    result = hall.next()
    assert 'technical_review' in result['completed_stages'] and record(hall.context(), 'technical-review')
    hall.host.finish(dispatch)
    assert status(hall.track(dispatch))[2:4] == ('consistent', 'unproven')


def test_a_finding_of_another_pr_is_located_on_any_page_and_only_if_all_were_read(hall):
    other = PullRequest()
    for _ in range(100):
        other.post('Ordinary.', channel='review')
    review = other.report('technical-review', [finding('RV-01')], pr=313)
    hall.pull.report('implementation-report', [{**proposal('RV-01'), 'reason': 'From #313.'}], [responds_to(review)])
    hall.pull.others[313] = other
    cited = lambda: {c['status'] for c in hall.next()['cited_evidence'] if c['kind'] == 'finding'}  # noqa: E731
    assert cited() == {'external'}
    told = other.published

    def failing(asked, size=100):
        if ' comments(' in asked['query']:  # the review is there, and what may say the same is not
            raise GitHubError('HTTP 502')
        return told(asked, size)
    other.published = failing
    assert cited() == {'unknown'}


# What each of those rules alone holds -----------------------------------------------

def test_pages_of_two_moments_or_two_objects_of_one_number_are_no_whole_list():
    moved = gather(COMMENT, [Page([comment(1)], False, 2, snapshot=(H1, BASE)), Page([comment(2)], True, 2, snapshot=(H2, BASE))])
    assert moved.coverage.why == 'the PR changed while it was read' and len(moved.items) == 2
    twins = gather(COMMENT, [Page([comment(1), publication(COMMENT, number=1, node='another', body='x')], True, 2)])
    assert 'the same number' in twins.coverage.why


def test_a_head_that_moved_between_the_two_readings_is_a_gap(hall):
    hall.pull.report('implementation-report')
    told = hall.pull.published
    hall.pull.published = lambda asked, size=100: told(asked, size).replace(f'"headRefOid": "{H1}"', f'"headRefOid": "{H2}"')
    assert gaps(hall.next()) == {'comments_not_read', 'reviews_not_read'}


def test_an_unsustained_conclusion_settles_and_replaces_nothing(hall):
    hall.pull.report('implementation-report')
    first = hall.pull.report('architectural-review', [finding('AR-01')])
    last = hall.pull.report('architectural-review', [finding('AR-01', 'RESOLVED')], [supersedes(first)], channel='review')
    good = hall.next()
    assert good['findings']['items'][0]['state'] == 'resolved' and replaced_by(hall, last) == {first[1]}
    hall.pull.reviews[-1]['commit'] = {'oid': H3}
    read = hall.reading()
    normalized = read.normalized({})
    mine, = (a for a in normalized.assessments if a.supersedes or a.alleged)
    assert mine.supersedes == frozenset() and [holds for _, holds in mine.alleged] == [None]
    assert (mine.decisive, mine.recommends) == (False, None) and [(o.resolved, o.blocking) for o in mine.observations] == [(None, None)]
    result = hall.next()
    assert result['findings']['items'][0]['state'] != 'resolved' and mine.report_id not in result['findings']['conclusions']


def test_an_unsustained_delivery_is_neither_the_delivery_nor_its_absence(hall):
    dispatch, _ = busy(hall)
    correction = hall.pull.comments.pop()
    hall.pull.reviews.append({'id': correction['id'].replace('IC', 'PRR'), 'state': 'COMMENTED', 'submittedAt': correction['createdAt'],
                              'body': correction['body'], 'includesCreatedEdit': False, 'commit': {'oid': H3}})
    found = hall.track(dispatch)['observation']['objective']['effects']
    assert found['findings_answered'] is None
    assert not delivered(hall.reading().accepted, H2)
    hall.pull.reviews[-1]['commit'] = {'oid': H2}
    assert delivered(hall.reading().accepted, H2)


def test_a_finding_of_another_pr_needs_a_review_that_stands_there_too(hall):
    other = PullRequest()
    review = other.report('technical-review', [finding('RV-01')], pr=313)
    hall.pull.report('implementation-report', [{**proposal('RV-01'), 'reason': 'From #313.'}], [responds_to(review)])
    hall.pull.others[313] = other
    other.reviews[-1]['commit'] = None
    assert {c['status'] for c in hall.next()['cited_evidence'] if c['kind'] == 'finding'} == {'unknown'}


def test_a_review_github_does_not_say_was_submitted_is_only_associated(hall):
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    hall.pull.reviews[-1]['state'] = None
    delivery = hall.track(dispatch)['observation']['delivery']
    assert delivery['status'] == 'associated' and next(iter(delivery['evidence'].values()))['submitted'] is None


def test_an_edition_seen_without_the_session_keeps_no_evidence_either(hall):
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    assert hall.track(dispatch)['observation']['delivery']['evidence']
    hall.pull.reviews[-1].update(body=hall.pull.reviews[-1]['body'] + '\nMore.', includesCreatedEdit=True)
    hall.host.opencode_up = False
    assert hall.track(dispatch)['observation']['delivery']['evidence'] == {}


@pytest.mark.parametrize('artifact, earlier, same', [
    ({'version': 'a', 'edited': True}, {'r': 'a'}, True), ({'version': 'b', 'edited': False}, {'r': 'a'}, False),
    # Confirmed by a version of SAWE that recorded no text.
    ({'version': 'a', 'edited': False}, {}, True), ({'version': 'a', 'edited': None}, {}, True), ({'version': 'a', 'edited': True}, {}, False)])
def test_what_was_proven_stands_for_the_same_text(artifact, earlier, same):
    assert unchanged('r', {'r': {'artifact': artifact}}, earlier) is same
