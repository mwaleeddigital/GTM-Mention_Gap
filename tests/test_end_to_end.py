import csv
import json

from mention_gap import assets, campaigns, content, funnel, report
from mention_gap.store import Store


def test_audit_covers_every_brand_and_engine(built):
    store = Store(built.db_path)
    run = store.last_run("audit")
    assert run["engines"] == ["chatgpt", "perplexity", "gemini", "ai_overviews"]
    assert run["brands"] == len(json.loads((built.market_dir / "companies.json").read_text()))
    v = store.query("SELECT * FROM visibility WHERE coverage > 0 ORDER BY coverage DESC LIMIT 1")[0]
    assert 0 < v["coverage"] <= 1 and v["answers"] > 0
    # gap is measured against the strongest other brand in the same category
    rival = store.query("SELECT coverage FROM visibility WHERE domain = ?", (v["top_competitor_domain"],))[0]
    assert abs(v["gap"] - 100 * (rival["coverage"] - v["coverage"])) < 0.11


def test_only_qualified_accounts_are_tiered(built):
    store = Store(built.db_path)
    assert store.query("SELECT COUNT(*) n FROM accounts WHERE qualified = 0 AND tier <> ''")[0]["n"] == 0
    assert store.query("SELECT COUNT(*) n FROM accounts WHERE qualified = 0 AND disqualified = ''")[0]["n"] == 0
    assert store.query("SELECT COUNT(*) n FROM accounts WHERE tier = 'one_to_one'")[0]["n"] == built.icp["tiers"]["one_to_one"]


def test_campaign_test_shapes_and_direction(built):
    store = Store(built.db_path)
    arms = {a["arm"]: a for a in funnel.arm_summary(store)}
    assert set(arms) == {"list_generic", "qualified_generic", "qualified_gap"}
    assert arms["qualified_gap"]["unqualified_meeting_share"] == 0
    assert arms["list_generic"]["unqualified_meeting_share"] > 0
    # the gap pitch books more meetings per account than the generic pitch
    assert arms["qualified_gap"]["meeting_rate"] > arms["qualified_generic"]["meeting_rate"]
    assert arms["qualified_gap"]["pipeline_per_100"] > arms["list_generic"]["pipeline_per_100"]


def test_gap_email_quotes_the_audit(built):
    rows = list(csv.DictReader(open(built.out_dir / "abm_plays.csv", encoding="utf-8")))
    first = next(r for r in rows if r["step"] == "1")
    store = Store(built.db_path)
    v = store.query("SELECT * FROM visibility WHERE domain = ?", (first["domain"],))[0]
    assert f"named in {round(v['coverage'] * v['answers'])} of {v['answers']} answers" in first["body"]
    assert v["top_competitor"] in first["body"]
    tiers = {r["tier"] for r in rows}
    assert {"one_to_one", "one_to_few", "one_to_many"} <= tiers
    assert any(r["channel"] == "founder_video" for r in rows if r["tier"] == "one_to_one")
    assert any(r["channel"] == "workshop" for r in rows if r["tier"] == "one_to_few")


def test_import_real_results(built, tmp_path):
    store = Store(built.db_path)
    dom = store.query("SELECT domain, acv FROM accounts WHERE qualified = 1 LIMIT 1")[0]
    f = tmp_path / "results.csv"
    f.write_text(f"domain,replied,meeting,opportunity\n{dom['domain'].upper()},1,1,1\n")
    assert campaigns.import_results(built, f) == 1
    live = next(a for a in funnel.arm_summary(store) if a["arm"] == "live")
    assert live["opps"] == 1 and live["pipeline"] == dom["acv"]


def test_assets_and_content(built):
    store = Store(built.db_path)
    written = assets.render_all(store, built.out_dir)
    assert written["snapshots"] == 15 and written["index"] == 11
    snap = next((built.out_dir / "snapshots").glob("*.html")).read_text()
    assert "Every answer, one dot each" in snap and "<script" not in snap      # static, crawlable
    posts = content.linkedin_posts(store)
    assert len(posts) >= 3 and all(p["body"] for p in posts)
    outline = content.workshop_outline(store)
    assert outline.startswith("# Workshop") and "Three live audits" in outline


def test_dashboard_renders(built):
    page = report.render(built).read_text()
    assert "Mention Gap" in page and "__DATA__" not in page and "/*__JS__*/" not in page
    assert "outbound pipeline" in page
