"""The format of the journal, and the generic contract of what it keeps."""
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from sawe.journal import FormatError, Journal, JournalError, ResourceBusyError
from sawe.work_unit import ResourceRef


SCHEMAS = Path(__file__).parent / 'fixtures/journals'
RELEASES = ['acc724d', 'c0e3dbf']  # the real schemas of the releases before 0.2.0


def files(directory):
    """Inventory of what a state directory keeps. Reading a WAL database leaves an empty WAL and its index there."""
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()
            if not p.name.endswith('-shm') and not (p.name.endswith('-wal') and not p.stat().st_size)}


def old_journal(path, release):
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.executescript((SCHEMAS / f'{release}.sql').read_text())
        db.execute("insert into operations(operation_id, operation_key, capability, target, worktree, state, created_at,"
                   " updated_at) values ('op_1', 'k', 'c', 't', 'id:a', 'uncertain', 1, 1)")
        db.execute("insert into work_units(unit_id, repository, pr, updated_at) values ('o/r#pr1', 'o/r', 1, 1)")
        db.commit()
    return path


def sawe(capsys, state, *args, code=0):
    from commands import main
    from sawe_orca.runtime import OrcaRuntime
    assert main(['--state-dir', str(state), '--config-dir', str(state), *args], runtimes=[OrcaRuntime()]) == code
    return json.loads(capsys.readouterr().out)


def refused(capsys, path):
    before = files(path.parent)
    with pytest.raises(FormatError, match='nothing was changed'):
        Journal(path)
    assert sawe(capsys, path.parent, 'status', code=1)['type'] == 'FormatError'
    checks = sawe(capsys, path.parent, 'doctor', code=1)['checks']
    assert {c['check']: c['ok'] for c in checks}['journal'] is False
    assert files(path.parent) == before


@pytest.mark.parametrize('release', RELEASES)
def test_a_journal_of_an_earlier_release_is_refused(tmp_path, capsys, release):
    refused(capsys, old_journal(tmp_path / 'journal.db', release))


def test_what_is_not_a_journal_is_refused(tmp_path, capsys):
    (tmp_path / 'journal.db').write_text('not a database, ' * 100)
    refused(capsys, tmp_path / 'journal.db')


def rebuilt(table, old, new):
    """The table written again with another definition, as no ``alter table`` could."""
    def alter(db):
        sql, = db.execute('select sql from sqlite_master where name=?', (table,)).fetchone()
        indexes = [r[0] for r in db.execute("select sql from sqlite_master where tbl_name=? and type='index'"
                                            ' and sql is not null', (table,))]
        assert old in sql
        db.execute(f'drop table {table}')
        for statement in (sql.replace(old, new), *indexes):
            db.execute(statement)
    return alter


ALTERED = {
    'no version': lambda db: db.execute('pragma user_version=0'),
    'newer version': lambda db: db.execute('pragma user_version=99'),
    'missing table': lambda db: db.execute('drop table events'),
    'other table': lambda db: db.execute('create table notes (text)'),
    'trigger': lambda db: db.execute('create trigger t after insert on events begin delete from events; end'),
    'more columns': lambda db: db.execute('alter table operations add column worktree text'),
    'other column name': lambda db: db.execute('alter table operations rename column resource to worktree'),
    'missing index': lambda db: db.execute('drop index operations_active_resource'),
    'index not unique': lambda db: (db.execute('drop index operations_active_resource'), db.execute(
        "create index operations_active_resource on operations(resource) where resource is not null and origin is null"
        " and state in ('intended','submitted','uncertain')")),
    'index over fewer states': lambda db: (db.execute('drop index operations_active_resource'), db.execute(
        "create unique index operations_active_resource on operations(resource) where resource is not null"
        " and origin is null and state in ('intended','submitted')")),
    'other type': rebuilt('attempts', 'number       integer', 'number       text'),
    'nullable': rebuilt('attempts', 'state        text not null', 'state        text'),
    'other default': rebuilt('operations', "default '{}'", "default '[]'"),
    'no primary key': rebuilt('attempts', 'text primary key', 'text'),
    'not unique': rebuilt('operations', 'text not null unique', 'text not null'),
    'no foreign key': rebuilt('events', 'references operations(operation_id)', ''),
    'key deferred': rebuilt('events', 'references operations(operation_id)',
                            'references operations(operation_id) deferrable initially deferred'),
    'key that cascades': rebuilt('events', 'references operations(operation_id)',
                                 'references operations(operation_id) on delete cascade'),
    'key to another table': rebuilt('events', 'references operations(operation_id)', 'references attempts(attempt_id)'),
    'key split by column': rebuilt('unit_references', 'foreign key (domain, unit_id) references units(domain, unit_id)',
                                   'foreign key (domain) references units(domain),'
                                   ' foreign key (unit_id) references units(unit_id)'),
    'other order of the primary key': rebuilt('units', 'primary key (domain, unit_id)', 'primary key (unit_id, domain)'),
    'one more index': lambda db: db.execute('create unique index one on operations(target)'),
    'guard over another column': lambda db: (db.execute('drop index work_units'),
                                             db.execute('create index work_units on units(goal)')),
    'guard over an expression': lambda db: (db.execute('drop index work_units'),
                                            db.execute('create index work_units on units(abs(updated_at))')),
    'guard in descending order': lambda db: (db.execute('drop index work_units'),
                                             db.execute('create index work_units on units(updated_at desc)')),
    'guard with another collation': lambda db: (db.execute('drop index work_units'),
                                                db.execute('create index work_units on units(updated_at collate nocase)')),
    'guard that is partial': lambda db: (db.execute('drop index work_units'), db.execute(
        'create index work_units on units(updated_at) where updated_at > 0')),
    'generated column': lambda db: db.execute("alter table units add column g text generated always as (goal) virtual"),
    'a view': lambda db: db.execute('create view v as select * from units'),
    'name like one of SQLite': lambda db: db.execute('create table sqlitexnotes (text)'),
    'a check': rebuilt('attempts', 'state        text not null', "state        text not null check (state <> 'x')"),
}


@pytest.mark.parametrize('kind', ALTERED)
def test_another_structure_is_refused_whatever_its_version(tmp_path, capsys, kind):
    path = Journal(tmp_path / 'journal.db').path
    with closing(sqlite3.connect(path)) as db:
        ALTERED[kind](db)
        db.commit()
    refused(capsys, path)


def test_how_the_schema_was_written_does_not_matter(tmp_path):
    path = Journal(tmp_path / 'journal.db').path
    with closing(sqlite3.connect(path)) as db:
        rebuilt('attempts', 'attempt_id   text primary key', '"attempt_id"\n  TEXT   PRIMARY KEY')(db)
        db.execute('analyze')  # what SQLite keeps for itself is not structure
        db.commit()
    assert Journal.compatible(path) and Journal(path).summary() == {}


def test_what_was_not_yet_checkpointed_stays_so(tmp_path):
    """Opening a file to write and closing it would move its WAL into it."""
    path = old_journal(tmp_path / 'live/journal.db', 'c0e3dbf')
    with closing(sqlite3.connect(path)) as db:
        db.execute('pragma journal_mode=wal')
        db.execute("update operations set detail='only in the WAL'")
        db.commit()
        shutil.copytree(path.parent, tmp_path / 'left')  # as a killed process leaves it
    left = tmp_path / 'left'
    before = files(left)
    assert 'journal.db-wal' in before
    with pytest.raises(FormatError):
        Journal(left / 'journal.db')
    assert files(left) == before


@pytest.mark.parametrize('release', RELEASES)
def test_earlier_releases_cannot_write_into_this_format(tmp_path, release):
    path = Journal(tmp_path / 'journal.db').path
    # What they run whenever they open a journal.
    schema = (SCHEMAS / f'{release}.sql').read_text().replace('CREATE TABLE', 'create table if not exists')
    with closing(sqlite3.connect(path)) as db, pytest.raises(sqlite3.OperationalError, match='work_units'):
        db.executescript(schema[schema.index('create table if not exists work_units'):])
    assert Journal.compatible(path)


@pytest.mark.parametrize('release', RELEASES)
def test_archive_clean_start_and_rollback(tmp_path, capsys, release):
    """The transition, on a copy: each format keeps its own directory, and none is lost."""
    state, archive, newer = (tmp_path / n for n in ('sawe', 'sawe.archived', 'sawe.0.2.0'))
    old_journal(state / 'journal.db', release)
    (state / 'lock').touch()
    inventory = files(state)
    state.rename(archive)
    assert files(archive) == inventory
    assert sawe(capsys, state, 'status')['journal'] == {}
    journal = Journal(state / 'journal.db')
    assert journal.unit('software-development', 'o/r#pr1') is None  # nothing is imported
    journal.reserve(operation_key='k', capability='c', target='t', resource=ResourceRef('n', 'k', 'r'))
    assert files(archive) == inventory
    refused(capsys, archive / 'journal.db')
    # Back: what was recorded meanwhile is kept aside, and still readable.
    state.rename(newer)
    archive.rename(state)
    assert files(state) == inventory
    assert Journal(newer / 'journal.db').summary() == {'intended': 1}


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
    refs = [ResourceRef('a', 'b/c', 'd'), ResourceRef('a/b', 'c', 'd'), ResourceRef('a', 'b', 'c/d')]
    assert len({r.key for r in refs}) == 3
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
