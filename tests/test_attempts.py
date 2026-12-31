"""The protocol of an attempt, asked of the kernel alone: who reserves, who begins, and how what is not known ends.

It stays in ``sawe`` as a library for a domain of its own (D-CE-11 of 1.4.0): no command and no capability of the package calls it.
These oracles are the ones of the dispatch of 1.2.0 and 1.3.0 (B04, R124-06, R124-12, R124-14 and R124-15 of #114 to #124, and
S-1b3) that ask nothing of Orca. The order of the events is in ``test_kernel_orders.py``, and the model in ``test_kernel_steps.py``.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, wait

import pytest

from sawe import coordination, reconciliation
from sawe import journal as journal_module
from sawe.journal import Journal, JournalError, ResourceBusyError, StaleError
from sawe.work_unit import ResourceRef
from sawe_orca.adapter import worktree_ref

def raises(exc):
    def run(*_, **__):
        raise exc
    return run


TARGET, HOST, TREE = 'demo/repo#1', 'local', '/w/one'
RESOURCE = ResourceRef('orca', 'worktree', 'tree')
EXITS = {'refusal': {'recheck': lambda: ['no longer open']}, 'error': {'recheck': raises(KeyError)}, 'busy': {}}
WHY = "Orca refused it"
HUMAN = {"status": "covered", "id": "human-1"}


def test_B04_the_operation_and_its_attempt_end_together_or_not_at_all(tmp_path, monkeypatch):
    journal = Journal(tmp_path / 'j.db')
    op = journal.reserve(operation_key='k', capability='c', target='t', parameters={})[0]['operation_id']
    attempt = journal.begin_attempt(op)
    with monkeypatch.context() as patch:
        patch.setattr(Journal, '_event', lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            journal.record_not_started(op, attempt, 'x')
    assert (journal.get(op)['state'], journal.attempts(op)[-1]['state']) == ('intended', 'started')
    journal.record_not_started(op, attempt, 'x' * 600)
    assert (journal.get(op)['state'], journal.attempts(op)[-1]['state'], len(journal.get(op)['detail'])) == ('not_committed', 'not_committed', 500)
    with pytest.raises(JournalError, match='already finished'):
        journal.record_not_started(op, attempt, 'x')


def test_B04_only_the_exception_of_the_kernel_says_that_nothing_started(tmp_path):
    journal = Journal(tmp_path / 'j.db')

    def submit(key, error):
        def start(_):
            raise error
        with pytest.raises(type(error)):
            coordination.submit(journal, key=key, capability='c', target=key, parameters={}, recheck=list, start=start, identify=str)
        return journal.by_key(key)['state']
    assert submit('a', coordination.NotStarted('x')) == 'not_committed'
    assert submit('b', RuntimeError('NotStarted')) == submit('c', KeyboardInterrupt()) == 'uncertain'


def submits(journal, **change):
    asked = {'recheck': list, 'start': lambda _: {'id': 'x'}, 'identify': lambda r: r['id'], **change}
    return coordination.submit(journal, key='k', capability='c', target='t', parameters={}, **asked)


def test_R124_06_what_fails_before_the_start_is_closed_and_after_it_is_not(tmp_path, monkeypatch):
    for n, (error, change) in enumerate(((KeyboardInterrupt(), {'recheck': raises(KeyboardInterrupt())}),
                                         (JournalError('x'), {'precall': {'executor': 3}}))):
        journal = Journal(tmp_path / f'{n}.db')
        with pytest.raises(type(error)) as failed:
            submits(journal, **change)
        assert journal.by_key('k')['state'] == 'not_committed' and failed.value.not_committed == journal.by_key('k')['operation_id']
    journal = Journal(tmp_path / 'started.db')
    with pytest.raises(KeyError):
        submits(journal, start=raises(KeyError()))
    assert journal.by_key('k')['state'] == 'uncertain'
    journal = Journal(tmp_path / 'broken.db')  # and what could not even be recorded does not hide why
    monkeypatch.setattr(Journal, 'mark', raises(OSError('disk')))
    with pytest.raises(KeyError):
        submits(journal, recheck=raises(KeyError()))


def test_R124_06_an_attempt_that_somebody_else_began_is_not_closed(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    op = journal.reserve(operation_key='k', capability='c', target='t', parameters={})[0]['operation_id']
    journal.begin_attempt(op)
    with pytest.raises(JournalError, match='reconcile before'):
        coordination.attempt(journal, op, recheck=list, start=dict, identify=str)
    assert journal.get(op)['state'] == 'intended' and journal.attempts(op)[-1]['state'] == 'started'


def two(tmp_path):
    return Journal(tmp_path / 'j.db'), Journal(tmp_path / 'j.db')


def leaves(journal, monkeypatch, way, meanwhile=lambda: None):
    """``journal`` reserves, and leaves before its start in this ``way``; ``meanwhile`` happens right before it closes."""
    change, release = dict(EXITS[way]), journal.release
    monkeypatch.setattr(journal, 'release', lambda *args, **how: (meanwhile(), release(*args, **how))[1])
    if way == 'busy':
        monkeypatch.setattr(journal, 'begin_attempt', raises(ResourceBusyError('held')))
    with pytest.raises((JournalError, KeyError)) as failed:
        submits(journal, start=raises(AssertionError('it is not started')), resource=RESOURCE, **change)
    return failed.value


@pytest.mark.parametrize('way', EXITS)
def test_R124_12_an_attempt_that_begins_right_before_it_is_closed_keeps_everything(tmp_path, monkeypatch, way):
    journal, other = two(tmp_path)
    begun = []
    exc = leaves(journal, monkeypatch, way, lambda: begun.append(other.begin_attempt(other.by_key('k')['operation_id'])))
    op = other.by_key('k')['operation_id']
    assert not hasattr(exc, 'not_committed')
    assert (other.get(op)['state'], other.attempts(op)[-1]['state'], other.occupied_slots()) == ('intended', 'started', 1)
    with pytest.raises(ResourceBusyError):
        other.reserve(operation_key='k2', capability='c', target='t2', resource=RESOURCE)
    with pytest.raises(JournalError, match='reconcile before'):
        journal.__class__.begin_attempt(journal, op)
    other.record_receipt(op, begun[0], {'id': 'x'}, dispatch_id='x')
    assert (other.get(op)['state'], len(other.attempts(op))) == ('submitted', 1)


@pytest.mark.parametrize('way', EXITS)
def test_R124_12_nobody_begins_between_the_reading_and_the_closing(tmp_path, monkeypatch, way):
    """The other order: whoever comes as it is being closed waits, and finds it closed."""
    journal, other = two(tmp_path)
    begun, came = Journal._begun, []

    def reads(connection, op):
        found = begun(connection, op)
        if not came:
            came.append(pool.submit(other.begin_attempt, op))
            assert not wait(came, timeout=0.2).done
        return found
    with ThreadPoolExecutor(1) as pool:
        monkeypatch.setattr(journal, '_begun', reads)
        exc = leaves(journal, monkeypatch, way)
        with pytest.raises(JournalError, match='is not_committed'):
            came[0].result()
    op = exc.not_committed
    assert other.get(op)['state'] == 'not_committed' and other.attempts(op) == [] and other.occupied_slots() == 0


@pytest.mark.parametrize('way', EXITS)
def test_R124_12_it_is_closed_only_as_it_was_reserved(tmp_path, monkeypatch, way):
    journal, other = two(tmp_path)

    def reopened():  # somebody else tried it, nothing was started, and it was reopened for another
        op = other.by_key('k')['operation_id']
        other.record_not_started(op, other.begin_attempt(op), 'x')
        other.reopen(op, 'again')
    assert not hasattr(leaves(journal, monkeypatch, way, reopened), 'not_committed')
    assert other.by_key('k')['state'] == 'intended'
    (tmp_path / 'seen').mkdir()
    journal, other = two(tmp_path / 'seen')  # what is only observed meanwhile begins nothing: it is no orphan
    exc = leaves(journal, monkeypatch, way, lambda: other.record_observation(other.by_key('k')['operation_id'], {'at': 1}))
    assert exc.not_committed == other.by_key('k')['operation_id'] and other.by_key('k')['state'] == 'not_committed'


def test_R124_12_the_journal_itself_does_not_deny_an_attempt_that_began(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    op = journal.reserve(operation_key='k', capability='c', target='t')[0]['operation_id']
    attempt = journal.begin_attempt(op)
    with pytest.raises(JournalError, match='may have had its effect'):
        journal.mark(op, 'not_committed')
    with journal.transaction() as connection:  # as the race of before could leave it
        connection.execute("update operations set state='not_committed'")
    before = journal.get(op), journal.events(op)
    with pytest.raises(JournalError, match='is not_committed, and its attempt 1 is started: cannot reopen') as refused:
        journal.reopen(op, 'again')
    # C0-06: ``reconcile`` leaves an operation that ended as it is, so nobody is sent there.
    assert 'reconcile' not in str(refused.value) and 'No command settles this' in str(refused.value)
    row, = reconciliation.reconcile(journal, [journal.get(op)], lambda *_: [], unit_of=lambda _: None)
    assert (row['outcome'], row['written']) == ('not_active', False)
    assert journal.attempts(op) == [{'attempt_id': attempt, 'number': 1, 'state': 'started', 'receipt': None, 'detail': None}]
    assert (journal.get(op), journal.events(op)) == before


@pytest.mark.parametrize('proven', ['failed', 'not_committed'])
def test_R124_12_an_uncertain_attempt_that_is_reopened_ends_as_it_was_proven(tmp_path, proven):
    journal = Journal(tmp_path / 'j.db')
    op = journal.reserve(operation_key='k', capability='c', target='t')[0]['operation_id']
    journal.record_failure(op, journal.begin_attempt(op), 'x')
    with pytest.raises(JournalError, match='is uncertain: cannot reopen'):
        journal.reopen(op, 'again')
    journal.mark(op, proven)
    journal.reopen(op, 'again')
    assert journal.attempts(op)[-1]['state'] == proven and journal.begin_attempt(op)


def reopens(other, how):
    """Somebody else ends the reservation, without having started anything, and reopens it: the generation there is now."""
    op = other.by_key('k')['operation_id']
    if how == 'attempted':
        other.record_not_started(op, other.begin_attempt(op), 'x')
    else:
        other.mark(op, 'not_committed')
    return other.reopen(op, 'again')['generation']


def stays_of(other, generation, attempts):
    """Nothing of the reservation of the other was touched, and whoever has it starts once, with its receipt."""
    op = other.by_key('k')['operation_id']
    assert other.get(op)['state'] == 'intended' and other.generation(op) == generation
    assert [a['state'] for a in other.attempts(op)] == ['not_committed'] * attempts and other.events(op)[-1]['kind'] == 'reopened'
    started = []
    coordination.attempt(other, op, recheck=list, start=lambda a: started.append(a) or {'id': 'x'}, identify=lambda r: r['id'],
                         generation=generation)
    assert len(started) == 1 and other.get(op)['state'] == 'submitted' and other.attempts(op)[-1]['receipt']


@pytest.mark.parametrize('through', ['submit', 'attempt', 'attempt of the present one'])
@pytest.mark.parametrize('how', ['attempted', 'closed'])
def test_R124_15_nothing_starts_in_the_reservation_of_somebody_else(tmp_path, through, how):
    journal, other = two(tmp_path)
    now = []
    asked = {'recheck': lambda: now.append(reopens(other, how)) or [], 'start': raises(AssertionError('it is of another')),
             'identify': str}
    with pytest.raises(StaleError, match='nothing was started') as refused:
        if through == 'submit':
            submits(journal, **asked)
        else:
            row = journal.reserve(operation_key='k', capability='c', target='t')[0]
            coordination.attempt(journal, row['operation_id'], **asked,
                                 **({'generation': row['generation']} if through == 'attempt' else {}))
    assert not hasattr(refused.value, 'not_committed') and not hasattr(refused.value, 'uncertain')
    stays_of(other, now[0], how == 'attempted')


@pytest.mark.parametrize('how', ['attempted', 'closed'])
def test_R124_15_submit_attempts_what_it_reserved_and_not_what_there_is_by_then(tmp_path, monkeypatch, how):
    """Reopened after the reservation, and before anything else of it was read."""
    journal, other = two(tmp_path)
    reserve, now = journal.reserve, []

    def reserved(**asked):
        made = reserve(**asked)
        now.append(reopens(other, how))
        return made
    monkeypatch.setattr(journal, 'reserve', reserved)
    with pytest.raises(StaleError):
        submits(journal, start=raises(AssertionError('it is of another')))
    stays_of(other, now[0], how == 'attempted')


def test_R124_15_the_generation_is_compared_where_the_attempt_is_recorded(tmp_path, monkeypatch):
    """Whoever reopens it as it is being compared waits: it is not between the comparison and the attempt."""
    journal, other = two(tmp_path)
    row = journal.reserve(operation_key='k', capability='c', target='t')[0]
    compare, came = Journal._generation, []

    def compares(connection, op):
        found = compare(connection, op)
        if not came:
            came.append(pool.submit(reopens, other, 'closed'))
            assert not wait(came, timeout=0.2).done
        return found
    with ThreadPoolExecutor(1) as pool:
        monkeypatch.setattr(journal, '_generation', compares)
        attempt = journal.begin_attempt(row['operation_id'], generation=row['generation'])
        with pytest.raises(JournalError, match='may have had its effect'):
            came[0].result()
    assert [(a['attempt_id'], a['state']) for a in other.attempts(row['operation_id'])] == [(attempt, 'started')]


def test_R124_15_what_is_only_observed_meanwhile_does_not_stop_it(tmp_path):
    journal, other = two(tmp_path)
    assert submits(journal, recheck=lambda: other.record_observation(other.by_key('k')['operation_id'], {'at': 1}) and []) == {'id': 'x'}
    assert other.by_key('k')['state'] == 'submitted'


def test_R124_14_of_any_other_failure_only_its_type_is_recorded(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    with pytest.raises(RuntimeError, match='MARKERONE'):
        submits(journal, start=raises(RuntimeError('token=MARKERONE')))
    assert journal.by_key('k')['detail'] == 'RuntimeError' and b'MARKERONE' not in (tmp_path / 'j.db').read_bytes()


def uncertain(journal, *, precall=True, task="task_1", known=(), key="k1", target=TARGET, directory=TREE):
    """A legacy dispatch_developer whose start timed out: uncertain, without a receipt."""
    row, _ = journal.reserve(operation_key=key, capability="dispatch_developer", target=target, executor="orca",
                             profile="p", resource=worktree_ref(HOST, directory),
                             expectation={"execution": {"task": task, "worktree": "identity:abc"}})
    op = row["operation_id"]
    told = {"executor": "orca", "dispatch_ids": list(known), "complete": True} if precall else None
    attempt = journal.begin_attempt(op, **({"precall": told} if told else {}))
    journal.record_failure(op, attempt, "TimeoutExpired: worker-start")
    return op


def test_s1b3_02_begin_attempt_records_the_precall_sorted_and_refuses_a_malformed_one(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = journal.reserve(operation_key="k", capability="c", target="t#1")[0]["operation_id"]
    for bad in ({"executor": "orca", "dispatch_ids": ["a", "a"], "complete": True},
                {"executor": "orca", "dispatch_ids": ["a"], "complete": False},
                {"executor": "orca", "dispatch_ids": [""], "complete": True}, {"dispatch_ids": []}):
        before = journal.events(op)
        with pytest.raises(JournalError):
            journal.begin_attempt(op, precall=bad)
        assert journal.events(op) == before and journal.attempts(op) == []
    attempt = journal.begin_attempt(op, precall={"executor": "orca", "dispatch_ids": ["d2", "d1"], "complete": True})
    detail = json.loads(journal.events(op)[-1]["detail"])
    assert detail == {"attempt_id": attempt, "number": 1,
                      "precall": {"executor": "orca", "dispatch_ids": ["d1", "d2"], "complete": True}}
    other = journal.reserve(operation_key="k2", capability="c", target="t#2")[0]["operation_id"]
    plain = journal.begin_attempt(other)
    assert json.loads(journal.events(other)[-1]["detail"]) == {"attempt_id": plain, "number": 1}  # as in main


def _recovered(journal, op, dispatch="d9", **change):
    attempt = journal.attempts(op)[-1]["attempt_id"]
    _, revision = journal.current(op)
    how = {"dispatch_id": dispatch, "evidence": {"row_c": "C10"}, "authority": {"id": "human-1"}, "revision": revision,
           **change}
    return journal.recover_receipt(op, change.pop("attempt_id", attempt), {"dispatchId": dispatch}, **how)


def test_s1b3_05_recover_receipt_refuses_and_writes_nothing(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    other = uncertain(journal, key="k2", target="demo/repo#2", directory="/w/two")
    journal.adopt(operation_key="r", capability="c", target="demo/repo#3", dispatch_id="taken", expectation={},
                  executor="orca")
    before = (journal.get(op), journal.attempts(op), journal.events(op))
    with pytest.raises(JournalError, match="already bound"):
        _recovered(journal, op, "taken")
    with pytest.raises(StaleError):
        _recovered(journal, op, revision=0)
    with pytest.raises(JournalError, match="not the current attempt"):
        journal.recover_receipt(op, journal.attempts(other)[-1]["attempt_id"], {}, dispatch_id="d9", evidence={},
                                authority={}, revision=journal.current(op)[1])
    assert (journal.get(op), journal.attempts(op), journal.events(op)) == before
    submitted = journal.reserve(operation_key="s", capability="c", target="demo/repo#4", executor="orca")[0]["operation_id"]
    with pytest.raises(JournalError, match="not uncertain"):
        journal.recover_receipt(submitted, "at_x", {}, dispatch_id="d9", evidence={}, authority={},
                                revision=journal.current(submitted)[1])
    received = uncertain(journal, key="k5", target="demo/repo#5", directory="/w/five")
    journal.mark(received, "failed")  # an attempt with a receipt, then uncertain again, is no recovery
    journal.reopen(received, "again")
    attempt = journal.begin_attempt(received)
    journal.record_receipt(received, attempt, {"dispatchId": "dr"}, dispatch_id="dr")
    journal.mark(received, "uncertain")
    with pytest.raises(JournalError, match="with a receipt"):
        _recovered(journal, received, "d8")


def test_s1b3_06_mark_still_cannot_take_uncertain_to_submitted(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    with pytest.raises(JournalError, match="invalid transition"):
        journal.mark(op, "submitted")
    assert journal_module._TRANSITIONS["uncertain"] == {"committed", "failed", "not_committed", "abandoned",
                                                        "worker_completed"}


def test_s1b3_05_07_recover_receipt_records_one_event_with_its_evidence(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = uncertain(journal)
    row = _recovered(journal, op, evidence={"row_c": "C10", "reason": "mine"})
    assert (row["state"], row["dispatch_id"], row["detail"]) == ("submitted", "d9", "receipt_recovered")
    assert journal.attempts(op)[-1]["state"] == "submitted" and row["resource"] == worktree_ref(HOST, TREE).key
    event = journal.events(op)[-1]
    assert event["kind"] == "receipt_recovered"
    assert set(json.loads(event["detail"])) == {"attempt_id", "dispatch_id", "evidence", "authority"}


@pytest.fixture
def journal(tmp_path):
    return Journal(tmp_path / "journal.db")


def states(journal, op):
    return journal.get(op)["state"], journal.attempts(op)[-1]["state"]


def test_only_the_last_attempt_uncertain_and_without_a_receipt_is_settled(journal):
    op = uncertain(journal)
    attempt, revision = journal.attempts(op)[-1]["attempt_id"], journal.current(op)[1]

    def settle(state="not_committed", attempt=attempt, op=op, **change):
        return journal.settle(op, attempt, state, **{"reason": WHY, "evidence": {}, "authority": HUMAN, "revision": revision, **change})
    for asked, why in (({"state": "failed"}, "not settled as"), ({"reason": " "}, "reason"), ({"authority": {}}, "authority"),
                       ({"attempt": "at_0"}, "not the current attempt"), ({"op": "op_0"}, "unknown operation")):
        with pytest.raises(JournalError, match=why):
            settle(**asked)
    with pytest.raises(StaleError):
        settle(revision=revision - 1)
    assert states(journal, op) == ("uncertain", "uncertain")
    settle()
    with pytest.raises(JournalError, match="is not_committed, not uncertain"):
        settle(revision=journal.current(op)[1])
    other = journal.reserve(operation_key="k2", capability="c", target="demo/repo#2", executor="orca")[0]["operation_id"]
    told = journal.begin_attempt(other)
    journal.record_receipt(other, told, {"dispatchId": "d1"}, dispatch_id="d1")
    journal.mark(other, "uncertain")
    with pytest.raises(JournalError, match="with a receipt"):
        settle(op=other, attempt=told, revision=journal.current(other)[1])
