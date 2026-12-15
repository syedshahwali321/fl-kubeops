"""Command-line entry point for the FL client self-check."""

import sys

from fl_client import SelfCheckError, selfcheck


def main() -> int:
    try:
        print(selfcheck())
    except SelfCheckError as exc:
        print(f"selfcheck: failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
