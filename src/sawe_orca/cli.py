"""Console entry point: generic CLI wired to the Orca runtime."""
import sys

from sawe.cli import main as _main
from sawe.cli import named

from .runtime import OrcaRuntime


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if named(argv):
        from .caller import answer  # it needs the CTK, and no command does
        return answer(argv)
    return _main(argv, runtimes=[OrcaRuntime()])


if __name__ == "__main__":
    raise SystemExit(main())
