"""exact.py WORLD authorize|publish : one exact authorization that ``grants publish`` of the candidate writes, and a version
that publishes with it (E4-16 of SEP-0004)."""
import json
import sys

import act
from world import World

d = World.load(sys.argv[1])
o = act.last(d)
if sys.argv[2] == "authorize":
    import io

    from sawe_orca import grants
    from sawe_orca.github import GitHub
    from sawe_orca.orca import Orca

    class Typed(io.StringIO):
        def isatty(self):
            return True

    text = d.path / "host/exact.md"
    text.write_text(d.body, encoding="utf-8")
    grants._discard_pending = lambda terminal: None
    sys.stdin, sys.stderr = Typed("AUTHORIZE\n"), Typed()
    code = grants.main(["publish", o["operation_id"], "--profile", "p", "--body-file", str(text), "--config-dir", str(d.path),
                        "--state-dir", str(d.path / "state"), "--output", str(d.path / "host/exact.json")],
                       orca=Orca(runner=d.orca), github=GitHub(runner=d.gh), reach=io.BytesIO, validator=d.validate)
    told = json.loads(d.capsys.readouterr().out)
else:
    grant = json.loads((d.path / "host/exact.json").read_text())
    d.authorization = lambda *_, **__: grant
    code, told = d.publish(o["dispatch_id"], d.body)
sys.stdout = sys.__stdout__
print(json.dumps({"code": code, "told": told, "posted": len(d.posted)}, sort_keys=True, default=str))
