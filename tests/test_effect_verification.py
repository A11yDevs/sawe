"""Effect verification as packages: the old imports are the same objects, and a third domain needs nothing new of the kernel."""
import importlib

import pytest

import sawe.effect_verification as kernel
import sawe_dev.effect_verification as software
from sawe import contracts
from sawe.effect_verification import (CURRENT, HISTORICAL, SHOWN, WITNESSES, ContractError, against, bind, brief, evaluate, requirements,
                                      unsupported, witnesses)
from sawe.rules import Module, Rules
from sawe_dev import effects


@pytest.mark.parametrize('old, new', [(contracts, kernel), (effects, software)])
def test_an_old_import_is_the_same_object_as_the_new_one(old, new):
    assert old.__all__ == new.__all__
    for name in old.__all__:
        assert getattr(old, name) is getattr(new, name), name


def test_every_name_is_defined_in_one_place():
    """Nothing is defined twice: what the old modules and the packages export is defined in the modules of the packages."""
    homes = {'sawe.effect_verification': ('sawe.effect_verification.contracts', 'sawe.effect_verification.evaluate'),
             'sawe_dev.effect_verification': ('sawe_dev.effect_verification.reviews',)}
    for package, modules in homes.items():
        exported = importlib.import_module(package)
        for name in exported.__all__:
            value = getattr(exported, name)
            owners = [m for m in modules if vars(importlib.import_module(m)).get(name) is value]
            assert owners, (package, name)
    for module in ('sawe.contracts', 'sawe_dev.effects', 'sawe.effect_verification', 'sawe_dev.effect_verification'):
        source = importlib.import_module(module).__file__
        with open(source) as text:
            assert not any(line.startswith(('def ', 'class ')) for line in text), source


def test_the_private_names_the_tests_compare_are_the_same_objects():
    from sawe_dev.effect_verification import reviews
    for name in ('_EVALUATORS', '_attributed', '_before', '_decoded', '_evaluator', '_judged', '_mine', '_shown'):
        assert getattr(effects, name) is getattr(reviews, name), name


# --- a third domain ------------------------------------------------------------

# Deployments: a version is up where it was asked. Its own catalog, rules and ``look``; nothing of software or documents.
CATALOG = {'deployed': {1: {'where': ('staging', 'production')}}}
RULES_TEXT = '''
(deftemplate seen (slot requirement (type STRING)) (slot ref (type STRING)) (slot where (type STRING))
  (slot wanted (type STRING)) (slot ours (allowed-symbols TRUE FALSE)))
(deftemplate unread (slot requirement (type STRING)))
(defrule it-was-read (logical (seen (requirement ?r))) => (assert (looked (requirement ?r) (complete TRUE) (reason nil))))
(defrule it-could-not-be-read (logical (unread (requirement ?r))) => (assert (looked (requirement ?r) (complete FALSE) (reason "unread"))))
(defrule one-of-ours (logical (seen (requirement ?r) (ref ?w) (ours TRUE)))
  => (assert (candidate (requirement ?r) (ref ?w) (strength "confirmed"))))
(defrule where-it-is (logical (seen (requirement ?r) (ref ?w) (where ?x) (wanted ?y)) (candidate (requirement ?r) (ref ?w)))
  => (assert (condition (requirement ?r) (ref ?w) (value (eq ?x ?y)) (why (if (eq ?x ?y) then nil else "elsewhere")))))
(defrule of-this-version (logical (candidate (requirement ?r) (ref ?w)))
  => (assert (about (requirement ?r) (ref ?w) (value TRUE))) (assert (applies (requirement ?r) (ref ?w) (to "current"))))
'''
BINDING = {'domain': 'deploys', 'work_unit': 'release-7', 'target': 'service', 'snapshot': {'version': '7.0'}, 'attempt': 'a1'}


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / 'deploys.clp'
    path.write_text(RULES_TEXT)
    return Rules(WITNESSES, Module('deploys.effects', 1, path))


def judged(rules, seen, before=None, where='production', refuted=lambda *told: ()):
    contract = bind({'id': 'deploy', 'version': 1, 'requires': {'all_of': [{'effect': 'deployed', 'version': 1, 'with': {'where': where}}]}},
                    CATALOG, BINDING, rules=rules.versions)

    traces = []

    def look(leaf):
        facts = [('seen', {'requirement': leaf['id'], 'wanted': leaf['with']['where'], **s}) for s in seen]
        concluded = rules.conclude(facts or [('unread', {'requirement': leaf['id']})], SHOWN)
        traces.append(concluded.trace)
        return witnesses(concluded, leaf['id'], lambda ref, strength: {'host': ref})

    return contract, evaluate(contract, CATALOG, look, before, rules=rules.versions, traces=lambda: traces, refuted=refuted)


def test_a_third_domain_is_judged_with_its_own_rules_and_nothing_new_of_the_kernel(rules):
    contract, got = judged(rules, [{'ref': 'h1', 'where': 'production', 'ours': True}])
    assert got['satisfaction'] is True and 'unsupported' not in got and got['evidence'] == {'h1': {'host': 'h1'}}
    assert contract['rules'] == {'sawe.contracts': 1, 'sawe.witnesses': 1, 'deploys.effects': 1}
    assert [r['rules'] for r in got['derivation']['runs']] == [{'sawe.witnesses': 1, 'deploys.effects': 1}, {'sawe.contracts': 1}]
    assert [leaf['id'] for leaf in requirements(contract['requires'])] == ['deployed@0']
    _, elsewhere = judged(rules, [{'ref': 'h1', 'where': 'staging', 'ours': True}])
    assert elsewhere['satisfaction'] is False and brief(elsewhere)['impeded_by']['deployed@0']['reasons'] == ['elsewhere']
    _, unread = judged(rules, [])
    assert unread['satisfaction'] is None


def test_a_third_domain_keeps_its_proof_and_does_not_take_unknown_for_false(rules):
    _, proven = judged(rules, [{'ref': 'h1', 'where': 'production', 'ours': True}])
    # Not seen again: the proof stays, as of then. Only the domain refutes it, by what it knows of the thing it saw.
    _, later = judged(rules, [], before=proven)
    assert later['satisfaction'] is True and later['requirements'][0]['applicability'] == HISTORICAL
    gone = against('taken_down', ['h1'], conclusive=True)
    _, doubted = judged(rules, [], before=proven, refuted=lambda leaf, told, record, now: [gone])
    assert doubted['satisfaction'] is None  # against an incomplete read, it is a doubt
    read = [{'ref': 'h9', 'where': 'production', 'ours': False}]
    _, refuted = judged(rules, read, before=proven, refuted=lambda leaf, told, record, now: [gone])
    assert refuted['satisfaction'] is False and refuted['requirements'][0]['against'] == [gone]
    _, nobody = judged(rules, [{'ref': 'h2', 'where': 'production', 'ours': False}])
    assert nobody['satisfaction'] is False


def test_a_third_domain_cannot_take_the_name_of_the_rules_of_the_kernel(rules):
    with pytest.raises(ContractError):
        bind({'id': 'deploy', 'version': 1, 'requires': {'all_of': [{'effect': 'deployed', 'version': 1, 'with': {'where': 'staging'}}]}},
             CATALOG, BINDING, rules={'sawe.contracts': 2})
    contract, _ = judged(rules, [])
    assert unsupported(contract, CATALOG, rules.versions) is None
    assert unsupported(contract, CATALOG, {**rules.versions, 'deploys.effects': 2}) == 'rules_not_supported'
    assert CURRENT == 'current'
