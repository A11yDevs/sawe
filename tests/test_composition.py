"""Domains and commands that a host puts together (spec 9.1, A12). Fixtures and temporary journals only."""
import json
import shutil

import pytest

from acp_fixtures import PR, REPO, define_domain
from commands import main
from orca_fixtures import listing
from sawe.journal import Journal
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime
from test_documents import SOURCE, demo
from test_managed import Desk

DOCUMENTS, SOFTWARE = ('--profile', 'documents'), ('--profile', 'p')


class Both(Desk):
    """One host with the two domains, over one configuration and one journal."""

    def __init__(self, path, capsys):
        shutil.copytree(SOURCE, path, dirs_exist_ok=True)
        super().__init__(path, capsys)

    def composition(self, runtime):
        return {'runtimes': [runtime, demo.DocumentsHost()]}

    @property
    def journal(self):
        return Journal(self.path / 'state/journal.db')


@pytest.fixture
def both(tmp_path, capsys):
    return Both(tmp_path / 'both', capsys)


# --- two domains -----------------------------------------------------------

def test_each_domain_is_chosen_by_the_profile(both):
    document = both.run('next', 'report', *DOCUMENTS)
    software = both.run('next', f'{REPO}#{PR}', *SOFTWARE)
    assert document['goal'] == {'name': 'accessible_export', 'proven': False} and document['next'] == 'extract'
    assert software['pr_ref'] == f'{REPO}#pr{PR}' and 'merge_ready' in software and 'merge_ready' not in document
    contexts = both.run('context', 'report', *DOCUMENTS), both.run('context', f'{REPO}#{PR}', *SOFTWARE)
    assert [c['now']['next'] for c in contexts] == [document['next'], software['next']]
    assert {'domain', 'work_unit', 'profile', 'now', 'snapshot', 'records', 'findings', 'resources', 'decisions',
            'operations', 'sources', 'gaps'} <= set(contexts[0]) & set(contexts[1])
    assert set(both.run('next', 'report', *DOCUMENTS, '--compact')) == {
        'work_unit', 'goal', 'next', 'next_kind', 'operations'}
    assert {u: both.journal.unit('documents-demo', u) is not None for u in ('report', REPO)} == {
        'report': True, REPO: False}


def test_an_operation_is_only_followed_by_its_own_domain(both, capsys):
    software = both.register(both.host.dispatch(1, 'developer'))['operation_id']
    demo.run(both.path / 'library/report', 'extract_structure', 'run-1')
    document = both.run('operation', 'register', 'report', *DOCUMENTS, '--dispatch', 'run-1', '--purpose', 'extract_structure')['operation_id']
    for operation, wrong, right in ((software, DOCUMENTS, SOFTWARE), (document, SOFTWARE, DOCUMENTS)):
        before = both.journal.get(operation), both.journal.events(operation)
        refused = both.run('operation', 'track', operation, *wrong, code=1)
        assert refused['type'] == 'ProfileError' and 'is of domain' in refused['message']
        assert (both.journal.get(operation), both.journal.events(operation)) == before
        assert both.run('operation', 'track', operation, *right)['operation_id'] == operation
        assert both.run('operation', 'show', operation)['operation_id'] == operation  # it needs no profile
    idle = OrcaRuntime(orca=Orca(runner=listing()))
    capsys.readouterr()
    assert main(['--config-dir', str(both.path), '--state-dir', str(both.path / 'state'), 'status'],
                **both.composition(idle)) == 0
    state = json.loads(capsys.readouterr().out)
    assert {r['operation_id'] for r in state['pending']} == {software}  # the other one is settled
    assert set(state['runtimes']) == {'software-development', 'documents-demo'}


def test_what_no_domain_here_serves_is_refused_without_a_default(both):
    define_domain(both.path, 'other', ['dispatch_developer', 'export_document'])  # its name says who serves it, not what it has
    for name in ('other', 'absent'):
        (both.path / f'profiles/{name}.json').write_text(json.dumps(
            {'schema_version': 1, 'name': name, 'domain': name, 'config': {'repository': REPO}}))
    for name, message in (('other', 'not served here'), ('absent', 'missing'),
                          ('nonexistent', 'missing profile')):
        refused = both.run('next', f'{REPO}#{PR}', '--profile', name, code=1)
        assert refused['type'] == 'ProfileError' and message in refused['message']
    assert not (both.path / 'state').exists()
