"""Allow ``python -m ingestor``."""

import sys

from .cli import main

sys.exit(main())
