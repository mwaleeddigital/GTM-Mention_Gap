"""AI visibility audit: who gets named when buyers ask an AI assistant about a category.

For every category: generate buyer prompts, ask every engine, then parse the
answers for brand mentions (name match, word boundaries, case-sensitive) and
citations of each brand's own domain. Brands named in the prompt itself are
not counted for that prompt, so "Alternatives to X" never credits X.

Per brand this yields:
  coverage      share of eligible answers that name the brand
  cited_rate    share of eligible answers that link to the brand's own site
  gap           coverage of the strongest competitor minus the brand's own, in points
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from urllib.parse import urlparse

from .config import Settings
from .engines import get_engines
from .prompts import llm_prompts, template_prompts
from .store import Store

log = logging.getLogger(__name__)
THIRD_PARTY_KINDS = {"g2": "review site", "capterra": "review site", "reddit": "community", "youtube": "video",
                     "techreviews": "publication", "fintechweekly": "publication", "saasbrief": "publication",
                     "opsjournal": "publication"}


def load_companies(settings: Settings) -> list[dict]:
    return json.loads((settings.market_dir / "companies.json").read_text(encoding="utf-8"))


def find_mentions(text: str, brands: list[dict], prompt: str) -> dict[str, int]:
    """domain -> 1-based position of first mention, for brands not named in the prompt."""
    hits = []
    for b in brands:
        if re.search(rf"\b{re.escape(b['name'])}\b", prompt):
            continue
        m = re.search(rf"\b{re.escape(b['name'])}\b", text)
        if m:
            hits.append((m.start(), b["domain"]))
    return {d: i + 1 for i, (_, d) in enumerate(sorted(hits))}


def source_kind(host: str, brand_domains: set[str]) -> str:
    if host in brand_domains:
        return "brand site"
    return THIRD_PARTY_KINDS.get(host.split(".")[0], "other")


def run(settings: Settings | None = None, categories: list[str] | None = None) -> dict:
    settings = settings or Settings()
    store = Store(settings.db_path)
    companies = load_companies(settings)
    truth_meta = json.loads((settings.market_dir / "_truth.json").read_text())["categories"]
    engines = get_engines(settings)
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for c in companies:
        by_cat[c["category"]].append(c)

    cats = categories or sorted(by_cat)
    store.clear("answers", "mentions", "visibility", "citation_sources",
                where=f"WHERE category IN ({','.join('?' * len(cats))})", params=tuple(cats))
    # visibility has no category filter column match for deleted brands; rebuild per category below.
    total_answers = 0
    for cat in cats:
        brands = by_cat[cat]
        meta = truth_meta.get(cat, {"persona": "buyers", "use_case": cat})   # category descriptions are public
        incumbents = [b["name"] for b in sorted(brands, key=lambda b: -b["revenue_musd"])]
        prompts = template_prompts(cat, meta["persona"], meta["use_case"], incumbents)
        if settings.live(settings.anthropic_key):
            prompts += llm_prompts(cat, meta["persona"], meta["use_case"], settings.anthropic_key,
                                   settings.anthropic_model)
        domains = {b["domain"] for b in brands}
        answers, mentions = [], []
        eligible: Counter = Counter()
        hits: Counter = Counter()
        cited: Counter = Counter()
        positions: dict[str, list[int]] = defaultdict(list)
        engine_hits: dict[str, Counter] = defaultdict(Counter)
        engine_elig: dict[str, Counter] = defaultdict(Counter)
        sources: Counter = Counter()

        for prompt in prompts:
            for eng in engines:
                try:
                    ans = eng.ask(prompt, cat)
                except Exception as exc:
                    log.warning("%s failed on %r: %s", eng.name, prompt, exc)
                    continue
                total_answers += 1
                answers.append({"category": cat, "engine": ans.engine, "prompt": prompt, "text": ans.text,
                                "citations": ans.citations})
                found = find_mentions(ans.text, brands, prompt)
                cited_hosts = {urlparse(u).netloc.removeprefix("www.") for u in ans.citations}
                for host in cited_hosts:
                    sources[host] += 1
                for b in brands:
                    if re.search(rf"\b{re.escape(b['name'])}\b", prompt):
                        continue
                    d = b["domain"]
                    eligible[d] += 1
                    engine_elig[d][ans.engine] += 1
                    is_cited = int(d in cited_hosts)
                    if d in found:
                        hits[d] += 1
                        engine_hits[d][ans.engine] += 1
                        positions[d].append(found[d])
                    cited[d] += is_cited
                    mentions.append({"category": cat, "engine": ans.engine, "prompt": prompt, "domain": d,
                                     "mentioned": int(d in found), "position": found.get(d), "cited": is_cited})

        cov = {b["domain"]: hits[b["domain"]] / eligible[b["domain"]] if eligible[b["domain"]] else 0.0 for b in brands}
        rows = []
        for b in brands:
            d = b["domain"]
            rivals = [x for x in brands if x["domain"] != d]
            top = max(rivals, key=lambda x: cov[x["domain"]]) if rivals else None
            rows.append({
                "domain": d, "name": b["name"], "category": cat, "answers": eligible[d], "mentions": hits[d],
                "coverage": round(cov[d], 4), "cited_rate": round(cited[d] / eligible[d], 4) if eligible[d] else 0,
                "avg_position": round(sum(positions[d]) / len(positions[d]), 2) if positions[d] else None,
                "by_engine": {e: round(engine_hits[d][e] / engine_elig[d][e], 3) for e in engine_elig[d]},
                "top_competitor": top["name"] if top else "", "top_competitor_domain": top["domain"] if top else "",
                "top_competitor_coverage": round(cov[top["domain"]], 4) if top else 0,
                "gap": round(100 * (cov[top["domain"]] - cov[d]), 1) if top else 0,
            })
        store.insert("answers", answers)
        store.insert("mentions", mentions, replace=False)
        store.insert("visibility", rows)
        store.insert("citation_sources", [{"category": cat, "source": h, "kind": source_kind(h, domains), "n": n}
                                          for h, n in sources.most_common()], replace=False)

    stats = {"categories": len(cats), "engines": [e.name for e in engines], "answers": total_answers,
             "brands": len(store.query("SELECT domain FROM visibility")),
             "prompts": len(store.query("SELECT DISTINCT prompt FROM answers"))}
    store.log_run("audit", stats)
    store.commit()
    return stats
