"""A whole workflow of another domain over the same kernel (examples/documents)."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from orca_fixtures import listing
from sawe.cli import main
from sawe.contracts import digest
from sawe.journal import Journal, JournalError, ResourceBusyError, StaleError
from sawe.profile import load_profile
from sawe.transitions import evaluate
from sawe.work_unit import ResourceRef

ROOT = Path(__file__).parents[1]
SOURCE = ROOT / 'examples/documents'
spec = importlib.util.spec_from_file_location('documents_demo', SOURCE / 'documents_demo.py')
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)

needs_opa = pytest.mark.skipif(shutil.which('opa') is None and not os.environ.get('SAWE_REQUIRE_OPA'),
                               reason='opa is not installed')


class Library:
    """The demo as somebody runs it: a new process per command over the same files and journal."""

    def __init__(self, path, capsys, **tools):
        shutil.copytree(SOURCE, path / 'd')
        self.path, self.capsys, self.tools = path / 'd', capsys, {**demo.TOOLS, **tools}
        self.document = self.path / 'library/report'

    @property
    def journal(self):
        return Journal(self.path / 'state/journal.db')

    @property
    def host(self):
        return demo.DocumentsHost(self.tools)

    @property
    def profile(self):
        return load_profile(self.path / 'profiles/documents.json')

    def run(self, *args, code=0):
        got = main(['--config-dir', str(self.path), '--state-dir', str(self.path / 'state'), *args],
                   runtimes=[self.host], extensions=[demo.DocumentCommands()])
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out

    def next(self):
        return self.run('next', 'report', '--profile', 'documents')

    def do(self, capability, *, code=0, track=True, options=()):
        out = self.run(*options, 'dispatch', 'report', '--profile', 'documents', '--capability', capability, '--live',
                       code=code)
        if code or not track:
            return out
        return self.run('operation', 'track', out['receipt']['execution'], '--profile', 'documents')

    def authorize(self, **changes):
        """The maintainer's decision, simulated: nothing in the demo can write it."""
        file = self.path / 'decision.json'
        file.write_text(json.dumps({
            'approved': True, 'authority_id': 'human-1', 'profile': 'documents', 'target': 'report',
            'capabilities': ['export_document'],
            'parameters_digest': self.next()['decision']['parameters_digest'],
            'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(), **changes}))
        return '--authorization', str(file)

    def ready(self):
        for capability in ('extract_structure', 'validate_structure', 'correct_structure', 'validate_structure'):
            assert self.do(capability)['state'] == 'committed'


@pytest.fixture
def library(tmp_path, capsys):
    return Library(tmp_path, capsys)


def outcome(result):
    return result['state'], result['observation']['objective']['status']


@needs_opa
def test_the_whole_cycle(library):
    seen = library.next()
    assert (seen['work_unit'], seen['next'], seen['next_kind']) == ('report', 'extract', 'action')
    for capability, following in (('extract_structure', 'validate'), ('validate_structure', 'correct'),
                                  ('correct_structure', 'validate'), ('validate_structure', 'decide_export')):
        assert outcome(library.do(capability)) == ('committed', 'proven')
        seen = library.next()
        assert (seen['next'], seen['next_kind'], seen['goal']['proven']) == (following, 'action', False)
    assert library.do('export_document', code=2)['reasons'] == ['EXPORT_NOT_AUTHORIZED']
    result = library.do('export_document', options=library.authorize())
    assert outcome(result) == ('committed', 'proven')
    assert result['observation']['compliance'] == {
        'status': 'compliant', 'checks': {'executor': 'satisfied', 'authorization': 'satisfied'}}
    seen = library.next()
    assert (seen['next'], seen['next_kind'], seen['goal']) == (
        'accessible_export', 'terminal', {'name': 'accessible_export', 'proven': True})
    assert '[Chart of results by region]' in json.loads((library.document / 'export.json').read_text())['text']
    # One identity from beginning to end; it may have several resources of one kind.
    journal = library.journal
    unit = journal.unit('documents-demo', 'report')
    assert unit['subject'] == ResourceRef('demo-library', 'document', 'report')
    kinds = [r['ref'].kind for r in journal.references('documents-demo', 'report')]
    assert kinds == ['structure', 'validation', 'structure', 'validation', 'export']
    assert journal.summary() == {'committed': 5}


@needs_opa
def test_observing_changes_nothing(library):
    assert library.run('dispatch', 'report', '--profile', 'documents', '--capability', 'extract_structure') == {
        'status': 'observed', 'allowed': True}
    assert library.journal.summary() == {} and not (library.document / 'structure.json').exists()


@needs_opa
def test_an_extraction_without_artifact_proves_nothing(tmp_path, capsys):
    library = Library(tmp_path, capsys, extract_structure=lambda folder, producer: None)
    result = library.do('extract_structure')
    assert outcome(result) == ('worker_completed', 'unmet')
    assert result['observation']['worker'] == {'status': 'ended', 'claimed': 'succeeded'}
    seen = library.next()
    assert seen['next_kind'] == 'reconciliation' and seen['facts']['operation_outcome_unproven'] is True
    assert library.do('extract_structure', code=2)['status'] == 'denied'


@needs_opa
@pytest.mark.parametrize('name, capability', [
    ('structure', 'extract_structure'), ('validation', 'correct_structure'), ('export', 'export_document')])
def test_what_cannot_be_observed_enables_nothing(library, name, capability):
    library.ready()
    (library.document / f'{name}.json').write_text('{"cut')
    seen = library.next()
    assert None in seen['facts'].values() and seen['next_kind'] == 'reconciliation'
    assert not any(t['eligible'] for t in seen['transitions'])
    assert 'PRECONDITIONS_NOT_PROVEN' in library.do(capability, code=2, options=library.authorize())['reasons']


@needs_opa
def test_an_old_report_does_not_validate_a_new_revision(library):
    library.do('extract_structure')
    first = library.do('validate_structure')
    assert library.next()['facts']['findings_open'] is True
    library.do('correct_structure')
    seen = library.next()
    assert (seen['facts']['validated'], seen['facts']['findings_open']) == (False, None)
    assert seen['next'] == 'validate'
    # What the first validation proved then is still proven, and still about then.
    shown = library.run('operation', 'show', first['operation_id'])
    assert shown['observation']['objective']['status'] == 'proven'
    assert shown['observation']['snapshots']['delivered'] != seen['snapshot']
    library.do('validate_structure')
    (library.document / 'source.txt').write_text('# Another\n')
    assert library.next()['next'] == 'extract'


@needs_opa
def test_a_tool_does_not_validate_its_own_work(tmp_path, capsys):
    def correct_and_approve(folder, producer):
        demo.correct(folder, producer)
        demo.validate(folder, producer)
    library = Library(tmp_path, capsys, correct_structure=correct_and_approve)
    library.do('extract_structure')
    library.do('validate_structure')
    library.do('correct_structure')
    assert library.next()['facts']['validated'] is False


@needs_opa
def test_a_second_attempt_is_not_credited_with_the_artifact_of_the_first(tmp_path, capsys):
    def fails(folder, producer):
        raise OSError('disk')
    library = Library(tmp_path, capsys, extract_structure=fails)
    library.do('extract_structure', code=1)
    record, = library.journal.pending()
    assert record['state'] == 'uncertain'
    tracked = library.run('operation', 'track', record['operation_id'], '--profile', 'documents')
    assert outcome(tracked) == ('failed', 'unmet')
    first = library.journal.attempts(record['operation_id'])[0]['attempt_id']
    library.tools['extract_structure'] = lambda folder, producer: demo.extract(folder, first)  # it shows up late
    library.host.retry(library.journal, library.profile, record['operation_id'], 'the disk is back')
    tracked = library.run('operation', 'track', record['operation_id'], '--profile', 'documents')
    assert outcome(tracked) == ('worker_completed', 'unproven')
    assert tracked['observation']['delivery']['status'] == 'consistent'
    assert [a['number'] for a in library.journal.attempts(record['operation_id'])] == [1, 2]


CRASH = '''
import sys, os
sys.path[:0] = {paths!r}
import documents_demo as demo
def dies(folder, producer):
    {before}
    os._exit(9)
host = demo.DocumentsHost({{**demo.TOOLS, 'extract_structure': dies}})
demo.main(['--config-dir', {root!r}, '--state-dir', {root!r} + '/state', 'dispatch', 'report', '--profile',
           'documents', '--capability', 'extract_structure', '--live'], runtimes=[host])
'''


@needs_opa
def test_a_crash_leaves_an_uncertain_operation_that_is_not_repeated(library):
    script = CRASH.format(paths=[str(ROOT / 'src'), str(SOURCE)], root=str(library.path),
                          before='demo.extract(folder, producer)')
    assert subprocess.run([sys.executable, '-c', script]).returncode == 9
    record, = library.journal.pending()
    for _ in range(2):  # however many times somebody starts again
        seen = library.next()
        assert seen['next_kind'] == 'waiting' and seen['facts']['conflicting_operation_pending'] is True
        assert library.do('extract_structure', code=2)['status'] == 'denied'
        with pytest.raises(JournalError, match='reconcile'):
            library.journal.begin_attempt(record['operation_id'])
        with pytest.raises(JournalError, match='cannot reopen'):
            library.host.retry(library.journal, library.profile, record['operation_id'], 'again')
        with pytest.raises(ResourceBusyError):
            library.journal.reserve(operation_key='x', capability='c', target='other',
                                    resource=ResourceRef('demo-library', 'document', 'report'))
    tracked = library.run('operation', 'track', record['operation_id'], '--profile', 'documents')
    # Its artifact is there, but nobody knows whether it has stopped.
    assert tracked['state'] == 'intended' and tracked['observation']['worker']['status'] == 'unknown'
    assert len(library.journal.attempts(record['operation_id'])) == 1


def test_two_writers_compete_for_the_same_document(library):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    barrier, journal = Barrier(2), library.journal

    def reserve(name):
        barrier.wait(timeout=5)
        try:
            return journal.reserve(operation_key=name, capability=name, target=name,
                                   resource=ResourceRef('demo-library', 'document', 'report'))[1]
        except ResourceBusyError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, ('one', 'two'))) == [False, True]


@needs_opa
@pytest.mark.parametrize('changes', [
    {'approved': False}, {'expires_at': '2020-01-01T00:00:00+00:00'}, {'expires_at': '2099-01-01T00:00:00'},
    {'expires_at': None}, {'target': 'another'}, {'profile': 'another'}, {'capabilities': ['extract_structure']},
    {'parameters_digest': '0' * 64}, {'parameters_digest': None}])
def test_an_export_needs_exactly_its_own_authorization(library, changes):
    library.ready()
    assert library.do('export_document', code=2, options=library.authorize(**changes))['reasons'] == [
        'EXPORT_NOT_AUTHORIZED']
    assert not (library.document / 'export.json').exists()


@needs_opa
def test_an_authorization_is_for_the_revision_that_was_seen(library):
    library.ready()
    options = library.authorize()
    structure = json.loads((library.document / 'structure.json').read_text())
    (library.document / 'structure.json').write_text(json.dumps({**structure, 'note': 'changed'}))
    assert library.do('export_document', code=2, options=options)['reasons'] == [
        'EXPORT_NOT_AUTHORIZED', 'PRECONDITIONS_NOT_PROVEN']


@needs_opa
def test_a_retry_needs_the_same_authorization(tmp_path, capsys):
    def fails(folder, producer):
        raise OSError('disk')
    library = Library(tmp_path, capsys, export_document=fails)
    library.ready()
    options = library.authorize()
    library.do('export_document', code=1, options=options)
    record, = library.journal.pending()
    library.run('operation', 'track', record['operation_id'], '--profile', 'documents')
    library.tools['export_document'] = demo.export
    with pytest.raises(JournalError, match='not authorized'):
        library.host.retry(library.journal, library.profile, record['operation_id'], 'again')
    library.host.retry(library.journal, library.profile, record['operation_id'], 'again',
                       json.loads(Path(options[1]).read_text()))
    tracked = library.run('operation', 'track', record['operation_id'], '--profile', 'documents')
    assert outcome(tracked) == ('committed', 'proven')


@needs_opa
@pytest.mark.parametrize('when', ['reopened', 'checked'])
def test_R124_15_a_retry_is_of_what_it_reopened(tmp_path, capsys, monkeypatch, when):
    """Somebody else closes and reopens it, right after this retry did or as it checks: this one starts nothing."""
    def fails(folder, producer):
        raise OSError('disk')
    library = Library(tmp_path, capsys, extract_structure=fails)
    library.do('extract_structure', code=1)
    operation = library.journal.pending()[0]['operation_id']
    library.run('operation', 'track', operation, '--profile', 'documents')
    started = []
    library.tools['extract_structure'] = lambda *asked: started.append(asked) or demo.extract(*asked)
    journal, other, host, now = library.journal, library.journal, library.host, []

    def another():
        other.mark(operation, 'not_committed')
        now.append(other.reopen(operation, 'mine')['generation'])
    if when == 'reopened':
        reopen = journal.reopen
        monkeypatch.setattr(journal, 'reopen', lambda *asked: (reopen(*asked), another())[0])
    else:
        recheck = host._recheck
        monkeypatch.setattr(host, '_recheck', lambda *asked: (recheck(*asked), another())[0])
    with pytest.raises(StaleError, match='nothing was started'):
        host.retry(journal, library.profile, operation, 'again')
    assert started == [] and other.get(operation)['state'] == 'intended' and other.generation(operation) == now[0]
    assert len(other.attempts(operation)) == 1
    demo.attempt(other, operation, recheck=list, start=lambda a: {'execution': a}, identify=lambda r: r['execution'], generation=now[0])
    assert other.get(operation)['state'] == 'submitted' and len(other.attempts(operation)) == 2


def test_a_human_decision_carries_the_conditions_of_its_domain():
    transition = {'name': 'decide', 'human_only': True, 'requires': {'exported': False}}
    facts = {'exported': False, 'validated': True, 'findings_open': False,
             'conflicting_operation_pending': False, 'operation_outcome_unproven': False}
    result, = evaluate(facts, [transition], human=demo.HUMAN)
    assert result['eligible'] and not any('merge' in name or 'review' in name for name in facts)
    assert evaluate({**facts, 'validated': None}, [transition], human=demo.HUMAN)[0]['unmet'] == ['validated']
    with pytest.raises(ValueError, match='contradicts'):
        evaluate(facts, [{**transition, 'requires': {'findings_open': True}}], human=demo.HUMAN)
    # Nobody said whether something is running: that does not mean that nothing is.
    silent = {k: v for k, v in facts.items() if k != 'conflicting_operation_pending'}
    assert evaluate(silent, [transition], human=demo.HUMAN)[0]['unmet'] == ['conflicting_operation_pending']


def exported(library):
    """An export done and not tracked yet: (its operation, the artifact, the log of its execution)."""
    library.ready()
    library.do('export_document', options=library.authorize(), track=False)
    record, = library.journal.pending()
    log = library.document / 'executions' / f'{record["dispatch_id"]}.json'
    return record['operation_id'], library.document / 'export.json', log


def again(library, operation):
    return library.run('operation', 'track', operation, '--profile', 'documents')


@needs_opa
def test_C14_C22_a_local_effect_is_proven_by_the_same_kernel_without_any_publication(library):
    operation, artifact, _ = exported(library)
    result = again(library, operation)
    evaluation = result['observation']['evaluation']
    assert outcome(result) == ('committed', 'proven') and evaluation['contract'] == 'documents.export@1'
    assert evaluation['satisfied_by'] == ['written@0', 'faithful@1']
    evidence, = evaluation['evidence'].values()
    assert (evidence['sha256'], evidence['modality']) == (demo._revision(artifact), 'observed')
    assert library.run('operation', 'show', operation)['judged_by'] == 'documents.export@1'
    # The rest of this domain goes on as it was, in the same journal.
    legacy = next(r for r in library.journal.settled(['report']) if r['capability'] == 'extract_structure')
    assert library.run('operation', 'show', legacy['operation_id'])['judged_by'] == 'legacy'


def rewrite(file, **changes):
    file.write_text(json.dumps({**json.loads(file.read_text()), **changes}, sort_keys=True))


def receipted(log, file, **changes):
    """As if the execution itself had written what is there now."""
    rewrite(log, wrote={**json.loads(log.read_text())['wrote'], 'revision': demo._revision(file), **changes})


@needs_opa
@pytest.mark.parametrize('break_it, objective, reason', [
    ('absent', 'unmet', 'export_missing'), ('unreadable', 'unproven', 'export_unreadable'), ('hash', 'unmet', 'hash_mismatch'),
    ('text', 'unmet', 'another_text'), ('revision', 'unmet', 'another_reference'), ('attempt', 'unproven', 'attribution_none'),
    ('replaced', 'unproven', 'attribution_associated'), ('structure', 'unproven', 'structure_not_available')])
def test_C22_the_export_is_judged_by_its_content_its_revision_and_its_execution(library, break_it, objective, reason):
    operation, artifact, log = exported(library)
    if break_it == 'absent':
        artifact.unlink()
    elif break_it == 'unreadable':
        artifact.write_text('{')
    elif break_it == 'hash':
        rewrite(artifact, text='something else')
    elif break_it == 'text':
        rewrite(artifact, text='something else', sha256=demo._digest('something else'))
    elif break_it == 'revision':
        rewrite(artifact, of={'source': '0' * 64, 'structure': '1' * 64})
    elif break_it == 'attempt':
        rewrite(artifact, producer='att_of_somebody')
    elif break_it == 'replaced':
        rewrite(artifact, note='the same text, from another hand')  # it still names this execution
    else:
        rewrite(library.document / 'structure.json', note='changed')
    if break_it in ('hash', 'text', 'revision'):
        receipted(log, artifact)
    result = again(library, operation)
    assert outcome(result) == ('worker_completed', objective)
    requirements = result['observation']['evaluation']['requirements']
    assert any(reason in r['reasons'] for r in requirements), requirements
    assert library.next()['goal']['proven'] is False and library.next()['next_kind'] == 'reconciliation'


@needs_opa
@pytest.mark.parametrize('receipt', [{}, {'producer': 'att_of_somebody'}, {'artifact': 'structure'}])
def test_PR18_01_the_receipt_and_the_export_have_to_say_the_same_of_who_made_it(library, receipt):
    """One of these very bytes is not enough if they say that they are of another attempt, or if it is of another write."""
    operation, artifact, log = exported(library)
    rewrite(artifact, producer=json.loads(log.read_text())['execution'] if 'artifact' in receipt else 'att_of_somebody')
    receipted(log, artifact, **receipt)
    result = again(library, operation)
    assert outcome(result) == ('worker_completed', 'unproven') and result['observation']['delivery']['status'] != 'confirmed'
    strength = 'attribution_associated' if 'artifact' in receipt else 'attribution_none'
    assert [r['reasons'] for r in result['observation']['evaluation']['requirements']] == [[strength]] * 2


def another(folder, _):
    return demo.export(folder, 'att_of_somebody')


def replaced(folder, attempt):
    receipt = demo.export(folder, attempt)
    another(folder, attempt)
    return receipt


def edited(folder, attempt):
    receipt = demo.export(folder, attempt)
    rewrite(folder / 'export.json', note='from another hand')  # it still names this attempt
    return receipt


@needs_opa
@pytest.mark.parametrize('tool, logged', [
    (lambda folder, attempt: another(folder, attempt) and None, False),  # somebody else publishes meanwhile
    (another, False),  # and the tool passes it off as its own
    (lambda folder, attempt: demo.export(folder, attempt) and None, False),  # nothing tells what it wrote
    (lambda folder, attempt: {**demo.export(folder, attempt), 'artifact': 'structure'}, False),
    (lambda folder, attempt: {k: v for k, v in demo.export(folder, attempt).items() if k != 'revision'}, False),
    (lambda folder, attempt: [demo.export(folder, attempt)], False),
    (replaced, True), (edited, True),
], ids=['of_another', 'passed_off', 'without_receipt', 'of_another_kind', 'cut', 'of_another_form', 'replaced', 'edited'])
def test_PR18_01_only_the_receipt_of_its_own_write_makes_an_export_of_the_attempt(tmp_path, capsys, tool, logged):
    library = Library(tmp_path, capsys, export_document=tool)
    operation, _, log = exported(library)
    assert ('wrote' in json.loads(log.read_text())) is logged
    result = again(library, operation)
    assert outcome(result) == ('worker_completed', 'unproven') and result['observation']['delivery']['status'] != 'confirmed'
    assert result['observation']['worker'] == {'status': 'ended', 'claimed': 'succeeded'}
    assert library.next()['goal']['proven'] is False


@needs_opa
def test_PR18_01_the_receipt_is_of_the_bytes_and_outlives_a_lost_answer(library):
    """Whoever goes on after a cut finds it in the log, with the kind, the attempt and the content."""
    operation, artifact, log = exported(library)
    told = json.loads(log.read_text())
    assert told['wrote'] == {'artifact': 'export', 'producer': log.stem, 'revision': demo._revision(artifact)}
    with library.journal.transaction() as db:
        db.execute("UPDATE operations SET state = 'intended', receipt = NULL, dispatch_id = NULL WHERE operation_id = ?", (operation,))
        db.execute("UPDATE attempts SET state = 'started' WHERE operation_id = ?", (operation,))
    assert outcome(again(library, operation)) == ('committed', 'proven')


@needs_opa
def test_PR18_01_a_log_from_before_the_receipt_shows_no_write(library):
    """It told what was at the path when the execution ended."""
    operation, artifact, log = exported(library)
    log.write_text(json.dumps({'execution': log.stem, 'outcome': 'succeeded', 'left': {'export': demo._revision(artifact)}}))
    assert outcome(again(library, operation)) == ('worker_completed', 'unproven')


@needs_opa
@pytest.mark.parametrize('name, place', [('structure', 'blocks'), ('structure', 'of'), ('validation', 'producer'), ('export', 'text'), ('export', 'note')])
def test_PR18_03_a_text_that_is_none_makes_an_artifact_unreadable_and_nothing_more(library, name, place):
    operation, _, _ = exported(library)
    file = library.document / f'{name}.json'
    before, wrong = file.read_text(), '\ud800'
    rewrite(file, **{place: {'blocks': [{'type': 'text', 'text': wrong}], 'of': {'source': wrong}}.get(place, wrong)})
    result, context = library.next(), library.run('context', 'report', '--profile', 'documents')
    assert result['facts'][{'structure': 'structure_available', 'validation': 'validated', 'export': 'exported'}[name]] is None
    assert not result['goal']['proven'] and not context['goal']['proven']
    assert (context['sources']['library']['status'], context['sources']['library']['why']) == ('partial', f'unreadable: {name}')
    tracked = again(library, operation)
    if name == 'validation':  # the export is not made from it
        assert outcome(tracked) == ('committed', 'proven')
    else:
        assert outcome(tracked) == ('worker_completed', 'unproven')
        file.write_text(before)
        assert outcome(again(library, operation)) == ('committed', 'proven')


@needs_opa
def test_PR18_03_any_text_there_is_can_be_exported(library):
    (library.document / 'source.txt').write_text('# Ação 日本 \U0001f600\n\ne\u0301\n', encoding='utf-8')
    library.do('extract_structure')
    library.do('validate_structure')
    assert outcome(library.do('export_document', options=library.authorize())) == ('committed', 'proven')


@needs_opa
def test_C22_an_export_of_a_source_that_changed_later_is_proven_and_of_before(library):
    operation, artifact, log_file = exported(library)
    again(library, operation)
    log = demo._revisions(library.document)
    (library.document / 'source.txt').write_text('# Another one\n')
    assert demo._revisions(library.document) != log
    binding = {'domain': 'documents-demo', 'work_unit': 'report', 'target': 'report', 'snapshot': log}
    leaf = {'id': 'written@0', 'effect': 'written', 'version': 1, 'with': {'artifact': 'export'}}
    (shown,), complete, _ = demo.look(library.document, binding, leaf, json.loads(log_file.read_text()))
    assert (shown['realization'], shown['reference'], shown['applicability'], complete) == (True, True, 'historical', True)


@needs_opa
def test_C22_a_proven_export_survives_a_restart_and_a_folder_that_cannot_be_read(library):
    operation, artifact, log = exported(library)
    content = json.loads(log.read_text())
    log.write_text(json.dumps({**content, 'outcome': None}))  # nobody knows yet that it ended
    first = again(library, operation)  # each command is a new process over the same files
    assert outcome(first) == ('submitted', 'proven')
    artifact.write_text('{')
    log.write_text(json.dumps(content))
    result = again(library, operation)
    assert outcome(result) == ('committed', 'proven')
    for requirement in result['observation']['evaluation']['requirements']:
        assert requirement['applicability'] == 'historical' and requirement['later']['reasons'] == ['export_unreadable']


def digested(content):
    return json.dumps({**content, 'sha256': demo._digest(content['text'])})


@needs_opa
@pytest.mark.parametrize('now, proven', [
    (lambda c: json.dumps(c, indent=3), True),  # the same content, written in another way
    (None, False), (lambda c: digested({**c, 'text': 'Something else'}), False), (lambda c: json.dumps({**c, 'sha256': '0' * 64}), False),
    (lambda c: json.dumps({**c, 'of': {**c['of'], 'structure': '0' * 64}}), False), (lambda c: json.dumps([c]), False), (lambda c: '{', False)])
def test_F03_18_the_goal_is_the_export_there_is(library, now, proven):
    operation, artifact, _ = exported(library)
    assert again(library, operation)['state'] == 'committed'
    content = json.loads(artifact.read_text())
    artifact.unlink() if now is None else artifact.write_text(now(content))
    for told in (library.next(), library.run('context', 'report', '--profile', 'documents')):
        assert told['goal'] == {'name': demo.GOAL, 'proven': proven, **({} if proven else {'was_proven': True})}
    artifact.write_text(json.dumps(content))
    assert library.next()['goal'] == {'name': demo.GOAL, 'proven': True}


@needs_opa
@pytest.mark.parametrize('change', ['nothing', 'export', 'log', 'folder'])
def test_F03_19_what_was_settled_is_not_looked_at_again(library, change):
    operation, artifact, log = exported(library)
    settled = again(library, operation)
    row, events = library.journal.get(operation), library.journal.events(operation)
    if change == 'export':
        artifact.write_text('[]')
    elif change == 'log':
        log.write_text('{')
    elif change == 'folder':
        shutil.rmtree(library.document)
    for _ in range(2):
        result = again(library, operation)
        assert (result['state'], result['observation']) == (settled['state'], settled['observation'])
    assert library.journal.get(operation) == row and library.journal.events(operation) == events


@needs_opa
@pytest.mark.parametrize('semantics, state', [('same', 'committed'), ('installed', 'worker_completed')])
@pytest.mark.parametrize('named', [True, False])
def test_F03_20_PR18_01_a_contract_is_judged_only_while_its_rules_mean_the_same(library, monkeypatch, named, semantics, state):
    """``installed``: made before there was a receipt, whether or not it says with which rules (f227e6e did not)."""
    operation, _, _ = exported(library)
    row = library.journal.get(operation)
    expectation = json.loads(row['expectation'])
    rules = expectation['contract'].pop('rules')
    if named:
        expectation['contract']['rules'] = {**rules, **({'documents.effects': 1} if semantics == 'installed' else {})}
    expectation['contract']['digest'] = digest(expectation['contract'])
    with library.journal.transaction() as db:
        db.execute('UPDATE operations SET expectation = ? WHERE operation_id = ?', (json.dumps(expectation), operation))
    if semantics == 'same':
        monkeypatch.setattr(demo, 'BASELINE', demo.RULES.versions)
    result = again(library, operation)
    assert result['state'] == state
    assert result['observation']['evaluation'].get('unsupported') == (None if semantics == 'same' else 'rules_not_supported')


@needs_opa
def test_F03_21_each_artifact_is_read_once(library, monkeypatch):
    """Another process replaces the files right after each one is read."""
    operation, artifact, _ = exported(library)
    read, counted = Path.read_bytes, []

    def replaced(path):
        told = read(path)
        if path.parent == library.document:
            counted.append(path.name)
            path.write_text('{"producer": "somebody", "of": {}, "text": "Another", "sha256": "0"}')
        return told
    monkeypatch.setattr(Path, 'read_bytes', replaced)
    result = again(library, operation)
    assert outcome(result) == ('committed', 'proven') and len(counted) == len(set(counted))


@needs_opa
@pytest.mark.parametrize('name, content', [
    (name, content) for name in ('structure', 'validation', 'export') for content in ('null', '[]', '"text"', '7', '{"of": []}', '{"of": {"source": 1}}')] + [
    ('structure', '{"of": {}}'), ('structure', '{"of": {}, "blocks": {}}'), ('structure', '{"of": {}, "blocks": [1]}'),
    ('structure', '{"of": {}, "blocks": [{"type": "text"}]}'), ('validation', '{"of": {}, "findings": {}}'), ('validation', '{"of": {}, "findings": [1]}'),
    ('export', '\udcff'), ('structure', '[' * 100000)])
def test_F03_23_an_artifact_of_another_form_cannot_be_read(library, name, content):
    """It is told as such, it enables nothing, and once it is mended everything goes on."""
    library.ready()
    file = library.document / f'{name}.json'
    before = file.read_bytes() if file.exists() else None
    file.write_bytes(content.encode('utf-8', 'surrogateescape'))
    result = library.next()
    assert result['facts'][{'structure': 'structure_available', 'validation': 'validated', 'export': 'exported'}[name]] is None and not result['goal']['proven']
    assert name in json.dumps(library.run('context', 'report', '--profile', 'documents'))
    file.write_bytes(before) if before is not None else file.unlink()
    assert library.do('export_document', options=library.authorize())['state'] == 'committed'


@needs_opa
@pytest.mark.parametrize('content', ['null', '[]', '{"execution": 1}', '{"execution": ID, "outcome": []}', '{"execution": ID, "outcome": "succeeded", "wrote": []}',
                                     '{"execution": ID, "outcome": "succeeded", "wrote": {"revision": 1}}',
                                     '{"execution": ID, "outcome": "succeeded", "wrote": {"revision": "\\ud800"}}'])
def test_F03_23_a_log_of_another_form_does_not_tell_an_end(library, content):
    operation, _, log = exported(library)
    before = log.read_text()
    log.write_text(content.replace('ID', json.dumps(log.stem)))
    result = again(library, operation)
    assert result['state'] not in ('committed', 'failed', 'worker_completed')
    log.write_text(before)
    assert outcome(again(library, operation)) == ('committed', 'proven')


@needs_opa
def test_F03_23_an_execution_that_wrote_nothing_is_judged(library):
    """It says that it ended well, and has no receipt."""
    operation, artifact, log = exported(library)
    artifact.unlink()
    log.write_text(json.dumps({'execution': log.stem, 'outcome': 'succeeded'}))
    result = again(library, operation)
    assert result['state'] not in ('committed', 'submitted') and 'unsupported' not in result['observation']['evaluation']


@needs_opa
def test_C22_alternatives_compose_over_local_effects(library):
    from sawe.contracts import bind, evaluate as judge
    operation, artifact, log = exported(library)
    binding = {'domain': 'documents-demo', 'work_unit': 'report', 'target': 'report',
               'snapshot': demo._revisions(library.document)}
    both = demo.CONTRACTS['export_document']['requires']['all_of']
    execution = json.loads(log.read_text())

    def judged(operator):
        contract = bind({'id': 'c', 'version': 1, 'requires': {operator: both}}, demo.EFFECTS, binding)
        return judge(contract, demo.EFFECTS, lambda leaf: demo.look(library.document, binding, leaf, execution))
    assert judged('all_of')['satisfaction'] is True and judged('any_of')['satisfied_by'] == ['written@0']
    rewrite(library.document / 'structure.json', note='changed')
    assert (judged('all_of')['satisfaction'], judged('any_of')['satisfaction']) == (None, True)


@needs_opa
def test_it_runs_without_the_software_domain_and_its_integrations(library):
    """Importing either of them, or any network module, fails in this process."""
    script = '''
import sys
for name in ("sawe_dev", "sawe_orca", "http", "http.client", "urllib.request"):
    sys.modules[name] = None
sys.path[:0] = {paths!r}
import documents_demo as demo
composition = dict(runtimes=[demo.DocumentsHost()], extensions=[demo.DocumentCommands()])
def sawe(*args, code=0):
    got = demo.main(["--config-dir", {root!r}, "--state-dir", {root!r} + "/state", *args], **composition)
    assert got == code, (args, got)
for capability in ("extract_structure", "validate_structure", "correct_structure", "validate_structure"):
    sawe("dispatch", "report", "--profile", "documents", "--capability", capability, "--live")
    journal = demo.Journal({root!r} + "/state/journal.db")
    sawe("operation", "track", journal.pending()[0]["operation_id"], "--profile", "documents")
sawe("document", "inspect", "report", "--profile", "documents")
sawe("document", "export", "report", "--profile", "documents", "--live", code=2)
sawe("doctor")
sawe("status")
'''.format(paths=[str(ROOT / 'src'), str(SOURCE)], root=str(library.path))
    done = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert library.next()['next'] == 'decide_export'


@needs_opa
def test_both_domains_share_one_journal_without_meeting(library):
    from acp_fixtures import REPO
    from sawe_dev import units
    from sawe_orca.adapter import reconcile_operations
    from sawe_orca.orca import Orca
    journal = library.journal
    units.observe(journal, REPO, issue=1, profile='p')
    other = journal.reserve(operation_key='k', capability='dispatch_developer', target=f'{REPO}#1',
                            resource=ResourceRef('n', 'k', 'a'), executor='orca', capacity_limit=1)[0]
    assert outcome(library.do('extract_structure')) == ('committed', 'proven')  # not held by the other domain
    library.do('validate_structure', track=False)
    seen = reconcile_operations(journal, Orca(runner=listing()))
    assert [o['operation_id'] for o in seen] == [other['operation_id']]
    assert units.record(journal, 'report') is None and journal.unit('documents-demo', f'{REPO}#1') is None


# --- ``sawe context``: the same form for another domain (F10, C10 and C17) ---

def seen(library, *extra):
    """It writes nothing, and its answer is the one of ``next``."""
    content = lambda: {p: p.read_bytes() for p in library.path.rglob('*')  # noqa: E731
                       if p.is_file() and p.stat().st_size and not p.name.endswith('-shm') and '__pycache__' not in p.parts}
    before = content()
    found = library.run('context', 'report', '--profile', 'documents', *extra)
    assert content() == before
    following = library.next()
    assert found['now']['next_kind'] == 'unavailable' or {
        k: found['now'][k] for k in ('next', 'next_kind')} == {k: following[k] for k in ('next', 'next_kind')}
    return found


@needs_opa
def test_a_document_has_a_context_along_its_whole_cycle(library):
    found = seen(library)
    assert found['operations'] == {'status': 'none_recorded', 'items': []} and found['records'] == []
    for capability in ('extract_structure', 'validate_structure'):
        library.do(capability)
    found = seen(library, '--compact')
    assert found['findings']['counts'] == {'open': 1, 'revalidate': 0, 'unknown': 0}
    library.do('correct_structure')
    found = seen(library)  # the report is of the structure that was corrected: it says nothing of this one
    assert {r['ref']: r['current'] for r in found['records']} == {'structure': True, 'validation': False}
    assert found['findings']['counts'] == {'open': 0, 'revalidate': 1, 'unknown': 0}
    library.do('validate_structure')
    assert seen(library)['decisions'] == [{'decision': 'export', 'capability': 'export_document', 'ready': True}]
    library.do('export_document', options=library.authorize())
    found = seen(library)
    assert (found['goal']['proven'], found['now']['next_kind'], len(found['operations']['items'])) == (True, 'terminal', 5)
    assert all(o['recorded']['objective'] == 'proven' for o in found['operations']['items'])


@needs_opa
def test_what_cannot_be_read_of_a_document_is_told_and_the_library_is_not_listed(library, monkeypatch):
    library.do('extract_structure', track=False)
    execution = library.document / 'executions'
    found = seen(library)
    operation = found['operations']['items'][0]
    assert (operation['recorded_state'], operation['recorded']['worker'], operation['observed_now']) == (
        'submitted', 'not_observed', {'answer': 'found', 'claimed': 'succeeded'})
    log = next(execution.iterdir())
    content = log.read_text()
    log.write_text('{')
    assert seen(library)['operations']['items'][0]['observed_now']['answer'] == 'unavailable'
    log.unlink()
    assert seen(library)['operations']['items'][0]['observed_now'] == {'answer': 'not_found'}
    log.write_text(content)
    (library.document / 'structure.json').write_text('{')
    found = seen(library)
    source = found['sources']['library']
    assert (source['status'], source['why'], source['scope']) == ('partial', 'unreadable: structure', 'this document only')
    assert source['at'] and found['now']['partly_read'] == ['library'] and found['now']['next_kind'] == 'unavailable'
    (library.path / 'library/other').mkdir()
    listed = []
    real = Path.iterdir
    monkeypatch.setattr(Path, 'iterdir', lambda self: listed.append(self) or real(self))
    found = library.run('context', 'nothing', '--profile', 'documents')
    assert found['resources'][0]['answer'] == 'not_found' and found['now']['next_kind'] == 'unavailable'
    assert listed == []


@needs_opa
@pytest.mark.parametrize("integrity", ["matches", "other_attempt", "wrong_log_only"])
def test_document_log_must_name_the_journal_attempt(library, integrity):
    library.ready()
    dispatched = library.do("export_document", options=library.authorize(), track=False)
    attempt = dispatched["receipt"]["execution"]
    if integrity != "matches":
        export = library.document / "export.json"
        log = library.document / "executions" / f"{attempt}.json"
        exported, logged = json.loads(export.read_text()), json.loads(log.read_text())
        logged["execution"] = "another-attempt"
        if integrity == "other_attempt":
            exported["producer"] = logged["execution"]
            export.write_text(json.dumps(exported))
            logged["wrote"].update(producer=logged["execution"], revision=demo._revision(export))
        log.write_text(json.dumps(logged))
    result = library.run("operation", "track", attempt, "--profile", "documents")
    assert (outcome(result) == ("committed", "proven")) == (integrity == "matches")
    if integrity != "matches":
        assert result["observation"]["delivery"]["status"] != "confirmed"


@needs_opa
@pytest.mark.parametrize("source", ["ordinary", "blank_line", "empty_heading"])
def test_document_export_accepts_empty_text_blocks(library, source):
    (library.document / "source.txt").write_text({
        "ordinary": "# Heading\nText", "blank_line": "# Heading\n\nText", "empty_heading": "# \nText",
    }[source])
    library.do("extract_structure")
    library.do("validate_structure")
    assert outcome(library.do("export_document", options=library.authorize())) == ("committed", "proven")


@needs_opa
def test_document_context_handles_artifact_extension(library):
    library.ready()
    export = library.document / "export.json"
    demo.export(library.document, "fixture")
    baseline = library.run("context", "report", "--profile", "documents")
    record = json.loads(export.read_text())
    record["of"]["format"] = "text"
    export.write_text(json.dumps(record))
    result = library.run("context", "report", "--profile", "documents")
    assert result["now"] == baseline["now"]
    assert result["records"] == baseline["records"]
