"""Composition properties of the read boundary (F20-12 to F20-14), on the adapter and on ``gather``.

Each expectation is computed from the answer the test builds: integrity when a part that came is in
another form or names another PR, a gap when a part did not come in an answer with errors. The
outcome is compared by items, coverage and integrity, never by the wording of a diagnosis.
"""
import copy
import itertools
import json

import pytest

from acp_fixtures import BASE, H1
from sawe_dev.published import REVIEW, Page, gather
from sawe_orca.github import GitHub, GitHubError
from test_acquisition import node

REPOSITORY, NUMBER = 'o/r', 1
PULL = ('data', 'repository', 'pullRequest')
PARTS = {  # where each part is, and a value of another PR when there is one
    'data': (('data',), None), 'repository': (('data', 'repository'), None), 'pullRequest': (PULL, None),
    'reviews': ((*PULL, 'reviews'), None), 'nameWithOwner': (('data', 'repository', 'nameWithOwner'), 'other/repo'),
    'number': ((*PULL, 'number'), NUMBER + 1), 'headRefOid': ((*PULL, 'headRefOid'), None),
    'baseRefOid': ((*PULL, 'baseRefOid'), None)}
CHANGES = ('wrong_type', 'null', 'omitted', 'other')


def answer(nodes=(), errors=True):
    built = {'data': {'repository': {'nameWithOwner': REPOSITORY, 'pullRequest': {
        'number': NUMBER, 'headRefOid': H1, 'baseRefOid': BASE, 'reviews': {
            'totalCount': len(nodes), 'nodes': list(nodes), 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}}}
    return {**built, **({'errors': [{'message': 'Partial result'}]} if errors else {})}


def changed(built, part, change):
    path, other = PARTS[part]
    holder = built
    for key in path[:-1]:
        holder = holder.get(key) if isinstance(holder, dict) else None
    if not isinstance(holder, dict) or path[-1] not in holder:
        return built  # an ancestor is gone already
    if change == 'omitted':
        holder.pop(path[-1])
    else:
        holder[path[-1]] = {'wrong_type': [], 'null': None, 'other': other}[change]
    return built


def read(built, mode='json'):
    """The reviews of the PR, as the adapter makes them of ``built``; the comments are an empty, whole list."""
    raw = json.dumps(built)

    def run(args):
        if ' reviews(' not in args[-1]:
            return json.dumps({'data': {'repository': {'nameWithOwner': REPOSITORY, 'pullRequest': {
                'number': NUMBER, 'headRefOid': H1, 'baseRefOid': BASE, 'comments': {
                    'totalCount': 0, 'nodes': [], 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}}})
        if mode == 'cli_error':
            raise GitHubError('GraphQL partial result', output=raw)
        return raw
    published = GitHub(runner=run).publications(REPOSITORY, NUMBER).of(REPOSITORY, NUMBER)
    reviews = next(listed for listed in published.lists if listed.coverage.scope == 'reviews')
    return tuple(p.number for p in reviews.items), reviews.coverage.complete, reviews.coverage.integrity is not None


def material(part, change):
    """Whether this change is integrity: another form, or a name or number of another PR."""
    return change == 'wrong_type' or change == 'other' and PARTS[part][1] is not None


VARIANTS = [(part, change) for part in PARTS for change in CHANGES if change != 'other' or PARTS[part][1] is not None]


@pytest.mark.parametrize('part, change', VARIANTS)
def test_the_same_answer_is_classified_alike_returned_or_ended_with(part, change):
    built = changed(answer([node(1)]), part, change)
    returned, ended = read(copy.deepcopy(built)), read(copy.deepcopy(built), 'cli_error')
    assert returned == ended
    assert returned[2] is material(part, change), (part, change, returned)
    assert returned[1] is False  # an answer with errors is never whole
    if returned[2]:
        assert returned[0] == ()  # of what is in no form, or of another PR, nothing is lent


def independent(a, b):
    first, second = PARTS[a][0], PARTS[b][0]
    return first[:len(second)] != second and second[:len(first)] != first


@pytest.mark.parametrize('part, change, removed', [(*v, removed) for v in VARIANTS if material(*v)
                                                   for removed in PARTS if independent(v[0], removed)])
@pytest.mark.parametrize('errors', (True, False))
def test_a_contradiction_survives_the_loss_of_an_independent_field(part, change, removed, errors):
    built = changed(changed(answer([node(1)], errors=errors), part, change), removed, 'omitted')
    for mode in ('json', 'cli_error'):
        numbers, complete, integrity = read(copy.deepcopy(built), mode)
        assert integrity and not complete and numbers == (), (mode, numbers)


FOREIGN = {
    'other_pr': 'https://github.com/o/r/pull/2?notification_referrer_id=1#pullrequestreview-2',
    'other_repository': 'https://github.com/x/y/pull/1#pullrequestreview-2',
    'other_review': 'https://github.com/o/r/pull/1?x=1#pullrequestreview-9'}


@pytest.mark.parametrize('foreign', list(FOREIGN))
def test_the_items_of_a_page_are_judged_alike_in_any_order(foreign):
    items = [node(1), node(2, url=FOREIGN[foreign]), node(3)]
    seen = {read(answer(order, errors=False)) for order in itertools.permutations(items)}
    assert seen == {((1, 3), False, True)}


@pytest.mark.parametrize('url, kept', [
    ('https://github.com/O/R/pull/1?x=1#pullrequestreview-2', True),  # letter case and a query say nothing of which one
    ('https://github.com/o/r/pull/1/#pullrequestreview-2', True),
    (None, True), ('not a locator', True),  # one in no form recognized is no contradiction
    ('https://github.com/o/r/pull/1#pullrequestreview-2', True)])
def test_a_locator_that_agrees_or_is_not_recognized_keeps_the_review(url, kept):
    assert read(answer([node(2, url=url)], errors=False)) == ((2,), True, False)


@pytest.mark.parametrize('about', (None, ('other/repo', NUMBER), (REPOSITORY, NUMBER + 1)))
@pytest.mark.parametrize('integrity', (None, 'in no form'))
@pytest.mark.parametrize('items', ((), (None,), 'publications'))
def test_what_is_of_an_unknown_scope_is_dropped_and_what_is_wrong_with_it_is_kept(about, integrity, items):
    from sawe_dev.published import publication
    first = Page((publication(REVIEW, number=1, body='x'),), False, 2, None, (H1, BASE), (REPOSITORY, NUMBER))
    unknown = Page((publication(REVIEW, number=2, body='y'),) if items == 'publications' else items, True, 2, 'partial',
                   (H1, BASE), about, integrity)
    listed = gather(REVIEW, [first, unknown], (REPOSITORY, NUMBER))
    assert [p.number for p in listed.items] == [1]  # what the verified page told still counts
    assert not listed.coverage.complete
    # Another PR said explicitly is integrity by itself; one that does not say keeps what the page carried.
    assert (listed.coverage.integrity is not None) is (integrity is not None or about is not None)
