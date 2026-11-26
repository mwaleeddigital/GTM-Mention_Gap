import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mention_gap.config import Settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def market():
    if not (ROOT / "data" / "market" / "_truth.json").exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "simulate_market.py")], check=True)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "PERPLEXITY_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    s = Settings()
    s.db_path = str(tmp_path / "mg.db")
    s.out_dir = tmp_path / "output"
    s.force_mock = True
    return s


@pytest.fixture
def built(settings):
    """A full run: audit, accounts, campaign."""
    from mention_gap import accounts, audit, campaigns

    audit.run(settings)
    accounts.build(settings)
    campaigns.run(settings)
    return settings
