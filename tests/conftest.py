import sys
from pathlib import Path

import pytest

from sawe_orca.github import GitHub
from sawe_orca.orca import Orca

# ``acp_fixtures`` is shared by test modules; tests/ is not a package.
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def _no_operational_state(tmp_path_factory, monkeypatch):
    """No test may open the journal or configuration of whoever runs it."""
    root = tmp_path_factory.mktemp('xdg')
    monkeypatch.setenv('XDG_STATE_HOME', str(root / 'state'))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(root / 'config'))


@pytest.fixture(autouse=True)
def _no_real_services(monkeypatch):
    """Nor ask the Orca or the GitHub of whoever runs it: a test says what they answer."""
    for service in (Orca, GitHub):
        _, *rest = service.__init__.__defaults__
        monkeypatch.setattr(service.__init__, '__defaults__', ('/nonexistent', *rest))


# S3A-03: every rendering of the planning suites is the PDDL main@58d36dc would have written (S-3a).
_SWEPT = ("test_planning", "test_planning_basis", "test_planning_binding", "test_binding_chain", "test_planning_ir")
SWEEP = {"domains": 0, "problems": 0}


@pytest.fixture(autouse=True)
def _pddl_is_main_s(request, monkeypatch):
    if request.module.__name__ not in _SWEPT:
        yield
        return
    import planning_render_main as main_renderer
    from sawe import planning_ir
    told: dict = {}
    domain_ir, problem_ir = planning_ir.domain_ir, planning_ir.problem_ir
    render_domain, render_problem = planning_ir.render_domain, planning_ir.render_problem

    def made_domain(catalog, requirements, vocabulary):
        ir = domain_ir(catalog, requirements, vocabulary)
        told[id(ir)] = main_renderer.render_domain(catalog, requirements, vocabulary)
        return ir

    def made_problem(catalog, goal, state, allowed):
        ir = problem_ir(catalog, goal, state, allowed)
        told[id(ir)] = main_renderer.render_problem(catalog, goal, state, allowed)
        return ir

    def rendered_domain(ir):
        text = render_domain(ir)
        if id(ir) in told:
            assert text == told[id(ir)], "the PDDL of the domain is not the one main rendered"
            SWEEP["domains"] += 1
        return text

    def rendered_problem(ir, domain):
        text = render_problem(ir, domain)
        if id(ir) in told:
            assert text == told[id(ir)], "the PDDL of the problem is not the one main rendered"
            SWEEP["problems"] += 1
        return text
    monkeypatch.setattr(planning_ir, "domain_ir", made_domain)
    monkeypatch.setattr(planning_ir, "problem_ir", made_problem)
    monkeypatch.setattr(planning_ir, "render_domain", rendered_domain)
    monkeypatch.setattr(planning_ir, "render_problem", rendered_problem)
    yield
