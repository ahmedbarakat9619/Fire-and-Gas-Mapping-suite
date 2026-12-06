import os
from pathlib import Path

import pytest

_DEFAULT = Path(__file__).parent / "fixtures_private"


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
