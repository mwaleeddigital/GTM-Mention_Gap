"""Qualification, scoring and ABM tiering.

    priority = fit + pain + triggers

  fit       revenue band and content capacity (can they act on the work?)
  pain      how far behind their strongest competitor they are in AI answers
  triggers  dated buying events, decayed by half-life

Accounts that fail qualification keep a written reason so nobody books a
meeting that can never become an opportunity.
"""

from __future__ import annotations

import json
from datetime import date

from .config import TODAY_ISO, Settings
from .store import Store


def decay(points: float, age_days: int, half_life: float) -> float:
    return points * 0.5 ** (max(age_days, 0) / half_life)


def qualify(c: dict, icp: dict) -> str:
    q = icp["qualify"]
    if c["segment"] not in icp["segments"]:
        return f"segment {c['segment']} outside ICP"
    if c["revenue_musd"] < q["min_revenue_musd"]:
        return f"revenue ${c['revenue_musd']}M below ${q['min_revenue_musd']}M"
    if c["stage"] in q["exclude_stages"]:
        return f"{c['stage'].replace('_', ' ')} stage"
    if q["needs_cms"] and not c["has_cms"]:
        return "no CMS anyone can publish to"
    return ""


def plan_for(c: dict, icp: dict) -> tuple[str, float]:
    plans = sorted(icp["plans"].items(), key=lambda kv: -kv[1]["min_revenue_musd"])
    for name, p in plans:
        if c["revenue_musd"] >= p["min_revenue_musd"]:
            return name, p["monthly"] * 12
    return "", 0.0


def score(c: dict, vis: dict | None, triggers: list[dict], icp: dict, today: date) -> dict:
    fit = 0.0
    for lo, hi, pts in icp["fit"]["revenue_bands"]:
        if lo <= c["revenue_musd"] < hi:
            fit += pts
            break
    if c["has_content_team"]:
        fit += icp["fit"]["has_content_team"]

    gap = vis["gap"] if vis else 0.0
    pain = min(icp["pain"]["max"], max(0.0, gap) * icp["pain"]["points_per_gap_pt"])

    best, total, seen = None, 0.0, set()
    for t in sorted(triggers, key=lambda t: t["date"], reverse=True):
        if t["type"] in seen or t["type"] not in icp["triggers"]:
            continue
        seen.add(t["type"])
        w, hl = icp["triggers"][t["type"]]
        pts = decay(w, (today - date.fromisoformat(t["date"])).days, hl)
        total += pts
        if best is None or pts > best[1]:
            best = (t, pts)
    return {"fit": round(fit, 1), "pain": round(pain, 1), "trigger_score": round(min(total, 40), 1),
            "top_trigger": best[0]["type"] if best else "", "top_trigger_detail": best[0]["detail"] if best else ""}


def build(settings: Settings | None = None) -> dict:
    settings = settings or Settings()
    icp = settings.icp
    store = Store(settings.db_path)
    today = date.fromisoformat(TODAY_ISO)
    companies = json.loads((settings.market_dir / "companies.json").read_text())
    triggers = json.loads((settings.market_dir / "triggers.json").read_text())
    by_domain: dict[str, list] = {}
    for t in triggers:
        by_domain.setdefault(t["domain"], []).append(t)
    vis = {v["domain"]: v for v in store.query("SELECT * FROM visibility")}

    rows = []
    for c in companies:
        v = vis.get(c["domain"])
        s = score(c, v, by_domain.get(c["domain"], []), icp, today)
        reason = qualify(c, icp)
        plan, acv = plan_for(c, icp)
        rows.append({
            "domain": c["domain"], "name": c["name"], "category": c["category"], "segment": c["segment"],
            "revenue_musd": c["revenue_musd"], "stage": c["stage"], "country": c["country"],
            "qualified": int(not reason), "disqualified": reason, "fit": s["fit"], "pain": s["pain"],
            "trigger_score": s["trigger_score"], "priority": round(s["fit"] + s["pain"] + s["trigger_score"], 1),
            "tier": "", "plan": plan, "acv": acv,
            "triggers": sorted(by_domain.get(c["domain"], []), key=lambda t: t["date"], reverse=True),
            "top_trigger": s["top_trigger"], "coverage": v["coverage"] if v else None,
            "gap": v["gap"] if v else None, "top_competitor": v["top_competitor"] if v else "",
        })

    ranked = sorted((r for r in rows if r["qualified"]), key=lambda r: -r["priority"])
    n1, n2 = icp["tiers"]["one_to_one"], icp["tiers"]["one_to_few"]
    for i, r in enumerate(ranked):
        r["tier"] = "one_to_one" if i < n1 else "one_to_few" if i < n1 + n2 else "one_to_many"
    store.clear("accounts")
    store.insert("accounts", rows)
    stats = {"accounts": len(rows), "qualified": len(ranked),
             "tiers": {t: sum(1 for r in ranked if r["tier"] == t) for t in ("one_to_one", "one_to_few", "one_to_many")},
             "disqualified_reasons": _reasons(rows)}
    store.log_run("accounts", stats)
    store.commit()
    return stats


def _reasons(rows: list[dict]) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        if r["disqualified"]:
            key = r["disqualified"].split(" below")[0].split(" outside")[0]
            key = "revenue under $5M" if key.startswith("revenue") else key
            out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))
