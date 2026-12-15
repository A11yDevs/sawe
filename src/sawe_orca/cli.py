"""Console entry point: generic CLI wired to the Orca runtime."""
from sawe.cli import main as _main

from .runtime import OrcaRuntime


def main(argv=None) -> int:
    return _main(argv, runtimes=[OrcaRuntime()])


if __name__ == "__main__":
    raise SystemExit(main())
