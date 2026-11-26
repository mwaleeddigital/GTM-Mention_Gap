"""ABM plays, outreach copy, the campaign test, and result import.

Plays by tier:
  one_to_one   bespoke AI visibility snapshot page + founder video + LinkedIn + email
  one_to_few   category AI Visibility Index + workshop invite + LinkedIn + email
  one_to_many  three-step email with the account's own gap numbers

The test runs three arms so each change can be measured on its own:
  A  list_generic       any account from the database, generic AEO pitch (how outbound often starts)
  B  qualified_generic  qualified and tiered accounts, same generic pitch
  C  qualified_gap      qualified and tiered accounts, pitch built from their audit
A→B isolates qualification (meeting-to-opportunity). B→C isolates the gap message (meetings booked).
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

from .buyers import Buyers
from .config import TODAY_ISO, Settings
from .store import Store

ARMS = ("list_generic", "qualified_generic", "qualified_gap")
ENGINE_LABEL = {"chatgpt": "ChatGPT", "perplexity": "Perplexity", "gemini": "Gemini",
                "ai_overviews": "Google AI Overviews", "claude": "Claude"}
TRIGGER_LINES = {
    "hiring_seo_or_content": "Saw you're hiring for content and SEO, so this is probably on the new hire's list already.",
    "organic_traffic_drop": "Organic traffic across your category has been falling as more buyers get answers without clicking.",
    "competitor_comparison_pages": "{competitor} has been publishing comparison pages, and those are the pages AI answers quote.",
    "new_cmo_or_vp_marketing": "Congrats on the new marketing leadership; first 90 days is when this usually gets prioritised.",
    "raised_funding": "Congrats on the raise.",
    "category_launch": "Saw the new product line; AI answers won't know about it until someone tells them.",
}


def snapshot_path(domain: str) -> str:
    return f"snapshots/{domain.replace('.', '-')}.html"


def index_path(category: str) -> str:
    return f"index/{category.replace(' ', '-')}.html"


def gap_copy(a: dict, v: dict, engines: list[str]) -> list[dict]:
    n = v["answers"]
    mine = round(v["coverage"] * n)
    theirs = round(v["top_competitor_coverage"] * n)
    eng = ", ".join(ENGINE_LABEL.get(e, e) for e in engines[:-1]) + f" and {ENGINE_LABEL.get(engines[-1], engines[-1])}"
    trig = TRIGGER_LINES.get(a["top_trigger"], "").format(competitor=v["top_competitor"])
    link = snapshot_path(a["domain"]) if a["tier"] == "one_to_one" else index_path(a["category"])
    steps = [
        {"channel": "email", "subject": f"{a['name']} in AI answers about {a['category']}",
         "body": (f"Hi {{first_name}},\n\nWe asked {eng} the {a['category']} questions your buyers ask before they "
                  f"talk to sales. {a['name']} was named in {mine} of {n} answers. {v['top_competitor']} was named in "
                  f"{theirs}.\n\n{trig}\n\nThe breakdown, including which sources those answers cite, is here: {link}\n\n"
                  "Worth 20 minutes to walk through what would close the gap?").replace("\n\n\n\n", "\n\n")},
        {"channel": "linkedin", "subject": "Connection note",
         "body": f"Hi {{first_name}}, I've been mapping who AI assistants recommend in {a['category']}. "
                 f"Sent you the {a['name']} numbers by email; happy to share the full category view here too."},
        {"channel": "email", "subject": "Re: " + f"{a['name']} in AI answers about {a['category']}",
         "body": (f"One detail from the audit: when {a['name']} is missing, the answers lean on review sites and "
                  "community threads rather than vendor pages. That's usually the fastest place to start. "
                  "Open to a short call this week or next?")},
    ]
    if a["tier"] == "one_to_one":
        steps.insert(1, {"channel": "founder_video", "subject": "90-second walkthrough",
                         "body": f"Script: open {link}, show the answer grid, point at the 2-3 prompts where "
                                 f"{v['top_competitor']} wins, end on the one page you'd write first."})
    if a["tier"] == "one_to_few":
        steps.insert(2, {"channel": "workshop", "subject": f"AEO workshop for {a['category']} teams",
                         "body": f"Invite: 45 minutes on what AI answers cite in {a['category']}, with three live "
                                 f"audits of volunteer brands. Category index: {index_path(a['category'])}"})
    return steps


def generic_copy(a: dict) -> list[dict]:
    return [
        {"channel": "email", "subject": "Getting recommended by ChatGPT",
         "body": "Hi {first_name},\n\nBuyers now shortlist vendors by asking AI assistants. We help B2B companies "
                 "get named and cited in those answers, and tie it to pipeline. Open to a quick chat?"},
        {"channel": "linkedin", "subject": "Connection note",
         "body": "Hi {first_name}, we work with B2B marketing teams on AI search visibility. Would love to connect."},
        {"channel": "email", "subject": "Re: Getting recommended by ChatGPT",
         "body": "Following up in case this got buried. Happy to share how other teams are approaching AI search."},
    ]


def arm_for(domain: str) -> str:
    """Stable 50/50 split of qualified accounts between B and C."""
    return ARMS[1 + int(hashlib.md5(domain.encode()).hexdigest(), 16) % 2]


def run(settings: Settings | None = None, list_size: int = 200) -> dict:
    settings = settings or Settings()
    store = Store(settings.db_path)
    buyers = Buyers(settings.market_dir, date.fromisoformat(TODAY_ISO))
    engines = store.last_run("audit").get("engines", ["chatgpt"])
    accounts = store.query("SELECT * FROM accounts")
    vis = {v["domain"]: v for v in store.query("SELECT * FROM visibility")}
    store.clear("touches", "outcomes")

    plan: list[tuple[dict, str, str]] = []           # (account, arm, tier treatment)
    rnd = sorted(accounts, key=lambda a: hashlib.sha1(("list|" + a["domain"]).encode()).hexdigest())[:list_size]
    plan += [(a, "list_generic", "one_to_many") for a in rnd]
    plan += [(a, arm_for(a["domain"]), a["tier"]) for a in accounts if a["qualified"]]

    touches, outcomes = [], []
    for a, arm, tier in plan:
        v = vis.get(a["domain"])
        use_gap = arm == "qualified_gap" and v is not None
        steps = gap_copy({**a, "tier": tier}, v, engines) if use_gap else generic_copy(a)
        touches += [{"domain": a["domain"], "arm": arm, "tier": tier, "channel": s["channel"], "step": i + 1,
                     "subject": s["subject"], "body": s["body"]} for i, s in enumerate(steps)]
        r = buyers.respond(a["domain"], arm, tier, use_gap, v["gap"] if v else None)
        outcomes.append({"domain": a["domain"], "arm": arm, "tier": tier, "channel": r["channel"],
                         "top_trigger": a["top_trigger"] or "none", "category": a["category"],
                         "qualified": a["qualified"], "replied": r["replied"], "meeting": r["meeting"],
                         "opportunity": r["opportunity"],
                         "pipeline": a["acv"] if r["opportunity"] and a["acv"] else 0.0})
    store.insert("touches", touches, replace=False)
    store.insert("outcomes", outcomes, replace=False)
    stats = {arm: {"accounts": sum(1 for o in outcomes if o["arm"] == arm),
                   "meetings": sum(o["meeting"] for o in outcomes if o["arm"] == arm),
                   "opportunities": sum(o["opportunity"] for o in outcomes if o["arm"] == arm)} for arm in ARMS}
    store.log_run("campaign", stats)
    store.commit()
    export(store, settings.out_dir, engines)
    return stats


def export(store: Store, out_dir: Path, engines: list[str]) -> list[Path]:
    """Production lists: every qualified account gets the gap-based play for its tier."""
    out_dir.mkdir(parents=True, exist_ok=True)
    vis = {v["domain"]: v for v in store.query("SELECT * FROM visibility")}
    rows = []
    for a in store.query("SELECT * FROM accounts WHERE qualified = 1 ORDER BY priority DESC"):
        for i, s in enumerate(gap_copy(a, vis[a["domain"]], engines)):
            rows.append({"account": a["name"], "domain": a["domain"], "tier": a["tier"], "priority": a["priority"],
                         "step": i + 1, "channel": s["channel"], "subject": s["subject"], "body": s["body"]})
    path = out_dir / "abm_plays.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    dq = out_dir / "disqualified_accounts.csv"
    with open(dq, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "domain", "category", "revenue_musd", "disqualified"],
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(store.query("SELECT * FROM accounts WHERE qualified = 0 ORDER BY name"))
    return [path, dq]


def import_results(settings: Settings, csv_path: Path, arm: str = "live") -> int:
    """Load real results. CSV columns: domain, replied, meeting, opportunity[, channel, pipeline]."""
    store = Store(settings.db_path)
    acc = {a["domain"]: a for a in store.query("SELECT * FROM accounts")}
    rows = []
    for r in csv.DictReader(open(csv_path, encoding="utf-8")):
        a = acc.get(r["domain"].strip().lower(), {})
        opp = int(r.get("opportunity") or 0)
        rows.append({"domain": r["domain"].strip().lower(), "arm": arm, "tier": a.get("tier", ""),
                     "channel": r.get("channel", ""), "top_trigger": a.get("top_trigger") or "none",
                     "category": a.get("category", ""), "qualified": a.get("qualified", 0),
                     "replied": int(r.get("replied") or 0), "meeting": int(r.get("meeting") or 0),
                     "opportunity": opp,
                     "pipeline": float(r.get("pipeline") or (a.get("acv", 0) if opp else 0))})
    store.insert("outcomes", rows, replace=False)
    store.commit()
    return len(rows)
