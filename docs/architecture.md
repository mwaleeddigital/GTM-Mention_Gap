# Architecture

```mermaid
flowchart LR
    M[(Account list<br/>firmographics + triggers)] --> P[Buyer prompts<br/>per category]
    P --> E1[ChatGPT] & E2[Perplexity] & E3[Gemini] & E4[AI Overviews]
    E1 & E2 & E3 & E4 --> A[Audit<br/>mentions, citations, gap]
    A --> Q[Qualify + score<br/>fit + pain + triggers]
    M --> Q
    Q -->|top 15| T1[1:1<br/>snapshot page, founder video,<br/>LinkedIn, email]
    Q -->|next 60| T2[1:few<br/>index page, workshop,<br/>LinkedIn, email]
    Q -->|rest| T3[1:many<br/>3-step gap email]
    Q -->|failed| X[Disqualified<br/>with a reason]
    T1 & T2 & T3 --> O[Outcomes<br/>reply, meeting, opportunity]
    O --> F[Funnel<br/>pipeline, meeting to opp,<br/>by channel and trigger]
    A --> C[Content<br/>posts, workshop, index pages]
    C --> T2
    F --> D[Dashboard]
```

## The idea

An AI search company has an unusual advantage in outbound: it can measure the
prospect's problem before the first email. If a buyer asks four assistants
eleven questions about spend management and the prospect is named in 2 of 44
answers while its closest competitor is named in 22, that is both the reason
to buy and the first line of the email. Every part of this project builds on
that one measurement.

## Design decisions

**The audit is the product of outbound, not a side tool.** The same answer set
produces the per-account gap (personalisation), the category index pages
(linkable assets), the LinkedIn posts (thought leadership) and the workshop
agenda. One weekly run feeds all four.

**Parse text, never trust structure.** Every engine returns raw answer text and
citation URLs; mentions are found by name with word boundaries and case
sensitivity, and a brand named in the question itself is never credited for
that question. That way simulated and live engines go through identical code,
and "Alternatives to X" can't inflate X.

**Qualify before the meeting, because the north star includes
meeting-to-opportunity.** A meeting with a $2M company that has no CMS is a
meeting that can't become an opportunity. Qualification rules come from Reach's
own published fit criteria and every rejected account keeps its reason.

**Score = fit + pain + triggers.** Fit says whether they can act, pain (the gap
to the category leader in AI answers) says whether they should, and triggers
(traffic drop, new marketing leader, SEO hire) say why now. Leaders have zero
pain, so they are never pitched on a gap they don't have.

**Measure each change separately.** The campaign test has three groups so the
effect of qualification (group 1 to 2, meeting-to-opportunity) and the effect
of the gap message (group 2 to 3, meetings booked) can be read on their own.
Results are reported with 90% intervals and p-values, and the dashboard says
"not conclusive yet" when that's the truth.

**Linkable assets are static HTML.** Snapshot and index pages have no
JavaScript, so they load instantly from an email and can be read by search and
AI crawlers, which is the whole point of a page meant to earn links and
citations.

## The simulated market

`scripts/simulate_market.py` generates 606 fictional companies in 11 B2B
categories (fintech, SaaS, commerce, marketplaces, services) with revenue,
funding stage, CMS and content-team flags, and 544 dated buying triggers.

`_truth.json` holds what the engine can't see: each brand's true AI visibility
strength and each account's propensity to buy. Two modules read it, and only
those two: `engines.SimulatedEngine` (to answer buyer questions) and
`buyers.Buyers` (to decide who replies, meets and becomes an opportunity). The
engine itself learns everything from answer text and outcomes.

The buyer model encodes three beliefs that the campaign test then checks:
gap-based messages get more replies, unqualified accounts take meetings but
rarely convert, and fresh triggers help both. Rates are set to realistic B2B
levels (about 9 to 15% of accounts take a meeting; 28 to 56% of meetings become
opportunities), not to make the demo look good.

## Going live

| Simulated piece | Production replacement |
|---|---|
| `companies.json` | Apollo, Clay or HubSpot export of target accounts |
| `triggers.json` | job-board, news and traffic-change feeds (Clay, Common Room, Similarweb) |
| `SimulatedEngine` | `OpenAIEngine`, `PerplexityEngine`, `AnthropicEngine` (set the API keys) |
| `Buyers.respond` | `import-results` with sequencer and CRM exports |
| snapshot links in emails | host `output/snapshots/` and `output/index/` on the company site |

The live engine adapters are written against each provider's public chat API
but have not been run against live accounts in this repository.
