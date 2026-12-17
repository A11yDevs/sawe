"""Contracts of expected effects in the kernel: form, identity, three values and one witness at a time."""
import copy
import itertools
import json

import pytest

from sawe.contracts import (CURRENT, DEPTH, HISTORICAL, LEAVES, ContractError, against, bind, brief, digest, evaluate,
                            requirements, semantics, unsupported, witness)
from sawe.managed import assess, next_state

CATALOG = {'made': {1: {'what': ('a', 'b')}, 2: {'what': ('a', 'b'), 'how': ('x',)}}, 'known': {1: {}}}
BINDING = {'domain': 'd', 'work_unit': 'u', 'target': 't', 'snapshot': {'revision': 'r1'}, 'attempt': 'a1'}
T, F, U = True, False, None


def made(what='a', **more):
    return {'effect': 'made', 'version': 1, 'with': {'what': what}, **more}


def bound(requires, binding=BINDING, catalog=CATALOG, **more):
    return bind({'id': 'c', 'version': 1, 'requires': requires, **more}, catalog, binding)


def seen(ref='w', *, realization=T, reference=T, attribution='confirmed', applicability=CURRENT, **more):
    return witness(ref, realization=realization, reference=reference, attribution=attribution,
                   applicability=applicability, evidence={'at': ref}, **more)


def judged(requires, answers, before=None, catalog=CATALOG):
    """``answers``: {effect id: (witnesses, complete)}; the rest was not looked at."""
    return evaluate(bound(requires), catalog, lambda leaf: (*answers.get(leaf['id'], ((), False)), None), before)


# --- three values ------------------------------------------------------------

@pytest.mark.parametrize('a, b, both, either', [
    (T, T, T, T), (T, F, F, T), (T, U, U, T), (F, F, F, F), (F, U, F, U), (U, U, U, U)])
def test_C05_the_three_valued_table(a, b, both, either):
    for pair in {(a, b), (b, a)}:
        answers = {f'made@{n}': (() if v is U else (seen(),) if v else (), v is not U) for n, v in enumerate(pair)}
        for operator, expected in (('all_of', both), ('any_of', either)):
            assert judged({operator: [made('a'), made('b')]}, answers)['satisfaction'] is expected


def test_C05_nested_expressions_say_what_satisfied_and_what_impeded_them():
    requires = {'all_of': [made('a'), {'any_of': [made('b'), {'effect': 'known', 'version': 1}]}]}
    result = judged(requires, {'made@0': ((seen('w0'),), True), 'made@1.0': ((), True), 'known@1.1': ((seen('w1'),), True)})
    assert result['satisfaction'] is True and result['satisfied_by'] == ['made@0', 'known@1.1']
    assert result['impeded_by'] == [] and result['evidence'] == {'w0': {'at': 'w0'}, 'w1': {'at': 'w1'}}
    result = judged(requires, {'made@0': ((seen(),), True), 'made@1.0': ((), True)})
    assert result['satisfaction'] is None and result['impeded_by'] == ['made@1.0', 'known@1.1']
    assert brief(result)['impeded_by']['made@1.0'] == {'satisfaction': False, 'reasons': ['nothing_found']}
    assert brief(result)['impeded_by']['known@1.1'] == {'satisfaction': None, 'reasons': ['not_fully_observed']}


# --- the form ----------------------------------------------------------------

def deep(levels):
    return {'all_of': [deep(levels - 1)]} if levels else made()


@pytest.mark.parametrize('requires, message', [
    ({}, 'starts with'), ({'all_of': []}, 'needs requirements'), ({'any_of': []}, 'needs requirements'),
    ({'all_of': [{'any_of': []}]}, 'needs requirements'), (made(), 'starts with'), ([made()], 'is an object'),
    ({'all_of': [made()], 'any_of': [made()]}, 'one operator'), ({'not': [made()]}, 'starts with'),
    ({'all_of': [{'not': [made()]}]}, 'unknown terms: not'), ({'all_of': made()}, 'needs requirements'),
    ({'all_of': [{'effect': 'other', 'version': 1}]}, 'unknown effect'), ({'all_of': [made(version=9)]}, 'unknown version'),
    ({'all_of': [made(version=True)]}, 'unknown version'), ({'all_of': [made(version='1')]}, 'unknown version'),
    ({'all_of': [{'effect': 'made', 'version': 1}]}, 'needs exactly: what'),
    ({'all_of': [{'effect': 'known', 'version': 1, 'with': {'x': 'y'}}]}, 'no parameters'),
    ({'all_of': [made('c')]}, 'cannot be c'), ({'all_of': [made(['a'])]}, 'cannot be'),
    ({'all_of': [made(attribution='sure')]}, 'unknown attribution'), ({'all_of': [made(run='rm')]}, 'unknown terms: run'),
    (deep(DEPTH), 'deeper'), ({'all_of': [made()] * (LEAVES + 1)}, 'more than')])
def test_C05_a_wrong_expression_is_refused_and_is_no_answer_about_an_effect(requires, message):
    with pytest.raises(ContractError, match=message):
        bound(requires)


def test_a_cycle_ends_as_too_deep():
    node = {'all_of': []}
    node['all_of'].append(node)
    with pytest.raises(ContractError, match='deeper'):
        bound(node)


@pytest.mark.parametrize('missing', ['domain', 'work_unit', 'target', 'snapshot'])
def test_a_contract_is_bound_to_one_piece_of_work(missing):
    with pytest.raises(ContractError, match=missing):
        bound({'all_of': [made()]}, {k: v for k, v in BINDING.items() if k != missing})


@pytest.mark.parametrize('definition', [
    {}, {'id': 'c', 'version': 1}, {'id': '', 'version': 1, 'requires': {'all_of': [made()]}},
    {'id': 'c', 'version': 0, 'requires': {'all_of': [made()]}}, {'id': 'c', 'version': True, 'requires': {'all_of': [made()]}},
    {'id': 'c', 'version': 1, 'requires': {'all_of': [made()]}, 'note': 'x'}])
def test_a_contract_has_an_identity_and_a_version(definition):
    with pytest.raises(ContractError):
        bind(definition, CATALOG, BINDING)


def test_C02_the_digest_is_stable_and_covers_everything_material():
    contract = bound({'all_of': [made('a'), made('b')]})
    again = bind({'requires': {'all_of': [{'with': {'what': 'a'}, 'version': 1, 'effect': 'made', 'attribution': 'confirmed'},
                                          made('b')]}, 'version': 1, 'id': 'c'}, CATALOG, dict(reversed(BINDING.items())))
    assert again == contract and len(contract['digest']) == 64
    # A fixed value: whoever changes the encoding has to change the version of the form.
    assert contract['digest'] == '8ebeb1513cdf2d4ded1ac9bdc1b1f5a3e7937b466eecb113c726903eb973dc33'
    assert digest(json.loads(json.dumps(contract))) == contract['digest'] and unsupported(contract, CATALOG) is None
    different = [bound({'any_of': [made('a'), made('b')]}), bound({'all_of': [made('b'), made('a')]}),
                 bound({'all_of': [made('a')]}), bound({'all_of': [made('a', attribution='associated'), made('b')]}),
                 bind({'id': 'c', 'version': 2, 'requires': {'all_of': [made('a'), made('b')]}}, CATALOG, BINDING),
                 bind({'id': 'e', 'version': 1, 'requires': {'all_of': [made('a'), made('b')]}}, CATALOG, BINDING)]
    different += [bound({'all_of': [made('a'), made('b')]}, {**BINDING, k: 'other'}) for k in BINDING]
    assert len({c['digest'] for c in (contract, *different)}) == len(different) + 1


def test_C02_the_definition_comes_back_from_the_contract_alone():
    contract = json.loads(json.dumps(bound({'any_of': [made('a'), {'all_of': [made('a'), made('b')]}]})))
    assert [leaf['id'] for leaf in requirements(contract['requires'])] == ['made@0', 'made@1.0', 'made@1.1']
    assert all(set(leaf) == {'id', 'effect', 'version', 'attribution', 'with'} for leaf in requirements(contract['requires']))


@pytest.mark.parametrize('change, catalog, why', [
    ({'schema': 2}, CATALOG, 'contract_form_not_supported'), ({'id': 'other'}, CATALOG, 'contract_altered'),
    ({}, {'made': {2: CATALOG['made'][2]}}, 'effect_not_supported'), ({}, {}, 'effect_not_supported'),
    ({}, {'made': {1: {'what': ('b',)}}}, 'effect_not_supported')])
def test_C02_what_cannot_be_judged_is_said_and_nothing_stands_in_for_it(change, catalog, why):
    contract, answers = {**bound({'all_of': [made()]}), **change}, ((seen(),), True, None)
    proven = evaluate(bound({'all_of': [made()]}), CATALOG, lambda leaf: answers)
    result = evaluate(contract, catalog, lambda leaf: pytest.fail('nothing is looked at'), proven)
    assert result['unsupported'] == why and result['satisfaction'] is None and result['last'] == proven
    assert brief(result) == {'contract': None, 'not_judged': why}
    over = assess(ended=True, claimed='failed', confirmed=[], associated=[], consistent=[], evaluation=result)
    assert over['objective']['status'] == 'unproven' and next_state('submitted', over, True) == 'worker_completed'
    # Judged again by whoever knows it, what had been shown is still there.
    back = evaluate(bound({'all_of': [made()]}), CATALOG, lambda leaf: ((), False, None), result)
    assert back['satisfaction'] is True and back['requirements'][0]['later']['reasons'] == ['not_fully_observed']


def test_C02_a_contract_whose_parts_do_not_have_their_own_identity_is_not_judged():
    contract = bound({'any_of': [made('a'), made('b')]})
    contract['requires']['any_of'][1]['id'] = 'made@0'  # two effects would share one answer
    assert unsupported({**contract, 'digest': digest(contract)}, CATALOG) == 'effect_not_supported'


# --- one effect, one witness at a time ------------------------------------------

@pytest.mark.parametrize('shown, complete, expected, reasons', [
    ({}, True, True, []),
    ({'attribution': 'none'}, True, None, ['attribution_none']),
    ({'attribution': 'consistent'}, True, None, ['attribution_consistent']),
    ({'attribution': 'associated'}, True, None, ['attribution_associated']),
    ({'realization': U}, True, None, ['realization_not_known']), ({'reference': U}, True, None, ['reference_not_known']),
    ({'reference': F}, True, False, ['another_reference']),
    ({'reference': F}, False, None, ['another_reference', 'not_fully_observed']),
    ({'realization': F, 'why': ['wrong']}, True, False, ['wrong']),
    ({'attribution': 'none', 'elsewhere': 'op'}, True, False, ['made_by_another_operation']),
    ({'applicability': HISTORICAL}, True, True, []), ({'conflict': ['op']}, True, None, ['conflicting_evidence'])])
def test_C04_the_dimensions_of_an_effect_are_kept_apart(shown, complete, expected, reasons):
    leaf, = judged({'all_of': [made()]}, {'made@0': ((seen(**shown),), complete)})['requirements']
    assert (leaf['satisfaction'], leaf['reasons']) == (expected, reasons)
    assert leaf['realization'] is shown.get('realization', True) and leaf['attribution'] == shown.get('attribution', 'confirmed')
    assert leaf['applicability'] == shown.get('applicability', CURRENT)  # whatever the contract refers to


def test_C07_what_one_witness_lacks_is_not_taken_from_another():
    parts = [{'realization': F, 'why': ['x']}, {'reference': F}, {'attribution': 'none'}, {'reference': U}, {'realization': U}]
    for one, other in itertools.combinations(parts, 2):
        result = judged({'all_of': [made()]}, {'made@0': ((seen('1', **one), seen('2', **other)), True)})
        assert result['satisfaction'] is not True, (one, other)
    result = judged({'all_of': [made()]}, {'made@0': ((seen('1', attribution='none'), seen('2')), True)})
    assert result['satisfaction'] is True and result['requirements'][0]['evidence'] == ['2']


def test_C13_the_same_effect_twice_keeps_its_parameters_and_witnesses_apart():
    result = judged({'all_of': [made('a'), made('b')]}, {'made@0': ((seen('a'),), True), 'made@1': ((), True)})
    assert result['satisfaction'] is False and result['impeded_by'] == ['made@1']
    assert [leaf['evidence'] for leaf in result['requirements']] == [['a'], []]


def test_a_conflict_outside_the_chosen_alternative_is_told():
    result = judged({'any_of': [made('a'), made('b')]}, {
        'made@0': ((seen('a'),), True), 'made@1': ((seen('b', conflict=['op']),), True)})
    assert result['satisfaction'] is True and result['conflicts'] == {'made@1': ['op']} == brief(result)['conflicts']


def test_an_effect_that_asks_for_no_attribution_is_satisfied_by_whoever_made_it():
    result = judged({'all_of': [made(attribution='none')]}, {'made@0': ((seen(attribution='none', elsewhere='op'),), True)})
    assert result['satisfaction'] is True


def test_R25_a_later_look_that_sees_less_does_not_undo_what_was_shown():
    requires = {'all_of': [made()]}
    proven = judged(requires, {'made@0': ((seen('w'),), True)})
    for answers in ({}, {'made@0': ((), True)}, {'made@0': ((seen('w2', attribution='none'),), True)}):
        later = judged(requires, answers, json.loads(json.dumps(proven)))
        leaf, = later['requirements']
        assert later['satisfaction'] is True and leaf['applicability'] == HISTORICAL and leaf['evidence'] == ['w']
        assert leaf['later']['satisfaction'] is not True and later['evidence']['w'] == {'at': 'w'}
    for against in ({'conflict': ['op']}, {'elsewhere': 'op', 'attribution': 'none'}):
        assert judged(requires, {'made@0': ((seen('w', **against),), True)}, proven)['satisfaction'] is not True
    # Shown again by another witness, there is nothing to tell apart.
    again, = judged(requires, {'made@0': ((seen('x', applicability=HISTORICAL),), True)}, proven)['requirements']
    assert again['satisfaction'] is True and 'later' not in again
    # Contested while nobody sees it any more: what it showed is neither kept as proof nor taken as absent.
    gone = evaluate(bound(requires), CATALOG, lambda leaf: ((), True, None), proven, contested=lambda record: ['op'])
    leaf, = gone['requirements']
    assert (leaf['satisfaction'], leaf['reasons'], leaf['absent']) == (None, ['conflicting_evidence'], False)
    # And it stays contested, whoever asks later.
    assert judged(requires, {'made@0': ((), True)}, json.loads(json.dumps(gone)))['satisfaction'] is None
    other = copy.deepcopy(proven)
    other['digest'] = '0' * 64  # the proof of another contract is not the proof of this one
    assert judged(requires, {}, other)['satisfaction'] is None


def test_AR06_what_is_against_a_premise_decides_and_what_was_shown_is_kept():
    """The kernel is told that a premise does not hold, and by what; never what the premise is."""
    contract = bound({'all_of': [made()]})

    def look(*witnesses):
        return lambda leaf: (witnesses, True, None)

    def now(before, *witnesses, refuted=lambda *told: ()):
        return evaluate(contract, CATALOG, look(*witnesses), json.loads(json.dumps(before)), refuted=refuted)
    first = evaluate(contract, CATALOG, look(seen('x', basis=['a'])))
    doubt, refutation = (against('premise', ['b'], conclusive=c) for c in (False, True))
    doubted = now(first, refuted=lambda *told: [doubt])
    leaf, = doubted['requirements']
    assert (leaf['satisfaction'], leaf['reasons'], leaf['against'], leaf['absent']) == (None, ['premise'], [doubt], False)
    assert leaf['witnesses'][0]['proven'] is True and 'later' not in leaf
    assert brief(doubted)['impeded_by']['made@0']['against'] == {'premise': ['b']}
    # Only the same witness, shown again with that in sight, ends a doubt.
    assert now(doubted)['satisfaction'] is None
    assert now(doubted, seen('x', basis=['a']))['satisfaction'] is None
    unsure = now(doubted, seen('x', realization=None, basis=['a', 'b']))
    assert unsure['satisfaction'] is None and unsure['requirements'][0]['against'] == [doubt]
    assert now(doubted, seen('x', basis=['a', 'b']))['satisfaction'] is True
    # Nothing ends a refutation, and what else was in doubt does not matter any more.
    gone = now(doubted, refuted=lambda *told: [refutation])
    assert gone['requirements'][0]['against'] == [refutation] and gone['satisfaction'] is False
    assert now(now(gone), seen('x', basis=['a', 'b']))['satisfaction'] is False
    # It may be against one that was never proven, and then it is added up with what the witness of now says.
    other = against('other', ['c'], conclusive=False)
    never = evaluate(contract, CATALOG, look(seen('x', realization=None, against=[doubt])))
    both = now(never, seen('x', realization=None, against=[other]))['requirements'][0]
    assert both['against'] == [other, doubt] and 'proven' not in both['witnesses'][0]
    assert now(never, seen('x', realization=F))['satisfaction'] is False
    # What was in sight is added up only by a look that shows it again.
    basis = lambda *looks: looks[-1]['requirements'][0]['witnesses'][0]['basis']
    assert basis(now(first, seen('x', basis=['b']))) == ['a', 'b']
    assert basis(now(first, seen('x', conflict=['op'], basis=['b']))) == ['a']
    # Another witness is judged by itself.
    assert now(gone, seen('y'))['satisfaction'] is True


@pytest.mark.parametrize('first', [seen('x'), seen('x', realization=None), seen('x', attribution='none')])
@pytest.mark.parametrize('told_by', ['look', 'callback'])
def test_AR10_a_conflict_stays_with_the_witness_that_is_seen_again(first, told_by):
    """True, None, None (T01), and the same if only ``contested`` says so (T02). It was proven before, or not."""
    contract = bound({'all_of': [made()]})

    def now(before, *witnesses, by=()):
        return evaluate(contract, CATALOG, lambda leaf: (witnesses, True, None), json.loads(json.dumps(before)),
                        contested=lambda record: by)
    told = evaluate(contract, CATALOG, lambda leaf: ((first,), True, None))
    assert told['satisfaction'] is (True if first == seen('x') else None)
    disputed = now(told, {**first, 'conflict': ['op']}) if told_by == 'look' else now(told, first, by=['op'])
    for again in (disputed, now(disputed, seen('x')), now(now(disputed, seen('x')), seen('x')), now(now(disputed), seen('x'))):
        leaf, = again['requirements']
        assert again['satisfaction'] is None and leaf['witnesses'][0]['conflict'] == ['op']
        assert again['conflicts'] == {'made@0': ['op']} == brief(again)['conflicts']
    assert leaf['reasons'] == ['conflicting_evidence']
    # Another operation adds to it; another witness is enough by itself, and the conflict is still told (T04).
    assert now(disputed, seen('x'), by=['other'])['conflicts'] == {'made@0': ['op', 'other']}
    enough = now(disputed, seen('x'), seen('y'))
    assert enough['satisfaction'] is True and enough['requirements'][0]['evidence'] == ['y']
    assert enough['conflicts'] == {'made@0': ['op']}


def test_the_order_of_the_witnesses_decides_nothing():
    shown = [seen('c', attribution='none'), seen('b', applicability=HISTORICAL), seen('a', realization=F, why=['x']), seen('d')]
    results = [judged({'all_of': [made()]}, {'made@0': (order, True)}) for order in itertools.permutations(shown)]
    assert all(r == results[0] for r in results) and results[0]['requirements'][0]['evidence'] == ['d']


@pytest.mark.parametrize('shown, complete, absent', [
    ([], True, True), ([], False, False), ([{'attribution': 'none', 'elsewhere': 'op'}], True, True),
    ([{'attribution': 'none', 'elsewhere': 'op'}], False, False), ([{'attribution': 'none'}], True, False),
    ([{'reference': F}], True, False), ([{'realization': F, 'why': ['x']}], True, False), ([{'conflict': ['op']}], True, False),
    ([{'attribution': 'none', 'elsewhere': 'op'}, {'reference': F}], True, False)])
def test_AR02_not_satisfied_is_not_absent_and_only_absence_lets_an_operation_fail(shown, complete, absent):
    evaluation = judged({'all_of': [made()]}, {'made@0': ([seen(str(n), **s) for n, s in enumerate(shown)], complete)})
    assert evaluation['requirements'][0]['absent'] is absent
    result = assess(ended=True, claimed='failed', confirmed=(), associated=(), consistent=(), evaluation=evaluation)
    assert next_state('submitted', result, True) == ('failed' if absent else 'worker_completed')


def test_AR02_every_effect_has_to_be_absent():
    evaluation = judged({'all_of': [made('a'), made('b')]}, {'made@0': ((), True), 'made@1': ((seen(reference=F),), True)})
    assert set(assess(ended=True, claimed='failed', confirmed=(), associated=(), consistent=(), evaluation=evaluation)[
        'objective']['effects'].values()) == {False}
    assert next_state('submitted', assess(ended=True, claimed='failed', confirmed=(), associated=(), consistent=(),
                                          evaluation=evaluation), True) == 'worker_completed'


def test_a_contract_nobody_can_read_is_not_a_legacy_one():
    assert [semantics(e) for e in ({}, {'contract': None}, {'contract': {}}, {'contract': {'id': 'c', 'version': 1}})] == [
        'legacy', 'unreadable', 'unreadable', 'c@1']
    assert evaluate(None, CATALOG, lambda leaf: pytest.fail('nothing is looked at'))['unsupported'] == 'contract_form_not_supported'


# --- the objective ---------------------------------------------------------------

def objective(value, *, ended=True, claimed='succeeded', confirmed=()):
    complete = value is not U
    evaluation = judged({'all_of': [made()]}, {'made@0': ((seen(),) if value else (), complete)})
    return assess(ended=ended, claimed=claimed, confirmed=confirmed, associated=(), consistent=(), evaluation=evaluation)


@pytest.mark.parametrize('value, ended, status', [
    (T, True, 'proven'), (T, False, 'proven'), (T, None, 'proven'), (F, False, 'pending'), (F, None, 'pending'),
    (U, None, 'pending'), (F, True, 'unmet'), (U, True, 'unproven')])
def test_C15_the_objective_follows_the_expression_and_the_end_of_the_worker(value, ended, status):
    result = objective(value, ended=ended)
    assert result['objective']['status'] == status and 'confirmed_delivery' not in result['objective']['missing']
    assert next_state('submitted', result, True) == (
        'submitted' if ended is not True else 'committed' if status == 'proven' else 'worker_completed')
    assert next_state('submitted', result, False) != 'committed'


@pytest.mark.parametrize('value, claimed, confirmed, state', [
    (F, 'failed', (), 'failed'), (F, None, (), 'worker_completed'), (F, 'ready', (), 'worker_completed'),
    (F, 'succeeded', (), 'worker_completed'), (U, 'failed', (), 'worker_completed'), (F, 'failed', ('r',), 'worker_completed')])
def test_C08_no_claim_proves_an_effect_or_its_absence(value, claimed, confirmed, state):
    assert next_state('submitted', objective(value, claimed=claimed, confirmed=confirmed), True) == state


def test_C14_an_effect_needs_no_publication_unless_the_contract_is_not_versioned():
    legacy = dict(ended=True, claimed='succeeded', effects={'made': True}, confirmed=(), associated=(), consistent=())
    assert assess(**legacy)['objective'] == {'status': 'unproven', 'effects': {'made': True}, 'missing': ['confirmed_delivery']}
    assert 'evaluation' not in assess(**legacy) and objective(T)['objective']['status'] == 'proven'
    # Silence still counts as giving up there: those operations keep the rules they were judged by.
    silent = assess(**{**legacy, 'claimed': None, 'effects': {'made': False}})
    assert next_state('submitted', silent, True) == 'failed'


# --- what cannot be read, and whose the rules are --------------------------------------------

LOOP = []
LOOP.append(LOOP)
DEEP = []
for _ in range(200_000):
    DEEP = [DEEP]


@pytest.mark.parametrize('change', [
    {'version': float('nan')}, {'title': float('inf')}, {'id': '\ud800'}, {'\ud800': 1}, {'binding': {1, 2}}, {'binding': LOOP}, {'binding': DEEP}, {1: 2, 'a': 3}])
def test_F03_22_a_contract_without_a_digest_is_an_altered_one(change):
    """With what was shown of it before, too. Nothing looks for evidence of it, and what was recorded is kept."""
    contract = bound({'all_of': [made()]})
    before = evaluate(contract, CATALOG, lambda leaf: ((seen(),), True, None))
    broken = {**contract, **change}
    assert unsupported(broken, CATALOG) == 'contract_altered'
    for last in (None, before):
        result = evaluate(broken, CATALOG, lambda leaf: pytest.fail('it was looked at'), last)
        assert (result['satisfaction'], result['unsupported'], result.get('last')) == (None, 'contract_altered', last)


@pytest.mark.parametrize('requires', [[1], 7, None, 'made', {'any': 3}, {'any': [None]}, {'effect': ['made']}, {'effect': 'made', 'version': 1, 'with': 3}])
def test_F03_22_one_with_a_digest_whose_parts_are_of_another_form_is_not_judged(requires):
    contract = {**bound({'all_of': [made()]}), 'requires': requires}
    contract['digest'] = digest(contract)
    assert unsupported(contract, CATALOG) is not None


@pytest.mark.parametrize('name, version', [('sawe.contracts', 1), ('sawe.contracts', 99), ('sawe.witnesses', 99)])
def test_F03_24_a_domain_does_not_speak_for_the_rules_of_the_kernel(name, version):
    """Neither when it binds, nor when it judges, nor of those old contracts that say none."""
    taken = {name: version, 'mine': 1}
    with pytest.raises(ContractError, match=name):
        bind({'id': 'c', 'version': 1, 'requires': {'all_of': [made()]}}, CATALOG, BINDING, rules=taken)
    contract = bound({'all_of': [made()]})
    assert unsupported(contract, CATALOG, taken) == 'rules_not_supported'
    old = {k: v for k, v in contract.items() if k != 'rules'}
    old['digest'] = digest(old)
    assert unsupported(old, CATALOG, None, None) is None and unsupported(old, CATALOG, None, {name: version}) == 'rules_not_supported'


def test_F03_24_a_domain_says_its_own_rules_and_the_words_it_loads():
    for rules in ({}, {'mine': 3}, {'sawe.witnesses': 1, 'mine': 3}):
        contract = bind({'id': 'c', 'version': 1, 'requires': {'all_of': [made()]}}, CATALOG, BINDING, rules=rules)
        assert unsupported(contract, CATALOG, rules) is None
        assert unsupported(contract, CATALOG, {**rules, 'mine': 4}) == 'rules_not_supported'
