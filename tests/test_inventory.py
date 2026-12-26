"""Which workers there are, when Orca lists them in pages (spec 0.2.1, section 4). Fixtures only."""
import json

import pytest

from orca_fixtures import ABSENT, full, listing, not_materialized, of_run, retained, row, shown, transferred, worker, workers_answer
from sawe import Action
from sawe.journal import Journal, JournalError
from sawe_orca.adapter import OrcaDomain, reconcile_operations
from sawe_orca.orca import _IDENTITY, Inventory, Orca, OrcaError, ended
from sawe_orca.review_transport import TransportRefused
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
        if args[2] in ('run-current', 'task-list'):  # since #116 the terminal is asked too: it is no reading of the inventory
            return of_run(args, tasks=[cfg()['task_id']])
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
    assert calls == ['worker-show'] * 6  # twice each, at the start and at the end of the window (S-1b2)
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


# Q03 of #60: a slot is freed only by a record that proves, by its structure alone, that it holds nothing ---------

def ids(workers):
    return [w['dispatchId'] for w in workers]


def test_Q1_a_dispatch_handed_on_holds_no_slot():
    inventory = Orca(runner=listing([transferred('t1'), worker('now', 'ready', 'running')])).inventory()
    assert all(tuple(w) == _IDENTITY for w in inventory.workers)  # what is listed is still only who it is
    assert ids(inventory.active) == ['now'] and inventory.non_occupying == {'t1': 'transferred'}
    assert inventory.summary() == {'total': 2, 'active': 1, 'unverifiable': 0, 'pages': 1, 'complete': True,
                                   'non_occupying': {'transferred': 1}}


NOT_TRANSFERRED = {
    'owned': {'resource': {'state': 'owned'}}, 'external': {'resource': {'state': 'external'}},
    'absent': {'resource': {'state': 'absent'}}, 'no resource': {'resource': ABSENT},
    'another reason': {'reason': 'host_unavailable'}, 'no reason': {'reason': None},
    'a terminal retained': {'terminal': 'retained'}, 'an empty terminal': {'terminal': ''},
    'no terminal key': {'terminal': ABSENT}, 'a terminal handle': {'handle': 'structworker_x'},
    'an empty handle': {'handle': ''}, 'no handle key': {'handle': ABSENT}, 'running': {'verdict': 'running'},
}


@pytest.mark.parametrize('change', NOT_TRANSFERRED)
def test_Q2_handed_on_without_all_of_its_proof_holds_its_slot(change):
    inventory = Orca(runner=listing([transferred('t1', **NOT_TRANSFERRED[change])])).inventory()
    assert ids(inventory.active) == ['t1'] and inventory.non_occupying == {}
    assert 'non_occupying' not in inventory.summary()


@pytest.mark.parametrize('state', ['failed', 'cancelled', 'stopped'])
def test_Q3_a_dispatch_never_materialized_holds_no_slot(state):
    inventory = Orca(runner=listing([not_materialized('n1', state), worker('now', 'ready', 'running')])).inventory()
    assert ids(inventory.active) == ['now'] and inventory.non_occupying == {'n1': 'not_materialized'}
    assert inventory.summary()['non_occupying'] == {'not_materialized': 1}


NOT_ABSENT = {
    **{state: {'state': state} for state in ('ready', 'running', 'succeeded', 'queued')},
    'owned': {'resource': {'state': 'owned', 'reason': 'not_materialized'}},
    'another reason': {'resource': {'state': 'absent', 'reason': 'released'}},
    'no reason': {'resource': {'state': 'absent'}}, 'no resource': {'resource': ABSENT},
    'a terminal retained': {'terminal': 'retained'}, 'no terminal key': {'terminal': ABSENT},
    'a terminal handle': {'handle': 'term_x'}, 'no handle key': {'handle': ABSENT},
}


@pytest.mark.parametrize('change', NOT_ABSENT)
def test_Q4_never_materialized_without_all_of_its_proof_holds_its_slot(change):
    inventory = Orca(runner=listing([not_materialized('n1', **NOT_ABSENT[change])])).inventory()
    assert ids(inventory.active) == ['n1'] and inventory.non_occupying == {}
    assert 'non_occupying' not in inventory.summary()


def test_Q5_a_retained_terminal_and_free_text_never_free_a_slot():
    held = [retained('h1'), retained('h2', 'external'), retained('m1', reason='missing_status', handle='term_x'),
            # what the text says is never read: only the structure frees
            full('d1', reason='host_unavailable', resource={'state': 'owned'},
                 detail='No durable record backs structured session 00000000-0000-0000-0000-000000000000.')]
    inventory = Orca(runner=listing(held)).inventory()
    assert ids(inventory.active) == ['h1', 'h2', 'm1', 'd1'] and inventory.non_occupying == {}
    summary = inventory.summary()
    assert summary['unverifiable'] == 4 and 'non_occupying' not in summary


def test_Q6_what_was_counted_before_is_counted_and_q04_is_unchanged():
    legacy = [worker('old', 'succeeded', 'unverifiable'), worker('now', 'ready', 'running'), *MANY]
    inventory = Orca(runner=listing(legacy)).inventory()
    assert ids(inventory.active) == ['old', 'now'] and inventory.non_occupying == {}
    assert inventory.summary() == {'total': 252, 'active': 2, 'unverifiable': 1, 'pages': 3, 'complete': True}
    assert Inventory(legacy, 3, None).active == inventory.active  # built as before, it is read as before
    assert [ended(v) for v in ('exited', 'live', 'running', 'unverifiable')] == [True, False, False, None]
    shown_ = Orca(runner=listing([transferred('t1'), not_materialized('n1')]))
    assert shown_.seen('t1') == worker('t1', 'succeeded', 'unverifiable')  # worker-show says what it said
    assert shown_.seen('n1') == worker('n1', 'failed', 'unverifiable')


def test_Q7_an_incomplete_inventory_frees_nothing():
    freed = [transferred('t1'), not_materialized('n1')]
    inventory = Orca(runner=listing([*freed, *MANY], page=DOUBTS['a later page fails'])).inventory()
    assert inventory.incomplete and {'t1', 'n1'} <= set(ids(inventory.active))
    assert 'non_occupying' not in inventory.summary()
    with pytest.raises(OrcaError, match='one Run'):
        Orca(runner=listing(freed, scope='bound')).inventory()


HOLDING = {'owned': transferred('t1', resource={'state': 'owned'}, terminal='retained', handle='h'),
           'running': worker('t1', 'ready', 'running')}


@pytest.mark.parametrize('other', HOLDING)
@pytest.mark.parametrize('first', ['transferred', 'holding'])
def test_Q7_two_answers_of_one_dispatch_free_nothing(first, other):
    """In either order, the one that may hold a slot is kept, and the inventory is incomplete."""
    proof, holding = transferred('t1'), HOLDING[other]
    listed, later = (proof, holding) if first == 'transferred' else (holding, proof)
    inventory = Orca(runner=listing([listed, *MANY], page=broken(2, lambda a: a['result']['workers'].append(
        row(later))))).inventory()
    assert 'twice' in inventory.incomplete and 't1' in ids(inventory.active) and 't1' not in inventory.non_occupying
    assert 'non_occupying' not in inventory.summary()
    with pytest.raises(OrcaError, match='twice'):  # on the first page, not even it can be used
        Orca(runner=listing([listed], page=broken(1, lambda a: a['result']['workers'].append(row(later))))).inventory()


def test_Q7_the_same_proof_listed_twice_is_one():
    inventory = Orca(runner=listing([transferred('t1'), *MANY], page=broken(2, lambda a: a['result']['workers'].append(
        row(transferred('t1')))))).inventory()
    assert inventory.incomplete is None and inventory.non_occupying == {'t1': 'transferred'}


def test_doctor_tells_whether_a_publication_could_reach_github(tmp_path):
    """A-16 of 1.2.0 (#115): it opens the connection a publication would, closes it, and says what a failure means."""
    closed = []

    class Connection:
        def close(self):
            closed.append(1)

    def check(reach):
        runtime = OrcaRuntime(orca=Orca(runner=listing([])), github=GitHub(runner=github_runner), reach=reach)
        return next(c for c in runtime.doctor(None) if c['check'] == 'github-tls')

    def untrusted():
        raise TransportRefused('SSLCertVerificationError')
    assert check(Connection) == {'check': 'github-tls', 'ok': True} and closed == [1]
    told = check(untrusted)
    assert told['ok'] is False and 'not trusted by this Python' in told['detail']
    assert check(None)['detail'] == 'ConnectionRefusedError: no connection to 127.0.0.1:1'  # the default, as conftest has it


def test_Q8_status_and_doctor_tell_what_holds_no_slot(tmp_path):
    listed = [transferred('t1'), transferred('t2'), not_materialized('n1'), worker('now', 'ready', 'running'),
              worker('old', 'succeeded', 'unverifiable')]
    runtime = OrcaRuntime(orca=Orca(runner=listing(listed)), github=GitHub(runner=github_runner))
    seen = runtime.status(Journal(tmp_path / 'j.db'))['workers']
    assert seen['non_occupying'] == {'transferred': 2, 'not_materialized': 1}
    assert (seen['total'], seen['active'], seen['unverifiable']) == (5, 2, 1) and ids(seen['items']) == ['now', 'old']
    check = next(c for c in runtime.doctor(None) if c['check'] == 'orca-workers')
    assert check['ok'] is True and check['non_occupying'] == {'transferred': 2, 'not_materialized': 1}
    runtime.orca = Orca(runner=listing([*listed, *MANY], page=DOUBTS['a later page fails']))
    check = next(c for c in runtime.doctor(None) if c['check'] == 'orca-workers')
    assert check['ok'] is False and 'non_occupying' not in check and 'detail' in check
