import sys
from pathlib import Path

import pytest

# ``acp_fixtures`` is shared by test modules; tests/ is not a package.
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(autouse=True)
def _no_operational_state(tmp_path_factory, monkeypatch):
    """No test may open, and so migrate, the journal or configuration of whoever runs it."""
    root = tmp_path_factory.mktemp('xdg')
    monkeypatch.setenv('XDG_STATE_HOME', str(root / 'state'))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(root / 'config'))
