"""Tests. Run them from the project folder with:  python3 -m unittest

They use the standard library only and never start Chrome or touch your registry:
the use cases get the in-memory stand-ins from fakes.py, and the file adapters
work in temporary folders.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
