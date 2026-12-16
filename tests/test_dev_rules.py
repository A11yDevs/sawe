"""The rules of the development domain by themselves: what was read goes in, without any host, and what it comes to."""
import pytest

from sawe.contracts import bind, evaluate
from sawe_dev import effects
from sawe_dev.findings import Assessment, Correction, EvidenceGap, Finding, Normalized, Observation, Snapshot
from sawe_dev.operations import moment

ONE, TWO = 'o/r:pr1:A:F1', 'o/r:pr1:A:F2'
H1, H2, BASE, OTHER = 'h1', 'h2', 'b1', 'b2'
START = {'head': H1, 'base': BASE, 'source': 'observed'}
MINE = {'strength': 'confirmed', 'how': 'receipt', 'receipt': {'succeeded': True, 'published': True, 'exclusive': True}}


def when(second):
    return None if second is None else f'2026-01-01T00:00:{second:02}Z'


def report(identifier, kind='correction-report', role='developer', at=20, head=H1, base=BASE, state='PUBLISHED', validated=True):
    return {'report_id': identifier, 'role': role, 'report_type': kind, 'head_sha': head, 'content': {'base': {'sha': base}, 'delivery': {'state': state}},
            'artifacts': [{'url': f'https://g/pull/1#issuecomment-{100 + ord(identifier[-1])}', 'snapshot': when(at), 'channel': 'comment', 'edited': False}],
            **({} if validated else {'unverified': True})}


def review(identifier, at=20, kind='architectural-review', role='architect', **more):
    return report(identifier, kind, role, at, **more)


def answers(identifier, *keys):
    return Correction(identifier, Snapshot(H1, BASE), frozenset(keys))


def assesses(identifier, *keys, complete=True, **more):
    return Assessment(identifier, Snapshot(H1, BASE), tuple(Observation(Finding('o/r', 1, 'A', k.rpartition(':')[2]), identifier, Snapshot(H1, BASE), None, None,
                                                                       'OPEN') for k in keys), complete=complete, **more)


def judge(name, *reports, said=(), gaps=(), cited=(), lineage=None, asked=(ONE, TWO), links=None, current=H1, revisions=None, before=None, **more):
    """One evaluation, with everything published here by this operation unless ``links`` says otherwise."""
    spec = effects.CONTRACTS[(name, 1)]
    binding = {'domain': 'd', 'work_unit': 'u', 'target': 'o/r#1', 'role': spec['role'], 'since': moment(when(10)), 'findings': sorted(asked), 'snapshot': START}
    contract = bind({'id': name, 'version': 1, 'requires': spec['requires']}, effects.EFFECTS, binding, rules=effects.VERSIONS)
    mine = effects.candidates(binding, reports)
    seen = effects.Seen(**{
        'target': 'o/r#1', 'current': {'head': current, 'base': BASE}, 'accepted': reports, 'revisions': revisions or {}, 'whole': True, 'at': 1.0,
        'links': {ref: (links or {}).get(p['report']['report_id'], MINE) for ref, p in mine.items()},
        'normalized': Normalized(tuple(a for a in said if isinstance(a, Assessment)), tuple(c for c in said if isinstance(c, Correction)),
                                 tuple(gaps), tuple(cited), {k: frozenset(v) for k, v in (lineage or {}).items()}), **more})
    examined = effects.Examined(contract, seen, before or {})
    found = evaluate(contract, effects.EFFECTS, examined.look, before, contested=examined.contested, refuted=examined.refuted,
                     rules=effects.VERSIONS, traces=examined.traces)
    assert 'unsupported' not in found, found
    effects.keep(found, (before or {}).get('evidence') or {}, examined)
    return found


def leaf(found, name):
    return next(r for r in found['requirements'] if r['id'].startswith(name))


def both(found, name):
    return leaf(found, name)['satisfaction'], leaf(found, name)['reasons']


ANSWERED, ASSESSED = 'findings_answered', 'findings_assessed@1'


def test_a_place_nobody_read_leaves_open_what_depends_on_there_being_nothing_there():
    assert leaf(judge('dev.correction'), 'report_published')['absent'] is True
    found = leaf(judge('dev.correction', unlisted=['comments']), 'report_published')
    assert (found['absent'], found['reasons']) == (False, ['publications_not_all_read'])
    # What is seen still counts, but not that it replaces none, considered all, or was the first.
    fix = judge('dev.correction', report('C'), said=[answers('C', ONE, TWO)], unlisted=['comments'])
    assert fix['satisfaction'] is True
    for kind, name in (('architectural-review', ASSESSED), ('architectural-reassessment', 'findings_assessed@0')):
        found = judge('dev.reassessment', review('R', kind=kind), said=[assesses('R', ONE, TWO)], unlisted=['reviews'])
        assert leaf(found, name)['satisfaction'] is None and 'publications_not_all_read' in leaf(found, name)['reasons']


# --- what is missing is not known, and what is there and is not so is false ---------------------------

def test_with_nothing_to_read_yet_nothing_is_absent():
    found = judge('dev.implementation', target=None)
    assert {r['satisfaction'] for r in found['requirements']} == {None}
    assert all(r['reasons'] == ['nothing_published_yet'] and not r['absent'] for r in found['requirements'])


def test_a_head_that_could_not_be_read_is_not_one_that_did_not_advance():
    assert both(judge('dev.implementation', current=None), 'head_advanced') == (None, ['head_not_read'])
    assert both(judge('dev.implementation'), 'head_advanced')[0] is False


@pytest.mark.parametrize('change, value, reason', [
    ({}, True, None), ({'at': None}, None, 'publication_date_not_known'), ({'state': 'BLOCKED'}, False, 'delivery_not_published'),
    ({'head': 'hx'}, None, None), ({'validated': False}, None, None)])
def test_the_publication_of_a_correction(change, value, reason):
    found = judge('dev.correction', report('C', **change), said=[answers('C', ONE, TWO)])
    satisfied, reasons = both(found, 'report_published')
    assert satisfied is value if value is not None else satisfied is not True
    assert reason is None or reason in reasons


def test_a_correction_may_be_about_where_it_started_or_what_it_pushed_and_nothing_else():
    for head, revisions, expected in ((H1, {}, True), (H2, {H2: False}, True), (H2, {}, None)):
        found = leaf(judge('dev.correction', report('C', head=head), said=[answers('C', ONE, TWO)], revisions=revisions, current=H2), 'report_published')
        assert found['reference'] is expected or expected is None and found['reference'] is not True


@pytest.mark.parametrize('said, value, reason', [
    ([answers('C', ONE, TWO)], True, None), ([answers('C', ONE)], False, 'findings_not_answered:1_of_2'), ([], None, 'answers_not_known')])
def test_what_a_correction_answers(said, value, reason):
    satisfied, reasons = both(judge('dev.correction', report('C'), said=said), ANSWERED)
    assert satisfied is value and (reason is None or reason in reasons)


@pytest.mark.parametrize('said, more, value, reason', [
    ([assesses('R', ONE, TWO)], {}, True, None), ([], {}, None, 'assessment_not_known'),
    ([assesses('R', ONE, TWO, complete=False)], {}, None, 'assessment_not_complete'),
    ([assesses('R', ONE)], {}, False, 'findings_not_assessed:1_of_2'),
    # What it lacks may be in something that it cites and nobody could trace.
    ([assesses('R', ONE)], {'cited': [{'report': 'R', 'status': 'unknown', 'relation': 'considers', 'target': 'issue_comment:9'}]}, None,
     'findings_not_assessed:1_of_2'),
    ([assesses('R', ONE)], {'gaps': [EvidenceGap('observation_not_linked', 'R:F9')]}, None, 'findings_not_assessed:1_of_2')])
def test_what_an_assessment_assesses(said, more, value, reason):
    satisfied, reasons = both(judge('dev.reassessment', review('R'), said=said, **more), ASSESSED)
    assert satisfied is value and (reason is None or reason in reasons), reasons


@pytest.mark.parametrize('validated, considered, value', [(True, True, True), (True, False, False), (False, False, None)])
def test_a_correction_that_was_not_considered_matters_also_if_nobody_validated_it(validated, considered, value):
    """Not validated, it may be no correction at all: what it says is not known."""
    found = judge('dev.reassessment', report('C', at=12, validated=validated), review('R'), said=[
        *([answers('C', ONE)] if validated else []), assesses('R', ONE, TWO, considers=frozenset('C' if considered else ()))])
    assert both(found, ASSESSED)[0] is value


@pytest.mark.parametrize('before, validated, replaces, value', [
    (True, True, True, True), (False, True, False, False), (True, False, False, None), (True, True, False, False)])
def test_what_a_reassessment_replaces(before, validated, replaces, value):
    """``supersedes`` of one that nobody validated cannot be read either: that one may be what it replaces."""
    first = [review('P', at=5, validated=validated)] if before else []
    found = judge('dev.reassessment', *first, review('R', kind='architectural-reassessment'), said=[
        *([assesses('P', ONE)] if before and validated else []), assesses('R', ONE, TWO, supersedes=frozenset('P' if replaces else ()))])
    assert both(found, 'findings_assessed@0')[0] is value


# --- answers in more than one publication --------------------------------------------------------------

def together(first=None, second=None, **more):
    return judge('dev.correction', report('C', **(first or {})), report('D', **(second or {})), said=[answers('C', ONE), answers('D', TWO)], **more)


def joint(found):
    return next((w for w in leaf(found, ANSWERED)['witnesses'] if '+' in w['ref']), None)


def test_parts_answer_together_only_if_each_one_could_by_itself():
    assert both(together(), ANSWERED)[0] is True and joint(together())['applicability'] == 'current'
    for wrong in ({'at': None}, {'state': 'BLOCKED'}, {'validated': False}):
        assert joint(together(second=wrong)) is None and both(together(second=wrong), ANSWERED)[0] is not True, wrong
    weak = {'D': {'strength': 'associated', 'how': 'mentioned'}}
    assert both(together(links=weak), ANSWERED)[0] is not True
    assert joint(together(links=weak))['attribution'] == 'associated'  # no more than the weakest
    assert joint(together(others={'D': ['another']}, links=weak)) is None


def test_parts_are_about_the_present_only_if_all_are():
    moved = {'revisions': {H2: False}, 'current': H2}
    found = together({'head': H1}, {'head': H2}, **moved)
    assert (joint(found)['applicability'], both(found, ANSWERED)[0]) == ('historical', True)
    assert joint(together({'head': H2}, {'head': H2}, **moved))['applicability'] == 'current'
    unknown = together({'head': H1}, {'head': 'hx'}, **moved)
    assert both(unknown, ANSWERED)[0] is not True


def test_with_no_findings_asked_nothing_is_answered():
    assert both(judge('dev.correction', report('C'), report('D'), said=[answers('C', ONE), answers('D', TWO)], asked=()), ANSWERED)[0] is None


# --- what was proven, and what is read later --------------------------------------------------------------

LINEAGE = {'C': ['A'], 'D': ['A']}
FIRST = review('A', at=2, kind='technical-review', role='reviewer')


def proven(*also, **more):
    """A correction of one publication that answered both findings of ``A``."""
    found = judge('dev.correction', FIRST, report('C'), *also, said=[assesses('A', ONE, TWO), answers('C', ONE, TWO)], lineage=LINEAGE, **more)
    assert both(found, ANSWERED)[0] is True
    return found


LATER_FOUND = review('B', at=3, kind='technical-review', role='reviewer')


def doubted(found):
    return {record['report']: set(record['doubts']) for record in found['evidence'].values() if 'doubts' in record}


def ambiguous(before, *reports, lineage=('A', 'B'), answered=(ONE,), **more):
    """``B`` was there and nobody had read it. Now it is, and ``C`` may have been about its ``F2``, so it is not said to answer that."""
    return judge('dev.correction', *(reports or (FIRST, LATER_FOUND, report('C'))), said=[
        assesses('A', ONE, TWO), assesses('B', TWO), answers('C', *answered)], lineage={'C': list(lineage)}, before=before, **more)


def test_a_finding_that_became_ambiguous_is_in_doubt_until_it_is_read_again():
    found = ambiguous(proven())
    assert doubted(found) == {'C': {TWO}}
    satisfied, reasons = both(found, ANSWERED)
    assert satisfied is None and reasons == ['findings_not_answered:1_of_2']
    witness, = leaf(found, ANSWERED)['witnesses']
    assert witness['proven'] is True and witness['against'][0]['conclusive'] is False and witness['against'][0]['by'] == ['issuecomment-166']
    # Once the same version is read as saying so, with what raised the doubt in sight, it is over.
    assert doubted(ambiguous(found, answered=(ONE, TWO))) == {} and both(ambiguous(found, answered=(ONE, TWO)), ANSWERED)[0] is True


def test_a_doubt_stays_if_what_raised_it_or_the_version_itself_cannot_be_read():
    found = ambiguous(proven())
    assert doubted(ambiguous(found, FIRST, report('C'), answered=(ONE, TWO))) == {'C': {TWO}}  # ``B`` is gone
    assert doubted(ambiguous(found, FIRST, LATER_FOUND, answered=(ONE, TWO))) == {'C': {TWO}}  # and here ``C`` is
    assert doubted(ambiguous(found)) == {'C': {TWO}}
    assert doubted(ambiguous(found, lineage=('A',))) == {'C': {TWO}}  # it does not say so yet, and nothing new explains why


def test_the_same_doubt_is_raised_of_an_assessment():
    def read(*reports, states, before=None):
        return judge('dev.reassessment', *reports, review('R'), said=[assesses('A', ONE, TWO), *([assesses('B', TWO)] if len(reports) > 1 else []),
                                                                     assesses('R', *states)], lineage={'R': ['A', 'B']}, before=before)
    known = read(FIRST, states=(ONE, TWO))
    assert both(known, ASSESSED)[0] is True
    found = read(FIRST, LATER_FOUND, states=(ONE,), before=known)
    witness, = leaf(found, ASSESSED)['witnesses']
    assert doubted(found) == {'R': {TWO}} and witness['satisfaction'] is None
    assert [(a['why'], a['conclusive']) for a in witness['against']] == [('findings_not_assessed:1_of_2', False)]
    assert both(read(FIRST, states=(ONE,), before=known), ASSESSED)[0] is True


def test_what_was_read_from_something_nobody_validated_cannot_be_asked_again():
    unread = review('U', at=3, kind='technical-review', role='reviewer', validated=False)
    known = judge('dev.correction', FIRST, unread, report('C'), said=[assesses('A', ONE, TWO), answers('C', ONE, TWO)], lineage={'C': ['A', 'U']})
    assert both(known, ANSWERED)[0] is True
    assert doubted(ambiguous(known, FIRST, unread, LATER_FOUND, report('C'), lineage=('A', 'B', 'U'))) == {}


def test_seeing_less_or_something_unrelated_or_later_raises_no_doubt():
    known = proven()
    assert doubted(ambiguous(known, FIRST, report('C'))) == {}  # it says less, and nothing new explains why
    assert doubted(ambiguous(known, FIRST, review('B', at=30, kind='technical-review', role='reviewer'), report('C'))) == {}
    assert doubted(ambiguous(known, LATER_FOUND, report('C'))) == {}  # without ``A`` it cannot be asked again
    assert doubted(ambiguous(known, lineage=('A',))) == {}
    assert doubted(ambiguous(proven(LATER_FOUND))) == {}  # it was in sight already
    assert all(both(ambiguous(known, *r), ANSWERED)[0] is True for r in ((FIRST, report('C')), (LATER_FOUND, report('C'))))


def test_a_proof_that_changes_with_something_found_later_is_not_known_and_tells_by_what():
    known = judge('dev.reassessment', review('R'), said=[assesses('R', ONE, TWO)])
    assert both(known, ASSESSED)[0] is True
    unread = judge('dev.reassessment', report('C', at=12, validated=False), review('R'), said=[assesses('R', ONE, TWO)], before=known)
    assert both(unread, ASSESSED)[0] is None
    refuted = judge('dev.reassessment', review('P', at=5), review('R'), said=[assesses('P', ONE), assesses('R', ONE, TWO)], before=known)
    against, = leaf(refuted, ASSESSED)['witnesses'][0]['against']
    assert (both(refuted, ASSESSED)[0], against['conclusive'], against['by']) == (False, True, ['issuecomment-180'])


def test_a_proof_whose_reading_became_incomplete_says_so():
    known = judge('dev.reassessment', review('R'), said=[assesses('R', ONE, TWO)])
    new = review('T', at=8, kind='technical-review', role='reviewer')
    found = judge('dev.reassessment', new, review('R'), said=[assesses('T', ONE), assesses('R', ONE, TWO, complete=False)], before=known)
    witness, = leaf(found, ASSESSED)['witnesses']
    assert witness['satisfaction'] is None and [(a['why'], a['by'], a['conclusive']) for a in witness['against']] == [
        ('assessment_not_complete', ['issuecomment-184'], False)]
    # Nothing new explains it, so it is only seen worse.
    alone = judge('dev.reassessment', review('R'), said=[assesses('R', ONE, TWO, complete=False)], before=known)
    assert both(alone, ASSESSED)[0] is True
