"""Console entry point: the names of SAWE, for the domain that the Orca runtime serves."""
import sys

from sawe.capabilities import main as _main

from .runtime import OrcaRuntime


def main(argv=None) -> int:
    return _main(sys.argv[1:] if argv is None else argv, runtimes=[OrcaRuntime()])


if __name__ == "__main__":
    raise SystemExit(main())
