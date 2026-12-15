from sawe import Action, Capability, Decision, Engine
from sawe_orca.cli import demo

class Policy:
    def evaluate(self, action, facts):
        return Decision(facts['ok'], () if facts['ok'] else ('DENIED',))


def test_other_domain(tmp_path):
    p = tmp_path/'sample'
    p.write_text('hello')
    assert demo(p) == {'status': 'submitted', 'receipt': {'bytes': 5}}
    assert demo(tmp_path/'missing')['status'] == 'denied'


def test_observe_no_effect():
    def never(_): raise AssertionError('executed')
    e = Engine(Policy(), {'a': Capability(lambda _: {'ok': True}, never)})
    assert e.run(Action('a','b'))['status'] == 'observed'


def test_denied_no_effect():
    def never(_): raise AssertionError('executed')
    e = Engine(Policy(), {'a': Capability(lambda _: {'ok': False}, never)})
    assert e.run(Action('a','b'), execute=True)['status'] == 'denied'


def test_unknown_action():
    assert Engine(Policy(), {}).check(Action('unknown','x')).reasons == ('UNKNOWN_CAPABILITY',)


def test_observation_failure():
    def fail(_): raise RuntimeError()
    e = Engine(Policy(), {'a': Capability(fail, fail)})
    assert not e.check(Action('a','b')).allowed
