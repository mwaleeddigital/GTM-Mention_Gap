"""Linkable assets: a snapshot page per 1:1 account and an AI Visibility Index page per category.

These are static HTML (Jinja2 templates, CSS inlined, no JavaScript) so they
load instantly from an email link and can be read by Google and AI crawlers,
which is the point of a linkable asset.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .campaigns import ENGINE_LABEL, index_path, snapshot_path
from .config import ROOT, TODAY_ISO
from .content import category_stats
from .store import Store

TEMPLATES = Path(__file__).parent / "templates"
DIST = ROOT / "frontend" / "dist"
ENGINE_ORDER = ["chatgpt", "perplexity", "gemini", "ai_overviews", "claude"]
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _engines(store: Store) -> list[str]:
    found = {r["engine"] for r in store.query("SELECT DISTINCT engine FROM answers")}
    return [e for e in ENGINE_ORDER if e in found] + sorted(found - set(ENGINE_ORDER))


def _engines_text(engines: list[str]) -> str:
    labels = [ENGINE_LABEL.get(e, e) for e in engines]
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


def _bars(rows: list[tuple[str, float]], max_v: float) -> list[dict]:
    return [{"kind": k, "pct": _pct(v), "width": max(1.5, 100 * v / max_v) if max_v else 0} for k, v in rows]


def snapshot_context(store: Store, domain: str, css: str) -> dict:
    a = store.query("SELECT * FROM accounts WHERE domain = ?", (domain,))[0]
    v = store.query("SELECT * FROM visibility WHERE domain = ?", (domain,))[0]
    rival = v["top_competitor_domain"]
    engines = _engines(store)
    cat = a["category"]
    mentions = store.query("SELECT prompt, engine, domain, mentioned FROM mentions WHERE category = ? AND domain IN (?, ?)",
                           (cat, domain, rival))
    cell: dict[tuple[str, str], dict] = {}
    for m in mentions:
        c = cell.setdefault((m["prompt"], m["engine"]), {"you": False, "them": False, "eligible_you": False})
        if m["domain"] == domain:
            c["you"], c["eligible_you"] = bool(m["mentioned"]), True
        else:
            c["them"] = bool(m["mentioned"])
    prompts = [r["prompt"] for r in store.query("SELECT DISTINCT prompt FROM answers WHERE category = ? ORDER BY rowid", (cat,))]
    grid = []
    for p in prompts:
        if not any(cell.get((p, e), {}).get("eligible_you") for e in engines):
            continue   # the question names this company itself
        cells = []
        for e in engines:
            c = cell.get((p, e), {"you": False, "them": False})
            who = [n for n, flag in ((a["name"], c["you"]), (v["top_competitor"], c["them"])) if flag]
            cells.append({**c, "title": f"{ENGINE_LABEL.get(e, e)}: " + (" and ".join(who) + " named" if who else "neither named")})
        grid.append({"prompt": p, "cells": cells})

    vis = store.query("SELECT domain, name, coverage FROM visibility WHERE category = ? ORDER BY coverage DESC", (cat,))
    top = vis[:8]
    max_cov = top[0]["coverage"] if top else 1
    board = [{"rank": i + 1, "name": r["name"], "domain": r["domain"], "pct": _pct(r["coverage"]),
              "width": max(1.5, 100 * r["coverage"] / max_cov)} for i, r in enumerate(top)]
    if domain not in {r["domain"] for r in top}:
        rank = next(i for i, r in enumerate(vis) if r["domain"] == domain) + 1
        board.append({"rank": rank, "name": a["name"], "domain": domain, "pct": _pct(v["coverage"]),
                      "width": max(1.5, 100 * v["coverage"] / max_cov)})

    stats = next(s for s in category_stats(store) if s["category"] == cat)
    src_max = max((x["share"] for x in stats["sources"]), default=1)
    sources = _bars([(x["kind"], x["share"]) for x in stats["sources"]], src_max)

    # Recommendations come straight from the data on this page.
    lost = [r["prompt"] for r in grid if sum(c["them"] and not c["you"] for c in r["cells"]) >= 2][:3]
    answers = store.query("SELECT citations FROM answers WHERE category = ?", (cat,))
    hosts = Counter()
    for r in answers:
        for u in json.loads(r["citations"]):
            h = urlparse(u).netloc
            if not h.endswith(tuple(x["domain"] for x in vis)):
                hosts[h] += 1
    rival_row = store.query("SELECT cited_rate FROM visibility WHERE domain = ?", (rival,))
    rival_cited = rival_row[0]["cited_rate"] if rival_row else 0
    recs = [
        {"title": "Win these questions first",
         "body": f"For each of these questions, at least two assistants name {v['top_competitor']} and leave {a['name']} out.",
         "points": lost or ["No question shows a two-engine loss yet; start with the comparison questions."]},
        {"title": "Get onto the sources AI already quotes",
         "body": f"These third-party sites are cited most often in {cat} answers. A profile, review or expert quote there reaches every assistant at once.",
         "points": [h for h, _ in hosts.most_common(3)]},
        {"title": "Give assistants a page to link to",
         "body": (f"{a['name']}'s own site was linked in {_pct(v['cited_rate'])} of answers, against {_pct(rival_cited)} for "
                  f"{v['top_competitor']}. Comparison and pricing pages written to answer these exact questions are what gets linked."),
         "points": []},
    ]
    n = v["answers"]
    return {"css": css, "a": a, "v": v, "n": n, "mine": round(v["coverage"] * n),
            "theirs": round(v["top_competitor_coverage"] * n), "engines": [{"key": e, "label": ENGINE_LABEL.get(e, e)} for e in engines],
            "engines_text": _engines_text(engines), "grid": grid, "board": board, "sources": sources,
            "own_cited": _pct(v["cited_rate"]), "rival_cited": _pct(rival_cited), "recs": recs,
            "n_prompts": len(prompts), "month": date.fromisoformat(TODAY_ISO).strftime("%B %Y"),
            "generated": datetime.now(timezone.utc).strftime("%d %B %Y")}


def index_context(store: Store, category: str, css: str) -> dict:
    s = next(x for x in category_stats(store) if x["category"] == category)
    asked = {r["prompt"] for r in store.query("SELECT DISTINCT prompt FROM answers WHERE category = ?", (category,))}
    src_max = max((x["share"] for x in s["sources"]), default=1)
    engines = _engines(store)
    # The persona is read back from the "What do <persona> recommend..." question we asked.
    persona = "buyers"
    first = next((p for p in sorted(asked) if p.startswith("What do ") and " recommend" in p), "")
    if first:
        persona = first.removeprefix("What do ").split(" recommend")[0]
    return {"css": css, "s": s, "invisible": _pct(s["invisible_share"]), "top3": _pct(s["top3_mention_share"]),
            "median": _pct(s["median_coverage"]), "sources": _bars([(x["kind"], x["share"]) for x in s["sources"]], src_max),
            "prompts": [r["prompt"] for r in store.query("SELECT DISTINCT prompt FROM answers WHERE category = ? ORDER BY rowid", (category,))],
            "engines_text": _engines_text(engines), "persona": persona,
            "month": date.fromisoformat(TODAY_ISO).strftime("%B %Y"), "generated": datetime.now(timezone.utc).strftime("%d %B %Y")}


def render_all(store: Store, out_dir: Path) -> dict:
    css = (DIST / "dashboard.css").read_text(encoding="utf-8")
    snap_t, idx_t = _env.get_template("snapshot.html"), _env.get_template("index.html")
    written = {"snapshots": 0, "index": 0}
    for a in store.query("SELECT domain FROM accounts WHERE tier = 'one_to_one' ORDER BY priority DESC"):
        path = out_dir / snapshot_path(a["domain"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(snap_t.render(**snapshot_context(store, a["domain"], css)), encoding="utf-8")
        written["snapshots"] += 1
    for r in store.query("SELECT DISTINCT category FROM visibility ORDER BY category"):
        path = out_dir / index_path(r["category"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(idx_t.render(**index_context(store, r["category"], css)), encoding="utf-8")
        written["index"] += 1
    return written
