"""Console entry point: generic CLI wired to the Orca runtime."""
import sys

from sawe.cli import main as _main
from sawe.cli import named

from .runtime import OrcaRuntime


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if named(argv):
        from sawe import capabilities  # it needs the CTK, and no command does
        return capabilities.main(argv, runtimes=[OrcaRuntime()])
    return _main(argv, runtimes=[OrcaRuntime()])


if __name__ == "__main__":
    raise SystemExit(main())
