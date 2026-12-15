"""Which workers there are, when Orca lists them in pages (spec 0.2.1, section 4). Fixtures only."""
import json

import pytest

from orca_fixtures import listing, shown, worker, workers_answer
from sawe import Action
from sawe.journal import Journal, JournalError
from sawe_orca.adapter import OrcaDomain, reconcile_operations
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.runtime import OrcaRuntime
from test_reliability import GitHub, cfg, github_runner

MANY = [worker(f'd{n}') for n in range(250)]


def broken(number, change):
    """A page ``number`` that is not what it should be."""
    def page(current, answer):
        if current == number:
            change(answer)
        return answer
    return page


def failing(answer):
    answer.clear()
    answer.update(ok=False, error={'code': 'runtime_unavailable'})


DOUBTS = {
    'a later page fails': broken(3, failing),
    'a page repeats': broken(2, lambda a: a['result']['page'].update(nextCursor='100')),
    'it stops before the end': broken(2, lambda a: a['result']['page'].update(hasMore=False, nextCursor=None)),
    'more pages without a cursor': broken(2, lambda a: a['result']['page'].update(nextCursor=None)),
    'a cursor without more pages': broken(2, lambda a: a['result']['page'].update(hasMore=False)),
    'another total': broken(2, lambda a: a['result']['page'].update(total=999)),
    'no total': broken(2, lambda a: a['result'].pop('page')),
    'an entry not understood': broken(3, lambda a: a['result']['workers'][0].pop('workerState')),
    'a page that is short': broken(2, lambda a: a['result']['workers'].pop()),
    'the same worker with another state': broken(2, lambda a: a['result']['workers'].append(
        {**a['result']['workers'][0], 'workerState': 'ready'})),
}


def test_every_page_is_read():
    workers, calls = [*MANY, worker('old', 'ready', 'running'), worker('older', 'succeeded', 'unverifiable')], []
    inventory = Orca(runner=listing(workers, calls)).inventory()
    assert inventory.workers == workers and calls == ['worker-list'] * 3
    assert [w['dispatchId'] for w in inventory.active] == ['old', 'older']
    assert inventory.summary() == {'total': 252, 'active': 2, 'unverifiable': 1, 'pages': 3, 'complete': True}


def test_a_worker_listed_twice_is_one():
    twice = broken(2, lambda a: a['result']['workers'].insert(0, a['result']['workers'][0]))
    inventory = Orca(runner=listing(MANY, page=twice)).inventory()
    assert len(inventory.workers) == 250 and inventory.incomplete is None


@pytest.mark.parametrize('doubt', DOUBTS)
def test_a_doubt_is_never_an_absence(tmp_path, doubt):
    """There would be room for it, if nobody else were there."""
    running = [worker('seen', 'ready', 'running'), *MANY]
    answer = listing(running, page=DOUBTS[doubt])
    inventory = Orca(runner=answer).inventory()
    assert inventory.incomplete and inventory.summary()['detail'] == inventory.incomplete
    assert inventory.pages <= 3  # it does not go on asking
    assert [w['dispatchId'] for w in inventory.active][:1] == ['seen']  # what was read still proves who is there
    domain, started = dispatcher(tmp_path, answer)
    facts = domain.observe(Action('dispatch_developer', domain.target))
    assert facts['orca_available'] is True and facts['capacity_available'] is False
    with pytest.raises(JournalError, match='inventory incomplete'):
        domain.execute(Action('dispatch_developer', domain.target))
    assert not started and domain.journal.pending() == []


def dispatcher(path, answer, limit=8):
    started = []

    def run(args):
        if 'worker-start' in args:
            started.append(args)
            return {'ok': True, 'result': {'dispatchId': 'new', 'taskId': 't'}}
        return shown(args) if 'worktree' in args else answer(args)
    return OrcaDomain(cfg(), Journal(path / 'j.db'), Orca(runner=run), GitHub(runner=github_runner),
                      worker_limit=limit), started


def test_conflicting_entries_keep_the_one_that_may_be_running():
    page = broken(1, lambda a: a['result']['workers'].append({
        **a['result']['workers'][0], 'projection': {'liveness': {'verdict': 'running'}}}))
    with pytest.raises(OrcaError, match='twice'):  # not even the first page can be used
        Orca(runner=listing([worker('d')], page=page)).inventory()
    page = broken(2, lambda a: a['result']['workers'].append({
        'dispatchId': 'd0', 'taskId': 't', 'workerState': 'ready', 'projection': {'liveness': {'verdict': 'running'}}}))
    inventory = Orca(runner=listing(MANY, page=page)).inventory()
    assert 'twice' in inventory.incomplete and [w['dispatchId'] for w in inventory.active] == ['d0']


def test_reading_has_a_limit(monkeypatch):
    for name, value in (('PAGES', 2), ('SECONDS', -1)):
        with monkeypatch.context() as patched:
            patched.setattr(Orca, name, value)
            inventory = Orca(runner=listing(MANY)).inventory()
            assert 'were read' in inventory.incomplete and inventory.workers


def test_a_list_of_one_run_is_not_the_inventory(tmp_path):
    answer = listing([], scope='bound')
    with pytest.raises(OrcaError, match='one Run'):
        Orca(runner=answer).inventory()
    domain, _ = dispatcher(tmp_path, answer)
    assert domain.observe(Action('dispatch_developer', domain.target))['capacity_available'] is False


def test_a_worker_beyond_the_first_page_takes_its_slot(tmp_path):
    domain, started = dispatcher(tmp_path, listing([*MANY, worker('old', 'succeeded', 'unverifiable')]), limit=1)
    action = Action('dispatch_developer', domain.target)
    assert domain.observe(action)['capacity_available'] is False
    with pytest.raises(JournalError):
        domain.execute(action)
    assert not started


def test_the_inventory_is_read_again_before_the_start(tmp_path):
    """It was complete for the reservation, and is not any more."""
    reads = []

    def answer(args):
        if '--cursor' not in args:
            reads.append(args)
        return workers_answer(args, MANY, page=DOUBTS['a later page fails'] if len(reads) > 1 else lambda n, p: p)
    domain, started = dispatcher(tmp_path, answer)
    with pytest.raises(JournalError, match='capacity not proven'):
        domain.execute(Action('dispatch_developer', domain.target))
    assert not started and len(reads) == 2
    assert [r['state'] for r in domain.journal.pending()] in ([], ['not_committed'])


def test_what_is_known_is_asked_by_its_id(tmp_path):
    journal, calls = Journal(tmp_path / 'j.db'), []
    ids = {}
    for dispatch in ('d1', 'gone', 'd2'):
        ids[dispatch] = journal.adopt(operation_key=dispatch, capability='c', target=dispatch, dispatch_id=dispatch,
                                      expectation={}, executor='orca')[0]['operation_id']
    workers = [*MANY, worker('x')]
    workers[2] = worker('d2', 'succeeded', 'unverifiable')
    seen = {o['dispatch_id']: o for o in reconcile_operations(journal, Orca(runner=listing(workers, calls)))}
    assert calls == ['worker-show'] * 3
    assert seen['d1']['reconciled'] == 'worker_completed' and seen['gone']['orca'] == 'not_found'
    assert {d: journal.get(o)['state'] for d, o in ids.items()} == {
        'd1': 'worker_completed', 'gone': 'submitted', 'd2': 'submitted'}


def test_one_that_cannot_be_read_does_not_hide_the_others(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    for dispatch in ('d1', 'd2'):
        journal.adopt(operation_key=dispatch, capability='c', target=dispatch, dispatch_id=dispatch,
                      expectation={}, executor='orca')

    def answer(args):
        return {'ok': False, 'error': {'code': 'runtime_unavailable'}} if 'd1' in args else workers_answer(args, MANY)
    first, second = reconcile_operations(journal, Orca(runner=answer))
    assert first['orca'] == 'unavailable' and 'runtime_unavailable' in first['detail']
    assert journal.get(first['operation_id'])['state'] == 'submitted' and second['reconciled'] == 'worker_completed'


def test_diagnosis_tells_how_much_was_read(tmp_path):
    old = [worker(f'o{n}', 'succeeded', 'unverifiable') for n in range(30)]
    runtime = OrcaRuntime(orca=Orca(runner=listing([*old, *MANY, worker('now', 'ready', 'running')])),
                          github=GitHub(runner=github_runner))
    seen = runtime.status(Journal(tmp_path / 'j.db'))['workers']
    assert (seen['total'], seen['active'], seen['unverifiable'], seen['complete']) == (281, 31, 30, True)
    assert len(seen['items']) == 20 and seen['items'][0]['dispatchId'] == 'now'
    for doubt, ok in ((lambda n, p: p, True), (DOUBTS['a later page fails'], False)):
        runtime.orca = Orca(runner=listing(MANY, page=doubt))
        check = next(c for c in runtime.doctor(None) if c['check'] == 'orca-workers')
        assert check['ok'] is ok and check['pages'] and ('detail' in check) is not ok


def test_the_reason_orca_gives_is_kept(tmp_path):
    program = tmp_path / 'orca'
    envelope = json.dumps({'ok': False, 'error': {'code': 'dispatch_not_found', 'message': 'm'}})
    program.write_text(f"#!/bin/sh\necho '{envelope}'\necho 'error: dispatch_not_found' >&2\nexit 1\n")
    program.chmod(0o755)
    assert Orca(executable=str(program)).seen('d') is None
    program.write_text('#!/bin/sh\nexit 1\n')
    with pytest.raises(OrcaError) as failed:
        Orca(executable=str(program)).seen('d')
    assert failed.value.code is None
