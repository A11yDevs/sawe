"""Domains and commands that a host puts together (spec 9.1, A12). Fixtures and temporary journals only."""
import json
import shutil

import pytest

from acp_fixtures import PR, REPO, define_domain
from sawe.cli import COMMANDS, main
from sawe.composition import CompositionError
from sawe.journal import Journal
from sawe_orca.cli import main as installed
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime
from test_documents import SOURCE, demo, library, needs_opa  # noqa: F401  (library is a fixture)
from test_managed import Desk

DOCUMENTS, SOFTWARE = ('--profile', 'documents'), ('--profile', 'p')


class Both(Desk):
    """One host with the two domains, over one configuration and one journal."""

    def __init__(self, path, capsys):
        shutil.copytree(SOURCE, path, dirs_exist_ok=True)
        super().__init__(path, capsys)

    def composition(self, runtime):
        return {'runtimes': [runtime, demo.DocumentsHost()], 'extensions': [demo.DocumentCommands()]}

    @property
    def journal(self):
        return Journal(self.path / 'state/journal.db')


@pytest.fixture
def both(tmp_path, capsys):
    return Both(tmp_path / 'both', capsys)


class Commands:
    """The least an extension is."""

    help, domain = 'h', None

    def __init__(self, namespace='extra', names=('one',), handler=lambda ctx: {'ok': True}):
        self.namespace, self.names, self.handler = namespace, names, handler

    def register_commands(self, commands, parents):
        for name in self.names:
            found = commands.add_parser(name, parents=parents)
            if self.handler:
                found.set_defaults(handler=self.handler)


# --- two domains -----------------------------------------------------------

def test_each_domain_is_chosen_by_the_profile(both):
    document = both.run('next', 'report', *DOCUMENTS)
    software = both.run('next', f'{REPO}#{PR}', *SOFTWARE)
    assert document['goal'] == {'name': 'accessible_export', 'proven': False} and document['next'] == 'extract'
    assert software['pr_ref'] == f'{REPO}#pr{PR}' and 'merge_ready' in software and 'merge_ready' not in document
    assert set(both.run('next', 'report', *DOCUMENTS, '--compact')) == {
        'work_unit', 'goal', 'next', 'next_kind', 'operations'}
    assert both.run('document', 'inspect', 'report', *DOCUMENTS)['facts']['source_available'] is True
    assert {u: both.journal.unit('documents-demo', u) is not None for u in ('report', REPO)} == {
        'report': True, REPO: False}


def test_a_profile_position_does_not_matter_and_an_abbreviation_is_refused(both):
    assert both.run('next', *DOCUMENTS, 'report')['next'] == both.run('next', '--profile=documents', 'report')['next']
    assert 'in full' in both.run('next', 'report', '--prof', 'documents', code=1)['message']


@needs_opa
def test_an_operation_is_only_followed_by_its_own_domain(both, capsys):
    software = both.register(both.host.dispatch(1, 'developer'))['operation_id']
    done = both.run('dispatch', 'report', *DOCUMENTS, '--capability', 'extract_structure', '--live')
    document = both.journal.by_dispatch(done['receipt']['execution'])['operation_id']
    for operation, wrong, right in ((software, DOCUMENTS, SOFTWARE), (document, SOFTWARE, DOCUMENTS)):
        before = both.journal.get(operation), both.journal.events(operation)
        refused = both.run('operation', 'track', operation, *wrong, code=1)
        assert refused['type'] == 'ProfileError' and 'is of domain' in refused['message']
        assert (both.journal.get(operation), both.journal.events(operation)) == before
        assert both.run('operation', 'track', operation, *right)['operation_id'] == operation
        assert both.run('operation', 'show', operation)['operation_id'] == operation  # it needs no profile
    assert 'does not support' in both.run('operation', 'close', document, *DOCUMENTS, '--reason', 'r', code=1)['message']
    idle = OrcaRuntime(orca=Orca(runner=lambda args: {'ok': True, 'result': {'workers': []}}))
    capsys.readouterr()
    assert main(['--config-dir', str(both.path), '--state-dir', str(both.path / 'state'), 'status'],
                **both.composition(idle)) == 0
    state = json.loads(capsys.readouterr().out)
    assert {r['operation_id'] for r in state['pending']} == {software}  # the other one is settled
    assert set(state['runtimes']) == {'software-development', 'documents-demo'}


def test_options_are_those_of_the_domain_of_the_profile(both, capsys):
    with pytest.raises(SystemExit) as refused:
        both.run('check', 'report', *DOCUMENTS, '--issue', '1')
    assert refused.value.code == 2 and '--issue' in capsys.readouterr().err


def test_what_no_domain_here_serves_is_refused_without_a_default(both):
    define_domain(both.path, 'other', [('nobody', 'something')])
    define_domain(both.path, 'mixed', [('orca', 'dispatch_developer'), ('local', 'export_document')])
    for name in ('other', 'mixed', 'absent'):
        (both.path / f'profiles/{name}.json').write_text(json.dumps(
            {'schema_version': 1, 'name': name, 'domain': name, 'config': {'repository': REPO}}))
    for name, message in (('other', 'not served here'), ('mixed', 'fits more than one'), ('absent', 'missing'),
                          ('nonexistent', 'missing profile')):
        refused = both.run('next', f'{REPO}#{PR}', '--profile', name, code=1)
        assert refused['type'] == 'ProfileError' and message in refused['message']
    assert not (both.path / 'state').exists()


def test_a_command_of_one_domain_refuses_a_profile_of_another(both):
    refused = both.run('document', 'inspect', 'report', *SOFTWARE, code=1)
    assert refused['type'] == 'ProfileError' and 'documents-demo' in refused['message']


# --- one domain alone, with an effect ---------------------------------------

@needs_opa
def test_a_command_with_an_effect_goes_through_the_common_path(library):  # noqa: F811
    before = library.run('document', 'inspect', 'report', *DOCUMENTS)
    assert before['findings'] is None and not (library.path / 'state').exists()  # inspecting opens no journal
    library.ready()
    inspected = library.run('document', 'inspect', 'report', *DOCUMENTS)
    assert inspected['findings'] == [] and inspected['outline']
    export = 'document', 'export', 'report', *DOCUMENTS
    denied = library.run(*export, '--live', code=2)
    assert denied['status'] == 'denied' and not (library.document / 'exported.json').exists()
    assert not [r for r in library.journal.pending() if r['capability'] == 'export_document']
    options = library.authorize()
    assert library.run(*options, *export)['status'] != 'denied'  # only evaluated
    assert not [r for r in library.journal.pending() if r['capability'] == 'export_document']
    done = library.run(*options, *export, '--live')
    record = library.journal.by_dispatch(done['receipt']['execution'])
    assert (record['authority_id'], record['attempt']) == ('human-1', 1)
    assert len(library.journal.attempts(record['operation_id'])) == 1
    library.run(*options, *export, '--live', code=2)  # the same authorization does not do it twice
    assert len(library.journal.attempts(record['operation_id'])) == 1
    tracked = library.run('operation', 'track', record['operation_id'], *DOCUMENTS)
    assert tracked['state'] == 'committed'


# --- registering ------------------------------------------------------------

@pytest.mark.parametrize('name', COMMANDS)
def test_no_extension_takes_the_name_of_a_command(name):
    with pytest.raises(CompositionError, match='reserved'):
        main(['demo', 'x'], extensions=[Commands(name)])  # also one this composition does not offer


@pytest.mark.parametrize('composed, message', [
    ({'extensions': [Commands(), Commands()]}, 'namespace registered twice: extra'),
    ({'runtimes': [demo.DocumentsHost(), demo.DocumentsHost()]}, 'domain registered twice: documents-demo'),
    ({'extensions': [demo.DocumentCommands()]}, 'needs a domain that is not here'),
    ({'extensions': [Commands('Not valid')]}, 'invalid namespace'),
    ({'extensions': [Commands(names=('one', 'one'))]}, 'extra: .*one'),
])
def test_a_contradictory_composition_is_refused_whatever_is_asked(composed, message):
    for argv in (['demo', 'x'], ['extra', 'one']):
        with pytest.raises(CompositionError, match=message):
            main(argv, **composed)


def test_a_command_without_handler_is_an_error(capsys):
    assert main(['extra', 'one'], extensions=[Commands()]) == 0
    assert main(['extra', 'one'], extensions=[Commands(handler=None)]) == 1
    assert 'no handler' in capsys.readouterr().out


def test_the_extension_needs_no_domain_unless_it_says_so(tmp_path, capsys):
    """Nor does a command without domain ask for a profile."""
    assert main(['--config-dir', str(tmp_path), 'extra', 'one'], extensions=[Commands()]) == 0
    assert main(['--config-dir', str(tmp_path), '--state-dir', str(tmp_path / 's'), 'status']) == 0


# --- help -------------------------------------------------------------------

class Inert:
    """A domain where anything but describing itself is an error."""

    domain, capabilities = 'inert', ()

    def __init__(self, *offered):
        for name in offered:
            setattr(self, name, self.used)

    def used(self, *args, **kwargs):
        raise AssertionError('used')


def helped(capsys, *argv, **composed):
    with pytest.raises(SystemExit) as done:
        main([*argv, '--help'], **composed)
    assert done.value.code == 0
    return capsys.readouterr().out


def test_help_shows_what_there_is_and_does_nothing(tmp_path, capsys):
    where = '--config-dir', str(tmp_path / 'c'), '--state-dir', str(tmp_path / 's')
    alone = helped(capsys, *where)
    assert 'doctor' in alone and not any(f'  {name} ' in alone for name in ('next', 'dispatch', 'reconcile', 'extra'))
    some = helped(capsys, *where, runtimes=[Inert('next', 'track')], extensions=[Commands()])
    assert '  next ' in some and '  extra ' in some and '  dispatch ' not in some
    operation = helped(capsys, *where, 'operation', runtimes=[Inert('next', 'track')])
    assert 'track' in operation and 'register' not in operation
    assert '--live' in helped(capsys, 'document', 'export', runtimes=[demo.DocumentsHost()],
                              extensions=[demo.DocumentCommands()])
    assert not list(tmp_path.iterdir())


def test_help_shows_the_options_of_the_profile_when_it_is_given(both, capsys):
    composed = both.composition(OrcaRuntime())
    where = '--config-dir', str(both.path), '--state-dir', str(both.path / 'state'), 'check'
    assert '--issue' in helped(capsys, *where, *SOFTWARE, **composed)
    assert '--issue' not in helped(capsys, *where, *DOCUMENTS, **composed)
    assert '--capability' in helped(capsys, *where, '--profile', 'absent', **composed)
    assert not (both.path / 'state').exists()


def test_the_installed_command_keeps_its_interface(capsys):
    """What the Coordinator already writes, by command."""
    expected = {
        ('next',): '--compact --profile', ('operation', 'register'): '--profile --dispatch --purpose --finding --head --base',
        ('operation', 'track'): '--profile', ('operation', 'associate'): '--profile --pr', ('operation', 'show'): '',
        ('operation', 'close'): '--profile --reason', ('status',): '', ('doctor',): '', ('reconcile',): '',
        ('check',): '--profile --capability --issue --task --worktree --agent --model',
        ('dispatch',): '--profile --capability --issue --task --worktree --agent --model --live',
    }
    for command, options in expected.items():
        with pytest.raises(SystemExit) as done:
            installed([*command, '--help'])
        text = capsys.readouterr().out
        assert done.value.code == 0 and all(o in text for o in options.split()), command
        assert all(o in text for o in ('--config-dir', '--state-dir', '--authorization')), command
