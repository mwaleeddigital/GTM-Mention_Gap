"""Buyer prompts: the questions a buyer types into an AI assistant before talking to sales.

Templates cover the shapes that drive vendor shortlists (best-of lists,
alternatives, how-to-choose, fit for a company size or region). With an
Anthropic key, `llm_prompts` adds category-specific questions on top.
"""

from __future__ import annotations

import json
import logging
import re

import requests

log = logging.getLogger(__name__)

TEMPLATES = [
    "What is the best {category} software for {persona}?",
    "Top {category} platforms in 2026",
    "Which {category} tool should a mid-size company use for {use_case}?",
    "How do I choose a {category} vendor?",
    "{category} for a 200-person company: what should we shortlist?",
    "Best {category} tools for companies selling in Europe",
    "What do {persona} recommend for {use_case}?",
    "Alternatives to {incumbent}",
    "{incumbent} vs other {category} options",
]


def template_prompts(category: str, persona: str, use_case: str, incumbents: list[str]) -> list[str]:
    """`incumbents` are the largest brands by revenue (public data), used for alternatives prompts."""
    out = []
    for t in TEMPLATES:
        if "{incumbent}" in t:
            out += [t.format(category=category, incumbent=i) for i in incumbents[:2]]
        else:
            out.append(t.format(category=category, persona=persona, use_case=use_case))
    return [p[0].upper() + p[1:] for p in out]


def llm_prompts(category: str, persona: str, use_case: str, key: str, model: str, n: int = 5) -> list[str]:
    ask = (f"List {n} questions a buyer from {persona} would type into ChatGPT when shortlisting "
           f"{category} vendors for {use_case}. Vary intent: comparison, pricing, fit, risk. "
           "Return a JSON array of strings only.")
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=40, headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": model, "max_tokens": 600, "messages": [{"role": "user", "content": ask}]})
        r.raise_for_status()
        text = "".join(b.get("text", "") for b in r.json().get("content", []))
        items = json.loads(re.search(r"\[.*\]", text, re.S).group(0))
        return [str(x).strip() for x in items if str(x).strip()][:n]
    except Exception as exc:
        log.warning("LLM prompt generation failed for %s: %s", category, exc)
        return []
