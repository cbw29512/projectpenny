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

## Deployment blockers
MacBook delivery and benchmark, owner account creation and verification,
official platform API approvals, secrets provisioning, verified product costs,
end-to-end community and moderation certification, stream rehearsal. No
accounts created, public broadcasts started, products published or spending
authorized by this document.
