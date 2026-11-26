from datetime import date

from mention_gap.accounts import decay, plan_for, qualify, score
from mention_gap.audit import find_mentions
from mention_gap.config import Settings
from mention_gap.engines import SimulatedEngine
from mention_gap.funnel import two_prop_p, wilson
from mention_gap.prompts import template_prompts

ICP = Settings().icp
BRANDS = [{"name": "Wren", "domain": "wren.example"}, {"name": "WrenHQ", "domain": "wrenhq.example"},
          {"name": "Cobalt", "domain": "cobalt.example"}]


def test_mentions_use_word_boundaries_and_order():
    text = "1. WrenHQ: good.\n2. Cobalt: fine.\n3. Wren: also fine."
    assert find_mentions(text, BRANDS, "Best tools?") == {"wrenhq.example": 1, "cobalt.example": 2, "wren.example": 3}


def test_brand_named_in_prompt_is_not_credited():
    assert "cobalt.example" not in find_mentions("Cobalt and Wren", BRANDS, "Alternatives to Cobalt")


def test_mentions_are_case_sensitive():
    # "wren" as a lowercase word is not the brand Wren
    assert find_mentions("a small wren sang", BRANDS, "q") == {}


def test_template_prompts_include_alternatives_for_incumbents():
    ps = template_prompts("spend management", "finance teams", "controlling spend", ["Alpha", "Beta", "Gamma"])
    assert "Alternatives to Alpha" in ps and "Alternatives to Beta" in ps
    assert not any("Gamma" in p for p in ps)
    assert all(p[0].isupper() for p in ps)


def test_simulated_engine_is_deterministic(settings):
    e = SimulatedEngine("chatgpt", settings.market_dir)
    a1, a2 = e.ask("Top spend management platforms in 2026", "spend management"), \
        e.ask("Top spend management platforms in 2026", "spend management")
    assert a1.text == a2.text and a1.citations == a2.citations
    assert SimulatedEngine("gemini", settings.market_dir).ask(
        "Top spend management platforms in 2026", "spend management").text != a1.text


def test_qualification_reasons():
    base = {"segment": "fintech", "revenue_musd": 20, "stage": "series_b", "has_cms": True}
    assert qualify(base, ICP) == ""
    assert "below" in qualify({**base, "revenue_musd": 2}, ICP)
    assert "CMS" in qualify({**base, "has_cms": False}, ICP)
    assert "seed" in qualify({**base, "stage": "seed"}, ICP)


def test_plan_follows_revenue():
    assert plan_for({"revenue_musd": 10}, ICP) == ("core", 96000)
    assert plan_for({"revenue_musd": 40}, ICP) == ("hardcore", 180000)


def test_score_rewards_gap_and_fresh_triggers():
    c = {"revenue_musd": 20, "has_content_team": True}
    today = date(2026, 11, 20)
    fresh = [{"type": "organic_traffic_drop", "date": "2026-11-15", "detail": "x"}]
    stale = [{"type": "organic_traffic_drop", "date": "2026-05-01", "detail": "x"}]
    behind, level = {"gap": 40}, {"gap": -5}
    assert score(c, behind, [], ICP, today)["pain"] == 32
    assert score(c, level, [], ICP, today)["pain"] == 0
    assert score(c, behind, fresh, ICP, today)["trigger_score"] > score(c, behind, stale, ICP, today)["trigger_score"]
    assert decay(20, 60, 60) == 10


def test_stats_helpers():
    lo, hi = wilson(10, 100)
    assert lo < 0.1 < hi
    assert two_prop_p(10, 100, 30, 100) < 0.01
    assert two_prop_p(0, 0, 1, 1) == 1.0
