"""Thought-leadership content from proprietary audit data.

The audit is a dataset nobody else has: every answer, every mention, every
cited source. This module turns it into
  - category index stats (the numbers behind each linkable index page)
  - LinkedIn post drafts with the finding up front
  - a workshop outline for one category, with three volunteer brands to audit live
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from pathlib import Path

from .campaigns import ENGINE_LABEL
from .store import Store

KIND_ORDER = ["review site", "community", "publication", "video", "brand site", "other"]


def category_stats(store: Store) -> list[dict]:
    vis = store.query("SELECT * FROM visibility")
    sources = store.query("SELECT category, kind, SUM(n) n FROM citation_sources GROUP BY category, kind")
    prompts = store.query("SELECT category, COUNT(DISTINCT prompt) p, COUNT(*) a FROM answers GROUP BY category")
    by_cat: dict[str, list] = defaultdict(list)
    for v in vis:
        by_cat[v["category"]].append(v)
    src: dict[str, dict] = defaultdict(dict)
    for s in sources:
        src[s["category"]][s["kind"]] = s["n"]
    pa = {p["category"]: p for p in prompts}
    out = []
    for cat, rows in sorted(by_cat.items()):
        rows.sort(key=lambda r: -r["coverage"])
        mentions = sum(r["mentions"] for r in rows) or 1
        total_src = sum(src[cat].values()) or 1
        out.append({
            "category": cat, "brands": len(rows), "prompts": pa.get(cat, {}).get("p", 0),
            "answers": pa.get(cat, {}).get("a", 0),
            "invisible_share": sum(1 for r in rows if r["coverage"] < 0.10) / len(rows),
            "top3_mention_share": sum(r["mentions"] for r in rows[:3]) / mentions,
            "median_coverage": statistics.median(r["coverage"] for r in rows),
            "leaders": [{"name": r["name"], "domain": r["domain"], "coverage": r["coverage"],
                         "cited_rate": r["cited_rate"]} for r in rows[:10]],
            "sources": [{"kind": k, "share": src[cat].get(k, 0) / total_src} for k in KIND_ORDER if src[cat].get(k)],
        })
    return out


def engine_disagreement(store: Store) -> dict | None:
    """The brand whose coverage differs most between two engines (needs >= 20 answers per engine)."""
    import json

    best = None
    for v in store.query("SELECT name, category, by_engine, answers FROM visibility WHERE answers >= 40"):
        be = json.loads(v["by_engine"])
        if len(be) < 2:
            continue
        hi, lo = max(be, key=be.get), min(be, key=be.get)
        diff = be[hi] - be[lo]
        if best is None or diff > best["diff"]:
            best = {"name": v["name"], "category": v["category"], "hi": hi, "lo": lo,
                    "hi_cov": be[hi], "lo_cov": be[lo], "diff": diff}
    return best


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def linkedin_posts(store: Store) -> list[dict]:
    stats = category_stats(store)
    run = store.last_run("audit")
    n_brands = sum(s["brands"] for s in stats)
    invisible = sum(s["invisible_share"] * s["brands"] for s in stats) / n_brands
    eng = [ENGINE_LABEL.get(e, e) for e in run.get("engines", [])]
    conc = max(stats, key=lambda s: s["top3_mention_share"])
    agg: dict[str, float] = defaultdict(float)
    for s in stats:
        for x in s["sources"]:
            agg[x["kind"]] += x["share"] / len(stats)
    third = 1 - agg.get("brand site", 0)
    dis = engine_disagreement(store)
    posts = [
        {"title": "The headline finding",
         "body": (f"We asked {', '.join(eng[:-1])} and {eng[-1]} {run.get('prompts', 0)} questions that B2B buyers "
                  f"ask before they ever talk to sales, across {len(stats)} software categories.\n\n"
                  f"{pct(invisible)} of the {n_brands} companies we tracked were named in fewer than 1 in 10 answers.\n\n"
                  "Most of them have good products, decent SEO and a blog. None of that guarantees a mention when "
                  "the buyer's first step is a chat window.\n\nThe full method and per-category numbers are in the "
                  "comments.")},
        {"title": f"Winner takes most in {conc['category']}",
         "body": (f"In {conc['category']}, three brands get {pct(conc['top3_mention_share'])} of every mention AI "
                  f"assistants make.\n\n{conc['leaders'][0]['name']} alone is named in "
                  f"{pct(conc['leaders'][0]['coverage'])} of answers. The median brand in the category: "
                  f"{pct(conc['median_coverage'])}.\n\nAI shortlists are shorter than Google's page one, so the gap "
                  "between #3 and #8 is much bigger than it used to be.")},
        {"title": "Where the answers come from",
         "body": (f"{pct(third)} of the sources AI answers cite in our dataset are not vendor websites: review sites "
                  f"({pct(agg.get('review site', 0))}), publications ({pct(agg.get('publication', 0))}), community "
                  f"threads ({pct(agg.get('community', 0))}) and video ({pct(agg.get('video', 0))}).\n\n"
                  "If your AI visibility plan is only 'publish more on our blog', you're working on the smallest "
                  "slice of what gets quoted.")},
    ]
    if dis:
        posts.append({"title": "Engines disagree",
                      "body": (f"{dis['name']} ({dis['category']}) is named in {pct(dis['hi_cov'])} of "
                               f"{ENGINE_LABEL.get(dis['hi'], dis['hi'])} answers and {pct(dis['lo_cov'])} of "
                               f"{ENGINE_LABEL.get(dis['lo'], dis['lo'])} answers to the same questions.\n\n"
                               "Tracking one assistant and calling it 'AI visibility' will mislead you. "
                               "Measure each engine your buyers actually use.")})
    return posts


def workshop_outline(store: Store, category: str | None = None) -> str:
    stats = {s["category"]: s for s in category_stats(store)}
    if category is None:
        rows = store.query("SELECT category, COUNT(*) n FROM accounts WHERE tier = 'one_to_few' GROUP BY category "
                           "ORDER BY n DESC LIMIT 1")
        category = rows[0]["category"] if rows else next(iter(stats))
    s = stats[category]
    # Three contrasting volunteers: closest to the leader, mid-pack, and nearly invisible.
    pool = store.query("SELECT name, gap, coverage, top_competitor FROM accounts WHERE category = ? "
                       "AND qualified = 1 AND gap > 10 ORDER BY coverage DESC", (category,))
    volunteers = [pool[i] for i in sorted({0, len(pool) // 2, len(pool) - 1}) if pool] if pool else []
    lines = [f"# Workshop: what AI assistants recommend in {category}", "",
             "45 minutes, live, for marketing and growth leads. Invitees: every one-to-few account in this category.", "",
             "## Agenda", "",
             f"1. **The state of the category (10 min).** {s['prompts']} buyer questions, {s['answers']} answers. "
             f"{pct(s['invisible_share'])} of brands are named in fewer than 1 in 10. Top three brands take "
             f"{pct(s['top3_mention_share'])} of mentions.",
             "2. **What gets cited (10 min).** Source mix: " +
             ", ".join(f"{x['kind']} {pct(x['share'])}" for x in s["sources"]) + ".",
             "3. **Three live audits (20 min).** Volunteer brands, screen shared:"]
    for v in volunteers:
        lines.append(f"   - {v['name']}: named in {pct(v['coverage'] or 0)} of answers, "
                     f"{v['gap']:.0f} points behind {v['top_competitor']}")
    lines += ["4. **Questions and next steps (5 min).** Offer every attendee their own snapshot within 48 hours.", "",
              "## Follow-up", "",
              "- Same day: recording and the category index page.",
              "- Within 48 hours: each attendee's own snapshot, sent by email.",
              "- Attendees who ask for a walkthrough are booked as meetings and tagged `workshop` in the CRM.", ""]
    return "\n".join(lines)


def write(store: Store, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    posts = linkedin_posts(store)
    note = ("> Drafts generated from the audit data. In the demo the market is simulated, so these numbers are "
            "fictional. Run the audit on a real account list before posting.\n\n")
    p1 = out_dir / "linkedin_posts.md"
    p1.write_text("# LinkedIn post drafts\n\n" + note + "\n\n---\n\n".join(
        f"## {p['title']}\n\n{p['body']}" for p in posts) + "\n", encoding="utf-8")
    p2 = out_dir / "workshop_outline.md"
    p2.write_text(workshop_outline(store), encoding="utf-8")
    return [p1, p2]
