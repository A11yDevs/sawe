"""#42: the three reviews of the flow, each by its own contract (D1-D5).

``technical_review``, ``architectural_review`` and ``reassessment`` measure only that their own report was
published (``report_published`` 1), by the receipt of their one call and by reading it again. One report never
stands for another. T1 to T9 of the issue; the call is the one that 1.3.0 recorded (``before_140``), and nothing reaches GitHub.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, PR, REPO
from sawe.effect_verification import RULES as KERNEL
from sawe.effect_verification import unsupported as check
from sawe.journal import Journal, StaleError
from sawe_dev import effects
from sawe_dev.effect_verification import reviews
from test_acquisition import hall_profile
from test_clips_attribution import OLD, PILOT, rebound
from test_managed import OPERATIONS, TARGET
from test_reconciliation import another_writes, reader
from test_review_receipt import COMMITTED, Press, told, written

ALL = ['technical_review', 'architectural_review', 'reassessment']
# purpose: (its report, the role that writes it, the profile its worker is served with)
OWN = {'technical_review': ('technical-review', 'reviewer', 'reviewer'),
       'architectural_review': ('architectural-review', 'architect', 'architect'),
       'reassessment': ('architectural-reassessment', 'architect', 'architect')}
NEW = ['architectural_review', 'reassessment']
# The catalog of v0.4.0 and v0.4.1, before #42.
BEFORE = {'report_published': {1: {'report': ('technical-review',)}}}
# dev.technical-review@1 bound with this, in main@42f3b2f before #42: the same, to the byte.
BOUND = dict(work_unit='github:o/r#7', target='o/r#7', profile='p', repository='o/r', pr=7,
             snapshot={'head': 'a' * 40, 'base': 'b' * 40}, operation='op_x', execution='orca:ctx_x')
TECHNICAL_DIGEST = '3127abc20d055b464252b8a21946b40597e28e03a0ce7200d370b12b6e5676e1'


def configure(press, **operations):
    found = json.loads((press.path / 'profiles/p.json').read_text())
    found['config']['operations'] = operations
    (press.path / 'profiles/p.json').write_text(json.dumps(found))


class Desk(Press):
    """A press whose project asks for a contract for each of the three reviews."""

    def __init__(self, path, capsys, contracts=ALL, **operations):
        super().__init__(path, capsys)
        self.contracts = list(contracts)
        configure(self, **{**OPERATIONS, **operations})

    def starts(self, number=1, purpose='technical_review', runtime='opencode'):
        dispatch = self.host.dispatch(number, OWN[purpose][2], runtime=runtime)
        self.register(dispatch, purpose)
        return dispatch


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


def report(purpose, **changes):
    return written(OWN[purpose][0], **changes)


def calls(press, dispatch):
    return press.journal.calls(press.operation(dispatch)['operation_id'])


# T1: a contract as it was recorded ---------------------------------------------

@pytest.mark.parametrize('purpose', ALL)
def test_T1_a_recorded_contract_is_of_its_own_purpose(tmp_path, capsys, purpose):
    asked = Desk(tmp_path / 'asked', capsys)
    contract = asked.contract(asked.starts(purpose=purpose))
    assert (contract['id'], contract['version']) == (reviews.CONTRACTS[purpose]['id'], 1)
    assert contract['requires']['all_of'][0]['with'] == {'report': OWN[purpose][0]}
    assert contract['binding']['snapshot'] == {'head': H1, 'base': BASE}
    others = [p for p in ALL if p != purpose]
    legacy = Desk(tmp_path / 'legacy', capsys, contracts=others)
    dispatch = legacy.starts(purpose=purpose)
    assert 'contract' not in json.loads(legacy.operation(dispatch)['expectation'])


# T2: track by the rules, with compliance said by the project ------------------------------------------

@pytest.mark.parametrize('purpose', NEW)
def test_T2_track_concludes_by_receipt_and_reading_through_the_rules(desk, purpose, monkeypatch):
    runs = []
    conclude = reviews.JUDGMENT.conclude
    monkeypatch.setattr(reviews.JUDGMENT, 'conclude', lambda *a, **k: runs.append(1) or conclude(*a, **k))
    dispatch = desk.starts(purpose=purpose)
    assert desk.contract(dispatch)['rules'] == {'sawe.contracts': 1, 'sawe.witnesses': 1, 'sawe_dev.attribution': 1,
                                                'sawe_dev.realization': 1}
    out = desk.publishes(dispatch, report(purpose))
    assert out['status'] == 'submitted' and out['receipt']['outcome'] == 'answered'
    result = desk.ends(dispatch)
    assert told(result) == COMMITTED and runs and len(desk.posted) == 1
    assert calls(desk, dispatch)[0]['answer']['publisher'] == 'github-review@1'


@pytest.mark.parametrize('purpose', NEW)
def test_T2_without_a_transcript_compliance_unknown_is_accepted_only_when_the_project_says_so(tmp_path, capsys, purpose):
    said = Desk(tmp_path / 'said', capsys)
    dispatch = said.starts(purpose=purpose, runtime='antigravity')
    said.publishes(dispatch, report(purpose))
    result = said.ends(dispatch)
    assert told(result) == COMMITTED and result['observation']['compliance']['status'] == 'unknown'
    operations = {k: v for k, v in OPERATIONS.items() if k != 'compliance'}
    silent = Press(tmp_path / 'silent', capsys)
    silent.contracts = ALL
    configure(silent, **operations)
    dispatch = silent.host.dispatch(1, OWN[purpose][2], runtime='antigravity')
    silent.register(dispatch, purpose)
    silent.publishes(dispatch, report(purpose))
    result = silent.ends(dispatch)
    assert told(result) == ('worker_completed', 'proven', True, 'confirmed')
    assert silent.next()['impediments']['operation_not_accepted'] == 'human' and len(silent.posted) == 1


# T3: one report never stands for another (D5) ---------------------------------------------------------

@pytest.mark.parametrize('purpose', ALL)
@pytest.mark.parametrize('kind', [own[0] for own in OWN.values()])
def test_T3_only_its_own_report_counts(tmp_path, capsys, purpose, kind):
    desk = Desk(tmp_path, capsys)
    dispatch = desk.starts(purpose=purpose)
    if kind == OWN[purpose][0]:
        desk.publishes(dispatch, written(kind))
        assert told(desk.ends(dispatch)) == COMMITTED
        return
    desk.pull.report(kind, channel='review')  # published by somebody else: still not this operation's report
    assert told(desk.ends(dispatch)) == ('worker_completed', 'unmet', False, 'none') and desk.posted == []


@pytest.mark.parametrize('purpose', ALL)
def test_T3_its_report_written_by_another_role_does_not_count(desk, purpose):
    other = 'architect' if OWN[purpose][1] == 'reviewer' else 'reviewer'
    dispatch = desk.starts(purpose=purpose)
    desk.pull.post(report(purpose, role=other), 'review')
    result = desk.ends(dispatch)
    assert result['state'] == 'worker_completed' and result['observation']['evaluation']['satisfaction'] is not True


# T4: what the validator refuses is no report -------------------------------------------------------------

def test_T4_a_reassessment_the_validator_rejects_satisfies_nothing(desk):
    desk.validate = lambda found: found['report_type'] != 'architectural-reassessment'
    dispatch = desk.starts(purpose='reassessment')
    desk.pull.report('architectural-reassessment', channel='review')
    result = desk.ends(dispatch)
    assert result['state'] == 'worker_completed' and result['observation']['evaluation']['satisfaction'] is not True
    assert desk.posted == []


# T6: what does not change ---------------------------------------------------------------------------------

def test_T6_the_domain_judges_no_relation_of_the_protocol():
    source = ''.join(p.read_text() for p in Path(reviews.__file__).parent.rglob('*') if p.suffix in ('.py', '.clp'))
    assert not any(word in source for word in ('supersedes', 'considers', 'verdict'))


# T7: digests and the contracts bound before ----------------------------------------------------------------

CLP = {'sawe.contracts': '1ba2fa92a3f0', 'sawe.witnesses': '4450351aa308', 'sawe_dev.attribution': '8bb2b46d7040',
       'sawe_dev.realization': 'e0b548520c23'}


def test_T7_the_rules_are_those_of_v040_and_v041():
    modules = {m.name: m for m in [*KERNEL.modules, *reviews.JUDGMENT.modules]}
    assert {name: hashlib.sha256(m.file.read_bytes()).hexdigest()[:12] for name, m in modules.items()} == CLP
    assert reviews.JUDGMENT.conclude([], ()).trace['digest'][:12] == '392c6d67dfd4'
    root = Path(__file__).parents[1] / 'examples/documents'
    spec = importlib.util.spec_from_file_location('documents_demo_t7', root / 'documents_demo.py')
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    assert demo.RULES.conclude([], ()).trace['digest'][:12] == '52b72b0a436c'


def test_T7_the_contract_of_the_technical_review_has_the_same_digest():
    assert reviews.contract('technical_review', **BOUND)['digest'] == TECHNICAL_DIGEST
    assert reviews.CONTRACTS['technical_review'] == {'id': 'dev.technical-review', 'version': 1, 'requires': {'all_of': [
        {'effect': 'report_published', 'version': 1, 'attribution': 'confirmed', 'with': {'report': 'technical-review'}}]}}


@pytest.mark.parametrize('purpose', ALL)
def test_T7_each_contract_keeps_the_judge_it_was_bound_with(purpose):
    new = effects.contract(purpose, work_unit='w', target=f'{REPO}#{PR}', profile='p', repository=REPO, pr=PR,
                           snapshot={'head': H1, 'base': BASE}, operation='external:ctx_1', execution='orca:ctx_1')
    old, pilot = json.loads(json.dumps(new)), json.loads(json.dumps(new))
    rebound(old, dict(OLD))
    rebound(pilot, dict(PILOT))
    assert (effects.made_with(new), effects.made_with(old), effects.made_with(pilot)) == (effects.RULES, {}, effects.ATTRIBUTION.versions)
    assert effects._evaluator(new) is effects._judged
    assert [effects._evaluator(c) for c in (old, pilot)] == [judge for _, judge in effects._EVALUATORS[:2]]
    assert effects.unsupported(new) is None


# T8: a package of before refuses the new contracts, and reads what ended -------------------------------------

@pytest.mark.parametrize('purpose', NEW)
def test_T8_the_catalog_of_before_does_not_know_the_new_contracts(purpose):
    contract = reviews.contract(purpose, **BOUND)
    assert check(contract, BEFORE, reviews.RULES, admits=reviews.admitted) == 'effect_not_supported'
    assert check(reviews.contract('technical_review', **BOUND), BEFORE, reviews.RULES, admits=reviews.admitted) is None


@pytest.mark.parametrize('purpose', NEW)
def test_T8_an_open_operation_is_left_unjudged_and_an_ended_one_stays_readable(tmp_path, capsys, purpose, monkeypatch):
    desk = Desk(tmp_path / 'ended', capsys)
    ended = desk.starts(purpose=purpose)
    desk.publishes(ended, report(purpose))
    assert told(desk.ends(ended)) == COMMITTED
    opened = desk.starts(2, purpose=purpose)
    desk.publishes(opened, report(purpose))
    desk.host.finish(opened)
    monkeypatch.setattr(reviews, 'CATALOG', BEFORE)
    result = desk.track(opened)
    evaluation = result['observation']['evaluation']
    assert result['state'] != 'committed' and evaluation['unsupported'] == 'effect_not_supported' and evaluation['satisfaction'] is None
    shown = desk.run('operation', 'show', ended)
    assert shown['state'] == 'committed' and shown['observation']['objective']['status'] == 'proven'
    assert len(desk.posted) == 2
    monkeypatch.undo()
    assert told(desk.track(opened)) == COMMITTED and len(desk.posted) == 2


# T9: M17 with the new contracts --------------------------------------------------------------------------------

@pytest.mark.parametrize('purpose', NEW)
def test_T9_a_conflict_is_read_again_once_and_then_told(desk, purpose):
    dispatch = desk.starts(purpose=purpose)
    desk.publishes(dispatch, report(purpose))
    desk.host.finish(dispatch)
    journal, runtime = reader(desk)
    operation_id = journal.by_dispatch(dispatch, 'orca')['operation_id']
    write, times = journal.record_observation, []

    def always(*args, **known):
        times.append(1)
        another_writes(journal, operation_id, len(times))
        return write(*args, **known)
    journal.record_observation = always
    with pytest.raises(StaleError):
        runtime.track(journal, hall_profile(desk), journal.by_dispatch(dispatch, 'orca'))
    assert len(times) == 2 and journal.get(operation_id)['state'] == 'submitted'
    assert told(desk.track(dispatch)) == COMMITTED and len(desk.posted) == 1 and len(journal.calls(operation_id)) == 1


@pytest.mark.parametrize('purpose', NEW)
def test_T9_one_stale_observation_is_dropped_and_the_next_is_of_the_record_as_it_is(desk, purpose):
    dispatch = desk.starts(purpose=purpose)
    desk.publishes(dispatch, report(purpose))
    desk.host.finish(dispatch)
    journal, runtime = reader(desk)
    operation_id = journal.by_dispatch(dispatch, 'orca')['operation_id']
    write, times = journal.record_observation, []

    def once(*args, **known):
        times.append(1)
        if len(times) == 1:
            another_writes(journal, operation_id, 1)
        return write(*args, **known)
    journal.record_observation = once
    result = runtime.track(journal, hall_profile(desk), journal.by_dispatch(dispatch, 'orca'))
    assert len(times) == 2 and result['state'] == 'committed'
    assert Journal(journal.path).get(operation_id)['state'] == 'committed' and len(desk.posted) == 1


@pytest.mark.parametrize('purpose', NEW)
def test_T3_a_purpose_served_by_another_role_does_not_take_the_report_of_the_architect(tmp_path, capsys, purpose):
    """The role is the project's: its own report, written as the protocol has it, is no report of a reviewer."""
    changed = json.loads(json.dumps(OPERATIONS))
    changed['purposes'][purpose]['role'] = 'reviewer'
    desk = Desk(tmp_path, capsys, purposes=changed['purposes'])
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, purpose)
    desk.pull.post(report(purpose), 'review')
    assert desk.ends(dispatch)['state'] != 'committed'
