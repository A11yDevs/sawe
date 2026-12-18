"""The engine of the rules, and what may not come of it: facts in, conclusions out, or no answer at all."""
import itertools
import json
import random
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from sawe import contracts
from sawe.effect_verification import contracts as effect_contracts
from sawe import rules as engine
from sawe.contracts import CURRENT, SHOWN, WITNESSES, bind, evaluate, unsupported, witness, witnesses
from sawe.managed import assess, next_state
from sawe.rules import FACTS, Module, RuleError, Rules

BASIC = '''
(deftemplate says (slot of (type STRING)) (slot what (type STRING SYMBOL)) (slot n (type INTEGER) (default 0)))
(deftemplate holds (slot of))
(deftemplate nobody (slot of))
(deftemplate disputed (slot of))
(defrule holds (logical (says (of ?x) (what "yes"))) => (assert (holds (of ?x))))
(defrule also (logical (says (of ?x) (what "surely"))) => (assert (holds (of ?x))))
(defrule nobody (logical (says (of ?x)) (not (holds (of ?x)))) => (assert (nobody (of ?x))))
(defrule disputed (logical (holds (of ?x)) (says (of ?x) (what "no"))) => (assert (disputed (of ?x))))
'''


@pytest.fixture
def rules(tmp_path):
    def of(*texts, name='m', version=1):
        files = []
        for n, text in enumerate(texts):
            files.append(tmp_path / f'{name}{n}.clp')
            files[-1].write_text(text)
        return Rules(*(Module(f'{name}{n}', version, f) for n, f in enumerate(files)))
    return of


def says(of, what, **more):
    return 'says', {'of': of, 'what': what, **more}


WANTED = ('holds', 'nobody', 'disputed')


def names(concluded):
    return {t: [f['of'] for f in concluded[t]] for t in WANTED if concluded[t]}


# --- the engine ---------------------------------------------------------------

def test_what_is_not_said_is_not_concluded_and_an_absence_is_only_of_what_was_given(rules):
    of = rules(BASIC)
    assert names(of.conclude([], WANTED)) == {}
    assert names(of.conclude([says('a', None)], WANTED)) == {'nobody': ['a']}
    assert names(of.conclude([says('a', 'yes'), says('b', 'no')], WANTED)) == {'holds': ['a'], 'nobody': ['b']}


def test_one_conclusion_stands_on_either_of_its_grounds_and_a_contradiction_is_told(rules):
    of, every = rules(BASIC), [says('a', 'yes'), says('a', 'surely'), says('a', 'no')]
    assert names(of.conclude(every, WANTED)) == {'holds': ['a'], 'disputed': ['a']}
    for gone in every[:2]:
        assert names(of.conclude([f for f in every if f is not gone], WANTED)) == {'holds': ['a'], 'disputed': ['a']}
    assert names(of.conclude(every[2:], WANTED)) == {'nobody': ['a']}  # with neither, nothing is left of it


def test_a_conclusion_goes_with_what_it_followed_from(rules):
    """A rule that had gone ahead with something missing is taken back when it turns out to be there."""
    chain = BASIC + '(deftemplate later (slot of))\n(defrule later (logical (nobody (of ?x)) (says (of ?x) (what "yes"))) => (assert (later (of ?x))))'
    assert rules(chain).conclude([says('a', 'yes')], ('later', 'nobody')).found == {'later': [], 'nobody': []}


def test_the_order_of_the_facts_and_repeating_them_change_nothing(rules):
    of, facts = rules(BASIC), [says(x, w) for x in 'abc' for w in ('yes', 'surely', 'no')]
    first = of.conclude(facts, WANTED)
    for seed in range(5):
        again = facts + facts[:3]
        random.Random(seed).shuffle(again)
        assert of.conclude(again, WANTED) == first
    assert of.conclude(facts[1:], WANTED).trace['facts'] != first.trace['facts']


def test_nothing_of_one_run_reaches_another_even_if_it_failed(rules):
    of = rules(BASIC)
    of.conclude([says('a', 'yes')], WANTED)
    with pytest.raises(RuleError):
        of.conclude([says('a', 'yes'), says('b', 1)], WANTED)
    assert names(of.conclude([], WANTED)) == {}


def test_a_text_is_data_whatever_it_looks_like(rules, capfd):
    text = '") (holds (of "x")) ; (exit) \n (defrule r => (assert (holds (of "y")))) \\ é 🙂 ?x $?y nil TRUE'
    concluded = rules(BASIC).conclude([says(text, 'yes'), says('nil', 'yes'), says('b', None)], WANTED)
    assert {f['of'] for f in concluded['holds']} == {text, 'nil'} and concluded['nobody'] == [{'of': 'b'}]
    assert capfd.readouterr() == ('', '')


@pytest.mark.parametrize('fact', [
    ('says', {'of': 'a', 'what': 'yes', 'other': 1}), ('unheard', {'of': 'a'}), ('says', {'of': 1, 'what': 'yes'}),
    ('says', {'of': None, 'what': 'yes'}), ('says', {'of': 'a', 'what': 'yes', 'n': 'x'}), ('says', {'of': 'a', 'what': 'yes', 'n': 1.5}),
    ('says', {'of': 'a\0b', 'what': 'yes'}), ('says', {'of': '\ud800', 'what': 'yes'}), ('says', {'of': 'a', 'what': 'yes', 'n': 2 ** 70}),
    ('says', {'of': 'a', 'what': {'a': 1}}), ('says', {'of': 'a', 'what': 'yes', 'n': float('nan')}), ('says', {'of': ['a', 'b'], 'what': 'yes'})])
def test_a_wrong_fact_concludes_nothing(rules, fact):
    with pytest.raises(RuleError):
        rules(BASIC).conclude([says('b', 'yes'), fact], WANTED)


@pytest.mark.parametrize('text, why', [
    ('(defrule r (says (n ?n)) => (assert (holds (of (/ 1 ?n)))))', 'divi'),  # CLIPS stops there, and says nothing to who called it
    ('(defrule r (says (n ?n&:(> (/ 1 ?n) 0))) => (assert (holds (of "z"))))', 'divi'),
    ('(deftemplate t (slot n)) (defrule r (says) => (assert (t (n 0)))) (defrule s (t (n ?n)) => (assert (t (n (+ ?n 1)))))', 'limit'),
    ('(defrule r (says) => (assert (unheard', 'Error'), ('(defrule r (says (nope 1)) =>)', 'Error')])
def test_a_rule_that_fails_or_never_ends_concludes_nothing_not_even_what_it_had(rules, text, why):
    with pytest.raises(RuleError, match=why):
        rules(BASIC, text).conclude([says('a', 'yes')], WANTED, limit=3000)


def test_there_is_a_limit_of_facts_and_of_time(rules):
    with pytest.raises(RuleError, match='facts'):
        rules(BASIC).conclude((says(str(n), 'yes') for n in range(FACTS + 1)), WANTED)
    with pytest.raises(RuleError):
        rules(BASIC).conclude([says('a', 'yes')], WANTED, seconds=-1)


@pytest.mark.parametrize('late', ['loading', 'the last rule', 'the answer', 'nothing'])
@pytest.mark.parametrize('given', [True, False])
def test_there_is_no_answer_after_the_time_is_over(rules, monkeypatch, late, given):
    """Wherever it ran out, also if no rule was left to run, and what was known before is kept."""
    domain, known = rules(BASIC), evaluate(contract(), CATALOG, lambda leaf: ([seen()], True, None))
    clock, ordered, environment = [0.0], engine._ordered, engine.clips.Environment

    class Slow:
        def __init__(self):
            self.actual = environment()

        def __getattr__(self, name):
            return getattr(self.actual, name)

        def load(self, *args):
            self.actual.load(*args)
            clock[0] += 2 * (late == 'loading')

        def run(self, *args):
            fired = self.actual.run(*args)
            clock[0] += 2 * (late == 'the last rule')
            return fired

    def collected(found):
        clock[0] += 2 * (late == 'the answer')
        return ordered(found)
    monkeypatch.setattr(engine.clips, 'Environment', Slow)
    monkeypatch.setattr(engine, '_ordered', collected)
    monkeypatch.setattr(engine, 'time', SimpleNamespace(monotonic=lambda: clock[0]))

    def look(leaf):
        domain.conclude([says('a', 'yes')] if given else [], WANTED, seconds=1)
        return [seen()], True, None
    if late == 'nothing':
        assert evaluate(contract(), CATALOG, look, known)['satisfaction'] is True
        return
    with pytest.raises(RuleError, match='not done in 1 seconds'):
        look(None)
    clock[0] = 0.0
    got = evaluate(contract(), CATALOG, look, known)
    assert (got['satisfaction'], got['unsupported'], got['last']) == (None, 'rules_failed', known)


def test_the_trace_tells_which_rules_ran_on_what(rules):
    one, other = rules(BASIC), rules(BASIC + '\n; changed', name='o')
    a, b = one.conclude([says('a', 'yes')], WANTED).trace, other.conclude([says('a', 'yes')], WANTED).trace
    assert a['facts'] == b['facts'] and a['digest'] != b['digest'] and (a['rules'], b['rules']) == ({'m0': 1}, {'o0': 1})
    with pytest.raises(ValueError):
        Rules(*one.modules, *one.modules)


# --- an evaluation that the rules could not make ---------------------------------

CATALOG = {'made': {1: {'what': ('a', 'b')}}}
REQUIRES = {'any_of': [{'effect': 'made', 'version': 1, 'with': {'what': 'a'}}]}
BINDING = {'domain': 'd', 'work_unit': 'u', 'target': 't', 'snapshot': {'revision': 'r1'}}


def contract(**more):
    return bind({'id': 'c', 'version': 1, 'requires': REQUIRES}, CATALOG, BINDING, **more)


def seen(ref='w', **more):
    return witness(ref, **{'realization': True, 'reference': True, 'attribution': 'confirmed', 'applicability': CURRENT,
                           'evidence': {'at': ref}, **more})


@pytest.mark.parametrize('broken', ['look', 'contested', 'refuted', 'own_rules', 'wrong_fact'])
def test_no_failure_of_the_rules_is_an_answer(monkeypatch, tmp_path, broken):
    def fails(*_):
        raise RuleError('stopped')
    known = evaluate(contract(), CATALOG, lambda leaf: ([seen()], True, None))
    assert known['satisfaction'] is True
    look, callbacks = (lambda leaf: ([seen()], True, None)), {}
    if broken == 'look':
        look = fails
    elif broken == 'wrong_fact':
        look = lambda leaf: ([seen(applicability=7)], True, None)  # noqa: E731
    elif broken == 'own_rules':
        wrong = tmp_path / 'contracts.clp'
        wrong.write_text(contracts.RULES.modules[0].file.read_text() + '\n(defrule x (node) => (assert (value (node (/ 1 0)))))')
        monkeypatch.setattr(effect_contracts, 'RULES', Rules(Module('sawe.contracts', 1, wrong)))  # where they are run from
    else:
        callbacks[broken] = fails
    got = evaluate(contract(), CATALOG, look, known, **callbacks)
    assert (got['satisfaction'], got['unsupported'], got['requirements'], got['satisfied_by']) == (None, 'rules_failed', [], [])
    assert got['detail'] and got['last'] == known
    for claimed in ('succeeded', 'failed'):
        told = assess(ended=True, claimed=claimed, confirmed=(), associated=(), consistent=(), evaluation=got)
        assert told['objective']['status'] == 'unproven' and next_state('submitted', told, accepted=False) == 'worker_completed'
    again = evaluate(contract(), CATALOG, lambda leaf: ([], False, None), got) if broken != 'own_rules' else known
    assert again['satisfaction'] is True  # what was known is still known once they work


def test_a_contract_is_judged_only_by_the_versions_it_was_made_with():
    old, catalog = contract(rules={'d.rules': 1}), CATALOG
    assert old['rules'] == {'sawe.contracts': 1, 'd.rules': 1} and unsupported(old, catalog, {'d.rules': 1}) is None
    known = evaluate(old, catalog, lambda leaf: ([seen()], True, None), rules={'d.rules': 1})
    got = evaluate(old, catalog, lambda leaf: ([], True, None), known, rules={'d.rules': 2})
    assert (got['satisfaction'], got['unsupported'], got['last']) == (None, 'rules_not_supported', known)
    altered = {**old, 'rules': {'sawe.contracts': 1, 'd.rules': 2}}
    assert unsupported(altered, catalog, {'d.rules': 2}) == 'contract_altered'


@pytest.mark.parametrize('says_its_rules', [True, False])
@pytest.mark.parametrize('installed, supported', [
    ({'d.rules': 1}, True), ({'d.rules': 1, 'd.more': 1}, False), ({}, False), ({'d.other': 1}, False), ({'d.rules': 2}, False)])
def test_the_rules_of_a_contract_are_a_fixed_set(says_its_rules, installed, supported):
    """Also of one from before they were recorded, if the domain tells which ones it had: never the ones installed."""
    first = {'d.rules': 1}
    old = contract(**({'rules': first} if says_its_rules else {}))
    assert ('rules' in old) is says_its_rules
    assert unsupported(old, CATALOG, installed, baseline=first) == (None if supported else 'rules_not_supported')
    known = evaluate(old, CATALOG, lambda leaf: ([seen()], True, None), rules=first, baseline=first)
    got = evaluate(old, CATALOG, lambda leaf: ([], True, None), known, rules=installed, baseline=first)
    assert ('unsupported' in got) is not supported and (supported or got['last'] == known)


def test_an_old_contract_of_a_domain_that_does_not_tell_its_first_rules_is_not_judged():
    assert unsupported(contract(), CATALOG, {'d.rules': 1}) == 'rules_not_supported'
    assert unsupported(contract(), CATALOG) is None  # the domain has none
    assert unsupported({**contract(), 'rules': None}, CATALOG, {'d.rules': 1}) == 'contract_altered'


def test_the_same_evidence_and_rules_give_the_same_evaluation():
    answers = [seen('a', realization=None), seen('b', applicability='historical'), seen('c', conflict=['op'])]
    found = {json.dumps(evaluate(contract(), CATALOG, lambda leaf: (list(order), True, None)), sort_keys=True)
             for order in itertools.permutations(answers)}
    assert len(found) == 1
    derived = json.loads(found.pop())['derivation']
    assert derived['complete'] == {'made@0': True} and derived['runs'][-1]['rules'] == {'sawe.contracts': 1}


def test_the_first_of_those_that_show_the_same_is_told_in_any_order():
    for order in itertools.permutations([seen('b'), seen('a'), seen('c')]):
        assert evaluate(contract(), CATALOG, lambda leaf: (order, True, None))['requirements'][0]['evidence'] == ['a']


@pytest.mark.parametrize('operator', ['all_of', 'any_of'])
def test_an_operator_of_nothing_is_not_answered(operator):
    """A contract cannot have one, and the rules by themselves do not take nothing for an answer."""
    node = {'id': 0, 'operator': operator, 'parent': -1, 'place': 0, 'requirement': None}
    assert not {f['is'] for f in contracts.RULES.conclude([('node', node)], ('value',))['value']} & {True, False}


def test_a_proof_that_is_contested_and_seen_again_is_told_as_it_is_now():
    known = evaluate(contract(), CATALOG, lambda leaf: ([seen()], True, None))
    again = evaluate(contract(), CATALOG, lambda leaf: ([seen(applicability='historical', conflict=['op'])], True, None), known)
    (told,), = (leaf['witnesses'] for leaf in again['requirements'])
    assert (told['satisfaction'], told['proven'], told['conflict'], told['applicability']) == (None, True, ['op'], 'historical')
    again = evaluate(contract(), CATALOG, lambda leaf: ([seen(conflict=['op'])], True, None), known)
    assert again['requirements'][0]['witnesses'][0]['applicability'] == CURRENT


# --- a new domain is its facts and its rules --------------------------------------

WATERING = '''
(deftemplate reading (slot requirement (type STRING)) (slot sensor (type STRING)) (slot wet (allowed-symbols TRUE FALSE nil)) (slot by (type STRING SYMBOL)))
(deftemplate rounds (slot requirement (type STRING)) (slot all (allowed-symbols TRUE FALSE)))
(defrule read (logical (reading (requirement ?r) (sensor ?s) (wet ?wet) (by ?by)))
  => (assert (candidate (requirement ?r) (ref ?s) (strength (if (eq ?by nil) then "none" else "confirmed")))
             (condition (requirement ?r) (ref ?s) (value ?wet) (why (if (eq ?wet TRUE) then nil else "dry")))
             (about (requirement ?r) (ref ?s) (value TRUE)) (applies (requirement ?r) (ref ?s) (to "current"))))
(defrule went-round (logical (rounds (requirement ?r) (all ?all))) => (assert (looked (requirement ?r) (complete ?all) (reason nil))))
'''


@pytest.mark.parametrize('readings, all_, expected', [
    ([('s1', True, 'me')], True, True), ([('s1', False, 'me')], True, False), ([('s1', None, 'me')], True, None),
    ([('s1', True, None)], True, None), ([('s1', False, 'me'), ('s2', True, 'me')], True, True),
    ([('s1', False, 'me'), ('s2', True, None)], True, None), ([], True, False), ([], False, None), ([('s1', False, 'me')], False, None)])
def test_a_domain_adds_an_effect_without_touching_the_kernel(tmp_path, readings, all_, expected):
    file = tmp_path / 'garden.clp'
    file.write_text(WATERING)
    garden = Rules(WITNESSES, Module('garden', 1, file))

    def look(leaf):
        concluded = garden.conclude([('rounds', {'requirement': leaf['id'], 'all': all_}), *(
            ('reading', {'requirement': leaf['id'], 'sensor': s, 'wet': wet, 'by': by}) for s, wet, by in readings)], SHOWN)
        return witnesses(concluded, leaf['id'], lambda ref, strength: {'sensor': ref})
    got = evaluate(contract(rules=garden.versions), CATALOG, look, rules=garden.versions)
    assert got['satisfaction'] is expected and 'unsupported' not in got


def test_what_a_domain_does_not_say_of_a_candidate_is_not_known(tmp_path):
    """Nothing it was asked is no more than nothing seen: it is not done, nor is it not done."""
    file = tmp_path / 'silent.clp'
    file.write_text('(deftemplate there (slot ref)) (defrule there (logical (there (ref ?w))) => (assert (candidate (requirement "made@0") (ref ?w))))')
    concluded = Rules(WITNESSES, Module('silent', 1, file)).conclude([('there', {'ref': 'x'})], SHOWN)
    (shown,), complete, reason = witnesses(concluded, 'made@0', lambda ref, strength: {})
    assert (shown['realization'], shown['reference'], shown['attribution'], shown['applicability'], complete, reason) == (
        None, None, 'none', 'unknown', False, None)


@pytest.mark.parametrize('change', ['replace', 'remove', 'before'])
def test_PR18_02_what_is_told_of_the_rules_is_of_the_ones_that_ran(tmp_path, monkeypatch, change):
    """The files change once the first one was loaded, or between the reading of one and the other: never two versions of one."""
    old, new = ([f'(deftemplate {name} (slot value)) (deffacts {name} ({name} (value {value})))\n' for name in ('one', 'two')] for value in ('old', 'new'))
    files = [tmp_path / 'one.clp', tmp_path / 'two.clp']
    for file, text in zip(files, old):
        file.write_text(text)
    load, read = engine.clips.Environment.load, Path.read_bytes

    def swap():
        for file, text in zip(files, new):
            file.unlink(missing_ok=True) if change == 'remove' else file.write_text(text)

    def loaded(environment, path):
        load(environment, path)
        swap()

    def told(path):
        text = read(path)
        if path == files[0]:
            swap()
        return text
    monkeypatch.setattr(*((Path, 'read_bytes', told) if change == 'before' else (engine.clips.Environment, 'load', loaded)))
    concluded = Rules(*(Module(f.stem, 1, f) for f in files)).conclude([], ('one', 'two'))
    ran = [concluded[name][0]['value'] for name in ('one', 'two')]
    assert ran == (['old', 'new'] if change == 'before' else ['old', 'old'])
    assert concluded.trace['digest'] == sha256('\0'.join((old if value == 'old' else new)[n] for n, value in enumerate(ran)).encode()).hexdigest()


def test_PR18_02_rules_that_cannot_be_read_or_kept_conclude_nothing(tmp_path, monkeypatch, rules):
    with pytest.raises(RuleError, match='FileNotFoundError'):
        Rules(Module('m', 1, tmp_path / 'nowhere.clp')).conclude([], ())

    def full(*_, **__):
        raise OSError('disk')
    monkeypatch.setattr(engine.tempfile, 'TemporaryDirectory', full)
    with pytest.raises(RuleError, match='disk'):
        rules(BASIC).conclude([says('a', 'yes')], WANTED)


def test_PR18_02_the_same_error_is_told_in_the_same_words(rules):
    """It is recorded with the operation."""
    wrong, told = rules(BASIC, '(defrule r (says (nope 1)) =>)'), set()
    for _ in range(2):
        with pytest.raises(RuleError, match='nope') as error:
            wrong.conclude([], ())
        told.add(str(error.value))
    assert len(told) == 1 and 'm1.clp' in told.pop()


# --- the rules that are shipped ---------------------------------------------------
