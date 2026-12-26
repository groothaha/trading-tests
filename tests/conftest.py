import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def load():
    """Load strategies/NAME/strategy.py. They all share a file name, so a plain import would clash."""
    def _load(name):
        spec = importlib.util.spec_from_file_location(name, Path(__file__).parents[1] / "strategies" / name / "strategy.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return _load
