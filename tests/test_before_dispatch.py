"""What is checked before a dispatch (#116, #118; PR B of 1.2.0): B-01 to B-13 of docs/specs/1.2.0/especificacao.md.

The terminal, the model and the profile, each before anything is started or a human types an authorization; what Orca says
of a start that it refused; and the text that a task needs. Orca, GitHub, OpenCode and agy are simulated (``conftest``
takes their programs away): no worker is started.
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, PR, REPO
from orca_fixtures import of_run, worker, worktree
from sawe import Action, coordination
from sawe.engine import Capability, Engine
from sawe.journal import Journal, JournalError
from sawe_dev.operations import purpose
from sawe_orca import permissions, preflight
from sawe_orca.antigravity import Antigravity
from sawe_orca.dispatch_pilot import CAPABILITIES, pilot_runtime
from sawe_orca.evidence import collect_reports, structural_reasons
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca, OrcaError, OrcaMismatch, homeless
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
        runtime = pilot_runtime(REPO, capabilities=CAPABILITIES, **self.transports(), validator=self.validate, runtimes={})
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

def pages(*lists, total=None, **last):
    """``task-list`` in pages. ``last`` changes how the last one says where it is."""
    total = sum(map(len, lists)) if total is None else total

    def run(args):
        if args[2] == 'run-current':
            return of_run(args)
        number = int(args[args.index('--cursor') + 1]) if '--cursor' in args else 1
        more = number < len(lists)
        page = {'total': total, 'hasMore': more, 'nextCursor': str(number + 1) if more else None, **({} if more else last)}
        return {'ok': True, 'result': {'tasks': [t if isinstance(t, dict) else {'id': t} for t in lists[number - 1]], 'page': page}}
    return run


def shaped(result):
    return lambda args: of_run(args) if args[2] == 'run-current' else {'ok': True, 'result': result}


def failing(command):
    def run(args):
        if args[2] == command:
            raise OrcaError(f'{command} failed in {HOME}/x')
        return of_run(args, tasks=[])
    return run


WHOLE = {'total': 1, 'hasMore': False, 'nextCursor': None}
RIGHT = {
    'the only page has it': pages([TASK]), 'a later page has it': pages(['task_1'], ['task_2', TASK]),
    'the list of the Run has it': lambda args: of_run(args, tasks=['task_1', TASK]),
    'a page that is not the last has it': pages([TASK], total=9, hasMore=True)}
WRONG = {
    'no Run': lambda args: of_run(args, None), 'the list of the Run is without it': lambda args: of_run(args, tasks=['task_1']),
    'the list of the Run is empty': of_run, 'the whole list is without it': pages(['task_1']),
    'no page of the whole list has it': pages(['task_1'], ['task_2']), 'a Run without tasks': pages([])}
UNKNOWN = {
    'run-current failed': failing('run-current'), 'task-list failed': failing('task-list'),
    'no runId': lambda args: {'ok': True, 'result': {}},
    'tasks is no list': shaped({'tasks': {'task_1': {}}, 'page': WHOLE}), 'no tasks': shaped({'page': WHOLE}),
    'an entry without an id': pages(['task_1', {'taskId': TASK}]), 'an id that is no text': pages([{'id': 7}]),
    'an entry that is no object': shaped({'tasks': ['task_1'], 'page': WHOLE}),
    'no page, and not of what Run': shaped({'tasks': [{'id': 'task_1'}]}),
    'no page, and of another Run': shaped({'tasks': [{'id': 'task_1'}], 'runId': 'run_2'}),
    'no page, and another Run has it': shaped({'tasks': [{'id': TASK}], 'runId': 'run_2'}),
    'no page, and a Run in another form': shaped({'tasks': [{'id': 'task_1'}], 'runId': {'id': 'run_1'}}),
    'no page, and an entry without an id': shaped({'tasks': [{'taskId': 'task_1'}], 'runId': 'run_1'}),
    'a page that says nothing': shaped({'tasks': [{'id': 'task_1'}], 'runId': 'run_1', 'page': None}),
    'no page after the first': lambda args: (
        shaped({'tasks': [{'id': 'task_2'}], 'runId': 'run_1'}) if '--cursor' in args else pages(['task_1'], ['task_2']))(args),
    'fewer than there are': pages(['task_1'], total=2),
    'more, and not where': pages(['task_1'], hasMore=True),
    'it says it is whole and where the next one is': pages(['task_1'], nextCursor='2'),
    'a page repeats': pages(['task_1'], hasMore=True, nextCursor='1')}


@pytest.mark.parametrize('answers, of_the_run, verified', [
    *(pytest.param(run, True, True, id=name) for name, run in RIGHT.items()),
    *(pytest.param(run, False, True, id=name) for name, run in WRONG.items()),
    *(pytest.param(run, True, False, id=name) for name, run in UNKNOWN.items())])
def test_B02_B03_only_what_was_seen_says_that_the_terminal_is_of_another_run(answers, of_the_run, verified):
    said = preflight.terminal(Orca(runner=answers), TASK)
    assert (said.refusal is None, said.note is None) == (of_the_run, verified)
    assert HOME not in str(said) and (verified or said.note.startswith('not verified'))


def test_B03_a_list_that_never_ends_is_left(monkeypatch):
    monkeypatch.setattr(Orca, 'PAGES', 3)
    asked = []

    def endless(args):
        if args[2] == 'run-current':
            return of_run(args)
        asked.append(args)
        return {'ok': True, 'result': {'tasks': [{'id': f'task_{len(asked)}'}], 'page': {
            'total': 99, 'hasMore': True, 'nextCursor': str(len(asked))}}}
    assert preflight.terminal(Orca(runner=endless), TASK).note and len(asked) == 3


@needs_opa
@pytest.mark.parametrize('bound, tasks, why', [(None, [], 'bound to no Run'), ('run_2', ['task_1'], 'is not a task of the Run')])
def test_B02_a_terminal_of_another_run_dispatches_nothing_and_nothing_is_recorded(yard, bound, tasks, why):
    yard.bound, yard.tasks = bound, tasks
    for live in (False, True):
        code, out = yard.live(live=live)
        assert (code, out['status'], out['reasons']) == (2, 'denied', ['TERMINAL_NOT_OF_RUN']) and why in out['notes'][0], out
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
    assert out['notes'] == ['not verified whether this terminal is of the Run of the task: a new form']


def test_B02_B07_the_dispatch_without_a_purpose_checks_the_same(tmp_path, cfg):  # noqa: F811
    from sawe_orca.adapter import OrcaDomain
    calls = []
    orca, github = clients(cfg, calls=calls)
    others, terminal = orca.runner, {'run': None, 'tasks': []}
    orca.runner = lambda args: of_run(args, **terminal) if args[2] in ('run-current', 'task-list') else others(args)
    domain = OrcaDomain({**cfg, 'agent': OPENCODE}, Journal(tmp_path / 'j.db'), orca, github,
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
    assert 'Orca says of ctx_new: model not found: x/y in ~/work' in out['message'] and HOME not in out['message']
    op, *states = yard.operation()
    assert states == ['uncertain', 'uncertain']  # it tells, and decides nothing
    assert 'model not found' in yard.journal.get(op)['detail'] and HOME not in yard.journal.get(op)['detail']


@needs_opa
def test_B05_what_was_there_before_the_call_is_no_cause_of_it(yard):
    yard.extra.append(worker('ctx_old', 'failed', 'exited', TASK))
    yard.refusal, yard.made = said_no(), made('ctx_old')
    assert 'model not found' not in yard.live()[1]['message']


@needs_opa
@pytest.mark.parametrize('answer', [OrcaError('dispatch-show failed'), RuntimeError('dispatch-show failed'), said_no(), {'ok': True, 'result': {}},
                                    {'ok': True, 'result': {'dispatch': None}}, made(failure=None), made(failure={'a': 1}), made(failure=' \n')],
                         ids=str)
def test_B05_without_a_cause_the_first_failure_is_told_as_it_was(yard, answer):
    yard.refusal, yard.made = said_no(), answer
    assert yard.live()[1]['message'] == 'unconfirmed Orca response: consumer_fenced'


@needs_opa
def test_B05_a_long_cause_is_cut_once_the_home_is_out_of_it(yard):
    yard.refusal, yard.made = said_no(), made(failure=f'{HOME}/' + 'x' * 400)
    assert yard.live()[1]['message'].endswith(': ~/' + 'x' * 298)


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
    assert 'does not know' in preflight.model({}, 'pi', 'a/b', '/').note


def test_B07_at_most_five_similar_names_are_told():
    said = preflight.model({OPENCODE: opencode('\n'.join(['far/away', *SIMILAR]))}, OPENCODE, MODEL, '/')
    told = said.refusal.partition('similar: ')[2].split(', ')
    assert len(told) == 5 and set(told) <= set(SIMILAR)
    assert 'similar' not in preflight.model({OPENCODE: opencode('far/away')}, OPENCODE, MODEL, '/').refusal


@needs_opa
def test_B07_a_model_that_opencode_does_not_list_is_not_dispatched(yard):
    yard.listed = '\n'.join(SIMILAR)
    code, out = yard.live()
    assert (code, out['reasons']) == (2, ['MODEL_NOT_LISTED']) and SIMILAR[0] in out['notes'][0]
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
    note, = out['notes']
    assert 'is not in the list of models' in note and SIMILAR[0] in note


@needs_opa
@pytest.mark.parametrize('listed', ['', RuntimeEvidenceError('opencode unavailable: TimeoutExpired')], ids=['empty', 'failed'])
def test_B06_a_model_that_could_not_be_verified_is_dispatched(yard, listed):
    yard.listed = listed
    code, out = yard.live()
    assert code == 0 and len(yard.started) == 1 and out['notes'][0].startswith('not verified whether the model exists')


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
    ('pi', '', 'SAWE does not know how pi lists its models')])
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
    assert out['notes'] == ['the profile does not ask for the contract of technical_review: add it to operations.contracts']
    yard.with_config(operations={**OPERATIONS, 'contracts': ['technical_review']})
    from sawe_orca import adapter
    monkeypatch.setattr(adapter.contracted_effects, 'unsupported', lambda contract: 'rules_not_supported')
    code, out = yard.live()
    assert out['reasons'] == ['CONTRACT_UNSUPPORTED'] and 'notes' not in out  # for another reason, that key is not blamed


def test_the_notes_of_a_capability_are_told_whatever_is_decided_and_decide_nothing():
    class Says:
        def __init__(self, allowed):
            self.allowed = allowed

        def evaluate(self, action, facts):
            from sawe.engine import Decision
            return Decision(self.allowed, () if self.allowed else ('NO',))
    for notes, told in ((lambda: ['n'], {'notes': ['n']}), (list, {}), (None, {})):
        capability = {'c': Capability(lambda _: {}, lambda _: {'done': 1}, notes)}
        assert Engine(Says(False), capability).run(Action('c', 't')) == {'status': 'denied', 'reasons': ['NO'], **told}
        assert Engine(Says(True), capability).run(Action('c', 't')) == {'status': 'observed', 'allowed': True, **told}
        assert Engine(Says(True), capability).run(Action('c', 't'), execute=True) == {'status': 'submitted', 'receipt': {'done': 1}, **told}
    assert Engine(Says(True), {}).run(Action('c', 't')) == {'status': 'denied', 'reasons': ['UNKNOWN_CAPABILITY']}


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
