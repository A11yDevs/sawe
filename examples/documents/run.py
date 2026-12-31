"""The executor of the example, apart from SAWE: it runs one tool on one document, and says what execution that was.

    python run.py library/report extract_structure run-1

Then ``run-1`` is what is registered and tracked. See ``documents_demo.py``.
"""
import json
import sys
from pathlib import Path

from documents_demo import TOOLS, run

if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[2] not in TOOLS:
        raise SystemExit(f"usage: run.py FOLDER {{{'|'.join(TOOLS)}}} EXECUTION")
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2], sys.argv[3])))
