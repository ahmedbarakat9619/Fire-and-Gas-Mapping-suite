import os
from pathlib import Path

import pytest

_DEFAULT = Path(__file__).parent / "fixtures_private"


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: benchmarks on big generated drawings; run them with  python -m pytest -q -s tests -m slow")


def pytest_collection_modifyitems(config, items):
    """The benchmarks run only when they are asked for (-m slow ...), so the usual run stays quick."""
    if config.getoption("-m"):
        return
    for it in items:
        if it.get_closest_marker("slow"):
            it.add_marker(pytest.mark.skip(reason="benchmark: python -m pytest -q -s tests -m slow"))


def private_dir() -> Path | None:
    """Company-internal fixtures (never committed). Set FGS_PRIVATE_FIXTURES or use tests/fixtures_private/."""
    p = Path(os.environ.get("FGS_PRIVATE_FIXTURES", _DEFAULT))
    return p if (p / "expected.json").exists() else None


@pytest.fixture
def private():
    p = private_dir()
    if p is None:
        pytest.skip("private study fixtures not available")
    return p
