"""Lets `python3 -m unittest tests.test_f03_host` run one file from the top of the repository.

The test files import each other by their own names, so this folder goes on the path.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
