"""From the journals of earlier releases to the versioned, domain-neutral one."""
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from sawe.journal import Journal, JournalError, MigrationRequired, ResourceBusyError
from sawe.work_unit import ResourceRef
from sawe_dev import DOMAIN, units
from sawe_dev.legacy import upgrade

SCHEMAS = Path(__file__).parent / 'fixtures/journals'
REPO = 'o/r'
UPGRADES = {0: upgrade}
AUTHORITY = {'status': 'covered', 'id': 'auth-9', 'expires_at': '2026-12-31T00:00:00+00:00'}
OPERATIONS = [  # id, state, worktree, dispatch, target, unit
    ('op_active', 'submitted', 'id:a', 'ctx_1', f'{REPO}#643', f'{REPO}#643'),
    ('op_uncertain', 'uncertain', 'identity:b', None, f'{REPO}#7', None),
    ('op_waiting', 'worker_completed', 'id:a', 'ctx_2', f'{REPO}#700', f'{REPO}#700'),
    ('op_done', 'committed', 'id:c', 'ctx_3', f'{REPO}#1066', f'{REPO}#pr1066'),
    ('op_failed', 'failed', None, 'ctx_4', f'{REPO}#1066', f'{REPO}#pr1066'),
    ('op_given_up', 'abandoned', None, 'ctx_5', f'{REPO}#1066', f'{REPO}#lost'),
]


def old_journal(path, release='c0e3dbf'):
    managed = release == 'c0e3dbf'
    with sqlite3.connect(path) as db:
        db.executescript((SCHEMAS / f'{release}.sql').read_text())
        for n, (name, state, worktree, dispatch, target, unit) in enumerate(OPERATIONS):
            row = dict(operation_id=name, operation_key=f'key-{name}', capability='dispatch_developer', target=target,
                       parameters='{"a": 1}', profile='p', worktree=worktree, task='task_1', dispatch_id=dispatch,
                       authority_id='auth-9', state=state, attempt=1, receipt='{"dispatchId": "x"}', detail='d',
                       created_at=100.5 + n, updated_at=200.5 + n)
            if managed and dispatch:
                row.update(origin='external', run_id='run_1', observation='{"objective": {"status": "proven"}}',
                           expectation=json.dumps({'work_unit': unit, 'authority': AUTHORITY}))
            db.execute(f"insert into operations({','.join(row)}) values ({','.join('?' * len(row))})", [*row.values()])
            db.execute('insert into attempts values (?,?,1,?,null,null,1,2)',
                       (f'at_{name}', name, 'uncertain' if state == 'uncertain' else 'submitted'))
            db.execute('insert into events(operation_id, at, kind, detail) values (?,?,?,?)',
                       (name, 3.5, state, json.dumps({'authority': AUTHORITY})))
        for issue, pr, basis in ((643, 1232, 'created_by_operation'), (700, 701, 'declared'), (800, None, None),
                                 (900, 901, None), (None, 1066, None)):
            row = dict(unit_id=units.unit_id(REPO, issue=issue, pr=None if issue else pr), repository=REPO, issue=issue,
                       pr=pr, profile='p', refs=json.dumps([f'https://x/{pr}'] if pr else []), updated_at=50.0)
            if managed:
                row['pr_basis'] = basis
            db.execute(f"insert into work_units({','.join(row)}) values ({','.join('?' * len(row))})", [*row.values()])
    return path


def content(path):
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        return {t: [dict(r) for r in db.execute(f'select * from {t} order by rowid')]
                for t in ('operations', 'attempts', 'events')}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(params=['acc724d', 'c0e3dbf'])
def old(request, tmp_path):
    return old_journal(tmp_path / 'journal.db', request.param)


def test_an_old_journal_is_refused_and_left_as_it_was(old):
    before = digest(old)
    with pytest.raises(MigrationRequired, match='sawe journal migrate'):
        Journal(old)
    assert digest(old) == before and Journal.version(old) == 0


def test_check_changes_nothing(old):
    before = digest(old)
    report = Journal.migrate(old, UPGRADES, check=True)
    assert (report['status'], report['operations'], report['active_operations'], report['units']) == ('checked', 6, 3, 5)
    assert digest(old) == before and [p.name for p in old.parent.iterdir()] == [old.name]


def test_everything_recorded_is_kept(old):
    before = content(old)
    report = Journal.migrate(old, UPGRADES)
    after = content(old)
    assert (report['attempts'], report['events'], report['references']) == (6, 6, 3)
    assert (after['attempts'], after['events']) == (before['attempts'], before['events'])
    for was, now in zip(before['operations'], after['operations'], strict=True):
        assert now['resource'] == was.pop('worktree')
        assert {k: now[k] for k in was} == was
        assert now['executor'] is None  # nobody wrote it down
    # The backup is the old journal, whole.
    backup = Path(report['backup'])
    assert Journal.version(backup) == 0 and len(content(backup)['operations']) == 6


def test_migrating_again_does_nothing(old):
    Journal.migrate(old, UPGRADES)
    before = content(old)
    assert Journal.migrate(old, UPGRADES)['status'] == 'current'
    assert content(old) == before and len(list(old.parent.glob('*.bak'))) == 1


def test_units_keep_their_identity_and_how_their_pr_is_known(tmp_path):
    path = old_journal(tmp_path / 'journal.db')
    Journal.migrate(path, UPGRADES)
    journal = Journal(path)
    unit = units.record(journal, f'{REPO}#643')
    assert (unit['issue'], unit['pr'], unit['pr_basis'], unit['refs']) == (
        643, 1232, 'created_by_operation', '["https://x/1232"]')
    known = {u: journal.references(DOMAIN, f'{REPO}#{u}') for u in (643, 700, 800, 900)}
    assert [(r['basis'], r['verified']) for rows in known.values() for r in rows] == [
        ('created_by_operation', True), ('declared', False), (None, None)]
    # When and by whom it was recorded was never written: it is not made up.
    assert all(r['recorded_at'] is None and r['source'] is None for rows in known.values() for r in rows)
    assert units.record(journal, f'{REPO}#pr1066')['pr'] == 1066
    assert units.of_pull(journal, REPO, 1232)['unit_id'] == f'{REPO}#643'
    links = {r['operation_id']: r['unit_id'] for r in content(path)['operations']}
    assert links['op_active'] == f'{REPO}#643' and links['op_done'] == f'{REPO}#pr1066'
    assert links['op_uncertain'] is links['op_given_up'] is None  # the unit it names does not exist


def test_reservations_and_uncertainty_survive(old):
    Journal.migrate(old, UPGRADES)
    journal = Journal(old)
    with pytest.raises(ResourceBusyError):
        journal.reserve(operation_key='n', capability='c', target='t', resource='id:a')
    with sqlite3.connect(old) as db, pytest.raises(sqlite3.IntegrityError):  # not only the check before it
        db.execute("insert into operations(operation_id, operation_key, capability, target, resource, state,"
                   " created_at, updated_at) values ('x','x','c','t','id:a','submitted',1,1)")
    with pytest.raises(JournalError, match='unresolved uncertainty'):
        journal.reserve(operation_key='n', capability='c', target=f'{REPO}#7')
    with pytest.raises(JournalError, match='reconcile'):
        journal.begin_attempt('op_uncertain')
    same, created = journal.reserve(operation_key='key-op_uncertain', capability='c', target='t')
    assert not created and same['operation_id'] == 'op_uncertain'
    # Its executor is unknown: it may be the one now asked about.
    assert journal.by_dispatch('ctx_1', 'orca')['operation_id'] == 'op_active'
    assert not journal.adopt(operation_key='other', capability='c', target='t', dispatch_id='ctx_1', expectation={},
                             executor='orca')[1]
    assert journal.occupied_slots((), 'orca') == 2
    assert journal.abandon('op_waiting', 'why', authority=AUTHORITY)['state'] == 'abandoned'


@pytest.mark.parametrize('moment', ['during', 'after'])
def test_a_failed_migration_leaves_the_old_journal(old, moment):
    before = content(old)

    def failing(connection):
        result = upgrade(connection)
        if moment == 'during':
            raise RuntimeError('power')
        connection.execute("update operations set state='committed' where operation_id='op_uncertain'")
        return result

    with pytest.raises((RuntimeError, JournalError), match='power|changed recorded operations'):
        Journal.migrate(old, {0: failing})
    assert content(old) == before and Journal.version(old) == 0
    assert Journal.migrate(old, UPGRADES)['status'] == 'migrated'


def test_a_unit_that_contradicts_itself_stops_the_migration(old):
    with sqlite3.connect(old) as db:
        db.execute("update work_units set issue=1 where issue=643")
    with pytest.raises(ValueError, match='does not match'):
        Journal.migrate(old, UPGRADES)
    assert Journal.version(old) == 0


def test_somebody_has_to_know_the_old_format(old, tmp_path):
    with pytest.raises(JournalError, match='nothing here translates'):
        Journal.migrate(old, {})
    with pytest.raises(JournalError, match='no journal'):
        Journal.migrate(tmp_path / 'absent.db', UPGRADES)


@pytest.mark.parametrize('release', ['acc724d', 'c0e3dbf'])
def test_earlier_releases_cannot_write_into_the_new_format(tmp_path, release):
    journal = Journal(tmp_path / 'journal.db')
    # What they run whenever they open a journal.
    schema = (SCHEMAS / f'{release}.sql').read_text().replace('CREATE TABLE', 'create table if not exists')
    with sqlite3.connect(journal.path) as db, pytest.raises(sqlite3.OperationalError, match='work_units'):
        db.executescript(schema[schema.index('create table if not exists work_units'):])


def test_a_newer_journal_is_refused(tmp_path):
    path = tmp_path / 'journal.db'
    Journal(path)
    with sqlite3.connect(path) as db:
        db.execute('pragma user_version=99')
    for attempt in (lambda: Journal(path), lambda: Journal.migrate(path, UPGRADES)):
        with pytest.raises(JournalError, match='newer'):
            attempt()


def test_a_journal_being_created_is_never_taken_for_an_old_one(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    for n in range(25):
        barrier = Barrier(4)

        def create(_):
            barrier.wait(timeout=5)
            return Journal(tmp_path / str(n) / 'j.db').summary()

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert list(pool.map(create, range(4))) == [{}] * 4


# --- the generic contract -------------------------------------------------

def test_resources_with_the_same_id_do_not_collide(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    refs = [ResourceRef('a', 'b/c', 'd'), ResourceRef('a/b', 'c', 'd'), ResourceRef('id:a', 'c', 'd')]
    assert len({r.key for r in refs}) == 3 and not any(':' in r.key for r in refs)
    for n, ref in enumerate(refs):
        assert journal.reserve(operation_key=str(n), capability='c', target=str(n), resource=ref)[1]
    with pytest.raises(ResourceBusyError):
        journal.reserve(operation_key='again', capability='c', target='z', resource=refs[0])


def test_dispatch_identities_belong_to_their_executor(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    mine, theirs = (journal.adopt(operation_key=e, capability='c', target=e, dispatch_id='d1', expectation={},
                                  executor=e) for e in ('one', 'two'))
    assert mine[1] and theirs[1]
    assert journal.by_dispatch('d1', 'two')['operation_id'] == theirs[0]['operation_id']
    with pytest.raises(JournalError, match='more than one executor'):
        journal.by_dispatch('d1')
    assert journal.occupied_slots(('d1',), 'one') == 1


# --- the command ----------------------------------------------------------

def sawe(capsys, path, *args, code=0):
    from sawe_orca.cli import main
    assert main(['--state-dir', str(path.parent), '--config-dir', str(path.parent), *args]) == code
    return json.loads(capsys.readouterr().out)


def test_only_the_explicit_command_migrates(old, capsys):
    refused = sawe(capsys, old, 'reconcile', code=1)
    assert refused['type'] == 'MigrationRequired' and 'sawe journal migrate' in refused['message']
    assert sawe(capsys, old, 'journal', 'migrate', '--check')['status'] == 'checked'
    assert Journal.version(old) == 0
    assert sawe(capsys, old, 'journal', 'migrate')['status'] == 'migrated'
    shown = sawe(capsys, old, 'operation', 'show', 'op_active')
    assert shown['worktree'] == 'id:a' and shown['state'] == 'submitted'
    assert sawe(capsys, old, 'journal', 'migrate')['status'] == 'current'


def test_a_host_that_does_not_know_the_old_format_does_not_migrate(old, capsys):
    from sawe.cli import main
    assert main(['--state-dir', str(old.parent), 'journal', 'migrate']) == 1
    assert 'nothing here translates' in json.loads(capsys.readouterr().out)['message']
