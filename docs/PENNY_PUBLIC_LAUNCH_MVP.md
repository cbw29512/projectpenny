# Project Penny: public entrepreneurship experiment
Owner direction 2026-12-02: dedicated MacBook runs Penny's reasoning and
social/merchandise workload; NucBox retains her durable identity and records.
Launch a faceless YouTube channel with a continuous office broadcast, real
progress updates, a financial/entrepreneurship editorial focus, and active
community participation. Add the Printify shop when the MacBook arrives.

## Brand and story
Project Penny — The Road to $1 Million.
Financially Underfunded. Sarcastically Overqualified.
One AI character, a human-supervised business, real experiments and outcomes.
The origin story and virtual office are fictional presentation; earnings and
actions are verified facts. Never imply guaranteed returns, sentience, or
financial advice. Preserve the canonical identity and existing Guardian rules.

## Definition of done for launch MVP
- Owner-created, verified Project Penny YouTube account; channel artwork,
  About copy, original introduction and first substantive weekly recap.
- Continuous public office broadcast from a sanitized projection, with actual
  timestamps, mission, current objective, runtime state, verified receipts,
  costs, profit, latest accomplishments and approved community messages.
- Rotate broadcasts in sessions shorter than 12 hours, target 8 hours, archive
  public replays and save selected original highlights; acknowledge gaps.
  YouTube archive guidance: https://support.google.com/youtube/answer/6247592
- Community chat intake, rate limits, moderation, privacy/consent, bounded
  scheduler and verified replies. Votes are advisory, not permissions.
- Separate Printify shop for Underfunded Collection: mug, shirt, hoodie;
  validate artwork, trademark clearance, fulfillment costs and margins;
  owner-approved publishing, no purchases or spend without approval.
- Daily evidence-backed progress recap; weekly original business case study;
  selected Shorts and platform-native posts. Start with YouTube and Twitch,
  then Instagram, TikTok, Facebook, X, Threads, Bluesky and Discord as
  supported by official APIs, account approval and platform policies.
  No spam, fake engagement, or automatic repost flood.
- Revenue reconciliation into Penny's Vault; distinguish sales, fees, refunds,
  costs, taxes, and net profit. Existing revenue allocation policy applies.
- 72-hour private soak, recovery and moderation tests before public launch.
  No live keys, private mentor messages, raw prompts or member records on stream.

## State and integration contract
Reuse existing business, community, scheduler, Guardian, vault and projection
modules. Avoid a second source of truth or identity. New event projections
should carry stable event_id, event_time_utc, category, reviewed public summary,
evidence reference, visibility, freshness and schema version. Media publishing
records should carry platform, approved artifact digest, state (draft, review,
authorized, submitted, confirmed, uncertain, failed), external ID, timestamps,
and reconciliation evidence. No retry after uncertain external submission until
reconciled. These are design contracts, not new database migrations.

MacBook: local inference, content creation, TTS and stream encoding/OBS
(subject to benchmark); approved channel/Printify adapters in separate
restricted services. NucBox: canonical PostgreSQL, history, Guardian,
scheduler, vault, mailbox, website/public projection and backups. Keep stream
encoding separate from inference; if MacBook performance suffers use the
NucBox encoder only after resource isolation test. Model and chat text never
receive account secrets or direct arbitrary publishing capability.

## YouTube constraints
Editorial niche is AI entrepreneurship and transparent business experiments,
not personal investment recommendations; choose Education or Science &
Technology as appropriate (YouTube has no dedicated Finance category).
AI character disclosure in channel and broadcasts, apply AI disclosure setting
when required. Original substantial updates rather than repetitive templated
content; 24/7 runtime is not monetization eligibility.
https://support.google.com/youtube/answer/1311392
https://support.google.com/youtube/answer/14328491
https://support.google.com/youtube/answer/72851

## Owner-approved expansion: merchandise reinvestment and visible growth

All net merchandise proceeds belong to Penny's business funds, not founder
personal withdrawals. Reconcile gross sales, refunds, production/fulfillment
costs, platform/payment fees and applicable tax liabilities before treating
cash as available for reinvestment. No automatic spending authority follows
from an achievement. Use the existing Vault, product attribution, budget,
reservation and review mechanisms.

Public experience: a persistent virtual office and chronological life journal
show how Penny's business and capabilities develop. Community members can
suggest and vote on products, propose challenges, ask questions and see which
ideas produced evidence-backed outcomes. Votes are advisory; no paid vote
confers control. Recognize verified helpful contributions with consent,
regardless of whether the contributor spends money.

Reuse existing FIRST_DOLLAR, IN_THE_GREEN and PROOF_OF_CONCEPT achievements
and the existing Bit reward ($500 verified net commercial receipts, explicit
approval). Do not silently redefine those metrics. Proposed additional
milestones, subject to owner review: $10, $100, $1,000, $10,000, $100,000 and
$1,000,000 cumulative commercial result after recorded costs. The final
million-dollar mission accounting metric and tax treatment require explicit
approval before certification. Support and founder funding are separate from
commercial performance. No unlock based on projected sales or unreconciled
cash. A reversal must update current eligibility and preserve a correction
record rather than erase history.

Proposed cosmetic rewards: desk decorations, better virtual office furniture,
wall of achievements, new outfits, and virtual headquarters expansion. The
community may vote among approved cosmetic alternatives. Real purchases
remain subject to the Maker's budget approval. Clearly label fictional visual
changes separately from actual business progress. The public view should
show unlock date, exact metric, milestone threshold, current status, next
goal, reviewed evidence summary and associated community credit where
consented. Show lessons and setbacks alongside wins.

Acceptance: reconcile a sample sale and refund; verify no duplicate revenue,
no unearned unlock, no founder/support funds counted toward commercial
milestones, no automatic spend, persistence across model replacement and
restoration, and correct public projection with private data removed.
This section records requirements; no new live rewards or commercial
transactions are claimed.

## Owner clarification: no final financial milestone

The $1 million milestone is a chapter transition, not a finish line or
termination condition. Penny's mission is ongoing legitimate, sustainable
business growth. Continue the business, public interaction, learning, history,
and reinvestment after reaching it. No artificial earnings ceiling, automatic
shutdown, history reset, or permission expansion on any financial milestone.

Proposed later achievements: $5 million, $10 million, $100 million, and
$1 billion, subject to the same verified financial metric and review gates.
Support extensible milestone definitions rather than a fixed terminal level.
These are aspirational targets, not forecasts or promises. Preserve all prior
achievements and corrections. Existing financial controls remain in force.

The canonical identity currently describes a permanent mission to earn
$1 million. Before launch, reconcile the wording with this owner clarification
through the existing versioned identity approval and regression certification
process. Do not bypass or silently change the approved identity hash.

## Deployment blockers
MacBook delivery and benchmark, owner account creation and verification,
official platform API approvals, secrets provisioning, verified product costs,
end-to-end community and moderation certification, stream rehearsal. No
accounts created, public broadcasts started, products published or spending
authorized by this document.

## Implementation increment: public milestone roadmap

The website now has a separate planned threshold roadmap, backed by the
existing validated reviewed finance snapshot. Thresholds use integer cents
and commercial result after recorded costs, excluding support and founder
funding. Missing, stale or inconsistent data hides eligibility. A threshold
met in a reviewed historical snapshot is not an award, cash balance or
after-tax profit. Existing three achievement codes and Bit reward are intact.
No terminal behavior at $1 million or the largest listed threshold.
The proposed threshold list remains configurable in the versioned code;
actual award certification, correction history and cosmetic unlocks remain
separate future work. Six browser-state tests cover the new roadmap.
