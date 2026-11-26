"""Answer engines: ask a buyer prompt, get back answer text and the URLs it cites.

Live adapters call the Anthropic, OpenAI and Perplexity APIs. `SimulatedEngine`
stands in for ChatGPT, Perplexity, Gemini and Google AI Overviews over the
fictional market; it is one of only two modules allowed to read _truth.json.

Every engine returns the same shape, and the audit only ever parses the text,
so the audit code is identical for simulated and live answers.
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

import requests

log = logging.getLogger(__name__)


@dataclass
class Answer:
    engine: str
    prompt: str
    text: str
    citations: list[str] = field(default_factory=list)


# ------------------------------------------------------------ simulated ----
class SimulatedEngine:
    """A deterministic answer engine over the simulated market.

    Brands are drawn by weighted sampling on their hidden visibility strength,
    with a per-engine twist so engines disagree the way real ones do.
    """

    PROFILES = {  # engine: (brands per answer, citations per answer, third-party share of citations)
        "chatgpt": ((3, 6), (0, 3), 0.65),
        "perplexity": ((3, 5), (4, 7), 0.55),
        "gemini": ((3, 6), (1, 4), 0.60),
        "ai_overviews": ((2, 5), (3, 6), 0.70),
    }
    THIRD_PARTY = ["g2.example/categories/{slug}", "reddit.example/r/{sub}/comments/{h}",
                   "capterra.example/{slug}-software", "{pub}.example/best-{slug}-tools",
                   "youtube.example/watch?v={h}", "techreviews.example/{slug}-roundup"]

    def __init__(self, name: str, market_dir: Path):
        if name not in self.PROFILES:
            raise ValueError(f"unknown simulated engine {name}")
        self.name = name
        truth = json.loads((market_dir / "_truth.json").read_text(encoding="utf-8"))
        self.strength = {d: t["strength"] for d, t in truth["brands"].items()}
        companies = json.loads((market_dir / "companies.json").read_text(encoding="utf-8"))
        self.by_category: dict[str, list[dict]] = {}
        for c in companies:
            self.by_category.setdefault(c["category"], []).append(c)

    def _rng(self, prompt: str) -> random.Random:
        return random.Random(int(hashlib.sha256(f"{self.name}|{prompt}".encode()).hexdigest(), 16))

    def ask(self, prompt: str, category: str) -> Answer:
        rng = self._rng(prompt)
        (lo, hi), (clo, chi), third_share = self.PROFILES[self.name]
        pool = [c for c in self.by_category.get(category, []) if c["name"] not in prompt]
        # Engine-specific noise: each engine favours some brands a little more than others.
        weights = []
        for c in pool:
            twist = random.Random(f"{self.name}|{c['domain']}").uniform(0.6, 1.5)
            weights.append(min(self.strength.get(c["domain"], 0.1), 10.0) ** 1.3 * twist)
        k = min(len(pool), rng.randint(lo, hi))
        picked: list[dict] = []
        candidates, w = list(pool), list(weights)
        for _ in range(k):
            i = rng.choices(range(len(candidates)), weights=w)[0]
            picked.append(candidates.pop(i))
            w.pop(i)

        slug = category.replace(" ", "-")
        blurbs = ["strong on integrations", "popular with mid-market teams", "known for fast onboarding",
                  "often picked for its reporting", "a good fit for multi-entity setups", "priced for growing teams"]
        lines = [rng.choice([f"Here are {category} options worth a look:",
                             f"These {category} vendors come up most often:",
                             f"A reasonable {category} shortlist:"])]
        for n, c in enumerate(picked, 1):
            lines.append(f"{n}. {c['name']}: {rng.choice(blurbs)}.")
        lines.append(rng.choice(["Ask each for a reference customer in your segment.",
                                 "Run a two-week pilot with your top two before committing.",
                                 "Check contract length and implementation fees before you sign."]))

        citations = []
        for _ in range(rng.randint(clo, chi)):
            if picked and rng.random() > third_share:
                own = rng.choices(picked, weights=[self.strength.get(c["domain"], 0.1) for c in picked])[0]
                citations.append(f"https://{own['domain']}/{rng.choice(['blog', 'compare', 'guides'])}/{slug}")
            else:
                t = rng.choice(self.THIRD_PARTY)
                citations.append("https://" + t.format(slug=slug, sub=slug.replace("-", ""), h=f"{rng.getrandbits(24):06x}",
                                                       pub=rng.choice(["fintechweekly", "saasbrief", "opsjournal"])))
        return Answer(self.name, prompt, "\n".join(lines), sorted(set(citations)))


# ----------------------------------------------------------------- live ----
_URL = re.compile(r"https?://[^\s)\]>\"']+")


class AnthropicEngine:
    name = "claude"

    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def ask(self, prompt: str, category: str) -> Answer:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=60, headers={
            "x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self.model, "max_tokens": 900, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        text = "".join(b.get("text", "") for b in r.json().get("content", []))
        return Answer(self.name, prompt, text, sorted(set(_URL.findall(text))))


class OpenAIEngine:
    name = "chatgpt"

    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def ask(self, prompt: str, category: str) -> Answer:
        r = requests.post("https://api.openai.com/v1/chat/completions", timeout=60,
                          headers={"Authorization": f"Bearer {self.key}"},
                          json={"model": self.model, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"] or ""
        return Answer(self.name, prompt, text, sorted(set(_URL.findall(text))))


class PerplexityEngine:
    name = "perplexity"

    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def ask(self, prompt: str, category: str) -> Answer:
        r = requests.post("https://api.perplexity.ai/chat/completions", timeout=60,
                          headers={"Authorization": f"Bearer {self.key}"},
                          json={"model": self.model, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        data = r.json()
        text = data["choices"][0]["message"]["content"] or ""
        cites = data.get("citations") or [s.get("url") for s in data.get("search_results", []) if s.get("url")]
        return Answer(self.name, prompt, text, sorted(set(cites)))


def get_engines(settings) -> list:
    live = []
    if settings.live(settings.openai_key):
        live.append(OpenAIEngine(settings.openai_key, settings.openai_model))
    if settings.live(settings.perplexity_key):
        live.append(PerplexityEngine(settings.perplexity_key, settings.perplexity_model))
    if settings.live(settings.anthropic_key):
        live.append(AnthropicEngine(settings.anthropic_key, settings.anthropic_model))
    if live:
        return live
    return [SimulatedEngine(n, settings.market_dir) for n in SimulatedEngine.PROFILES]
