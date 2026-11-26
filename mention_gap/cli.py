"""mention-gap command line.

    python -m mention_gap.cli demo                 # simulate market, audit, qualify, run the test, build everything
    python -m mention_gap.cli audit [--category C] # ask every engine every buyer question
    python -m mention_gap.cli accounts             # qualify, score and tier
    python -m mention_gap.cli campaign             # ABM plays + the three-group campaign test
    python -m mention_gap.cli import-results FILE  # load real outcomes (domain, replied, meeting, opportunity)
    python -m mention_gap.cli assets               # snapshot pages, index pages, posts, workshop outline
    python -m mention_gap.cli dashboard
    python -m mention_gap.cli status               # which answer engines are live
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

from . import accounts, assets, audit, campaigns, content, funnel, report
from .config import ROOT, Settings
from .store import Store


def cmd_status(a, s):
    for label, key in (("OpenAI (ChatGPT)", s.openai_key), ("Perplexity", s.perplexity_key), ("Anthropic (Claude)", s.anthropic_key)):
        print(f"  {label:22s} {'LIVE' if s.live(key) else 'not set'}")
    if not any(s.live(k) for k in (s.openai_key, s.perplexity_key, s.anthropic_key)):
        print("  No keys set: using the four simulated engines.")


def cmd_audit(a, s):
    print(json.dumps(audit.run(s, [a.category] if a.category else None)))


def cmd_accounts(a, s):
    print(json.dumps(accounts.build(s)))


def cmd_campaign(a, s):
    print(json.dumps(campaigns.run(s)))
    for arm in funnel.arm_summary(Store(s.db_path)):
        print(f"  {arm['label']:32s} meetings {arm['meetings']:3d}  meeting->opp {arm['meeting_to_opp']:5.1%}  "
              f"pipeline ${arm['pipeline']:,.0f}")


def cmd_import(a, s):
    print(f"imported {campaigns.import_results(s, Path(a.file))} rows")


def cmd_assets(a, s):
    store = Store(s.db_path)
    print(assets.render_all(store, s.out_dir))
    for p in content.write(store, s.out_dir):
        print(f"  {p}")


def cmd_dashboard(a, s):
    print(report.render(s))


def cmd_demo(a, s):
    subprocess.run([sys.executable, str(ROOT / "scripts" / "simulate_market.py")], check=True)
    Path(s.db_path).unlink(missing_ok=True)
    a.category = None
    for step in (cmd_audit, cmd_accounts, cmd_campaign, cmd_assets, cmd_dashboard):
        step(a, s)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="mention-gap")
    p.add_argument("--mock", action="store_true", help="ignore API keys and use the simulated engines")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(f=cmd_status)
    au = sub.add_parser("audit"); au.add_argument("--category"); au.set_defaults(f=cmd_audit)
    sub.add_parser("accounts").set_defaults(f=cmd_accounts)
    sub.add_parser("campaign").set_defaults(f=cmd_campaign)
    im = sub.add_parser("import-results"); im.add_argument("file"); im.set_defaults(f=cmd_import)
    sub.add_parser("assets").set_defaults(f=cmd_assets)
    sub.add_parser("dashboard").set_defaults(f=cmd_dashboard)
    sub.add_parser("demo").set_defaults(f=cmd_demo)
    a = p.parse_args(argv)
    s = Settings()
    s.force_mock = s.force_mock or a.mock
    a.f(a, s)


if __name__ == "__main__":
    main()
