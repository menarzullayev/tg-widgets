"""python -m tgwidgets entry point."""

import sys

from tgwidgets.runtime.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
