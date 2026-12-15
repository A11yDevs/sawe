import sys
from pathlib import Path

# ``acp_fixtures`` is shared by test modules; tests/ is not a package.
sys.path.insert(0, str(Path(__file__).parent))
