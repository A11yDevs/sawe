"""What is checked before a dispatch (#116, #118; PR B of 1.2.0): B-01 to B-13 of docs/specs/1.2.0/especificacao.md.

The terminal, the model and the profile, each before anything is started or a human types an authorization; what Orca says
of a start that it refused; and the text that a task needs. Orca, GitHub, OpenCode and agy are simulated (``conftest``
takes their programs away): no worker is started.
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, PR, REPO
from orca_fixtures import Knows, of_run, worker, worktree
from sawe import Action, coordination, reconciliation
from sawe.engine import Capability, Decision, Engine
from sawe.journal import Journal, JournalError, ResourceBusyError, StaleError
from sawe.work_unit import ResourceRef
from sawe_dev.operations import purpose
from sawe_orca import adapter, permissions, preflight, publishing
from sawe_orca.antigravity import Antigravity
from sawe_orca.dispatch_pilot import CAPABILITIES
from sawe_orca.evidence import collect_reports, structural_reasons
from sawe_orca.opencode import OpenCode
from sawe_orca.github import GitHubError
from sawe_orca.orca import Inventory, Orca, OrcaError, OrcaMismatch, homeless
from sawe_orca.permissions import AGY, OPENCODE, brief, judge, rules
from sawe_orca.runtime import OrcaRuntime
from sawe_orca.transcript import RuntimeEvidenceError
from test_dispatch_contracts_and_pilot import AGENT, FIXTURE, SELECTOR, TASK, TREE, Yard, argv, material
from test_documents import needs_opa
from test_grants import desk, refused, unflushed  # noqa: F401 - fixtures of the command that writes an authorization
from test_managed import MODEL, OPERATIONS
from test_orca import cfg, clients  # noqa: F401 - the configuration of a dispatch without a purpose
from test_permissions import Ruled
from test_v080_frente_a import Scoped

HOME = str(Path.home())
SIMILAR = [f'{MODEL}-{x}' for x in ('low', 'medium', 'high', 'xhigh', 'max', 'mini')]


class Early(Scoped):
    """A pilot whose ``worker-start`` may answer something else, and whose agents list models."""

    refusal = None     # what ``worker-start`` answers, if it does not start
    made = None        # what ``dispatch-show`` answers
    listed = None      # what ``opencode models`` and ``agy models`` print, if they are asked

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.models_asked = []

    def orca(self, args):
        if args[1:3] == ['orchestration', 'dispatch-show']:
            assert args[3:] == ['--task', TASK, '--json']
            if isinstance(self.made, Exception):
                raise self.made
            return self.made
        if args[1:3] == ['orchestration', 'worker-start'] and self.refusal is not None:
            self.started.append(args)
            return self.refusal(args) if callable(self.refusal) else self.refusal
        return super().orca(args)

    def models(self, args, directory=None):
        self.models_asked.append((tuple(args[1:]), directory))
        if isinstance(self.listed, Exception):
            raise self.listed
        return self.listed

    def live(self, *args, agent=AGENT, live=True, **change):
        """The dispatch of the review, authorized for that agent."""
        self.authorize(asked=material(agent=agent, **{k: v for k, v in change.items() if k in ('supersedes',)}))
        runtime = self.runtime(CAPABILITIES)
        if self.listed is not None:
            runtime.model_readers = {OPENCODE: OpenCode(runner=self.models), AGY: Antigravity(runner=self.models)}
        return self.dispatch(*argv(live=live, **{'--agent': agent}), *args, runtime=runtime)

    def operation(self):
        """The last operation and its last attempt: (id, state, state of the attempt)."""
        row = self.journal.every()[-1]
        return row['operation_id'], row['state'], self.journal.attempts(row['operation_id'])[-1]['state']

    def older_policy(self):
        """The policy of a host that was copied from 1.1.0."""
        path = self.path / 'domains/d/guard.rego'
        path.write_text('\n'.join(x for x in path.read_text().splitlines() if 'terminal_of_run' not in x and 'model_listed' not in x))


@pytest.fixture
def yard(tmp_path, capsys):
    return Early(tmp_path, capsys)


def nothing_recorded(yard):
    return yard.started == [] and yard.journal.every() == []


# B-01: the Run of the terminal ------------------------------------------------------------------------------------

def test_B01_the_run_is_asked_where_and_as_whoever_calls(tmp_path, monkeypatch):
    """The same directory and the same environment that ``worker-start`` has: they are how Orca knows the terminal."""
    program = tmp_path / 'orca'
    program.write_text(f'#!{sys.executable}\nimport json, os, sys\nprint(json.dumps({{"ok": True, "result": {{"dispatchId": "d", "runId":'
                       ' " ".join([sys.argv[2], os.getcwd(), *(os.environ.get(k, "-") for k in ("ORCA_TERMINAL_HANDLE", "ORCA_PANE_KEY"))])}}))')
    program.chmod(0o755)
    monkeypatch.setenv('ORCA_TERMINAL_HANDLE', 'term_1')
    monkeypatch.setenv('ORCA_PANE_KEY', 'pane_1')
    monkeypatch.chdir(tmp_path)
    orca, here = Orca(str(program)), f'{os.path.realpath(tmp_path)} term_1 pane_1'
    assert orca.current_run() == f'run-current {here}'
    assert orca.worker_start(task='t', worktree='w', agent='a')['runId'] == f'worker-start {here}'


@pytest.mark.parametrize('result, run', [({'runId': None}, None), ({'runId': 'run_1'}, 'run_1'), ({}, OrcaMismatch),
                                         ({'run': None}, OrcaMismatch), ({'runId': ''}, OrcaMismatch), ({'runId': {'id': 'run_1'}}, OrcaMismatch)])
def test_B01_only_a_null_run_is_no_run(result, run):
    orca = Orca(runner=lambda args: {'ok': True, 'result': result})
    if run is OrcaMismatch:
        with pytest.raises(OrcaMismatch):
            orca.current_run()
    else:
        assert orca.current_run() == run


# B-02 and B-03: the table of the specification --------------------------------------------------------------------

def shaped(result):
    return lambda args: of_run(args) if args[2] == 'run-current' else {'ok': True, 'result': result}


def lists(*tasks, run='run_1', **more):
    return shaped({'tasks': [t if isinstance(t, dict) else {'id': t} for t in tasks], 'runId': run, **more})


def failing(command):
    def run(args):
        if args[2] == command:
            raise OrcaError(f'{command} failed in {HOME}/x')
        return of_run(args, tasks=[])
    return run


PAGE = {'total': 1, 'hasMore': False, 'nextCursor': None}
RIGHT = {
    'the list of the Run has it': lambda args: of_run(args, tasks=['task_1', TASK]),
    'a page of the Run has it': lists(TASK, page={'total': 9, 'hasMore': True, 'nextCursor': '2'}),
    'a page that says nothing has it': lists(TASK, page={})}
WRONG = {
    'no Run': lambda args: of_run(args, None), 'the list of the Run is without it': lambda args: of_run(args, tasks=['task_1']),
    'the list of the Run is empty': of_run}
UNKNOWN = {
    'run-current failed': failing('run-current'), 'task-list failed': failing('task-list'),
    'no runId': lambda args: {'ok': True, 'result': {}},
    'tasks is no list': shaped({'tasks': {'task_1': {}}, 'runId': 'run_1'}), 'no tasks': shaped({'runId': 'run_1'}),
    'an entry without an id': lists('task_1', {'taskId': TASK}), 'an id that is no text': lists({'id': 7}),
    'an entry that is no object': shaped({'tasks': ['task_1'], 'runId': 'run_1'}),
    'not of what Run': shaped({'tasks': [{'id': 'task_1'}]}), 'not of what Run, and it has it': shaped({'tasks': [{'id': TASK}]}),
    'a Run in another form': lists('task_1', run={'id': 'run_1'}), 'a Run in another form has it': lists(TASK, run={'id': 'run_1'}),
    'another Run': lists('task_1', run='run_2'), 'another Run has it': lists(TASK, run='run_2'),
    # R124-05: with a page, the Run has to be the same too, and a task that is not there may be in another page.
    'a page of another Run': lists('task_1', run='run_2', page=PAGE), 'a page of another Run has it': lists(TASK, run='run_2', page=PAGE),
    'a page of no Run has it': shaped({'tasks': [{'id': TASK}], 'page': PAGE}),
    'a page without it': lists('task_1', page=PAGE), 'a page that says nothing': lists('task_1', page=None)}


@pytest.mark.parametrize('answers, of_the_run, verified', [
    *(pytest.param(run, True, True, id=name) for name, run in RIGHT.items()),
    *(pytest.param(run, False, True, id=name) for name, run in WRONG.items()),
    *(pytest.param(run, True, False, id=name) for name, run in UNKNOWN.items())])
def test_B02_B03_only_what_was_seen_says_that_the_terminal_is_of_another_run(answers, of_the_run, verified):
    said = preflight.terminal(Orca(runner=answers), TASK)
    assert (said.refusal is None, said.note is None) == (of_the_run, verified)
    assert HOME not in str(said) and (verified or said.note.startswith('not verified'))


@needs_opa
@pytest.mark.parametrize('bound, tasks, why', [(None, [], 'bound to no Run'), ('run_2', ['task_1'], 'is not a task of the Run')])
def test_B02_a_terminal_of_another_run_dispatches_nothing_and_nothing_is_recorded(yard, bound, tasks, why):
    yard.bound, yard.tasks = bound, tasks
    for live in (False, True):
        code, out = yard.live(live=live)
        assert (code, out['status'], out['reasons']) == (2, 'denied', ['TERMINAL_NOT_OF_RUN']) and why in out['notes'][0]['text'], out
    assert nothing_recorded(yard)


@needs_opa
def test_B02_a_policy_that_does_not_know_the_fact_starts_nothing_either(yard):
    yard.older_policy()
    yard.bound = None
    code, out = yard.live()
    assert code == 1 and 'bound to no Run' in out['message'] and yard.started == []
    assert yard.journal.every()[-1]['state'] == 'not_committed'


@needs_opa
def test_B03_what_could_not_be_verified_is_told_and_dispatched(yard, monkeypatch):
    def another_form(_):
        raise OrcaMismatch('a new form')
    monkeypatch.setattr(Orca, 'current_run', another_form)
    code, out = yard.live()
    assert code == 0 and out['status'] == 'submitted' and len(yard.started) == 1
    assert out['notes'] == [{'stage': 'start', 'text': 'not verified whether this terminal is of the Run of the task: a new form'}]


def test_B02_B07_the_dispatch_without_a_purpose_checks_the_same(tmp_path, cfg):  # noqa: F811
    calls = []
    orca, github = clients(cfg, calls=calls)
    others, terminal = orca.runner, {'run': None, 'tasks': []}
    orca.runner = lambda args: of_run(args, **terminal) if args[2] in ('run-current', 'task-list') else others(args)
    domain = adapter.OrcaDomain({**cfg, 'agent': OPENCODE}, Journal(tmp_path / 'j.db'), orca, github,
                        model_readers={OPENCODE: OpenCode(runner=lambda args, directory: 'other/model\n')})
    action = Action('dispatch_developer', domain.target)
    facts = domain.observe(action)
    assert (facts['terminal_of_run'], facts['model_listed'], len(domain.notes)) == (False, False, 2)
    with pytest.raises(JournalError, match='bound to no Run.*is not in the list of models'):
        domain.execute(action)
    terminal.update(run='run_1', tasks=[cfg['task_id']])
    assert domain.observe(action)['terminal_of_run'] is True and calls == []


# B-04: a refusal that says that nothing changed -------------------------------------------------------------------

def said_no(**data):
    return {'ok': False, 'error': {'code': 'consumer_fenced', 'message': 'no', **({'data': data} if data else {})}}


@needs_opa
def test_B04_what_orca_says_it_did_not_start_is_not_committed_and_its_work_dispatched_again(yard):
    yard.refusal = said_no(effectsApplied=False)
    yard.made = AssertionError('there is nothing more to ask')
    code, out = yard.live()
    op, *states = yard.operation()
    assert code == 1 and out['type'] == 'NotStarted' and 'consumer_fenced' in out['message'], out
    assert states == ['not_committed', 'not_committed'] and yard.journal.pending() == []
    assert op in json.dumps(out) and 'settle' not in json.dumps(out)
    events = yard.journal.events(op)
    assert [e['kind'] for e in events] == ['intended', 'attempt', 'not_committed']
    assert json.loads(events[-1]['detail'])['attempt_id'] == yard.journal.attempts(op)[-1]['attempt_id']
    assert json.loads(events[-1]['detail'])['evidence'] == {'source': 'orca', 'effects_applied': False, 'code': 'consumer_fenced'}
    yard.refusal = None
    code, out = yard.live('--supersedes', op, supersedes=op)
    assert code == 0 and out['status'] == 'submitted' and len(yard.started) == 2


@needs_opa
@pytest.mark.parametrize('answer', [
    said_no(), said_no(effectsApplied=0), said_no(effectsApplied=None), said_no(effectsApplied='false'), said_no(effectsApplied=True),
    said_no(other=False), {'ok': False, 'error': {'effectsApplied': False}}, {'ok': True, 'result': {}, 'error': {'data': {'effectsApplied': False}}},
    {'error': {'data': {'effectsApplied': False}}}], ids=lambda a: json.dumps(a)[:70])
def test_B04_in_any_other_form_it_stays_uncertain(yard, answer):
    yard.refusal, yard.made = answer, {'ok': True, 'result': {'dispatch': None}}
    code, out = yard.live()
    op, *states = yard.operation()
    assert code == 1 and states == ['uncertain', 'uncertain'] and f'settle {op}' in json.dumps(out)


@needs_opa
def test_B04_what_another_command_did_not_change_says_nothing_of_the_start(yard):
    yard.refusal, yard.made = said_no(), said_no(effectsApplied=False)
    yard.live()
    assert yard.operation()[1:] == ('uncertain', 'uncertain')


@pytest.mark.parametrize('code', [0, 1])
@pytest.mark.parametrize('data, untouched', [('{"effectsApplied": false}', True), ('{"effectsApplied": 0}', False), ('{}', False), ('null', False)])
def test_B04_the_answer_is_read_whatever_the_program_exits_with(tmp_path, code, data, untouched):
    program = tmp_path / 'orca'
    program.write_text(f"#!/bin/sh\necho '{{\"ok\": false, \"error\": {{\"code\": \"c\", \"data\": {data}}}}}'\nexit {code}\n")
    program.chmod(0o755)
    with pytest.raises(OrcaError) as failed:
        Orca(str(program)).worker_start(task='t', worktree='w', agent='a')
    assert (failed.value.code, failed.value.untouched) == ('c', untouched)


@needs_opa
@pytest.mark.parametrize('ok', [None, 'null', '0', 'true', '"false"'], ids=str)
def test_B04_an_answer_that_is_no_refusal_stays_uncertain_whatever_it_says_was_not_changed(yard, ok):
    """R124-01: the program failed, and only ``ok: false`` makes a refusal of what it printed."""
    program = yard.path / 'orca'
    said = ', '.join([*([] if ok is None else [f'"ok": {ok}']), '"error": {"code": "c", "data": {"effectsApplied": false}}'])
    program.write_text(f"#!/bin/sh\necho '{{{said}}}'\nexit 1\n")
    program.chmod(0o755)
    yard.refusal = lambda args: Orca(str(program)).worker_start(task=TASK, worktree='w', agent=AGENT)
    yard.made = {'ok': True, 'result': {'dispatch': None}}
    code, out = yard.live()
    op, *states = yard.operation()
    assert code == 1 and 'exited 1 (c)' in out['message'] and states == ['uncertain', 'uncertain'] and f'settle {op}' in json.dumps(out)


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


# B-05: the cause that Orca has ------------------------------------------------------------------------------------

def made(dispatch='ctx_new', failure=f'model not found: x/y\n  in {HOME}/work', **change):
    return {'ok': True, 'result': {'dispatch': {'id': dispatch, 'task_id': TASK, 'status': 'failed', 'last_failure': failure, **change}}}


@needs_opa
def test_B05_a_start_that_failed_tells_what_orca_says_of_its_dispatch(yard):
    yard.refusal, yard.made = said_no(), made()
    code, out = yard.live()
    assert code == 1 and out['type'] == 'OrcaError' and 'consumer_fenced' in out['message']
    assert (out['dispatch'], out['cause']) == ('ctx_new', 'model not found: x/y in ~/work') and 'model not found' not in out['message']
    op, *states = yard.operation()
    assert states == ['uncertain', 'uncertain']  # it tells, and decides nothing
    assert [e['kind'] for e in yard.journal.events(op)] == ['intended', 'attempt', 'uncertain', 'dispatch_seen']  # recorded first
    assert json.loads(yard.journal.events(op)[-1]['detail']) == {
        'attempt_id': yard.journal.attempts(op)[-1]['attempt_id'], 'dispatch_id': 'ctx_new'}


SECRETS = ['ghp_ONLYSYNTHETIC0000', 'sk-ONLYSYNTHETIC0000', 'github_pat_ONLYSYNTHETIC00', 'MARKERONE', 'MARKERTWO', 'MARKERTHREE',
           'MARKERFOUR', 'MARKERFIVE', 'MARKERSIX', 'MARKERSEVEN']
SECRET_TEXT = ('model not found: x/y; token=MARKERONE API_KEY: "MARKERTWO" {"client_secret":"MARKERTHREE"} Authorization: Bearer MARKERFOUR'
               ' https://me:MARKERFIVE@host/a?signature=MARKERSIX&b=1 password = \'MARKERSEVEN\' ghp_ONLYSYNTHETIC0000'
               ' sk-ONLYSYNTHETIC0000 github_pat_ONLYSYNTHETIC00 /opt/other/place \x1b[2J end')


@needs_opa
def test_R124_04_the_text_of_orca_is_shown_without_credentials_and_never_recorded(yard):
    """D-120-12. Every value here is made up."""
    yard.refusal, yard.made = said_no(), made(failure=SECRET_TEXT)
    code, out = yard.live()
    op = yard.operation()[0]
    assert code == 1 and out['cause'].startswith('model not found: x/y; token=***') and '\x1b' not in out['cause']
    assert not [x for x in SECRETS if x in json.dumps(out)]
    kept = json.dumps([yard.journal.get(op), yard.journal.attempts(op), yard.journal.events(op)])
    assert not [x for x in (*SECRETS, 'model not found', '/opt/other', '\\u001b') if x in kept]


@needs_opa
def test_R124_04_an_id_that_is_none_is_not_recorded(yard):
    yard.refusal, yard.made = said_no(), made('token=MARKERONE and more')
    code, out = yard.live()
    assert code == 1 and 'cause' not in out and 'dispatch' not in out
    assert 'MARKERONE' not in json.dumps(yard.journal.events(yard.operation()[0]))


@needs_opa
def test_B05_what_was_there_before_the_call_is_no_cause_of_it(yard):
    yard.extra.append(worker('ctx_old', 'failed', 'exited', TASK))
    yard.refusal, yard.made = said_no(), made('ctx_old')
    out = yard.live()[1]
    assert out['type'] == 'OrcaError' and 'cause' not in out and 'dispatch' not in out


@needs_opa
@pytest.mark.parametrize('answer', [OrcaError('dispatch-show failed'), RuntimeError('dispatch-show failed'), said_no(), {'ok': True, 'result': {}},
                                    {'ok': True, 'result': {'dispatch': None}}, made(failure=None), made(failure={'a': 1}), made(failure=' \n')],
                         ids=str)
def test_B05_without_a_cause_the_first_failure_is_told_as_it_was(yard, answer):
    yard.refusal, yard.made = said_no(), answer
    out = yard.live()[1]
    assert out['message'] == 'unconfirmed Orca response: consumer_fenced: no' and 'cause' not in out


@needs_opa
def test_B05_a_long_cause_is_cut_once_the_home_is_out_of_it(yard):
    yard.refusal, yard.made = said_no(), made(failure=f'{HOME}/' + 'x' * 400)
    assert yard.live()[1]['cause'] == '~/' + 'x' * 298


def test_B05_only_the_home_is_taken_out(monkeypatch):
    monkeypatch.setattr(Path, 'home', lambda: Path('/Users/ana'))
    assert homeless('/Users/ana/x /Users/ana: /Users/anabela/x') == '~/x ~: /Users/anabela/x'
    assert homeless(None) is None
    monkeypatch.setattr(Path, 'home', lambda: Path('/'))
    assert homeless('/a/b') == '/a/b'


# B-06 and B-07: the model -----------------------------------------------------------------------------------------

def opencode(text):
    return OpenCode(runner=lambda args, directory: text)


def test_B06_each_agent_lists_its_models_as_it_was_seen_to():
    asked = []
    reader = OpenCode(runner=lambda args, directory: asked.append((args[1:], directory)) or 'a/b\nopencode-go/x-1\n\n')
    assert reader.models('/w') == ['a/b', 'opencode-go/x-1'] and asked == [(['models'], '/w')]
    reader = Antigravity(runner=lambda args: asked.append(args[1:]) or 'gemini-low\tGemini (Low)\ngemini-high\tGemini (High)\n')
    assert reader.models('/w') == ['gemini-low', 'gemini-high'] and asked[1:] == [['models']]


@pytest.mark.parametrize('reader, text', [
    *((opencode, t) for t in ('', '\n \n', 'No models\n', 'a/b  A model\n', 'a/b\nUpdate available\n', '\x1b[0ma/b\n')),
    *((lambda text: Antigravity(runner=lambda args: text), t) for t in ('', 'gemini-low\n', '\tGemini\n', 'x\tX\nsign in first\n'))])
def test_B06_a_list_that_is_empty_or_of_another_form_verifies_nothing(reader, text):
    with pytest.raises(RuntimeEvidenceError):
        reader(text).models('/')
    for agent in (OPENCODE, AGY):
        said = preflight.model({agent: reader(text)}, agent, 'x/y', '/')
        assert said.refusal is None and said.note.startswith('not verified')


def test_B06_a_program_that_fails_or_is_not_there_verifies_nothing(tmp_path):
    program = tmp_path / 'agent'
    program.write_text('#!/bin/sh\nprintf "a/b\\tB\\n"\nexit 3\n')
    program.chmod(0o755)
    for reader in (OpenCode, Antigravity):
        for executable, why in ((str(program), 'exited 3'), (str(tmp_path / 'none'), 'unavailable')):
            assert why in preflight.model({'x': reader(executable)}, 'x', 'a/b', str(tmp_path)).note
    assert 'no list of the models of pi' in preflight.model({}, 'pi', 'a/b', '/').note


def test_B07_at_most_five_similar_names_are_told():
    said = preflight.model({OPENCODE: opencode('\n'.join(['far/away', *SIMILAR]))}, OPENCODE, MODEL, '/')
    told = said.refusal.partition('similar: ')[2].split(', ')
    assert len(told) == 5 and set(told) <= set(SIMILAR)
    assert 'similar' not in preflight.model({OPENCODE: opencode('far/away')}, OPENCODE, MODEL, '/').refusal


@needs_opa
def test_B07_a_model_that_opencode_does_not_list_is_not_dispatched(yard):
    yard.listed = '\n'.join(SIMILAR)
    code, out = yard.live()
    assert (code, out['reasons']) == (2, ['MODEL_NOT_LISTED']) and SIMILAR[0] in out['notes'][0]['text']
    assert nothing_recorded(yard) and yard.models_asked == [(('models',), TREE)]  # in the worktree
    yard.listed += f'\n{MODEL}'
    code, out = yard.live()
    assert code == 0 and 'notes' not in out


@needs_opa
def test_B07_a_policy_that_does_not_know_the_fact_starts_nothing_either(yard):
    yard.older_policy()
    yard.listed = SIMILAR[0]
    code, out = yard.live()
    assert code == 1 and 'is not in the list of models' in out['message'] and yard.started == []
    assert yard.journal.every()[-1]['state'] == 'not_committed'


@needs_opa
def test_B07_agy_is_warned_of_and_dispatched(yard):
    """D-120-6: the pilot ran with a name that ``agy models`` does not have."""
    yard.listed = '\n'.join(f'{name}\tA name' for name in SIMILAR)
    code, out = yard.live(agent=AGY)
    assert code == 0 and len(yard.started) == 1
    note = {n['text'] for n in out['notes'] if n['stage'] == 'start'}.pop()
    assert len(out['notes']) == 1
    assert 'is not in the list of models' in note and SIMILAR[0] in note


@needs_opa
@pytest.mark.parametrize('listed', ['', RuntimeEvidenceError('opencode unavailable: TimeoutExpired')], ids=['empty', 'failed'])
def test_B06_a_model_that_could_not_be_verified_is_dispatched(yard, listed):
    yard.listed = listed
    code, out = yard.live()
    assert code == 0 and len(yard.started) == 1 and out['notes'][0]['text'].startswith('not verified whether the model exists')


# B-08 and B-09: before a human types ------------------------------------------------------------------------------

@pytest.fixture
def screen(yard, desk, monkeypatch):  # noqa: F811
    """``grants review`` with the models that an agent lists."""
    def ask(listed, agent=AGENT, call=desk, **kwargs):
        yard.listed = listed
        with monkeypatch.context() as patch:
            patch.setattr(preflight, 'model_readers', lambda: {OPENCODE: OpenCode(runner=yard.models), AGY: Antigravity(runner=yard.models)})
            return call(**{'--agent': agent}, **kwargs)
    return ask


def test_B08_a_model_that_opencode_does_not_list_is_not_authorized(yard, desk, screen):  # noqa: F811
    shown = screen('\n'.join(SIMILAR), call=lambda **kwargs: refused(desk, why=SIMILAR[0], **kwargs))
    assert shown == '' and yard.models_asked == [(('models',), os.getcwd())]


@pytest.mark.parametrize('agent, listed, said', [
    (AGENT, MODEL, 'it is in the list of models of opencode'), (AGENT, '', 'not verified whether the model exists'),
    (AGY, f'{MODEL}\tX', 'it is in the list of models of antigravity'), (AGY, f'{SIMILAR[0]}\tX', f'similar: {SIMILAR[0]}'),
    (AGY, f'{SIMILAR[0]}\tX', 'is not in the list'), (AGY, RuntimeEvidenceError('agy unavailable'), 'not verified whether the model exists'),
    ('pi', '', 'no list of the models of pi is read here')])
def test_B08_the_screen_says_what_is_known_of_the_model(screen, agent, listed, said):
    code, out, shown = screen(listed, agent)
    assert code == 0 and out['status'] == 'written' and said in shown


@pytest.mark.parametrize('missing', [['dispatch_reviewer'], ['publish_review'], ['dispatch_reviewer', 'publish_review']])
def test_B09_what_the_domain_does_not_declare_is_not_authorized(yard, desk, missing):  # noqa: F811
    path = yard.path / 'domains/d/domain.json'
    domain = json.loads(path.read_text())
    whole = domain['capabilities']
    path.write_text(json.dumps({**domain, 'capabilities': {k: v for k, v in whole.items() if k not in missing}}))
    code, out, shown = desk()
    assert code == 1 and shown == '' and not desk.output.exists()
    add = json.loads('{' + out['message'].partition('domain.json: ')[2] + '}')
    assert add == {k: whole[k] for k in missing}  # what it says to add is what was missing


def test_B09_a_profile_without_the_contract_is_told_the_key(yard, desk):  # noqa: F811
    yard.with_config(operations={**OPERATIONS, 'contracts': []})
    assert refused(desk, why='Add "technical_review" to operations.contracts') == ''


# B-10: the key that is missing, in the dispatch -------------------------------------------------------------------

@needs_opa
def test_B10_a_dispatch_without_its_contract_says_the_key(yard, monkeypatch):
    yard.with_config(operations={**OPERATIONS, 'contracts': []})
    code, out = yard.live()
    assert (code, out['reasons']) == (2, ['CONTRACT_UNSUPPORTED']) and nothing_recorded(yard)
    assert out['notes'] == [{'stage': 'observation', 'text':
                             'the profile does not ask for the contract of technical_review: add it to operations.contracts'}]
    yard.with_config(operations={**OPERATIONS, 'contracts': ['technical_review']})
    monkeypatch.setattr(adapter.contracted_effects, 'unsupported', lambda contract: 'rules_not_supported')
    code, out = yard.live()
    assert out['reasons'] == ['CONTRACT_UNSUPPORTED'] and 'notes' not in out  # for another reason, that key is not blamed


def test_the_notes_of_a_capability_are_told_whatever_is_decided_and_decide_nothing():
    class Says:
        def __init__(self, allowed):
            self.allowed = allowed

        def evaluate(self, action, facts):
            return Decision(self.allowed, () if self.allowed else ('NO',))
    note = {'stage': 'observation', 'text': 'n'}
    for notes, told in ((lambda: [note], {'notes': [note]}), (list, {}), (None, {})):
        capability = {'c': Capability(lambda _: {}, lambda _: {'done': 1}, notes)}
        assert Engine(Says(False), capability).run(Action('c', 't')) == {'status': 'denied', 'reasons': ['NO'], **told}
        assert Engine(Says(True), capability).run(Action('c', 't')) == {'status': 'observed', 'allowed': True, **told}
        assert Engine(Says(True), capability).run(Action('c', 't'), execute=True) == {'status': 'submitted', 'receipt': {'done': 1}, **told}
    assert Engine(Says(True), {}).run(Action('c', 't')) == {'status': 'denied', 'reasons': ['UNKNOWN_CAPABILITY']}


# R124-03: an authorization that expires while it is all being checked -----------------------------------------------

class Clock:
    """The time of whoever asks, which goes on two hours when something slow happens."""

    def __init__(self, monkeypatch):
        self.late, real = 0, time.time
        monkeypatch.setattr(time, 'time', lambda: real() + self.late)

        class Then(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(time.time(), tz)
        monkeypatch.setattr(adapter, 'datetime', Then)
        self.limit = datetime.fromtimestamp(real() + 3600, timezone.utc).isoformat()

    def slow(self, call, times=1):
        """``call``, which takes two hours the ``times``-th time."""
        left = [times]

        def run(*args, **kwargs):
            left[0] -= 1
            if left[0] == 0:
                self.late += 7200
            return call(*args, **kwargs)
        return run


@needs_opa
@pytest.mark.parametrize('what, attempts', [('models', 0), ('task-list', 0), ('begin', 1), (None, 1)])
def test_R124_03_nothing_starts_with_an_authorization_that_expired_meanwhile(yard, monkeypatch, what, attempts):
    clock = Clock(monkeypatch)
    yard.listed = MODEL
    if what == 'models':
        yard.models = clock.slow(yard.models, 2)  # the first one is of the observation
    elif what == 'task-list':
        monkeypatch.setattr(Orca, 'has_task', clock.slow(Orca.has_task, 2))
    elif what == 'begin':
        monkeypatch.setattr(Journal, 'begin_attempt', clock.slow(Journal.begin_attempt))
    real, limit = yard.authorize, clock.limit
    yard.authorize = lambda **kwargs: real(**kwargs, expires_at=limit)
    code, out = yard.live()
    row, = yard.journal.every()
    assert len(yard.journal.attempts(row['operation_id'])) == attempts
    if what is None:
        assert code == 0 and row['state'] == 'submitted' and len(yard.started) == 1
        return
    assert code == 1 and yard.started == [] and row['state'] == 'not_committed' and row['receipt'] is None and 'expired' in out['message']
    if attempts:  # the last look, once the attempt is recorded: SAWE says it, and not Orca
        assert yard.journal.attempts(row['operation_id'])[-1]['state'] == 'not_committed'
        assert json.loads(yard.journal.events(row['operation_id'])[-1]['detail'])['evidence'] == {
            'source': 'sawe', 'reason': 'authorization_expired'}


@pytest.mark.parametrize('what', ['models', 'task-list', 'begin', None])
def test_R124_03_nor_without_a_purpose(tmp_path, cfg, monkeypatch, what):  # noqa: F811
    clock, calls = Clock(monkeypatch), []
    cfg = {**cfg, 'agent': OPENCODE, 'expires_at': clock.limit}
    orca, github = clients(cfg, calls=calls)
    others = orca.runner
    orca.runner = lambda args: of_run(args, tasks=[cfg['task_id']]) if args[2] in ('run-current', 'task-list') else others(args)
    reader = Knows(cfg['model'])
    if what == 'models':
        reader.models = clock.slow(reader.models)
    elif what == 'task-list':
        orca.has_task = clock.slow(orca.has_task)
    elif what == 'begin':
        monkeypatch.setattr(Journal, 'begin_attempt', clock.slow(Journal.begin_attempt))
    journal = Journal(tmp_path / 'j.db')
    domain = adapter.OrcaDomain(cfg, journal, orca, github, model_readers={OPENCODE: reader})
    started, orca.worker_start = [], lambda **asked: started.append(asked) or {'dispatchId': 'd1'}
    if what is None:
        assert domain.execute(Action('dispatch_developer', domain.target))['dispatchId'] == 'd1' and len(started) == 1
        return
    with pytest.raises((JournalError, coordination.NotStarted), match='authorization expired'):
        domain.execute(Action('dispatch_developer', domain.target))
    assert started == [] and journal.every()[-1]['state'] == 'not_committed'


# R124-06: what cannot be read, and a check that fails ------------------------------------------------------------

@pytest.mark.parametrize('stream', ['', ' >&2'])
def test_R124_06_what_is_not_text_verifies_nothing(tmp_path, stream):
    program = tmp_path / 'any'
    program.write_text(f"#!/bin/sh\nprintf 'a/b\\tB\\n\\377'{stream}\n")
    program.chmod(0o755)
    for reader in (OpenCode, Antigravity):
        said = preflight.model({'x': reader(str(program))}, 'x', 'a/b', str(tmp_path))
        assert said.refusal is None and 'UnicodeDecodeError' in said.note
    said = preflight.terminal(Orca(str(program)), TASK)
    assert said.refusal is None and 'not text' in said.note


@needs_opa
def test_R124_06_a_list_that_was_read_and_then_cannot_be_is_told_and_dispatched(yard, monkeypatch):
    reads = [Knows(MODEL).models, OpenCode(runner=lambda *_: (_ for _ in ()).throw(RuntimeEvidenceError('opencode unavailable: UnicodeDecodeError'))).models]
    monkeypatch.setattr(Early, 'runtime', lambda self, capabilities, real=Early.runtime: reading(real(self, capabilities), reads))
    code, out = yard.live()
    assert code == 0 and len(yard.started) == 1 and yard.operation()[1:] == ('submitted', 'submitted')
    assert [n['stage'] for n in out['notes']] == ['start'] and 'UnicodeDecodeError' in out['notes'][0]['text']


def reading(runtime, reads):
    """The runtime, whose agent lists its models as each of ``reads`` does, in order."""
    class Reads:
        def models(self, directory):
            return reads.pop(0)(directory)
    runtime.model_readers = {OPENCODE: Reads()}
    return runtime


@needs_opa
def test_R124_06_a_check_that_fails_leaves_no_reservation_behind(yard, monkeypatch):
    def breaks(*_):
        raise KeyError('token=MARKERONE')
    monkeypatch.setattr(adapter.PurposedDispatch, '_recheck', breaks)
    code, out = yard.live()
    row, = yard.journal.every()
    assert code == 1 and out['type'] == 'KeyError' and yard.started == [] and yard.journal.attempts(row['operation_id']) == []
    assert (row['state'], row['detail']) == ('not_committed', 'the checks before the start failed: KeyError')
    assert f"{row['operation_id']} is not_committed" in out['note'] and 'MARKERONE' not in json.dumps(yard.journal.events(row['operation_id']))


def submits(journal, **change):
    asked = {'recheck': list, 'start': lambda _: {'id': 'x'}, 'identify': lambda r: r['id'], **change}
    return coordination.submit(journal, key='k', capability='c', target='t', parameters={}, **asked)


def raises(exc):
    def run(*_, **__):
        raise exc
    return run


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


# R124-12: a reservation is closed in one transaction, and only if nobody began it --------------------------------------

RESOURCE = ResourceRef('orca', 'worktree', 'tree')
EXITS = {'refusal': {'recheck': lambda: ['no longer open']}, 'error': {'recheck': raises(KeyError)}, 'busy': {}}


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


# R124-15: an attempt is of the reservation it was checked for ----------------------------------------------------------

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


# R124-14: what somebody else wrote is shown and never recorded ---------------------------------------------------------

def written_anywhere(yard, text):
    """Whether it is in any file of the state, the journal and what SQLite keeps beside it."""
    return any(text.encode() in p.read_bytes() for p in (yard.path / 'state').rglob('*') if p.is_file())


def program(yard, body, code=1):
    path = yard.path / 'bin' / 'orca'
    path.parent.mkdir(exist_ok=True)
    path.write_text(f'#!{sys.executable}\nimport json, sys\n{body}\nsys.exit({code})\n')
    path.chmod(0o755)
    return Orca(str(path))


@needs_opa
@pytest.mark.parametrize('applied, state', [(0, 'uncertain'), (None, 'uncertain'), (False, 'not_committed')])
@pytest.mark.parametrize('where', ['stderr', 'message', 'code'])
@pytest.mark.parametrize('code', [0, 1])
def test_R124_14_nothing_that_orca_wrote_of_a_start_is_recorded(yard, where, applied, state, code):
    text = 'worker-start token=MARKERONE at /opt/private/place'
    error = {'code': text if where == 'code' else 'consumer_fenced', 'message': text if where == 'message' else 'm',
             'data': {'effectsApplied': applied}}
    orca = program(yard, f"print(json.dumps({({'ok': False, 'error': error})!r}))"
                   + (f'\nsys.stderr.write({text!r})' if where == 'stderr' else ''), code)
    yard.refusal, yard.made = lambda args: orca.worker_start(task=TASK, worktree='w', agent=AGENT), made('ctx_new')
    exit_code, out = yard.live()
    op, *states = yard.operation()
    assert exit_code == 1 and states == [state, state]
    assert not any(written_anywhere(yard, x) for x in ('MARKERONE', '/opt/private', str(yard.path / 'bin')))
    assert 'MARKERONE' not in json.dumps(out) and str(yard.path / 'bin') not in json.dumps(out)
    if (where, code) != ('stderr', 0):  # what the person has to go by, whatever the program exits with (R124-16)
        assert 'worker-start token=***' in out['message']
    known = 'not known' if where == 'code' else 'consumer_fenced'
    said = f'orchestration worker-start exited 1 ({known})' if code else f'orchestration worker-start refused ({known})'
    kept = f'OrcaError: {said}'
    assert yard.journal.get(op)['detail'] == (kept if state == 'uncertain' else f'NotStarted: {kept}')
    if state == 'uncertain':
        assert out['dispatch'] == 'ctx_new'
        assert [e['kind'] for e in yard.journal.events(op)][-2:] == ['uncertain', 'dispatch_seen']
    else:
        assert json.loads(yard.journal.events(op)[-1]['detail'])['evidence'] == {
            'source': 'orca', 'effects_applied': False, 'code': known}


@needs_opa
@pytest.mark.parametrize('what', ['inventory', 'pages', 'worktree', 'github', 'permissions'])
def test_R124_14_nor_of_what_could_not_be_read_right_before_it(yard, monkeypatch, what):
    text, dispatch = 'token=MARKERONE at /opt/private/place', adapter.PurposedDispatch
    broken = {'inventory': (Orca, 'inventory', raises(OrcaError(text, text))),
              'pages': (Orca, 'inventory', lambda self: Inventory([], 1, text, {})),
              'worktree': (Orca, 'worktree_info', raises(OrcaError(text))),
              'github': (dispatch, '_seen', raises(GitHubError(text))),
              'permissions': (dispatch, '_not_applied', lambda *_: text)}[what]
    real = dispatch._recheck

    def recheck(self, *args):
        monkeypatch.setattr(*broken)
        return real(self, *args)
    monkeypatch.setattr(dispatch, '_recheck', recheck)
    code, out = yard.live()
    assert code == 1 and yard.started == [] and yard.journal.every()[-1]['state'] == 'not_committed'
    assert not written_anywhere(yard, 'MARKERONE') and not written_anywhere(yard, '/opt/private')
    assert 'preconditions failed' in out['message'] and '/opt/private/place' in out['message']
    detail = {'inventory': 'orca unavailable: OrcaError: not known', 'pages': 'capacity not proven',
              'worktree': 'worktree not identified: OrcaError', 'github': 'github unavailable: GitHubError',
              'permissions': 'permissions not applied'}[what]
    assert yard.journal.every()[-1]['detail'] == detail and 'MARKERONE' not in out['message']


def test_R124_14_of_any_other_failure_only_its_type_is_recorded(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    with pytest.raises(RuntimeError, match='MARKERONE'):
        submits(journal, start=raises(RuntimeError('token=MARKERONE')))
    assert journal.by_key('k')['detail'] == 'RuntimeError' and b'MARKERONE' not in (tmp_path / 'j.db').read_bytes()


# R124-07: a capability with the adapter of another ----------------------------------------------------------------

@pytest.mark.parametrize('wrong', [['dispatch_reviewer'], ['publish_review'], ['dispatch_reviewer', 'publish_review']])
def test_R124_07_a_capability_with_another_adapter_is_not_authorized(yard, desk, wrong):  # noqa: F811
    path = yard.path / 'domains/d/domain.json'
    domain = json.loads(path.read_text())
    whole = domain['capabilities']
    path.write_text(json.dumps({**domain, 'capabilities': {**whole, **{k: {'adapter': 'other'} for k in wrong}}}))
    code, out, shown = desk()
    assert code == 1 and shown == '' and not desk.output.exists() and out['message'].count('(it has "other")') == len(wrong)
    assert json.loads('{' + out['message'].partition('domain.json: ')[2] + '}') == {k: whole[k] for k in wrong}
    runtime = yard.runtime()  # and they are those that the hosts register
    assert (whole['dispatch_reviewer']['adapter'], 'dispatch_reviewer') in runtime.capabilities
    assert whole['publish_review']['adapter'] == publishing.ADAPTER


# R124-08: the notes are of the last check -------------------------------------------------------------------------

@needs_opa
def test_R124_08_what_was_not_known_at_first_and_then_was_is_not_told(yard, monkeypatch):
    reads = [raises(RuntimeEvidenceError('later')), Knows(MODEL).models]
    monkeypatch.setattr(Early, 'runtime', lambda self, capabilities, real=Early.runtime: reading(real(self, capabilities), reads))
    code, out = yard.live()
    assert code == 0 and reads == [] and 'notes' not in out


@needs_opa
def test_R124_08_a_start_that_failed_tells_the_notes_of_its_check(yard):
    yard.listed, yard.refusal = '', said_no(effectsApplied=False)
    code, out = yard.live()
    assert code == 1 and [n['stage'] for n in out['notes']] == ['start'] and 'model' in out['notes'][0]['text']


@needs_opa
@pytest.mark.parametrize('live, stage', [(False, 'observation'), (True, 'start')])
def test_R124_08_an_agent_whose_models_are_not_read_is_told_of(yard, live, stage):
    code, out = yard.live(agent='pi', live=live)
    assert code == 0 and out['notes'] == [
        {'stage': stage, 'text': 'not verified whether the model exists: no list of the models of pi is read here'}]


@pytest.mark.parametrize('unread, stages', [((False, True), ['start']), ((True, False), [])], ids=['at the start', 'at first'])
def test_R124_10_without_a_purpose_only_the_last_check_is_told(tmp_path, cfg, unread, stages):  # noqa: F811
    cfg = {**cfg, 'agent': OPENCODE}
    orca, github = clients(cfg)
    others = orca.runner
    orca.runner = lambda args: of_run(args, tasks=[cfg['task_id']]) if args[2] in ('run-current', 'task-list') else others(args)
    reads = [raises(RuntimeEvidenceError('later')) if fails else Knows(cfg['model']).models for fails in unread]
    domain = reading(adapter.OrcaDomain(cfg, Journal(tmp_path / 'j.db'), orca, github), reads)

    class Allows:
        def evaluate(self, action, facts):
            return Decision(all(facts.values()), ())
    done = Engine(Allows(), {'dispatch_developer': domain.capability('dispatch_developer')}).run(
        Action('dispatch_developer', domain.target), execute=True)
    assert done['status'] == 'submitted' and reads == []
    assert [n['stage'] for n in done.get('notes', [])] == stages and all('model' in n['text'] for n in done.get('notes', []))


@pytest.mark.parametrize('notes', [raises(ValueError('x')), lambda: ['no mapping'], lambda: 7, lambda: [{'text': 'x'}]])
def test_R124_08_notes_that_cannot_be_told_change_nothing(notes):
    class Says:
        def __init__(self, *reasons):
            self.reasons = reasons

        def evaluate(self, action, facts):
            return Decision(not self.reasons, self.reasons)
    done, asked = [], Action('c', 't')
    capability = {'c': Capability(lambda _: {}, lambda _: done.append(1) or {'done': 1}, notes)}

    def lost(stage):
        return [{'stage': stage, 'text': 'the notes of this check could not be read'}]
    assert Engine(Says('NO'), capability).run(asked, execute=True) == {'status': 'denied', 'reasons': ['NO'], 'notes': lost('observation')}
    assert done == []
    assert Engine(Says(), capability).run(asked, execute=True) == {'status': 'submitted', 'receipt': {'done': 1}, 'notes': lost('start')}
    assert done == [1]
    failing = {'c': Capability(lambda _: {}, raises(KeyError('first')), notes)}
    with pytest.raises(KeyError, match='first') as failed:
        Engine(Says(), failing).run(asked, execute=True)
    assert failed.value.notes == lost('start')


# B-11: links out of what may be read ------------------------------------------------------------------------------

SET = {'schema': permissions.SCHEMA, 'other': 'deny', 'groups': ['inspect', 'deliver'], 'read': [], 'write': ['review.md']}


@pytest.fixture
def ruled(tmp_path, capsys):
    found = Ruled(tmp_path, capsys)
    for name in ('agents/skills', 'real/one', 'real/two', 'known/three', 'agents/plain'):
        (tmp_path / name).mkdir(parents=True)
    return found


def links(tmp_path, **to):
    for name, target in to.items():
        place = tmp_path / 'agents' / name.replace('__', '/')
        place.parent.mkdir(parents=True, exist_ok=True)
        place.symlink_to(target)


def test_B11_apply_and_check_tell_each_link_out_with_the_path_to_add(ruled, tmp_path):
    links(tmp_path, skills__one='../../real/one', two=tmp_path / 'real/two', skills__three=tmp_path / 'known/three', skills__tree=ruled.tree,
          skills__plain='../plain', skills__gone=tmp_path / 'none', plain__deep=tmp_path / 'real/one')
    ruled.gives({**SET, 'read': [str(tmp_path / 'agents'), str(tmp_path / 'known')]})
    for command in ('apply', 'check'):
        code, out = ruled.command(command)
        assert (code, out['status'], len(out['warnings'])) == (0, 'applied', 2), out
        for link, real in (('agents/two', 'real/two'), ('agents/skills/one', 'real/one')):
            told, = [w for w in out['warnings'] if w.startswith(f'{tmp_path / link} ')]
            assert told.endswith(f'add "{os.path.realpath(tmp_path / real)}" to read')
    added = [str(tmp_path / x) for x in ('agents', 'known', 'real/one', 'real/two')]
    ruled.gives({**SET, 'read': added})  # what it said to add is enough
    assert 'warnings' not in ruled.command('apply')[1] and 'warnings' not in ruled.command('check')[1]


def test_B11_at_most_twenty_are_told_and_a_folder_that_is_a_link_is_not_entered(ruled, tmp_path):
    for n in range(25):
        links(tmp_path, **{f'l{n}': tmp_path / 'real/one'})
    ruled.gives({**SET, 'read': [str(tmp_path / 'agents')]})
    assert len(ruled.command('apply')[1]['warnings']) == 20
    (tmp_path / 'other').mkdir()
    (tmp_path / 'other/skills').symlink_to(tmp_path / 'agents')
    ruled.gives({**SET, 'read': [str(tmp_path / 'other'), str(tmp_path / 'none')]})
    warning, = ruled.command('apply')[1]['warnings']
    assert str(tmp_path / 'agents') in warning


def test_B11_of_opencode_nothing_is_told(tmp_path):
    links(tmp_path, one=tmp_path)
    found = {'set': {**SET, 'read': [str(tmp_path / 'agents')]}}
    assert permissions.linked_out(found, tmp_path / 'tree', OPENCODE) == [] != permissions.linked_out(found, tmp_path / 'tree', AGY)


# B-12: the text of the task ---------------------------------------------------------------------------------------

ALL = {**SET, 'groups': ['inspect', 'test', 'setup', 'deliver', 'commit', 'publish'], 'write': ['.'], 'run': [['python3', '~/a b/v.py', 'r.md']]}
SETS = {
    'agy': (AGY, 'technical_review', {**SET, 'run': [['python3', '~/p/v.py', 'review.md'], ['make', 'x y']], 'must': ['git diff origin/develop...HEAD']}),
    'agy, developer': (AGY, 'implementation', {**SET, 'groups': ['inspect', 'test', 'setup', 'deliver'], 'write': ['.']}),
    'agy, nothing': (AGY, 'architectural_review', {**SET, 'groups': [], 'write': [], 'other': 'ask'}),
    'opencode, developer': (OPENCODE, 'implementation', ALL),
    'opencode, correction': (OPENCODE, 'correction', {**ALL, 'groups': ['inspect', 'commit']}),
    'opencode, a run that is never allowed': (OPENCODE, 'technical_review', {**SET, 'run': [['env', 'git', 'push', '-f']]})}


def text_of(agent, name, given):
    operations = {**json.loads(json.dumps(OPERATIONS)), 'contracts': ['technical_review'], 'permission_sets': {'s': given}}
    operations['purposes'][name]['permissions'] = 's'
    config = {'repository': REPO, 'acp_versions': ['1.0'], 'integration_branches': ['develop'], 'operations': operations}
    found = permissions.of(config, name, agent)[0]
    return brief.task_text(config, purpose(config, name), found, agent), found


@pytest.mark.parametrize('agent, name, given', SETS.values(), ids=SETS)
def test_B12_no_command_of_the_text_is_refused_by_the_set(tmp_path, agent, name, given):
    text, found = text_of(agent, name, given)
    reports = OPERATIONS['purposes'][name]['reports']
    commands = [c.replace('NUMBER', '7').replace('FILE', 'r.md') for c in re.findall('`(.+?)`', text) if c not in reports]
    judged = rules.refused if agent == OPENCODE else judge.refused
    assert judged(tmp_path, {**found['set'], 'must': commands}) == []
    assert bool(commands) == bool(given['groups'])
    assert all(f'`{r}`' in text for r in reports)


@pytest.mark.parametrize('agent, name, given', SETS.values(), ids=SETS)
def test_B12_a_report_with_the_envelope_of_the_text_is_taken_by_sawe(agent, name, given):
    body = text_of(agent, name, given)[0]
    for told, real in (('A NEW UUID', '0' * 8 + '-0000-0000-0000-' + '0' * 12), ('NUMBER,', f'{PR},'), ('FULL SHA OF THE HEAD', H1), ('FULL SHA OF THE BASE', BASE)):
        body = body.replace(told, real)
    accepted, rejected = collect_reports([{'body': body, 'channel': 'comment', 'url': 'u', 'snapshot': None}], repository=REPO, pr=PR,
                                         validator=lambda data: structural_reasons(data, repository=REPO, pr=PR) == [])
    assert not rejected and [r['report_type'] for r in accepted] == OPERATIONS['purposes'][name]['reports']


def test_B12_the_order_of_the_delivery_is_what_the_set_and_the_contract_let_it_be():
    def steps(which):
        text = text_of(*SETS[which])[0]
        return text, [text.find(x) for x in ('`git commit`', '`git push origin HEAD`', '`gh pr create --base develop', 'Write the report',
                                             '`gh pr comment NUMBER', 'tell Orca that the task ended')]
    text, places = steps('opencode, developer')
    assert -1 not in places and places == sorted(places) and '`python3 ~/"a b/v.py" r.md`' in text
    text, places = steps('agy')
    assert places[:3] == [-1] * 3 and places[4] == -1 and places[3] < text.index('SAWE publishes it') < places[5]
    assert '`python3 ~/p/v.py review.md`' in text and "`make 'x y'`" in text and '"review.md"' in text
    text, places = steps('agy, nothing')
    assert places == [-1] * 6 and 'You may write no file' in text and 'not allowed to call Orca' in text and '`gh' not in text
    assert 'Do not push' in steps('agy, developer')[0] and 'Do not push' in steps('opencode, correction')[0]
    assert 'git push' not in steps('opencode, a run that is never allowed')[0]


def test_B12_show_has_the_text(ruled):
    code, out = ruled.command('show')
    assert code == 0 and 'technical-review' in out['task_text'] and f'"repository": "{REPO}"' in out['task_text']


# B-13: nothing real is asked --------------------------------------------------------------------------------------

def test_B13_no_test_can_reach_the_programs_of_whoever_runs_it():
    runtime = OrcaRuntime()
    readers = {**runtime.model_readers, **preflight.model_readers()}
    assert set(readers) == {OPENCODE, AGY}
    assert {x.executable for x in (runtime.orca, runtime.github, *readers.values(), runtime.runtimes[OPENCODE])} == {'/nonexistent'}
    assert OrcaRuntime(runtimes={}).model_readers == {}  # and a host that says its runtimes has no other
    assert set(OrcaRuntime(runtimes={OPENCODE: OpenCode()}).model_readers) == {OPENCODE}
