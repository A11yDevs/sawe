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
