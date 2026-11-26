# Mention Gap

An outbound engine for a company that sells AI search visibility (AEO). It
asks ChatGPT, Perplexity, Gemini and Google AI Overviews the questions buyers
ask before they talk to sales, measures how often each prospect is named
against its strongest competitor, and turns that gap into qualified, tiered
ABM plays. It then measures the two numbers that matter for a founding GTM
engineer: **outbound pipeline generated** and **meeting-to-opportunity
conversion**.

It runs fully offline against a simulated market of 606 fictional companies,
so every number below is reproducible with one command.

![Mention Gap dashboard](docs/dashboard.png)

## Results from the demo run

Three groups of accounts, same three-step sequence, so each change can be
measured on its own:

| Group | Accounts | Meetings | Meeting to opportunity | Pipeline | Pipeline per 100 accounts |
|---|---|---|---|---|---|
| 1. Database list, generic pitch | 200 | 18 (9.0%) | 28% | $564K | $282K |
| 2. Qualified list, generic pitch | 197 | 16 (8.1%) | 56% | $864K | $439K |
| 3. Qualified list, gap pitch | 213 | 31 (14.6%) | 45% | $1.43M | $670K |

- **Leading with the account's own gap** raised meetings per account from 8.1%
  to 14.6% (p = 0.04).
- **Qualifying before outreach** raised meeting-to-opportunity from 28% to 56%.
  With only 34 meetings this is **not conclusive yet** (p = 0.09), and the
  dashboard says so. 28% of group 1's meetings were with accounts that could
  never have bought.
- Group 3 converts a smaller share of meetings than group 2 (45% vs 56%):
  the gap message pulls in more accounts, including some with weaker intent.
  It still produces the most pipeline per account, but this is the next thing
  to test.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make demo     # market → audit → qualify → campaign test → assets → dashboard
make test     # 16 tests
open output/dashboard.html
```

## What it builds

1. **AI visibility audit.** 11 buyer questions per category (best-of lists,
   alternatives, how to choose, fit by size and region) asked to four
   assistants: 484 answers in all. Each answer is parsed for brand mentions
   and cited URLs. Per brand: coverage, own-site citation rate, average
   position, per-engine coverage, and the gap to the strongest competitor.
2. **Qualification and scoring.** Reach's published fit criteria (B2B SaaS,
   fintech, commerce, marketplaces or services; past $5M revenue; a CMS someone
   can publish to). `priority = fit + pain + triggers`, where pain is the gap in
   AI answers and triggers (organic traffic drop, new marketing leader, SEO
   hire, funding) decay by half-life. 196 accounts are kept out, each with a
   written reason.
3. **ABM plays by tier.**
   - **1:1 (top 15):** a snapshot page of their own, a 90-second founder video
     script built on it, LinkedIn and email.
   - **1:few (next 60):** the category's AI Visibility Index page, an invite to
     a live AEO workshop for their category, LinkedIn and email.
   - **1:many:** a three-step email that quotes the account's own numbers.

   All plays are exported to `output/abm_plays.csv`, ready for a sequencer.
4. **Linkable assets.** Static, crawlable HTML: one snapshot page per 1:1
   account, built around an answer grid (every question × every assistant, one
   dot each), and one AI Visibility Index page per category.
   ![Snapshot page](docs/snapshot.png)
5. **Thought leadership from proprietary data.** LinkedIn post drafts with the
   finding up front ([docs/linkedin_posts.md](docs/linkedin_posts.md)) and a
   workshop agenda with three contrasting volunteer brands to audit live
   ([docs/workshop_outline.md](docs/workshop_outline.md)).
6. **Funnel analytics.** Pipeline and meeting-to-opportunity by test group,
   meeting channel (email, LinkedIn, workshop, founder video) and buying
   trigger, with 90% intervals. Real outcomes load with `import-results`.

## How this maps to the role

| The role asks for | Where it lives |
|---|---|
| Build the outbound engine and pipeline infrastructure from scratch | the whole pipeline: `audit.py` → `accounts.py` → `campaigns.py` → `funnel.py` |
| North star: outbound pipeline and meeting-to-opportunity conversion | `funnel.py`, dashboard hero and campaign test |
| Make founder-led sales repeatable and measurable | three-group test with p-values; weekly GitHub Action; one CLI |
| Targeted ABM campaigns | 1:1 / 1:few / 1:many plays in `campaigns.py` |
| LinkedIn thought leadership | `content.linkedin_posts` from audit data |
| Workshops on AEO and organic growth | `content.workshop_outline`; workshop channel tracked in the funnel |
| Free tools and linkable assets | snapshot pages and category index pages in `assets.py` |
| Content that educates the market | AI Visibility Index pages and posts built on proprietary data |

## Commands

```bash
mention-gap demo
mention-gap audit [--category "spend management"]
mention-gap accounts
mention-gap campaign
mention-gap import-results results.csv     # domain, replied, meeting, opportunity[, channel, pipeline]
mention-gap assets
mention-gap dashboard
mention-gap status                         # which answer engines are live
```

(Use `python -m mention_gap.cli` if you haven't run `pip install -e .`.)

## Using real data

Set `OPENAI_API_KEY`, `PERPLEXITY_API_KEY` and/or `ANTHROPIC_API_KEY` in `.env`
to audit live assistants instead of the simulated ones, and replace
`data/market/companies.json` with a real account export. The live adapters are
written against each provider's public API but **have not been run against
live accounts in this repo**; try one category first. The production
replacement for every simulated input is listed in
[docs/architecture.md](docs/architecture.md).

## The dashboard and pages

Built with open-source tooling: [Tailwind CSS v4](https://tailwindcss.com),
[Alpine.js](https://alpinejs.dev), [Apache ECharts](https://echarts.apache.org)
(the gap map), [Lucide](https://lucide.dev) icons and the
[Geist](https://fontsource.org/fonts/geist) font via Fontsource, bundled with
[esbuild](https://esbuild.github.io). Snapshot and index pages are rendered
with [Jinja2](https://jinja.palletsprojects.com). Everything is inlined, so each
page is one file that works offline. `docs/site/` is ready for GitHub Pages.
The compiled assets in `frontend/dist/` are committed; run `make frontend` only
to change the design.

## Project layout

```
mention_gap/
  prompts.py     buyer questions per category
  engines.py     answer engines: simulated + OpenAI, Perplexity, Anthropic adapters
  audit.py       mentions, citations, coverage, gap
  accounts.py    qualification, scoring, tiers
  campaigns.py   ABM plays, outreach copy, campaign test, results import
  buyers.py      simulated prospects (reads _truth.json; replaced by real results)
  funnel.py      pipeline and meeting-to-opportunity analysis
  content.py     index stats, LinkedIn drafts, workshop outline
  assets.py      snapshot and index pages
  report.py      dashboard data
  templates/     dashboard, snapshot and index templates
config/icp.yaml  fit criteria, plans, pain, triggers, tier sizes
frontend/        Tailwind + Alpine + ECharts build
docs/            architecture, screenshots, sample posts and outline, site/ for GitHub Pages
```

All companies and results are fictional and use the reserved `.example`
domain. This project is not affiliated with Reach AI.
