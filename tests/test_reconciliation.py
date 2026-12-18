"""F03, #23: what a reader judged on a record that changed since is not recorded; the one that changed it stands.

Each case interleaves two readers of one journal by a callback, at the write of the first: what is kept is compared
whole (the row, its events and the references of its unit), and not only the state given back.
"""
import json
from pathlib import Path

import pytest

from sawe.journal import Journal, StaleError
from sawe_orca.opencode import OpenCode
from sawe_orca.pi import Pi
from sawe_orca.runtime import OrcaRuntime
from test_acquisition import confirmed_review, hall, hall_profile  # noqa: F401  (hall is a fixture)
from test_acquisition_matrix import ends, kept
from test_documents import Library, again, demo, exported, library, needs_opa, outcome  # noqa: F401  (library is a fixture)
from test_managed import ISSUE, REPO, desk  # noqa: F401  (desk is a fixture)
from test_review_receipt import COMMITTED, press, told, written  # noqa: F401  (press is a fixture)


def references(journal, domain, unit):
    return [{k: v for k, v in r.items() if k != 'updated_at'} for r in journal.references(domain, unit)]


def reader(room, **runtimes):
    """Another process that tracks the same operation, with its own journal."""
    return Journal(room.path / 'state/journal.db'), OrcaRuntime(**room.transports(), validator=room.validate, runtimes=runtimes)


def another_writes(journal, operation_id, n):
    """Somebody else records of the operation: only that it was seen again, and how many times."""
    other = Journal(journal.path)
    record = other.get(operation_id)
    other.record_observation(operation_id, {**json.loads(record['observation'] or '{}'), 'seen_by_another': n})


# Software, without a contract -------------------------------------------------------------------------

def test_a_change_still_open_is_judged_again_on_what_there_is_now(hall):
    """Two observations short of an end: the stale one is dropped, and the next is of the record as it is."""
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    journal, runtime = reader(hall)
    write, seen = journal.record_observation, []

    def meanwhile(*args, **known):
        if not seen:
            hall.pull.report('technical-review')
            hall.host.publish(dispatch, hall.pull)
            assert hall.track(dispatch)['observation']['delivery']['status'] == 'confirmed'
        seen.append(known['revision'])
        return write(*args, **known)
    journal.record_observation = meanwhile
    result = runtime.track(journal, hall_profile(hall), journal.by_dispatch(dispatch, 'orca'))
    assert len(seen) == 2 and seen[0] < seen[1]  # the first was refused, the second judged again from the record
    record = journal.by_dispatch(dispatch, 'orca')
    assert result['state'] == record['state'] == 'submitted' and result['observation']['delivery']['status'] == 'confirmed'
    assert result['observation'] == json.loads(record['observation'])


def test_a_conflict_that_persists_is_told_and_leaves_the_newest_record(hall):
    dispatch = confirmed_review(hall)
    hall.host.finish(dispatch)
    journal, runtime = reader(hall)
    operation_id = journal.by_dispatch(dispatch, 'orca')['operation_id']
    write, times = journal.record_observation, []

    def always(*args, **known):
        times.append(1)
        another_writes(journal, operation_id, len(times))
        return write(*args, **known)
    journal.record_observation = always
    with pytest.raises(StaleError, match='changed while it was judged'):
        runtime.track(journal, hall_profile(hall), journal.by_dispatch(dispatch, 'orca'))
    record = kept(journal, operation_id)
    assert len(times) == 2 and record['state'] == 'submitted'  # once more, and no more; nothing of its own recorded
    assert json.loads(record['observation'])['seen_by_another'] == 2 and record['events'][-1][1] == 'observed'
    journal.record_observation = write
    assert hall.track(dispatch)['state'] == 'committed'  # whoever asks again settles it


def test_a_settled_operation_is_shown_as_kept_and_its_worker_is_not_asked(hall, monkeypatch):
    dispatch = confirmed_review(hall)
    assert ends(hall, dispatch)['state'] == 'committed'
    journal, runtime = reader(hall)
    operation_id = journal.by_dispatch(dispatch, 'orca')['operation_id']
    before = kept(journal, operation_id)
    monkeypatch.setattr(OrcaRuntime, 'worker', lambda *a, **k: pytest.fail('a settled operation does not ask its worker'))
    for _ in range(2):
        result = runtime.track(journal, hall_profile(hall), journal.by_dispatch(dispatch, 'orca'))
        assert result['observation'] == json.loads(before['observation']) and kept(journal, operation_id) == before


def test_a_conflict_on_one_operation_is_not_of_another(hall):
    first, second = confirmed_review(hall), hall.host.dispatch(2, 'reviewer')
    hall.register(second, 'technical_review')
    journal, runtime = reader(hall)
    other = journal.by_dispatch(second, 'orca')['operation_id']
    write, times = journal.record_observation, []

    def meanwhile(*args, **known):
        times.append(1)
        another_writes(journal, other, len(times))
        return write(*args, **known)
    journal.record_observation = meanwhile
    hall.host.finish(first)
    assert runtime.track(journal, hall_profile(hall), journal.by_dispatch(first, 'orca'))['state'] == 'committed'
    assert len(times) == 1  # recorded at once: what changed is of another operation


def issue_with_its_pr(desk):
    """An operation started from an issue, whose PR it opened and delivered: it is associated by ``track``."""
    dispatch = desk.host.dispatch(1, None, runtime='pi')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    desk.open_pull(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    desk.host.save_pi()
    journal = Journal(desk.path / 'state/journal.db')
    runtime = OrcaRuntime(**desk.transports(), validator=lambda report: True,
                          runtimes={'opencode': OpenCode(runner=desk.host.opencode), 'pi': Pi(desk.host.pi)})
    return dispatch, journal, runtime


def associations(journal, operation_id):
    return [e for e in kept(journal, operation_id)['events'] if e[1] == 'associated']


def test_its_own_association_does_not_make_its_judgement_stale(desk):
    dispatch, journal, runtime = issue_with_its_pr(desk)
    write, revisions = journal.record_observation, []

    def counted(*args, **known):
        revisions.append(known['revision'])
        return write(*args, **known)
    journal.record_observation = counted
    result = runtime.track(journal, hall_profile(desk), journal.by_dispatch(dispatch, 'orca'))
    operation_id = result['operation_id']
    assert result['state'] == 'committed' and result['observation']['association'] == 'created_by_operation'
    # It associated the PR, and judged again on what there was then: one write, and it was accepted.
    events = kept(journal, operation_id)['events']
    assert len(revisions) == 1 and len(associations(journal, operation_id)) == 1
    assert [e[1] for e in events if e[0] > revisions[0]] == ['observed', 'worker_completed', 'committed']
    assert next(e for e in events if e[1] == 'associated')[0] <= revisions[0]


def test_an_association_found_on_a_stale_record_is_not_recorded(desk):
    dispatch, journal, runtime = issue_with_its_pr(desk)
    refer, settled = journal.refer, []

    def meanwhile(*args, **known):
        if not settled:
            assert desk.track(dispatch)['state'] == 'committed'
            settled.append(kept(journal, journal.by_dispatch(dispatch, 'orca')['operation_id']))
            settled.append(journal.references('software', f'{REPO}#{ISSUE}'))
        return refer(*args, **known)
    journal.refer = meanwhile
    result = runtime.track(journal, hall_profile(desk), journal.by_dispatch(dispatch, 'orca'))
    operation_id = settled[0]['operation_id']
    assert kept(journal, operation_id) == settled[0] and len(associations(journal, operation_id)) == 1
    assert journal.references('software', f'{REPO}#{ISSUE}') == settled[1]
    assert result['state'] == 'committed' and result['observation'] == json.loads(settled[0]['observation'])


# Documents ----------------------------------------------------------------------------------------------

@needs_opa
def test_stale_document_track_preserves_the_terminal_observation(library, monkeypatch):
    operation, artifact, log = exported(library)
    final_log = log.read_text()
    log.write_text(json.dumps({**json.loads(final_log), 'outcome': None}))
    journal = library.journal
    original = journal.record_observation
    settled = []

    def meanwhile(*args, **kwargs):
        if not settled:
            log.write_text(final_log)
            settled.append(again(library, operation))
            assert outcome(settled[0]) == ('committed', 'proven')
            settled.append((kept(journal, operation), references(journal, demo.DOMAIN, 'report')))
        return original(*args, **kwargs)

    monkeypatch.setattr(journal, 'record_observation', meanwhile)
    result = library.host.track(journal, library.profile, journal.get(operation))
    record = library.journal.get(operation)
    assert record['state'] == 'committed'
    assert json.loads(record['observation']) == settled[0]['observation'] == result['observation']
    # The stale reading added nothing: no event, and the reference of the export is the one the other accepted.
    assert (kept(journal, operation), references(journal, demo.DOMAIN, 'report')) == settled[1]
    produced = [r for r in settled[1][1] if r['basis'] == 'produced' and r['ref'].kind == 'export']
    assert [(r['ref'].identifier, r['source']) for r in produced] == [(demo._revision(artifact), operation)]
    evidence, = result['observation']['evaluation']['evidence'].values()
    assert evidence['sha256'] == demo._revision(artifact)


@needs_opa
def test_what_it_produced_is_kept_with_its_observation_in_one_commit(library):
    operation, _, _ = exported(library)
    journal = library.journal
    before = len(kept(journal, operation)['events'])
    assert outcome(again(library, operation)) == ('committed', 'proven')
    kinds = [e[1] for e in kept(journal, operation)['events'][before:]]
    assert kinds == ['associated', 'observed', 'worker_completed', 'committed']


@needs_opa
def test_a_receipt_recovered_on_a_stale_record_is_not_recorded(library, monkeypatch):
    """Cut off before its receipt: two readers find it in the log, and only the first records it."""
    operation, _, _ = exported(library)
    with library.journal.transaction() as db:
        db.execute("UPDATE operations SET state = 'intended', receipt = NULL, dispatch_id = NULL WHERE operation_id = ?", (operation,))
        db.execute("UPDATE attempts SET state = 'started' WHERE operation_id = ?", (operation,))
    journal = library.journal
    record_receipt, settled = journal.record_receipt, []

    def meanwhile(*args, **known):
        if not settled:
            assert outcome(again(library, operation)) == ('committed', 'proven')
            settled.append(kept(journal, operation))
        return record_receipt(*args, **known)
    monkeypatch.setattr(journal, 'record_receipt', meanwhile)
    result = library.host.track(journal, library.profile, journal.get(operation))
    assert outcome(result) == ('committed', 'proven') and kept(journal, operation) == settled[0]
    assert [e[1] for e in settled[0]['events']].count('submitted') == 2  # the first receipt, and the one recovered once


@needs_opa
def test_a_reading_of_the_attempt_before_does_not_touch_the_next(tmp_path, capsys, monkeypatch):
    def fails(folder, producer):
        raise OSError('disk')
    library = Library(tmp_path, capsys, export_document=fails)
    library.ready()
    options = library.authorize()
    library.do('export_document', code=1, options=options)
    record, = library.journal.pending()
    operation = record['operation_id']
    started, = library.journal.attempts(operation)
    first = library.document / 'executions' / f"{started['attempt_id']}.json"
    failed = first.read_text()
    first.write_text(json.dumps({**json.loads(failed), 'outcome': None}))  # still running, as the first reader sees it
    journal = library.journal
    write, settled = journal.record_observation, []

    def meanwhile(*args, **known):
        if not settled:
            first.write_text(failed)
            assert again(library, operation)['state'] == 'failed'
            library.tools['export_document'] = demo.export
            library.host.retry(Journal(journal.path), library.profile, operation, 'again', json.loads(Path(options[1]).read_text()))
            settled.append(kept(journal, operation))
        return write(*args, **known)
    monkeypatch.setattr(journal, 'record_observation', meanwhile)
    result = library.host.track(journal, library.profile, journal.get(operation))
    attempts = journal.attempts(operation)
    assert len(attempts) == 2 and attempts[-1]['attempt_id'] != started['attempt_id']
    # Judged again, on the attempt there is now: what proves it is of the second, and nothing of the first was written.
    assert outcome(result) == ('committed', 'proven')
    assert json.loads(journal.get(operation)['receipt'])['execution'] == attempts[-1]['attempt_id']
    assert kept(journal, operation)['events'][:len(settled[0]['events'])] == settled[0]['events']
    produced = [r for r in references(journal, demo.DOMAIN, 'report') if r['basis'] == 'produced' and r['ref'].kind == 'export']
    assert [r['source'] for r in produced] == [operation] and len(produced) == 1


@needs_opa
def test_a_settled_export_is_shown_as_kept_and_its_log_is_not_read(library, monkeypatch):
    operation, _, _ = exported(library)
    assert outcome(again(library, operation)) == ('committed', 'proven')
    journal = library.journal
    before = (kept(journal, operation), references(journal, demo.DOMAIN, 'report'))
    monkeypatch.setattr(demo, '_artifact', lambda *a, **k: pytest.fail('a settled operation does not read its log'))
    for _ in range(2):
        result = library.host.track(journal, library.profile, journal.get(operation))
        assert result['observation'] == json.loads(before[0]['observation'])
        assert (kept(journal, operation), references(journal, demo.DOMAIN, 'report')) == before


@needs_opa
def test_a_document_conflict_that_persists_is_told(library, monkeypatch):
    operation, _, _ = exported(library)
    journal = library.journal
    write, times = journal.record_observation, []

    def always(*args, **known):
        times.append(1)
        another_writes(journal, operation, len(times))
        return write(*args, **known)
    monkeypatch.setattr(journal, 'record_observation', always)
    with pytest.raises(StaleError):
        library.host.track(journal, library.profile, journal.get(operation))
    record = kept(journal, operation)
    assert len(times) == 2 and record['state'] == 'submitted' and json.loads(record['observation'])['seen_by_another'] == 2
    assert not [r for r in references(journal, demo.DOMAIN, 'report') if r['basis'] == 'produced' and r['ref'].kind == 'export']
    monkeypatch.undo()
    assert outcome(again(library, operation)) == ('committed', 'proven')


# Technical review by its contract ---------------------------------------------------------------------

def test_by_contract_a_conflict_that_persists_is_told_and_publishes_nothing_more(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.host.finish(dispatch)
    journal, runtime = reader(press)
    operation_id = journal.by_dispatch(dispatch, 'orca')['operation_id']
    write, times = journal.record_observation, []

    def always(*args, **known):
        times.append(1)
        another_writes(journal, operation_id, len(times))
        return write(*args, **known)
    journal.record_observation = always
    with pytest.raises(StaleError):
        runtime.track(journal, hall_profile(press), journal.by_dispatch(dispatch, 'orca'))
    assert len(times) == 2 and journal.get(operation_id)['state'] == 'submitted'
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1 and len(journal.calls(operation_id)) == 1


@needs_opa
def test_a_receipt_recovered_for_one_attempt_does_not_hold_back_that_of_the_next(library, monkeypatch):
    """A recovers the receipt of the first attempt; meanwhile it fails, a second one runs and is cut off before its own."""
    operation, artifact, log = exported(library)
    first = log.stem
    log.write_text(json.dumps({'execution': first, 'outcome': 'failed'}))  # it ended, and made nothing
    artifact.unlink()
    with library.journal.transaction() as db:
        db.execute("UPDATE operations SET state = 'intended', receipt = NULL, dispatch_id = NULL WHERE operation_id = ?", (operation,))
        db.execute("UPDATE attempts SET state = 'started' WHERE operation_id = ?", (operation,))
    journal = library.journal
    record_receipt, run, seen, ran = journal.record_receipt, demo.DocumentsHost._run, {}, []
    observed = journal.record_observation

    def meanwhile(*args, **known):
        recorded = record_receipt(*args, **known)
        if not seen:
            seen['first'] = args[1]
            assert again(library, operation)['state'] == 'failed'  # another reader settles the first attempt
            other = Journal(journal.path)
            other.reopen(operation, 'again')  # an explicit repetition, cut off before its receipt
            seen['second'] = other.begin_attempt(operation)
            run(library.host, 'export_document', library.document, seen['second'])
            seen['before'] = kept(journal, operation)
        return recorded

    def watched(*args, **known):
        seen.setdefault('observed', []).append((journal.get(operation)['state'], args[1]['objective']['status']))
        return observed(*args, **known)
    monkeypatch.setattr(journal, 'record_receipt', meanwhile)
    monkeypatch.setattr(journal, 'record_observation', watched)
    monkeypatch.setattr(demo.DocumentsHost, '_run', lambda *a, **k: ran.append(a) or pytest.fail('track runs nothing'))
    result = library.host.track(journal, library.profile, journal.get(operation))
    attempts = journal.attempts(operation)
    assert seen['first'] == first and [a['attempt_id'] for a in attempts] == [first, seen['second']]
    # The second attempt is recovered from its own log and judged on its own export.
    assert outcome(result) == ('committed', 'proven') and result['observation']['worker']['status'] == 'ended'
    assert json.loads(journal.get(operation)['receipt'])['execution'] == seen['second'] and attempts[-1]['state'] != 'started'
    evidence, = result['observation']['evaluation']['evidence'].values()
    assert evidence['sha256'] == demo._revision(artifact) and json.loads(artifact.read_text())['producer'] == seen['second']
    after = kept(journal, operation)['events'][len(seen['before']['events']):]
    assert [e[1] for e in after] == ['submitted', 'associated', 'observed', 'worker_completed', 'committed']
    assert json.loads(after[0][2])['attempt_id'] == seen['second']  # one recovery for each attempt
    assert seen['observed'] == [('submitted', 'proven')]  # one observation, and none judged while it was intended
    produced = [r for r in references(journal, demo.DOMAIN, 'report') if r['basis'] == 'produced' and r['ref'].kind == 'export']
    assert [(r['ref'].identifier, r['source']) for r in produced] == [(demo._revision(artifact), operation)] and not ran


@needs_opa
def test_attempts_that_keep_changing_under_the_recovery_are_told(library, monkeypatch):
    """The same, and again while it reads once more: it gives up its preparation each time, and records no observation."""
    operation, artifact, log = exported(library)
    log.write_text(json.dumps({'execution': log.stem, 'outcome': 'failed'}))
    artifact.unlink()
    with library.journal.transaction() as db:
        db.execute("UPDATE operations SET state = 'intended', receipt = NULL, dispatch_id = NULL WHERE operation_id = ?", (operation,))
        db.execute("UPDATE attempts SET state = 'started' WHERE operation_id = ?", (operation,))
    journal = library.journal
    record_receipt, run, started = journal.record_receipt, demo.DocumentsHost._run, []

    def meanwhile(*args, **known):
        recorded = record_receipt(*args, **known)
        if len(started) < 2:
            assert again(library, operation)['state'] == 'failed'
            other = Journal(journal.path)
            other.reopen(operation, 'again')
            started.append(other.begin_attempt(operation))
            Path(library.document / 'executions' / f'{started[-1]}.json').write_text(json.dumps({'execution': started[-1], 'outcome': 'failed'}))
        return recorded
    monkeypatch.setattr(journal, 'record_receipt', meanwhile)
    monkeypatch.setattr(journal, 'record_observation', lambda *a, **k: pytest.fail('nothing judged on a preparation of before'))
    with pytest.raises(StaleError, match='another attempt to recover'):
        library.host.track(journal, library.profile, journal.get(operation))
    attempts = journal.attempts(operation)
    record = journal.get(operation)
    assert [a['attempt_id'] for a in attempts][1:] == started and attempts[-1]['state'] == 'started'
    assert record['state'] == 'intended' and json.loads(record['receipt'])['execution'] != started[-1]  # left to whoever asks again
    monkeypatch.undo()
    assert again(library, operation)['state'] == 'failed'  # recovered from its own log, which says it failed
    assert json.loads(journal.get(operation)['receipt'])['execution'] == started[-1]
