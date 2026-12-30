"""A grant and the effective configuration it was given under (SEP-0005, C3g; RC-13). Orca and GitHub are simulated."""
import ast
import json
import time
from dataclasses import replace
from pathlib import Path

import pytest

from sawe import cli, effective
from sawe.authorization import AuthorizationError, parameters_digest
from sawe.composition import Composition
from sawe.coordination import NotStarted
from sawe.effective import PARTS, check_configuration
from sawe.engine import Action
from sawe.journal import Journal, JournalError
from sawe_orca import grants
from sawe_orca.adapter import OrcaDomain, PurposedDispatch
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca
from sawe_orca.publishing import Publishing
from sawe_orca.runtime import IMMATERIAL, OrcaRuntime
from orca_fixtures import of_run
from test_dispatch_contracts_and_pilot import argv, material  # noqa: F401
from test_documents import needs_opa
from test_grants import desk, one_review, unflushed, yard  # noqa: F401
from test_grants_publish import TEXT, Ready
from test_managed import ISSUE, PR, REPO, Desk
from test_not_started import Refuses
from test_recovery import Fake, full, observed, uncertain
from test_recovery import grant as recovery_grant
from test_orca import cfg, clients  # noqa: F401

ALLOW = 'package sawe.pilot\nimport rego.v1\ndecision := {"allow": true, "reasons": []}\n'


def policy(y): (y.path / 'domains/d/guard.rego').write_text(ALLOW)
def validator(y): y.with_config(acp_validator='/another/validator.py')
def limit(y): y.with_config(worker_limit=3)
def unknown(y): y.with_config(something_new=1)
def implementation(y): y.patch.setattr(effective, 'implementation', lambda code: 'another')


def binding(y):
    file = y.path / 'domains/d/domain.json'
    told = json.loads(file.read_text())
    told['capabilities']['dispatch_reviewer']['config'] = told['capabilities']['publish_review']['config'] = {'a': 1}
    file.write_text(json.dumps(told))


def gone(y): (y.path / 'domains/d/domain.json').unlink()


def query(y):
    file = y.path / 'domains/d/domain.json'
    told = json.loads(file.read_text())
    (y.path / 'domains/d/guard.rego').write_text((y.path / 'domains/d/guard.rego').read_text() + '\nother := decision\n')
    told['policy']['query'] = told['policy']['query'].replace('decision', 'other')
    file.write_text(json.dumps(told))


def coordinator(y):
    operations = json.loads((y.path / 'profiles/p.json').read_text())['config']['operations']
    operations['roles']['coordinator'] = {'profiles': ['x'], 'actions': ['status']}
    y.with_config(operations=operations)


def planning(y): y.with_config(planning='dev.review-cycle@2')
def transitions(y): y.with_config(transitions=[])
def lifecycle(y): y.with_config(lifecycle=[])
def variants(y): y.with_config(variants={'classes': {'small': {}}})
def human_stages(y): y.with_config(human_stages=['merge', 'another'])
def required_checks(y): y.with_config(required_checks=['another'])
def other(y): (y.path / 'profiles/another.json').write_text('{}')


MATERIAL = {policy: 'policy', validator: 'profile', limit: 'profile', unknown: 'profile', implementation: 'implementation',
            binding: 'bindings', query: 'policy'}
SAME = [coordinator, planning, transitions, lifecycle, variants, human_stages, required_checks, other, lambda y: None]
name = lambda f: getattr(f, '__name__', None)  # noqa: E731


def now(y):
    layout = cli.ConfigLayout(y.path)
    return Composition([y.runtime()]).resolve(layout.profile('p'), layout.domains_dir)[0].configuration


@pytest.fixture(params=['exact', 'scoped'])
def given(request, yard, desk, monkeypatch):
    """A yard with a grant to dispatch, given under its configuration."""
    yard.patch = monkeypatch
    if request.param == 'scoped':
        assert desk()[0] == 0
        yard.grant.write_bytes(desk.output.read_bytes())
    else:
        yard.authorize(configuration=now(yard).told(['dispatch_reviewer']))
    return yard


@needs_opa
@pytest.mark.parametrize('change', MATERIAL, ids=name)
def test_a_material_change_after_the_grant_starts_nothing(given, change):
    change(given)
    code, out = given.dispatch(*argv())
    assert code != 0 and given.started == [], out
    assert f'another configuration: {MATERIAL[change]}' in json.dumps(out.get('notes', out)), out
    with pytest.raises(AuthorizationError, match=f'another configuration: {MATERIAL[change]}$'):
        now(given).check(json.loads(given.grant.read_text()))


@needs_opa
@pytest.mark.parametrize('change', SAME, ids=name)
def test_what_is_not_material_changes_nothing(given, change):
    change(given)
    code, out = given.dispatch(*argv())
    assert code == 0 and len(given.started) == 1, out
    assert given.expected(out['receipt']['dispatchId'])['authority']['configuration'] == json.loads(given.grant.read_text())['configuration']


@needs_opa
@pytest.mark.parametrize('change', [*MATERIAL, gone], ids=name)
@pytest.mark.parametrize('when', ['before the recheck', 'after it'])
def test_a_change_after_the_preflight_starts_nothing(given, monkeypatch, change, when):
    real = PurposedDispatch._recheck

    def recheck(self, *args):
        if when == 'before the recheck':
            change(given)
            return real(self, *args)
        found = real(self, *args)
        change(given)
        return found
    monkeypatch.setattr(PurposedDispatch, '_recheck', recheck)
    code, out = given.dispatch(*argv())
    assert code != 0 and given.started == [], out
    row, = given.journal.settled([out.get('target') or 'example/repo#1']) or given.journal.every()
    assert row['state'] == 'not_committed'
    if when == 'after it':
        assert 'configuration_changed' in json.dumps(given.journal.events(row['operation_id']))


@pytest.fixture(params=['exact', 'scoped'])
def to_publish(request, tmp_path, capsys, monkeypatch):
    """A review that is ready, and a grant to publish it that is given under its configuration."""
    ready = Ready(tmp_path, capsys)
    ready.patch = monkeypatch
    ready.ends(ready.dispatch_id)
    grant = ready.granted() if request.param == 'exact' else one_review(configuration=now(ready).told(
        one_review()['capabilities']))
    assert grant['configuration'] == now(ready).told(grant['capabilities'])
    return ready, ready.dispatch_id, grant


@needs_opa
def test_what_was_loaded_is_compared_too(given, monkeypatch):
    """Loaded under one configuration, with a grant of the one that is written meanwhile: what would be done is of the first."""
    real, was = PurposedDispatch.observe, (given.path / 'profiles/p.json').read_bytes()
    limit(given)
    grant = {**json.loads(given.grant.read_text()), 'configuration': now(given).told(json.loads(given.grant.read_text())['capabilities'])}
    given.grant.write_text(json.dumps(grant))
    (given.path / 'profiles/p.json').write_bytes(was)

    def observe(self, action):
        limit(given)
        return real(self, action)
    monkeypatch.setattr(PurposedDispatch, 'observe', observe)
    code, out = given.dispatch(*argv())
    assert code == 2 and given.started == [], out


@needs_opa
@pytest.mark.parametrize('change', [*MATERIAL, gone], ids=name)
@pytest.mark.parametrize('when', ['before', 'observed', 'connected', 'reserved', 'sending'])
def test_a_change_before_the_publication_sends_nothing(to_publish, monkeypatch, change, when):
    yard, dispatch, grant = to_publish
    if when == 'before':
        change(yard)
    elif when in ('observed', 'connected'):  # it connects twice: when it is observed, and before the call is reserved
        real, connected = Publishing._ready, []

        def ready(self):
            found = real(self)
            connected.append(1)
            if len(connected) == (1 if when == 'observed' else 2):
                change(yard)
            return found
        monkeypatch.setattr(Publishing, '_ready', ready)
    elif when == 'reserved':
        real_begin = type(yard.journal).begin_call
        monkeypatch.setattr(type(yard.journal), 'begin_call', lambda self, *a, **k: (real_begin(self, *a, **k), change(yard))[0])
    else:
        real_proceed = Publishing._proceed
        monkeypatch.setattr(Publishing, '_proceed', lambda self: (change(yard), real_proceed(self))[1])
    from sawe_orca.review_transport import NotAllowed  # what the publisher raises when it is told not to go on
    raised, real_init = [], NotAllowed.__init__
    monkeypatch.setattr(NotAllowed, '__init__', lambda self, *a, **k: (raised.append(1), real_init(self, *a, **k))[1])
    code, out = yard.publish_with(dispatch, TEXT, grant)
    assert code != 0 and yard.posted == [], out
    assert bool(raised) is (when == 'sending')  # otherwise the publisher was not even asked
    calls = yard.journal.calls(yard.record(dispatch)['operation_id'])
    if when in ('reserved', 'sending'):
        assert out['reason'] == 'configuration_changed', out
        call, = calls
        assert call['unsent'] == 'configuration_changed' and call['intent']['configuration'] == grant['configuration'], call
    else:
        assert calls == []
        assert change is gone or ('the configuration changed' if when == 'connected'
                                  else f'another configuration: {MATERIAL[change]}') in json.dumps(out), out
        assert str(yard.path) not in json.dumps(out.get('notes', '')), out


@needs_opa
@pytest.mark.parametrize('change', SAME, ids=name)
def test_what_is_not_material_does_not_hold_a_publication(to_publish, change):
    yard, dispatch, grant = to_publish
    change(yard)
    code, out = yard.publish_with(dispatch, TEXT, grant)
    assert code == 0 and len(yard.posted) == 1, out


@needs_opa
def test_a_publication_is_not_made_by_what_was_loaded_before(to_publish, monkeypatch):
    """Row 7: the grant is of the new one, that is on the disk; what was loaded is the old one."""
    yard, dispatch, grant = to_publish
    was = (yard.path / 'profiles/p.json').read_bytes()
    limit(yard)
    grant = {**grant, 'configuration': now(yard).told(grant['capabilities'])}
    (yard.path / 'profiles/p.json').write_bytes(was)
    real = Publishing._observe
    monkeypatch.setattr(Publishing, '_observe', lambda self, action: (limit(yard), real(self, action))[1])
    code, out = yard.publish_with(dispatch, TEXT, grant)
    assert code == 2 and yard.posted == [], out


@needs_opa
def test_a_grant_without_it_is_still_a_grant_and_not_where_it_is_asked(yard):
    yard.authorize()
    code, out = yard.dispatch(*argv())
    assert code == 0, out
    with pytest.raises(AuthorizationError, match='names no configuration'):
        check_configuration({}, None, bound=True)


@pytest.mark.parametrize('told', [None, {}, [], 'x', {'schema': 'sawe.effective-configuration@2'}])
def test_a_configuration_that_is_not_understood_covers_nothing(yard, told):
    with pytest.raises(AuthorizationError):
        check_configuration({'configuration': told, 'capabilities': ['dispatch_reviewer']}, now(yard))
    with pytest.raises(AuthorizationError):
        check_configuration({'configuration': now(yard).told(['a'])}, None)


def test_the_parts(yard):
    assert set(now(yard).told(['dispatch_reviewer'])) == {'schema', *PARTS}


@needs_opa
@pytest.mark.parametrize('changed', [False, True])
def test_the_document_domain_is_held_to_it_without_a_change_in_the_kernel(tmp_path, capsys, changed):
    from sawe.layout import ConfigLayout
    from test_documents import Library
    library = Library(tmp_path, capsys)
    for name in ('extract_structure', 'validate_structure', 'correct_structure', 'validate_structure'):
        library.do(name)
    layout = ConfigLayout(library.path)
    profile = Composition([library.host]).resolve(layout.profile('documents'), layout.domains_dir)[0]
    options = library.authorize(configuration=profile.configuration.told(['export_document']))
    if changed:
        file = profile.configuration.domain.policy.file
        file.write_text(file.read_text() + '\n# another\n')
    out = library.do('export_document', code=2 if changed else 0, options=options)
    assert out.get('reasons') == (['EXPORT_NOT_AUTHORIZED'] if changed else None)


@needs_opa
def test_a_dispatch_is_not_slower_than_the_gate_allows(yard, desk, monkeypatch):
    """§9: 100 ms for a dispatch, so 20 for each check. The fastest of some is what a check takes, whatever else is running."""
    assert desk()[0] == 0
    yard.grant.write_bytes(desk.output.read_bytes())
    asked, real = [], effective.Configuration.check
    monkeypatch.setattr(effective.Configuration, 'check', lambda self, a: (asked.append(1), real(self, a))[1])
    assert yard.dispatch(*argv())[0] == 0
    grant, configuration, took = json.loads(yard.grant.read_text()), now(yard), []
    for _ in range(20):
        start = time.perf_counter()
        real(configuration, grant)
        took.append(time.perf_counter() - start)
    assert 1 <= len(asked) <= 5 and len(asked) * min(took) < 0.1


# The review of the specification (R184) -------------------------------------------------------------------------------

def test_what_python_leaves_behind_is_no_code(tmp_path):
    package = tmp_path / 'p'
    (package / '__pycache__').mkdir(parents=True)
    (package / 'a.py').write_text('1')
    was = effective.implementation({'p': package})
    (package / '__pycache__/a.cpython-313.pyc.4242').write_text('half')
    (package / '.DS_Store').write_text('x')
    assert effective.implementation({'p': package}) == was
    (package / 'b.clp').write_text('')
    assert effective.implementation({'p': package}) != was


@pytest.mark.parametrize('names', [None, [], 'dispatch_reviewer', ['dispatch_reviewer', 7], ['']])
def test_a_grant_without_a_list_of_capabilities_covers_nothing(yard, names):
    configuration = now(yard)
    with pytest.raises(AuthorizationError, match='list of one or more capabilities'):
        configuration.check({'configuration': configuration.told(['dispatch_reviewer']), 'capabilities': names})


def test_a_capability_that_the_domain_starts_to_declare_is_a_change(yard):
    grant = {'configuration': now(yard).told(['recover_receipt']), 'capabilities': ['recover_receipt']}
    now(yard).check(grant)
    file = yard.path / 'domains/d/domain.json'
    told = json.loads(file.read_text())
    told['capabilities']['recover_receipt'] = {'adapter': 'orca'}
    file.write_text(json.dumps(told))
    with pytest.raises(AuthorizationError, match='bindings$'):
        now(yard).check(grant)


@pytest.mark.parametrize('how', ['attests', 'another runtime'])
def test_it_is_read_again_by_the_rules_of_the_first_time(yard, how):
    configuration = now(yard)
    grant = {'configuration': configuration.told(['dispatch_reviewer']), 'capabilities': ['dispatch_reviewer']}
    configuration.check(grant)
    if how == 'attests':
        yard.with_config(model_and_account_verified=True)
    else:
        object.__setattr__(configuration, 'select', lambda domain: object())
    with pytest.raises(AuthorizationError, match='could not be read: ProfileError'):
        configuration.check(grant)


def test_the_command_shows_what_a_grant_by_hand_says(yard, capsys):
    asked = ['configuration', '--profile', 'p', '--config-dir', str(yard.path)]
    assert grants.main([*asked, '--capability', 'publish_review', '--capability', 'dispatch_reviewer']) == 0
    told = json.loads(capsys.readouterr().out)
    assert told == {'configuration': now(yard).told(['dispatch_reviewer', 'publish_review'])}
    assert grants.main([*asked, '--capability', 'nothing']) == 1 and 'nothing' in capsys.readouterr().out


@needs_opa
def test_a_document_is_not_exported_if_it_changes_after_the_recheck(tmp_path, capsys, monkeypatch):
    from sawe.layout import ConfigLayout
    from test_documents import Library, demo
    library = Library(tmp_path, capsys)
    library.ready()
    layout = ConfigLayout(library.path)
    configuration = Composition([library.host]).resolve(layout.profile('documents'), layout.domains_dir)[0].configuration
    options = library.authorize(configuration=configuration.told(['export_document']))
    real = demo.DocumentsHost._recheck

    def recheck(self, *args):
        found = real(self, *args)
        file = configuration.domain.policy.file
        file.write_text(file.read_text() + '\n# another\n')
        return found
    monkeypatch.setattr(demo.DocumentsHost, '_recheck', recheck)
    out = library.do('export_document', code=1, options=options)
    assert out['type'] == 'NotStarted' and not (library.document / 'export.json').exists(), out


@pytest.mark.parametrize('when', [None, 'observation', 'recheck', 'start'])
def test_a_dispatch_without_a_purpose_is_held_to_it_at_the_same_points(tmp_path, cfg, monkeypatch, when):  # noqa: F811
    changed, calls, told = [], [], {'schema': effective.SCHEMA}
    orca, github = clients(cfg, calls=calls)
    others = orca.runner
    orca.runner = lambda args: of_run(args, tasks=[cfg['task_id']]) if args[2] in ('run-current', 'task-list') else others(args)
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain({**cfg, 'configuration': told}, journal, orca, github,
                        still=lambda: 'given under another configuration: policy' if changed else None)
    action = Action('dispatch_developer', domain.target)
    if when == 'observation':
        changed.append(1)
        assert domain.observe(action)['authorized'] is False
        assert 'configuration: policy' in domain.notes[-1]['text']
        return
    assert domain.observe(action)['authorized'] is True
    if when == 'recheck':
        changed.append(1)
    elif when == 'start':
        real = Journal.begin_attempt
        monkeypatch.setattr(Journal, 'begin_attempt', lambda self, *a, **k: (real(self, *a, **k), changed.append(1))[0])
    if when is None:
        domain.execute(action)
    else:
        with pytest.raises((JournalError, NotStarted), match='configuration'):
            domain.execute(action)
    row, = journal.every()
    # The last check comes before the attempt; only what changes after it is stopped at the start, and said so.
    assert ('configuration_changed' in json.dumps(journal.events(row['operation_id']))) is (when == 'start')
    assert len(calls) == (when is None) and row['state'] == ('submitted' if when is None else 'not_committed')
    assert json.loads(row['expectation'])['authority'] == {'configuration': told}


def test_what_a_publication_said_before_is_not_said_again(yard, monkeypatch):
    """R184-04: the notes are of the last observation, and a publisher that does not ask says that it expired."""
    from sawe_orca import publishing
    judged = publishing.Publishing(None, None, None, {}, None)
    assert judged._last is None
    judged._notes = [{'stage': 'observation', 'text': 'old'}]
    with pytest.raises(AttributeError):  # one that could not be made says nothing of the one before
        judged._observe(None)
    assert judged._notes == []
    judged._notes = [{'stage': 'observation', 'text': 'old'}]
    monkeypatch.setattr(judged, '_examined', lambda action: ({'already_called': True}, {}, []))
    judged.profile = type('P', (), {'configuration': None})
    judged._observe(None)
    assert judged._notes == []


# What the implementation adds to the prototype -------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('told', [None, {}, 'more', 'less', 'version', 'capabilities'], ids=str)
def test_a_form_that_is_not_known_starts_and_sends_nothing(given, told):
    """Row 9, for both ways to dispatch."""
    grant = json.loads(given.grant.read_text())
    of = grant['configuration']
    changed = {'more': {**of, 'x': 'y'}, 'less': {k: v for k, v in of.items() if k != 'policy'},
               'version': {**of, 'schema': 'sawe.effective-configuration@2'}}
    grant['configuration'] = changed.get(told, told) if isinstance(told, str) and told != 'capabilities' else of if told else told
    if told == 'capabilities':
        grant['capabilities'] = 'dispatch_reviewer'
    given.grant.write_text(json.dumps(grant))
    code, out = given.dispatch(*argv())
    assert code != 0 and given.started == [], out


@needs_opa
@pytest.mark.parametrize('told', ['more', 'less', 'version', None])
def test_a_form_that_is_not_known_publishes_nothing(to_publish, told):
    yard, dispatch, grant = to_publish
    of = grant['configuration']
    changed = {'more': {**of, 'x': 'y'}, 'less': {k: v for k, v in of.items() if k != 'policy'},
               'version': {**of, 'schema': 'sawe.effective-configuration@2'}, None: None}
    code, out = yard.publish_with(dispatch, TEXT, {**grant, 'configuration': changed[told]})
    assert code == 2 and yard.posted == [], out


@pytest.mark.parametrize('content', [b'\xff\xfe', b'{', b'[]', b'{"schema_version": 1}'], ids=['no text', 'half', 'list', 'less'])
def test_one_that_cannot_be_read_again_is_a_refusal_and_no_other_error(yard, content):
    configuration = now(yard)
    grant = {'configuration': configuration.told(['dispatch_reviewer']), 'capabilities': ['dispatch_reviewer']}
    for file in ('profiles/p.json', 'domains/d/domain.json'):
        was = (yard.path / file).read_bytes()
        (yard.path / file).write_bytes(content)
        with pytest.raises(AuthorizationError, match='^the configuration could not be read: [A-Za-z]+$'):
            configuration.check(grant)
        (yard.path / file).write_bytes(was)
    configuration.check(grant)


def copied(tmp_path):
    """A runtime whose code is a copy that can be changed."""
    package = tmp_path / 'copy/sawe_dev'
    package.mkdir(parents=True)
    (package / 'rules.clp').write_text('1')
    return package


def test_what_is_loaded_is_the_code_of_then(yard, tmp_path):
    """Code that is replaced while a process runs is not what it does (D-C3G-6): neither grant is good for it."""
    package = copied(tmp_path)

    class Runtime(OrcaRuntime):
        code = {**OrcaRuntime.code, 'sawe_dev': package}
    old, runtime = now(yard), Runtime()
    old = effective.Configuration(old.profile, old.domain, old.domains_dir, runtime)
    names = ['dispatch_reviewer']
    of_old = {'configuration': old.told(names), 'capabilities': names}
    old.check(of_old)
    (package / 'rules.clp').write_text('2')
    of_new = {'configuration': effective.Configuration(old.profile, old.domain, old.domains_dir, runtime).told(names), 'capabilities': names}
    for grant in (of_old, of_new):
        with pytest.raises(AuthorizationError, match='another configuration: implementation$'):
            old.check(grant)


def test_the_code_is_of_the_three_packages(yard, monkeypatch):
    asked = []
    monkeypatch.setattr(effective, 'implementation', lambda code: asked.append(code) or 'x')
    now(yard).hold()
    assert {name: place.name for name, place in asked[0].items()} == {n: n for n in ('sawe', 'sawe_dev', 'sawe_orca')}
    assert all((place / '__init__.py').is_file() for place in asked[0].values())


@pytest.mark.parametrize('code', [None, {'gone': Path('/nowhere/at/all')}], ids=['says nothing', 'is not there'])
def test_a_runtime_that_does_not_say_where_its_code_is_serves_no_such_grant(yard, code):
    """C3G-05. It goes on serving one that names no configuration."""
    runtime = type('Runtime', (), {'code': code} if code else {})()
    was = now(yard)
    configuration = effective.Configuration(was.profile, was.domain, was.domains_dir, runtime)
    check_configuration({}, configuration)
    with pytest.raises(AuthorizationError, match='could not be read'):
        configuration.check({'configuration': was.told(['a']), 'capabilities': ['a']})


def keys(*places):
    """The names that are read of ``config``, in ``config.get("…")``, ``config["…"]`` or through ``profile.config``."""
    found = set()
    for place in places:
        for file in sorted(place.rglob('*.py')) if place.is_dir() else [place]:
            for node in ast.walk(ast.parse(file.read_text())):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get' and node.args:
                    of, name = node.func.value, node.args[0]
                elif isinstance(node, ast.Subscript):
                    of, name = node.value, node.slice
                else:
                    continue
                if (getattr(of, 'attr', None) or getattr(of, 'id', None)) == 'config' and isinstance(name, ast.Constant):
                    found.add(name.value)
    return found


def test_every_key_that_is_read_of_a_profile_is_material_or_said_not_to_be():
    """C3G-03"""
    read = keys(*OrcaRuntime.code.values())
    assert {'repository', 'worker_limit', 'acp_validator', 'operations', 'report_stages', 'integration_branches'} <= read
    kept = OrcaRuntime.material(dict.fromkeys([*read, 'unknown'], 1))
    assert set(kept) == {*read, 'unknown'} - set(IMMATERIAL) and set(IMMATERIAL) <= read
    # And none of those is read by what dispatches, publishes, recovers or says what an agent may do.
    here = OrcaRuntime.code['sawe_orca']
    assert not keys(*(here / n for n in ('adapter.py', 'publishing.py', 'preflight.py', 'recovery.py', 'permissions'))) & set(IMMATERIAL)


@needs_opa
@pytest.mark.parametrize('changed', [False, True])
def test_what_the_command_shows_is_taken_in_a_grant_by_hand(yard, capsys, changed):
    """C3G-09. It writes nothing, asks nobody and opens no journal."""
    before = {f: f.read_bytes() for f in yard.path.rglob('*') if f.is_file()}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(grants, 'JournalReading', lambda *a, **k: pytest.fail('the journal was opened'))
        patch.setattr('subprocess.run', lambda *a, **k: pytest.fail('a program was run'))
        assert grants.main(['configuration', '--profile', 'p', '--capability', 'dispatch_reviewer', '--config-dir', str(yard.path)]) == 0
    told = json.loads(capsys.readouterr().out)
    assert {f: f.read_bytes() for f in yard.path.rglob('*') if f.is_file()} == before
    yard.authorize(**told)
    if changed:
        policy(yard)
    code, out = yard.dispatch(*argv())
    assert (code == 0, len(yard.started)) == (not changed, int(not changed)), out


def test_the_command_takes_the_three_that_only_end_an_operation(yard, capsys):
    for capability in ('recover_receipt', 'settle_not_started', 'abandon_operation'):
        assert grants.main(['configuration', '--profile', 'p', '--config-dir', str(yard.path), '--capability', capability]) == 0
        assert json.loads(capsys.readouterr().out) == {'configuration': now(yard).told([capability])}


@pytest.mark.parametrize('good', [True, False])
def test_an_operation_is_registered_and_given_up_only_under_it(tmp_path, capsys, good):
    """The note of §6: ``operation register`` and ``operation close``."""
    desk = Desk(tmp_path, capsys)
    layout = cli.ConfigLayout(tmp_path)
    configuration = Composition([OrcaRuntime()]).resolve(layout.profile('p'), layout.domains_dir)[0].configuration
    of = {name_: configuration.told([name_]) if good else {**configuration.told([name_]), 'policy': 'another'}
          for name_ in ('dispatch_developer', 'abandon_operation')}
    dispatch = desk.host.dispatch(1, 'developer')
    execution = desk.register(dispatch)['expectation']['execution']
    desk.host.finish(dispatch)
    out = desk.close(dispatch, code=0 if good else 1, bound=('pr', PR), configuration=of['abandon_operation'])
    assert good or 'another configuration: policy' in out['message'], out
    second = desk.host.dispatch(2, 'developer')
    desk.authorize({**execution, 'task': 'task_000000000002'}, configuration=of['dispatch_developer'])
    told = desk.run('--authorization', str(tmp_path / 'a.json'), 'operation', 'register', f'{REPO}#{ISSUE}', '--profile', 'p',
                    '--dispatch', second, '--purpose', 'implementation')['expectation']['authority']
    assert told['status'] == ('covered' if good else 'not_covered'), told
    assert good or 'another configuration: policy' in told['reason']


@needs_opa
@pytest.mark.parametrize('undelivered', [False, True], ids=['not started', 'undelivered'])
def test_an_attempt_is_settled_only_under_it_and_grants_settle_does_not_write_it(tmp_path, capsys, undelivered):
    yard = Refuses(tmp_path, capsys)
    yard.undelivered = undelivered
    op, _ = yard.refused()
    yard.older()
    _, told, _ = yard.settle(op)
    path = yard.path / 'host/settle.json'
    grant = json.loads(path.read_text())
    assert 'configuration' not in grant  # D-C3G-8
    of = now(yard).told(grant['capabilities'])
    path.write_text(json.dumps({**grant, 'configuration': {**of, 'profile': 'another'}}))
    assert yard.pasted(told['command'], code=1)['code'] == 'authorization_required'
    path.write_text(json.dumps({**grant, 'configuration': of}))
    yard.pasted(told['command'])


@pytest.mark.parametrize('good', [True, False])
def test_a_receipt_is_recovered_only_under_it(yard, tmp_path, good):
    """R185-04: through ``OrcaRuntime.recover``, which writes the receipt or does not."""
    journal, fake = Journal(tmp_path / 'other.db'), Fake(d9=full('d9'))
    op, record = uncertain(journal), observed(fake, 'd9')
    yard.with_config(repository='demo/repo')
    configuration = now(yard)
    profile = replace(configuration.profile, configuration=configuration)
    of = configuration.told(['recover_receipt'])
    grant = recovery_grant(journal, op, record, configuration=of if good else {**of, 'policy': 'another'})
    runtime = OrcaRuntime(orca=Orca(runner=fake), github=GitHub(runner=lambda args: pytest.fail('GitHub was asked')))
    answer = runtime.recover(journal, profile, journal.get(op), 'd9', 'it is mine', grant)
    assert journal.get(op)['state'] == ('submitted' if good else 'uncertain'), answer
    assert good or answer['code'] == 'authorization_required'


# The review of the implementation (R185) -------------------------------------------------------------------------------

def test_the_command_refuses_a_profile_of_another_domain(tmp_path, capsys):
    """R185-01"""
    from test_documents import Library
    library = Library(tmp_path, capsys)
    code = grants.main(['configuration', '--profile', 'documents', '--capability', 'export_document', '--config-dir', str(library.path)])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and 'is not served here' in out['message'] and 'configuration' not in out, out


def test_a_policy_that_is_replaced_is_not_the_one_that_was_loaded(yard):
    """R185-02: neither the grant of the old one nor the grant of the new one is good for who loaded the old one."""
    names, held = ['dispatch_reviewer'], now(yard)
    held.hold()
    of_old = {'configuration': held.told(names), 'capabilities': names}
    held.check(of_old)
    policy(yard)
    assert held.told(names) == of_old['configuration']
    of_new = {'configuration': now(yard).told(names), 'capabilities': names}
    now(yard).check(of_new)
    for grant in (of_old, of_new):
        with pytest.raises(AuthorizationError, match='another configuration: policy$'):
            held.check(grant)


@needs_opa
@pytest.mark.parametrize('names', [True, False])
def test_the_code_is_only_read_for_a_grant_that_names_its_configuration(yard, monkeypatch, names):
    """R185-03: it is held when the profile is resolved, before anything else is read, and never without the field."""
    yard.authorize(**({'configuration': now(yard).told(['dispatch_reviewer'])} if names else {}))
    asked, real, resolved = [], effective.implementation, Composition.resolve
    monkeypatch.setattr(effective, 'implementation', lambda code: asked.append('code') or real(code))
    monkeypatch.setattr(Composition, 'resolve', lambda *a: (resolved(*a), asked.append('resolved'))[0])
    transports = yard.transports()['github'].runner
    monkeypatch.setattr(yard, 'gh', lambda args: asked.append('github') or transports(args))
    assert yard.dispatch(*argv())[0] == 0
    assert asked[:3] == ['resolved', 'code', 'github'] if names else 'code' not in asked, asked
    assert 'github' in asked


@pytest.mark.parametrize('when', [None, 'before', 'observation', 'recheck', 'start'])
def test_the_dispatch_without_a_purpose_is_held_to_the_real_one(yard, cfg, monkeypatch, tmp_path, when):  # noqa: F811
    """As the one above, through the runtime and with a configuration that is on the disk."""
    calls, parameters = [], {k: cfg.pop(k) for k in ('repository', 'issue', 'task_id', 'worktree', 'agent', 'model')}
    orca, github = clients(parameters, calls=calls)
    others = orca.runner
    orca.runner = lambda args: of_run(args, tasks=[parameters['task_id']]) if args[2] in ('run-current', 'task-list') else others(args)
    yard.with_config(repository=parameters['repository'])
    runtime, layout = OrcaRuntime(orca=orca, github=github), cli.ConfigLayout(yard.path)
    profile = Composition([runtime]).resolve(layout.profile('p'), layout.domains_dir)[0]
    target = f"{parameters['repository']}#1"
    grant = {**cfg, 'authority_id': 'h', 'profile': 'p', 'target': target, 'capabilities': ['dispatch_developer'],
             'parameters_digest': parameters_digest(parameters), 'configuration': profile.configuration.told(['dispatch_developer'])}
    journal = Journal(tmp_path / 'j.db')
    make = lambda: runtime._dispatcher('dispatch_developer', profile, grant, parameters, journal)  # noqa: E731
    if when == 'before':
        policy(yard)
        with pytest.raises(AuthorizationError, match='another configuration: policy$'):
            make()
        return
    capability, action = make(), Action('dispatch_developer', target)
    if when == 'observation':
        policy(yard)
        assert capability.observe(action)['authorized'] is False
        return
    assert capability.observe(action)['authorized'] is True
    if when == 'recheck':
        policy(yard)
    elif when == 'start':
        real = Journal.begin_attempt
        monkeypatch.setattr(Journal, 'begin_attempt', lambda self, *a, **k: (real(self, *a, **k), policy(yard))[0])
    if when is None:
        capability.execute(action)
    else:
        with pytest.raises((JournalError, NotStarted), match='configuration'):
            capability.execute(action)
    row, = journal.every()
    # The last check comes before the attempt; only what changes after it is stopped at the start, and said so.
    assert ('configuration_changed' in json.dumps(journal.events(row['operation_id']))) is (when == 'start')
    assert len(calls) == (when is None) and row['state'] == ('submitted' if when is None else 'not_committed')
    assert json.loads(row['expectation'])['authority'] == {'configuration': grant['configuration']}
