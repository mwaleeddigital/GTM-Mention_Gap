"""North-star metrics: outbound pipeline generated and meeting-to-opportunity conversion.

Everything here reads the `outcomes` table, so it works the same on simulated
results and on real ones imported from the sequencer and CRM.
"""

from __future__ import annotations

import math

from .store import Store

ARM_LABELS = {
    "list_generic": "Database list, generic pitch",
    "qualified_generic": "Qualified list, generic pitch",
    "qualified_gap": "Qualified list, gap pitch",
    "live": "Live results",
}


def wilson(k: int, n: int, z: float = 1.645) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - m) / d), min(1.0, (c + m) / d)


def two_prop_p(k1: int, n1: int, k2: int, n2: int) -> float:
    if not n1 or not n2:
        return 1.0
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = (k2 / n2 - k1 / n1) / se
    return math.erfc(abs(z) / math.sqrt(2))


def arm_summary(store: Store) -> list[dict]:
    rows = store.query(
        "SELECT arm, COUNT(*) accounts, SUM(replied) replied, SUM(meeting) meetings, SUM(opportunity) opps, "
        "SUM(pipeline) pipeline, SUM(meeting * (1 - qualified)) unqualified_meetings FROM outcomes GROUP BY arm")
    order = {a: i for i, a in enumerate(ARM_LABELS)}
    out = []
    for r in sorted(rows, key=lambda r: order.get(r["arm"], 99)):
        n, m, o = r["accounts"], r["meetings"] or 0, r["opps"] or 0
        lo, hi = wilson(o, m)
        out.append({**r, "label": ARM_LABELS.get(r["arm"], r["arm"]),
                    "reply_rate": (r["replied"] or 0) / n if n else 0,
                    "meeting_rate": m / n if n else 0,
                    "meeting_to_opp": o / m if m else 0, "m2o_low": lo, "m2o_high": hi,
                    "pipeline_per_100": 100 * (r["pipeline"] or 0) / n if n else 0,
                    "unqualified_meeting_share": (r["unqualified_meetings"] or 0) / m if m else 0})
    return out


def tests(arms: list[dict]) -> dict:
    by = {a["arm"]: a for a in arms}
    a, b, c = by.get("list_generic"), by.get("qualified_generic"), by.get("qualified_gap")
    out = {}
    if a and b:
        out["qualification"] = {"metric": "meeting-to-opportunity", "from": a["meeting_to_opp"], "to": b["meeting_to_opp"],
                                "p": two_prop_p(a["opps"], a["meetings"], b["opps"], b["meetings"])}
    if b and c:
        out["gap_message"] = {"metric": "meetings per account", "from": b["meeting_rate"], "to": c["meeting_rate"],
                              "p": two_prop_p(b["meetings"], b["accounts"], c["meetings"], c["accounts"])}
    return out


def breakdown(store: Store, key: str, arm: str = "qualified_gap") -> list[dict]:
    rows = store.query(
        f"SELECT {key} AS k, COUNT(*) accounts, SUM(meeting) meetings, SUM(opportunity) opps, SUM(pipeline) pipeline "
        f"FROM outcomes WHERE arm = ? GROUP BY {key} ORDER BY SUM(pipeline) DESC", (arm,))
    for r in rows:
        r["meeting_to_opp"] = r["opps"] / r["meetings"] if r["meetings"] else 0
        r["m2o_low"], r["m2o_high"] = wilson(r["opps"] or 0, r["meetings"] or 0)
    return rows


def meeting_channels(store: Store) -> list[dict]:
    rows = store.query("SELECT channel AS k, SUM(meeting) meetings, SUM(opportunity) opps, SUM(pipeline) pipeline "
                       "FROM outcomes WHERE meeting = 1 AND arm IN ('qualified_generic', 'qualified_gap', 'live') GROUP BY channel "
                       "ORDER BY meetings DESC")
    for r in rows:
        r["meeting_to_opp"] = r["opps"] / r["meetings"] if r["meetings"] else 0
        r["m2o_low"], r["m2o_high"] = wilson(r["opps"], r["meetings"])
    return rows
