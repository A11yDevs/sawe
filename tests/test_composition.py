"""Domains and commands that a host puts together (spec 9.1, A12). Fixtures and temporary journals only."""
import json
import shutil

import pytest

from acp_fixtures import PR, REPO, define_domain
from orca_fixtures import listing
from sawe.cli import COMMANDS, main
from sawe.composition import CompositionError
from sawe.journal import Journal
from sawe_orca.cli import main as installed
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
    contexts = both.run('context', 'report', *DOCUMENTS), both.run('context', f'{REPO}#{PR}', *SOFTWARE)
    assert [c['now']['next'] for c in contexts] == [document['next'], software['next']]
    assert {'domain', 'work_unit', 'profile', 'now', 'snapshot', 'records', 'findings', 'resources', 'decisions',
            'operations', 'sources', 'gaps'} <= set(contexts[0]) & set(contexts[1])
    assert set(both.run('next', 'report', *DOCUMENTS, '--compact')) == {
        'work_unit', 'goal', 'next', 'next_kind', 'operations'}
    assert both.run('document', 'inspect', 'report', *DOCUMENTS)['facts']['source_available'] is True
    assert {u: both.journal.unit('documents-demo', u) is not None for u in ('report', REPO)} == {
        'report': True, REPO: False}


def test_a_profile_position_does_not_matter_and_an_abbreviation_is_refused(both):
    assert both.run('next', *DOCUMENTS, 'report')['next'] == both.run('next', '--profile=documents', 'report')['next']
    with pytest.raises(SystemExit) as refused:
        both.run('next', 'report', '--prof', 'documents')
    assert refused.value.code == 1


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


def test_options_are_those_of_the_domain_of_the_profile(both, capsys):
    with pytest.raises(SystemExit) as refused:
        both.run('operation', 'register', 'report', *DOCUMENTS, '--dispatch', 'x', '--purpose', 'y', '--head', '1')
    assert refused.value.code == 1 and '--head' in capsys.readouterr().err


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


def test_a_command_of_one_domain_refuses_a_profile_of_another(both):
    refused = both.run('document', 'inspect', 'report', *SOFTWARE, code=1)
    assert refused['type'] == 'ProfileError' and 'documents-demo' in refused['message']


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
    assert 'inspect' in helped(capsys, 'document', runtimes=[demo.DocumentsHost()], extensions=[demo.DocumentCommands()])
    assert not list(tmp_path.iterdir())


def test_help_shows_the_options_of_the_profile_when_it_is_given(both, capsys):
    composed = both.composition(OrcaRuntime())
    where = '--config-dir', str(both.path), '--state-dir', str(both.path / 'state'), 'operation', 'register'
    assert '--head' in helped(capsys, *where, *SOFTWARE, **composed)
    assert '--head' not in helped(capsys, *where, *DOCUMENTS, **composed)
    assert '--dispatch' in helped(capsys, *where, '--profile', 'absent', **composed)
    assert not (both.path / 'state').exists()


def test_the_installed_command_keeps_its_interface(capsys):
    """What the Coordinator already writes, by command."""
    expected = {
        ('next',): '--compact --profile', ('operation', 'register'): '--profile --dispatch --purpose --finding --head --base',
        ('operation', 'track'): '--profile', ('operation', 'associate'): '--profile --pr', ('operation', 'show'): '',
        ('status',): '', ('doctor',): '', ('reconcile',): '',
    }
    for command, options in expected.items():
        with pytest.raises(SystemExit) as done:
            installed([*command, '--help'])
        text = capsys.readouterr().out
        assert done.value.code == 0 and all(o in text for o in options.split()), command
        assert all(o in text for o in ('--config-dir', '--state-dir')), command


# --- options only by their whole name (spec 0.2.1, section 2.1) ----------------

def commands(parser, path=()):
    """Every command of a parser, with its own."""
    import argparse
    yield path, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, found in action.choices.items():
                yield from commands(found, (*path, name))


class Loose(Commands):
    """An extension that asks for abbreviations, also below its own commands."""

    def register_commands(self, subparsers, parents):
        import argparse
        one = subparsers.add_parser('one', parents=parents, allow_abbrev=True)
        two = one.add_subparsers(parser_class=argparse.ArgumentParser).add_parser('two')
        for found in (one, two):
            found.set_defaults(handler=self.handler)
            found.add_argument('--live', action='store_true')


def test_no_command_takes_an_abbreviation():
    from sawe.cli import _parser
    from sawe.composition import Composition
    domains = [OrcaRuntime(), demo.DocumentsHost()]
    composition = Composition(domains, [demo.DocumentCommands(), Loose()], COMMANDS)
    found = [(path, p) for domain in domains for path, p in commands(_parser(composition, domain))]
    assert len(found) > 40
    for path, parser in found:
        for option in [o for a in parser._actions for o in a.option_strings if o.startswith('--')]:
            for end in range(3, len(option)):
                short = option[:end]
                if short not in parser._option_string_actions:
                    assert not parser._get_option_tuples(short) or not parser.allow_abbrev, (path, short)
        assert parser.allow_abbrev is False, path


@pytest.mark.parametrize('argv', [
    ['next', f'{REPO}#1', '--profile', 'p', '--comp'], ['next', f'{REPO}#1', '--profile', 'p', '--compact=1'],
    ['next', f'{REPO}#1', '--prof', 'p'], ['operation', 'register', f'{REPO}#1', '--profile', 'p', '--disp', 'x', '--purpose', 'y'],
    ['--conf', 'x', 'next', f'{REPO}#1', '--profile', 'p'], ['--state', 'x', 'status'],
    ['document', 'inspect', 'report', '--prof', 'documents'], ['extra', 'one', '--liv'],
    ['extra', 'one', 'two', '--liv'],
])
def test_an_abbreviation_is_refused_before_anything_happens(both, capsys, argv):
    used = Inert('next', 'register', 'status', 'doctor')
    used.domain = 'software-development'  # the one of the profile
    used.options = lambda command, parser: None
    for composed in (both.composition(OrcaRuntime()), {'runtimes': [used, demo.DocumentsHost()],
                                                      'extensions': [demo.DocumentCommands()]}):
        composed['extensions'] = [*composed['extensions'], Loose(handler=used.used)]
        with pytest.raises(SystemExit) as refused:
            main(['--config-dir', str(both.path), '--state-dir', str(both.path / 'state'), *argv], **composed)
        assert refused.value.code == 1
    assert not (both.path / 'state').exists() and not (both.path / 'x').exists()


def test_whole_options_keep_every_form(both, capsys):
    target = f'{REPO}#{PR}'
    said = [both.run(*argv)['next'] for argv in (
        ('next', target, '--profile', 'p', '--compact'), ('next', '--compact', '--profile=p', target),
        ('next', '--config-dir', str(both.path), target, '--profile', 'p'))]
    assert len(set(said)) == 1
