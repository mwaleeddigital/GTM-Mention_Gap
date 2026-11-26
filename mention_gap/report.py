"""The dashboard: north-star metrics, the campaign test, ABM plays and content.

Python gathers the numbers into JSON; the page uses Tailwind CSS, Alpine.js,
Apache ECharts and Lucide, compiled by frontend/build.mjs and inlined so the
result is one self-contained HTML file.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import funnel
from .campaigns import gap_copy, index_path, snapshot_path
from .config import ROOT, Settings
from .content import category_stats, linkedin_posts
from .store import Store

TEMPLATE = Path(__file__).parent / "templates" / "dashboard.html"
DIST = ROOT / "frontend" / "dist"
TRIGGER_LABELS = {
    "organic_traffic_drop": "Organic traffic drop", "hiring_seo_or_content": "Hiring SEO or content",
    "competitor_comparison_pages": "Competitor comparison pages", "new_cmo_or_vp_marketing": "New marketing leader",
    "raised_funding": "Raised funding", "category_launch": "New product line", "none": "No trigger",
}
CHANNEL_LABELS = {"email": "Email", "linkedin": "LinkedIn", "workshop": "Workshop", "founder_video": "Founder video"}
CHANNEL_ICONS = {"email": "mail", "linkedin": "linkedin", "workshop": "presentation", "founder_video": "video"}


def money(v: float) -> str:
    v = float(v or 0)
    return f"${v / 1e6:.2f}M" if v >= 1e6 else f"${v / 1e3:.0f}K" if v >= 1e4 else f"${v:,.0f}"


def engine_heat(store: Store) -> dict:
    """How often each assistant names each category's overall leader (the brand named most across all engines)."""
    from .campaigns import ENGINE_LABEL

    leaders = store.query("SELECT category, domain, name FROM visibility v WHERE coverage = (SELECT MAX(coverage) "
                          "FROM visibility w WHERE w.category = v.category) GROUP BY category ORDER BY category")
    found = {r["engine"] for r in store.query("SELECT DISTINCT engine FROM mentions")}
    engines = [e for e in ("chatgpt", "perplexity", "gemini", "ai_overviews", "claude") if e in found]
    cells = []
    for l in leaders:
        cov = {r["engine"]: r["cov"] for r in store.query(
            "SELECT engine, AVG(mentioned) cov FROM mentions WHERE domain = ? GROUP BY engine", (l["domain"],))}
        cells.append([round(cov.get(e, 0), 3) for e in engines])
    def nice(cat: str) -> str:
        cat = cat.replace("b2b", "B2B").replace("hr ", "HR ")
        return cat[0].upper() + cat[1:]

    return {"rows": [nice(l["category"]) for l in leaders],
            "leaders": [l["name"] for l in leaders],
            "cols": [ENGINE_LABEL.get(e, e).replace("Google ", "") for e in engines], "cells": cells,
            "levels": [0.25, 0.40, 0.50],
            "legend": ["under 25%", "25 to 40%", "40 to 50%", "50% and up"]}


def build_data(store: Store) -> dict:
    audit = store.last_run("audit")
    acc_run = store.last_run("accounts")
    arms = funnel.arm_summary(store)
    by = {a["arm"]: a for a in arms}
    tests = funnel.tests(arms)
    gap, base, lst = by.get("qualified_gap", {}), by.get("qualified_generic", {}), by.get("list_generic", {})

    test_cards = []
    if "qualification" in tests:
        t = tests["qualification"]
        sig = t["p"] < 0.05
        test_cards.append({"title": "Qualifying before outreach (group 1 to 2)", "significant": sig,
                           "body": (f"Meeting to opportunity went from {t['from']:.0%} to {t['to']:.0%}. "
                                    f"{lst.get('unqualified_meeting_share', 0):.0%} of group 1's meetings were with accounts that could never buy. "
                                    + (f"Conclusive (p = {t['p']:.3f})." if sig else
                                       f"Not conclusive yet (p = {t['p']:.2f}, {lst.get('meetings', 0) + base.get('meetings', 0)} meetings); keep running it."))})
    if "gap_message" in tests:
        t = tests["gap_message"]
        sig = t["p"] < 0.05
        test_cards.append({"title": "Leading with the account's own gap (group 2 to 3)", "significant": sig,
                           "body": (f"Meetings per account went from {t['from']:.1%} to {t['to']:.1%}. "
                                    + (f"Conclusive (p = {t['p']:.3f})." if sig else f"Not conclusive yet (p = {t['p']:.2f})."))})

    accounts = store.query("SELECT a.*, v.top_competitor_coverage FROM accounts a LEFT JOIN visibility v USING (domain) "
                           "WHERE a.qualified = 1")
    gmap = [{"name": a["name"], "category": a["category"], "tier": a["tier"], "coverage": a["coverage"] or 0,
             "rival": a["top_competitor_coverage"] or 0, "rival_name": a["top_competitor"], "acv": a["acv"]}
            for a in sorted(accounts, key=lambda a: -a["priority"])]

    one = store.query("SELECT * FROM accounts WHERE tier = 'one_to_one' ORDER BY priority DESC")
    for a in one:
        trig = json.loads(a["triggers"] or "[]")
        a["trigger_detail"] = next((t["detail"] for t in trig if t["type"] == a["top_trigger"]), "")
        a["snapshot"] = snapshot_path(a["domain"])
    first = one[0] if one else None
    sample = {"account": "", "subject": "", "body": ""}
    if first:
        v = store.query("SELECT * FROM visibility WHERE domain = ?", (first["domain"],))[0]
        step = gap_copy(first, v, audit.get("engines", ["chatgpt"]))[0]
        sample = {"account": first["name"], "subject": step["subject"], "body": step["body"].replace("{first_name}", "Sam")}

    tiers = acc_run.get("tiers", {})
    plays = [
        {"tier": "one_to_one", "name": "1:1", "accounts": tiers.get("one_to_one", 0),
         "body": "Own snapshot page, 90-second founder video walking through it, LinkedIn connect, three emails."},
        {"tier": "one_to_few", "name": "1:few", "accounts": tiers.get("one_to_few", 0),
         "body": "Category index page, invite to a live AEO workshop for their category, LinkedIn connect, three emails."},
        {"tier": "one_to_many", "name": "1:many", "accounts": tiers.get("one_to_many", 0),
         "body": "Three emails that quote the account's own numbers and link to its category index page."},
    ]

    trig = funnel.breakdown(store, "top_trigger")
    stats = category_stats(store)
    n_q, n_all = acc_run.get("qualified", 0), acc_run.get("accounts", 0)
    m2o = gap.get("meeting_to_opp", 0)
    per100 = [{"label": "Plain list, generic pitch", "short": "Plain list", "value": lst.get("pipeline_per_100", 0)},
              {"label": "Qualified, generic pitch", "short": "Qualified", "value": base.get("pipeline_per_100", 0)},
              {"label": "Qualified, gap pitch", "short": "Gap pitch", "value": gap.get("pipeline_per_100", 0)}]
    lift = (gap.get("pipeline_per_100", 0) / lst["pipeline_per_100"] - 1) * 100 if lst.get("pipeline_per_100") else 0
    return {
        "badge": f"Simulated market, {datetime.now(timezone.utc).strftime('%B %Y')}",
        "title": "Outbound for an AI search company, built on each prospect's own gap.",
        "hero": {"pipeline": gap.get("pipeline", 0), "accounts": gap.get("accounts", 0), "m2o": m2o,
                 "opps": gap.get("opps", 0), "meetings": gap.get("meetings", 0),
                 "m2o_list": lst.get("meeting_to_opp", 0), "per100": per100, "per100_lift": f"{lift:+.0f}".lstrip("+"),
                 "per100_max": max(r["value"] for r in per100) or 1},
        "strip": [
            {"label": "AI answers audited", "value": f"{audit.get('answers', 0):,}"},
            {"label": "Buyer questions", "value": f"{audit.get('prompts', 0):,}"},
            {"label": "Accounts qualified", "value": f"{n_q} of {n_all}"},
            {"label": "Meetings booked, all groups", "value": str(sum(a["meetings"] for a in arms))},
        ],
        "tier_counts": tiers, "accounts_total": n_all, "heat": engine_heat(store),
        "generated": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        "headline": f"{money(gap.get('pipeline', 0))} in outbound pipeline from {gap.get('accounts', 0)} accounts, "
                    f"with {m2o:.0%} of meetings becoming opportunities.",
        "subhead": (f"Every prospect is measured first: how often ChatGPT, Perplexity, Gemini and AI Overviews name it "
                    f"against its strongest competitor, across {len(stats)} categories. Qualified accounts pitched on that "
                    f"gap produced {money(gap.get('pipeline', 0))} in pipeline, and {m2o:.0%} of their meetings became "
                    "opportunities."),
        "kpis": [
            {"label": "Outbound pipeline", "value": money(gap.get("pipeline", 0)), "note": "group 3, annual value"},
            {"label": "Meeting to opportunity", "value": f"{m2o:.0%}", "note": f"{gap.get('opps', 0)} of {gap.get('meetings', 0)} meetings"},
            {"label": "Pipeline per 100 accounts", "value": money(gap.get("pipeline_per_100", 0)),
             "note": f"{money(lst.get('pipeline_per_100', 0))} from a plain list"},
            {"label": "Accounts qualified", "value": f"{n_q}", "note": f"of {n_all} in the market"},
        ],
        "map": gmap, "arms": arms, "tests": test_cards,
        "channels": funnel.meeting_channels(store), "channel_labels": CHANNEL_LABELS, "channel_icons": CHANNEL_ICONS,
        "triggers": trig, "trigger_labels": TRIGGER_LABELS, "trigger_max": max([t["pipeline"] or 0 for t in trig] or [1]),
        "one_to_one": one, "sample_email": sample, "plays": plays,
        "posts": linkedin_posts(store),
        "index_pages": [{"category": s["category"], "href": index_path(s["category"]), "invisible": s["invisible_share"]}
                        for s in stats],
        "qualify_note": (f"{n_all - n_q} of {n_all} accounts are kept out of every sequence, each with a written reason, "
                         "because a meeting with them can't become an opportunity."),
        "disqualified": [{"reason": k[0].upper() + k[1:], "n": v}
                         for k, v in acc_run.get("disqualified_reasons", {}).items()],
    }


def render(settings: Settings | None = None, out: Path | None = None) -> Path:
    settings = settings or Settings()
    data = build_data(Store(settings.db_path))
    css = (DIST / "dashboard.css").read_text(encoding="utf-8")
    js = (DIST / "dashboard.js").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    page = (TEMPLATE.read_text(encoding="utf-8").replace("/*__CSS__*/", css).replace("__DATA__", payload)
            .replace("/*__JS__*/", js.replace("</script", "<\\/script")))
    out = out or settings.out_dir / "dashboard.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
