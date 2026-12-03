"""PyInstaller entry point. pcremote/__main__.py uses relative imports, so it cannot be the script itself."""
import sys

from pcremote.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
