"""probe.py packages | malformed-purpose DIR CASE : probes for CP-16 and CP-17."""
import importlib
import importlib.metadata
import json
import sys
from pathlib import Path


def probe_packages():
    import sawe
    import sawe_dev
    import sawe_orca

    try:
        importlib.import_module("sawe.guided")
        has_guided = True
    except ModuleNotFoundError:
        has_guided = False
    return {
        "files": {"sawe": sawe.__file__, "sawe_dev": sawe_dev.__file__, "sawe_orca": sawe_orca.__file__},
        "version": importlib.metadata.version("sawe-engine"),
        "has_guided": has_guided,
    }


def probe_malformed_purpose(root, case):
    from world import TARGET, new

    d = new(Path(root) / case, planning="dev.review-cycle@1")
    if case == "bad_type":
        transition = {
            "name": "custom_purpose_bad_type",
            "capability": "dispatch_developer",
            "purpose": 123,
            "requires": {"reassessment_required": True},
        }
    elif case == "no_capability":
        transition = {
            "name": "custom_purpose_no_cap",
            "purpose": "reassessment",
            "requires": {"reassessment_required": True},
        }
    else:
        raise ValueError(f"unknown case: {case}")
    d.with_config(transitions=[transition])
    code, body = d.cli("next", TARGET, "--profile", "p")
    return {"code": code, "body": body, "transition": transition["name"]}


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "packages":
        out = probe_packages()
    elif mode == "malformed-purpose":
        out = probe_malformed_purpose(sys.argv[2], sys.argv[3])
    else:
        raise ValueError(f"unknown mode: {mode}")
    sys.stdout = sys.__stdout__
    print(json.dumps(out, sort_keys=True, default=str))
