"""Settings and the ICP config."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent
TODAY_ISO = os.getenv("MENTION_GAP_TODAY", "2026-11-20")   # the simulated market's "today"


@dataclass
class Settings:
    market_dir: Path = field(default_factory=lambda: Path(os.getenv("MARKET_DIR", ROOT / "data" / "market")))
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", str(ROOT / "data" / "mention_gap.db")))
    out_dir: Path = field(default_factory=lambda: Path(os.getenv("OUTPUT_DIR", ROOT / "output")))
    anthropic_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY"))
    anthropic_model: str = field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"))
    openai_key: str | None = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))
    perplexity_key: str | None = field(default_factory=lambda: os.getenv("PERPLEXITY_API_KEY"))
    perplexity_model: str = field(default_factory=lambda: os.getenv("PERPLEXITY_MODEL", "sonar"))
    force_mock: bool = field(default_factory=lambda: os.getenv("MENTION_GAP_MOCK", "").lower() in {"1", "true"})

    def live(self, key: str | None) -> bool:
        return bool(key) and not self.force_mock

    @property
    def icp(self) -> dict:
        return yaml.safe_load((ROOT / "config" / "icp.yaml").read_text(encoding="utf-8"))
