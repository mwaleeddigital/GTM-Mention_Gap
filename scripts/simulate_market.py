"""Generate a fictional B2B market for the engine to prospect into.

Writes data/market/:
  companies.json   firmographics a data provider would return (revenue, stage, CMS, content team)
  triggers.json    dated buying triggers (job posts, traffic drops, funding, new marketing leaders)
  _truth.json      hidden facts only the simulators read: each brand's real AI visibility
                   strength, and each account's real propensity to buy

Every company uses the reserved `.example` TLD.   python scripts/simulate_market.py [--seed 21]
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "market"
TODAY = date(2026, 11, 20)

CATEGORIES = {  # category: (segment, buyer persona, use case)
    "spend management": ("fintech", "finance teams", "controlling company card spend"),
    "fraud prevention": ("fintech", "payments teams", "stopping card-not-present fraud"),
    "b2b payments": ("fintech", "finance teams", "paying suppliers internationally"),
    "sales engagement": ("b2b_saas", "sales teams", "running outbound sequences"),
    "product analytics": ("b2b_saas", "product teams", "understanding feature adoption"),
    "hr compliance": ("b2b_saas", "HR teams", "staying compliant across countries"),
    "security awareness training": ("b2b_saas", "IT teams", "reducing phishing risk"),
    "headless commerce": ("commerce", "ecommerce teams", "running a fast storefront"),
    "returns management": ("commerce", "ecommerce teams", "cutting the cost of returns"),
    "freight marketplace": ("marketplace", "logistics managers", "booking truck capacity"),
    "fractional finance services": ("services", "founders", "outsourcing the finance function"),
}
PREFIX = ["Ample", "Brisk", "Cobalt", "Dovetail", "Ember", "Fathom", "Gable", "Halyard", "Inlet", "Jetty",
          "Keel", "Lumen", "Marlow", "Nimbus", "Orchard", "Parcel", "Quill", "Rally", "Sable", "Tally",
          "Umber", "Vantage", "Wren", "Yield", "Zephyr", "Atlas", "Beacon", "Cinder", "Drift", "Elm",
          "Flint", "Grove", "Harbor", "Iris", "Juniper", "Kite", "Larch", "Mosaic", "Nova", "Onyx",
          "Pine", "Quartz", "Ridge", "Slate", "Tidal"]
SUFFIX = ["", "HQ", "ly", "io", "Labs", "Works", "Stack", "Pay", "Flow", "Base", "Grid", "Path", "Loop",
          "Desk", "Wise", "Point", "Bridge", "Signal"]   # 45 x 18 = 810 unique names
STAGES = ["seed", "series_a", "series_b", "series_c", "growth", "bootstrapped"]
TRIGGERS = {  # type: (share of accounts, detail text, effect on true propensity)
    "hiring_seo_or_content": (0.22, "Hiring: Head of Content / SEO Lead", 2.6),
    "organic_traffic_drop": (0.18, "Organic sessions down {n}% quarter over quarter", 3.0),
    "competitor_comparison_pages": (0.15, "A competitor published {n} new comparison pages", 1.8),
    "new_cmo_or_vp_marketing": (0.12, "New VP Marketing started", 2.4),
    "raised_funding": (0.14, "Raised a Series {r}", 1.3),
    "category_launch": (0.08, "Launched a new product line", 1.2),
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--per-category", type=int, default=55)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    OUT.mkdir(parents=True, exist_ok=True)

    companies, truth, triggers, used = [], {}, [], set()
    for category, (segment, persona, use_case) in CATEGORIES.items():
        n = args.per_category + rng.randint(-3, 3)
        # A few category leaders soak up most AI mentions; the long tail is nearly invisible.
        strengths = sorted((rng.paretovariate(1.6) for _ in range(n)), reverse=True)
        for i in range(n):
            for _ in range(10_000):
                name = f"{rng.choice(PREFIX)}{rng.choice(SUFFIX)}"
                if name not in used:
                    used.add(name)
                    break
            else:
                raise SystemExit("ran out of unique company names; add prefixes or suffixes")
            domain = name.lower() + ".example"
            revenue = round(max(0.3, rng.lognormvariate(2.6, 1.1)), 1)          # $M ARR, median ~13
            stage = ("seed" if revenue < 2 else rng.choice(STAGES[1:]) if revenue < 80 else "growth")
            companies.append({
                "domain": domain, "name": name, "category": category, "segment": segment,
                "revenue_musd": revenue, "employees": int(revenue * rng.uniform(5, 9)) + 5, "stage": stage,
                "has_cms": rng.random() < 0.85, "has_content_team": rng.random() < (0.3 + min(revenue, 60) / 120),
                "country": rng.choice(["US", "US", "US", "GB", "DE", "NL", "PT", "CA"]),
            })
            # Leaders (i < 3) are rarely buyers; the mid-pack losing to them feels the pain most.
            truth[domain] = {"strength": round(strengths[i], 3), "base_propensity": rng.uniform(0.04, 0.12),
                             "leader": i < 3}
            for t, (share, text, _) in TRIGGERS.items():
                if rng.random() < share:
                    when = TODAY - timedelta(days=int(rng.expovariate(1 / 40)))
                    if when < TODAY - timedelta(days=200):
                        continue
                    triggers.append({"domain": domain, "type": t, "date": when.isoformat(),
                                     "detail": text.format(n=rng.randint(12, 45), r=rng.choice("ABC"))})

    (OUT / "companies.json").write_text(json.dumps(companies, indent=1))
    (OUT / "triggers.json").write_text(json.dumps(triggers, indent=1))
    (OUT / "_truth.json").write_text(json.dumps({
        "brands": truth, "trigger_lift": {t: v[2] for t, v in TRIGGERS.items()},
        "categories": {c: {"segment": s, "persona": p, "use_case": u} for c, (s, p, u) in CATEGORIES.items()},
    }, indent=1))
    print(f"categories={len(CATEGORIES)} companies={len(companies)} triggers={len(triggers)}")


if __name__ == "__main__":
    main()
