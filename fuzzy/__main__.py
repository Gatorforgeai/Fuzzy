"""Module entrypoint for `python -m fuzzy`."""

import sys

from fuzzy.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
