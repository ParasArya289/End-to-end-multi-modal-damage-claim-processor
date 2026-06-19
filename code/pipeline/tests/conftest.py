"""
conftest.py — Insert repo root onto sys.path so `code.pipeline` imports
resolve when pytest is invoked from any directory.

This file lives at code/pipeline/tests/conftest.py, so repo root is parents[3].
"""
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
