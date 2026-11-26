"""Simulated prospects: how accounts respond to outreach, and whether a meeting turns into an opportunity.

This and engines.SimulatedEngine are the only readers of _truth.json. In
production, outcomes come from the sequencer, LinkedIn and the CRM through
`campaigns.import_results`.

The model encodes three beliefs the campaign test is designed to check:
  1. Showing an account its own gap in AI answers gets more replies than a generic pitch.
  2. Accounts that fail qualification still take meetings, but rarely become opportunities.
  3. Fresh triggers (traffic drop, new marketing leader, SEO hire) raise both.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date
from pathlib import Path


class Buyers:
    CONTACTS_PER_ACCOUNT = 3
    MEETING_SOURCES = {
        "one_to_one": [("email", 0.40), ("linkedin", 0.35), ("founder_video", 0.25)],
        "one_to_few": [("email", 0.45), ("linkedin", 0.25), ("workshop", 0.30)],
        "one_to_many": [("email", 0.80), ("linkedin", 0.20)],
    }
    TIER_LIFT = {"one_to_one": 1.7, "one_to_few": 1.3, "one_to_many": 1.0}
    CHANNEL_OPP_LIFT = {"workshop": 1.3, "founder_video": 1.15}

    def __init__(self, market_dir: Path, today: date):
        truth = json.loads((market_dir / "_truth.json").read_text())
        self.brands = truth["brands"]
        self.lift = truth["trigger_lift"]
        self.companies = {c["domain"]: c for c in json.loads((market_dir / "companies.json").read_text())}
        triggers = json.loads((market_dir / "triggers.json").read_text())
        self.triggers: dict[str, list] = {}
        for t in triggers:
            self.triggers.setdefault(t["domain"], []).append(t)
        self.today = today
        self.max_strength: dict[str, float] = {}
        for d, c in self.companies.items():
            cat = c["category"]
            self.max_strength[cat] = max(self.max_strength.get(cat, 0), self.brands[d]["strength"])

    def _rng(self, domain: str, arm: str) -> random.Random:
        return random.Random(int(hashlib.sha256(f"{domain}|{arm}".encode()).hexdigest(), 16))

    def _trigger_mult(self, domain: str) -> float:
        m = 1.0
        for t in self.triggers.get(domain, []):
            age = (self.today - date.fromisoformat(t["date"])).days
            m *= 1 + (self.lift[t["type"]] - 1) * 0.5 ** (age / 60)
        return min(m, 3.0)

    def truly_qualified(self, domain: str) -> bool:
        c = self.companies[domain]
        return c["revenue_musd"] >= 5 and c["has_cms"] and c["stage"] != "seed"

    def true_pain(self, domain: str) -> float:
        """0 for a category leader, near 1 for a brand nobody's AI answers mention."""
        b = self.brands[domain]
        if b["leader"]:
            return 0.0
        return 1 - b["strength"] / self.max_strength[self.companies[domain]["category"]]

    def respond(self, domain: str, arm: str, tier: str, gap_copy: bool, observed_gap: float | None) -> dict:
        rng = self._rng(domain, arm)
        copy = 1.0
        if gap_copy:
            copy = 1 + min(max(observed_gap or 0, 0), 60) / 40 if (observed_gap or 0) > 10 else 1.1
        p_reply = min(0.035 * copy * self.TIER_LIFT[tier] * self._trigger_mult(domain), 0.6)
        replied = sum(rng.random() < p_reply for _ in range(self.CONTACTS_PER_ACCOUNT))
        meeting = any(rng.random() < 0.45 for _ in range(replied))
        channel = rng.choices(*zip(*self.MEETING_SOURCES[tier]))[0] if meeting else ""
        opp = False
        if meeting:
            if self.truly_qualified(domain):
                p = 0.10 + 0.30 * self.true_pain(domain) + 0.5 * self.brands[domain]["base_propensity"]
                p *= 1.15 if self.triggers.get(domain) else 1.0
            else:
                p = 0.05
            opp = rng.random() < min(p * self.CHANNEL_OPP_LIFT.get(channel, 1.0), 0.9)
        return {"replied": int(replied > 0), "meeting": int(meeting), "opportunity": int(opp), "channel": channel}
