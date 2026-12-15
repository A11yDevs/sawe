"""One worktree, one writer, whoever dispatched it and however it was named. Fixtures only: no worker is started."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from orca_fixtures import shown, workers_answer, worktree
from sawe import Action
from sawe.journal import Journal, JournalError, ResourceBusyError
from sawe.work_unit import ResourceRef
from sawe_orca.adapter import OrcaDomain, reconcile_operations, worktree_ref
from sawe_orca.orca import Orca, OrcaError
from acp_fixtures import PR, REPO
from test_managed import TREE, Desk
from test_reliability import GitHub, cfg, github_runner

KEY = 'wt2:local:1d1461dd'
SAME = worktree(KEY, path=TREE)  # the worktree of the fixtures of test_managed, as Orca shows it


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


class Sawe:
    """SAWE's own dispatch, with the same journal as the registered ones."""

    def __init__(self, path, worktrees=(SAME,), start=None):
        self.path, self.worktrees, self.started, self.start = path, list(worktrees), [], start

    @property
    def journal(self):
        return Journal(self.path)

    def _orca(self, args):
        if 'worker-start' in args:
            self.started.append(args)
            if self.start:
                self.start()
            return {'ok': True, 'result': {'dispatchId': f'd{len(self.started)}', 'taskId': 't'}}
        if 'worktree' in args:
            return shown(args, self.worktrees)
        return workers_answer(args)

    def dispatch(self, issue=7, name=KEY):
        config = cfg(issue=issue, worktree=f'identity:{name}')
        domain = OrcaDomain(config, self.journal, Orca(runner=self._orca), GitHub(runner=github_runner))
        return domain.execute(Action('dispatch_developer', f'demo/repo#{issue}', {'issue': issue}))


@pytest.fixture
def own(desk):
    return Sawe(desk.path / 'state/journal.db')


def conflict(journal, operation):
    return [json.loads(e['detail']) for e in journal.events(operation) if e['kind'] == 'resource_conflict']


def test_a_registered_operation_keeps_its_worktree_from_a_dispatch(desk, own):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    assert 'resource_conflict' not in record
    with pytest.raises(ResourceBusyError, match=record['operation_id']):
        own.dispatch()
    assert not own.started
    # Not until it is known to have stopped.
    desk.host.finish(dispatch)
    desk.track(dispatch)
    assert own.dispatch()['dispatchId'] == 'd1'


def test_who_is_registered_between_the_reservation_and_the_start_prevents_it(desk, own):
    """The last read before the attempt finds nobody; the registration comes right after it."""
    dispatch, registered, look = desk.host.dispatch(1, 'developer'), [], own._orca

    def orca(args):
        answer = look(args)
        if 'worktree' in args and not registered and own.journal.pending():  # it is already reserved
            registered.append(desk.register(dispatch))
        return answer
    own._orca = orca
    with pytest.raises(ResourceBusyError, match='resource busy'):
        own.dispatch()
    theirs, = registered
    mine, = theirs['resource_conflict']
    assert not own.started and own.journal.attempts(mine) == []
    assert own.journal.get(mine)['state'] == 'not_committed'  # known: it keeps nobody else out
    assert own.journal.contenders(theirs['operation_id']) == []
    with pytest.raises(ResourceBusyError):
        own.journal.reopen(mine, 'again')
    desk.host.finish(dispatch)
    desk.track(dispatch)
    own.journal.reopen(mine, 'the other one ended')


def test_next_tells_who_else_may_be_writing(desk, own):
    options = 'next', f'{REPO}#{PR}', '--profile', 'p'
    own.dispatch()  # some other work, in the same worktree
    other, = (r['operation_id'] for r in own.journal.pending())
    mine = desk.register(desk.host.dispatch(1, 'developer'))['operation_id']
    both = desk.run(*options, '--compact')
    assert both.pop('resource_conflicts') == desk.run(*options)['resource_conflicts'] == {mine: [other]}
    own.journal.mark(other, 'worker_completed')
    assert desk.run(*options)['resource_conflicts'] == {}
    assert desk.run(*options, '--compact') == both  # without a conflict, the field is not there, and nothing else moved


def test_a_dispatch_does_not_hide_who_was_registered_later(desk, own):
    own.dispatch()
    mine, = own.journal.pending()
    record = desk.register(desk.host.dispatch(1, 'developer'))
    assert record['created'] and record['resource_conflict'] == [mine['operation_id']]
    assert conflict(own.journal, record['operation_id']) == [{
        'resource': worktree_ref('local', TREE).key, 'operations': [mine['operation_id']]}]
    # The end of one of them frees nothing while the other may be running.
    own.journal.mark(mine['operation_id'], 'worker_completed')
    with pytest.raises(ResourceBusyError, match=record['operation_id']):
        own.dispatch(issue=8)
    assert len(own.started) == 1


def test_two_that_were_already_running_are_both_kept(desk, own):
    first = desk.register(desk.host.dispatch(1, 'developer'))
    second = desk.register(desk.host.dispatch(2, 'developer'))
    assert second['resource_conflict'] == [first['operation_id']]
    own.journal.mark(first['operation_id'], 'worker_completed')
    with pytest.raises(ResourceBusyError, match=second['operation_id']):
        own.dispatch()


def test_records_are_shown_with_the_selectors_they_were_made_with(desk, own):
    own.dispatch()
    record = desk.register(desk.host.dispatch(1, 'developer'))
    mine, theirs = (desk.run('operation', 'show', o) for o in ('d1', record['operation_id']))
    assert mine['resource'] == theirs['resource'] == f'orca/worktree/local:{TREE}'
    assert (mine['worktree'], theirs['worktree']) == (f'identity:{KEY}', f'id:repo::{TREE}')
    assert (mine['task'], theirs['task'], theirs['run_id']) == ('task_abc', 'task_000000000001', 'run_1')


@pytest.mark.parametrize('repeat', range(5))
def test_adoption_and_dispatch_compete_through_their_own_connections(desk, own, repeat):
    dispatch, barrier = desk.host.dispatch(1, 'developer'), Barrier(2)
    ref, journal = worktree_ref('local', TREE), own.journal

    def adopt():
        barrier.wait(timeout=5)
        return Journal(journal.path).adopt(operation_key='a', capability='c', target='t', dispatch_id=dispatch,
                                           expectation={}, resource=ref, executor='orca')[0]['operation_id']

    def start():
        barrier.wait(timeout=5)
        try:
            return own.dispatch()['dispatchId']
        except ResourceBusyError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        adopted, started = pool.submit(adopt), pool.submit(start)
        adopted, started = adopted.result(), started.result()
    # Either the dispatch was refused, or it was first and the adoption says so. Never both in silence.
    seen = conflict(journal, adopted)
    assert bool(started) == bool(own.started) and (seen or not started)
    if seen and not started:  # it had only reserved: the adoption saw that, and its start was refused
        (reserved,), = [c['operations'] for c in seen]
        assert journal.get(reserved)['state'] == 'not_committed' and journal.attempts(reserved) == []


def test_uncertainty_keeps_the_worktree_across_a_restart(desk):
    def lost():
        raise TimeoutError('no answer')
    own = Sawe(desk.path / 'state/journal.db', start=lost)
    with pytest.raises(TimeoutError):
        own.dispatch()
    own.start = None
    uncertain, = own.journal.pending()
    assert uncertain['state'] == 'uncertain'
    with pytest.raises(ResourceBusyError):
        own.dispatch(issue=8)
    assert desk.register(desk.host.dispatch(1, 'developer'))['resource_conflict'] == [uncertain['operation_id']]
    reconcile_operations(own.journal, Orca(runner=own._orca))  # nobody knows about it: nothing is concluded
    assert own.journal.get(uncertain['operation_id'])['state'] == 'uncertain'
    assert len(own.started) == 1


def test_different_worktrees_do_not_collide(desk, own):
    desk.register(desk.host.dispatch(1, 'developer'))
    desk.host.dispatch(2, 'developer', directory=TREE, host='ssh-1')
    assert 'resource_conflict' not in desk.register('ctx_000000000002')  # the same path of another host
    own.worktrees = [worktree(KEY, path=TREE + '0')]  # a similar path
    assert own.dispatch()['dispatchId'] == 'd1'
    assert worktree_ref('a:/b', '/c') != worktree_ref('a', '/b:/c')


def test_two_workspaces_in_one_directory_are_one_resource(desk, own):
    """Orca gives each an id, but the files are the same."""
    first = desk.register(desk.host.dispatch(1, 'developer', folder='::workspace:1'))
    assert desk.register(desk.host.dispatch(2, 'developer'))['resource_conflict'] == [first['operation_id']]
    own.worktrees = [worktree(KEY, path=TREE, id=f'repo::{TREE}::workspace:2')]
    with pytest.raises(ResourceBusyError):
        own.dispatch()


def test_a_reader_holds_nothing(desk, own):
    desk.register(desk.host.dispatch(1, 'reviewer'), 'technical_review')
    assert own.dispatch()['dispatchId'] == 'd1'


@pytest.mark.parametrize('found', [
    [worktree('wt2:local:another', path=TREE)],  # not found
    [{**SAME, 'hostId': None}], [{**SAME, 'path': None}], [{**SAME, 'id': None}],
    [{**SAME, 'id': 'repo::/w/another'}],  # its identifiers disagree
    [{**SAME, 'identity': {**SAME['identity'], 'executionHostId': 'ssh-1'}}]])
def test_a_worktree_that_cannot_be_identified_is_not_dispatched_to(own, found):
    own.worktrees = found
    with pytest.raises(JournalError, match='worktree not identified'):
        own.dispatch()
    assert not own.started and own.journal.summary() == {}


def test_another_worktree_than_asked_is_not_accepted():
    orca = Orca(runner=lambda args: {'ok': True, 'result': {'worktree': SAME}})
    assert orca.worktree(f'id:repo::{TREE}') == orca.worktree(f'identity:{KEY}') == {'host': 'local', 'directory': TREE}
    for selector in ('identity:wt2:local:other', 'id:repo::/w/other', KEY, f'path:{TREE}'):
        with pytest.raises(OrcaError, match='another worktree'):
            orca.worktree(selector)


def test_a_worktree_that_moved_after_the_reservation_is_not_used(own):
    answers = [SAME, worktree(KEY, path='/w/moved')]
    own._orca = lambda args, ask=own._orca: (
        {'ok': True, 'result': {'worktree': answers.pop(0)}} if 'worktree' in args and 'show' in args else ask(args))
    with pytest.raises(JournalError, match='no longer the reserved worktree'):
        own.dispatch()
    assert not own.started and own.journal.summary() == {'not_committed': 1}


def test_a_registered_writer_in_an_unknown_worktree_keeps_all_of_them(desk, own):
    """It may be in any of them: that no other record names the same one is not evidence."""
    dispatch = desk.host.dispatch(1, 'developer', host=None)
    record = desk.register(dispatch)
    assert desk.run('operation', 'show', dispatch)['resource'] == 'orca/worktree/'
    own.worktrees = [worktree(KEY, path='/w/elsewhere')]
    with pytest.raises(ResourceBusyError, match=record['operation_id']):
        own.dispatch()
    assert desk.register(desk.host.dispatch(2, 'developer'))['resource_conflict'] == [record['operation_id']]
    for number in (1, 2):
        own.journal.mark(f'{own.journal.by_dispatch(f"ctx_{number:012x}")["operation_id"]}', 'worker_completed')
    assert own.dispatch()['dispatchId'] == 'd1'


# --- the same protection, without any domain -------------------------------

def test_an_unknown_resource_only_affects_its_kind(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    unknown, a = ResourceRef('n', 'k', None), ResourceRef('n', 'k', 'a')
    with pytest.raises(JournalError, match='without knowing which'):
        journal.reserve(operation_key='0', capability='c', target='0', resource=unknown)
    held = journal.reserve(operation_key='1', capability='c', target='1', resource=a)[0]
    adopted = journal.adopt(operation_key='2', capability='c', target='2', dispatch_id='d', expectation={},
                            resource=unknown)[0]
    assert journal.contenders(adopted['operation_id']) == [held['operation_id']]
    assert journal.contenders(held['operation_id']) == [adopted['operation_id']]
    for n, ref in enumerate((ResourceRef('n', 'k2', 'a'), ResourceRef('n2', 'k', 'a'), ResourceRef('n/k', 'a', 'a'))):
        assert journal.reserve(operation_key=f'o{n}', capability='c', target=f'o{n}', resource=ref)[1]
    with pytest.raises(ValueError, match='known subject'):
        from sawe.work_unit import WorkUnit
        WorkUnit('d', 'u', unknown, 'g')


@pytest.mark.parametrize('identifier', ['a', None])
def test_an_attempt_asks_for_the_resource_again(tmp_path, identifier):
    journal, ref = Journal(tmp_path / 'j.db'), ResourceRef('n', 'k', 'a')
    mine = journal.reserve(operation_key='1', capability='c', target='1', resource=ref)[0]['operation_id']
    journal.adopt(operation_key='2', capability='c', target='2', dispatch_id='d', expectation={},
                  resource=ResourceRef('n', 'k', identifier))
    with pytest.raises(ResourceBusyError):
        journal.begin_attempt(mine)
    assert journal.attempts(mine) == [] and journal.get(mine)['attempt'] == 0
    free = journal.reserve(operation_key='3', capability='c', target='3', resource=ResourceRef('n', 'z', 'a'))[0]
    assert journal.begin_attempt(free['operation_id'])


def test_reopening_asks_for_the_resource_again(tmp_path):
    journal, ref = Journal(tmp_path / 'j.db'), ResourceRef('n', 'k', 'a')
    first = journal.reserve(operation_key='1', capability='c', target='1', resource=ref)[0]['operation_id']
    journal.mark(first, 'not_committed')
    journal.adopt(operation_key='2', capability='c', target='2', dispatch_id='d', expectation={}, resource=ref)
    with pytest.raises(ResourceBusyError):
        journal.reopen(first, 'again')
    assert journal.get(first)['state'] == 'not_committed'


def test_the_database_itself_refuses_two_reservations(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    journal.reserve(operation_key='1', capability='c', target='1', resource=ResourceRef('n', 'k', 'a'))
    with sqlite3.connect(journal.path) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("insert into operations(operation_id, operation_key, capability, target, resource, state,"
                   " created_at, updated_at) values ('x','x','c','t','n/k/a','submitted',1,1)")


@pytest.mark.parametrize('table, event', [('attempts', 'update'), ('operations', 'update'), ('events', 'insert')])
def test_a_receipt_is_kept_whole_or_not_at_all(tmp_path, table, event):
    """So no attempt has a receipt that its operation lacks, and nothing has to look for one."""
    journal = Journal(tmp_path / 'j.db')
    operation = journal.reserve(operation_key='k', capability='c', target='t')[0]['operation_id']
    attempt = journal.begin_attempt(operation)
    connect = journal._connect

    def failing():
        connection = connect()
        connection.execute(f"create temp trigger cut after {event} on main.{table} begin select raise(abort, 'cut'); end")
        return connection
    journal._connect = failing
    with pytest.raises(sqlite3.IntegrityError, match='cut'):
        journal.record_receipt(operation, attempt, {'dispatchId': 'd1'}, dispatch_id='d1')
    journal._connect = connect
    kept, = journal.attempts(operation)
    assert (kept['state'], kept['receipt']) == ('started', None)
    assert (journal.get(operation)['state'], journal.get(operation)['dispatch_id']) == ('intended', None)
