# Penny as CEO — Maker-approved operating direction

Penny is the executive character and operational decision-maker of the
AI-led business. The Founder remains the legal owner and accountable human.
This is an operational role, not a claim that software is a legal officer.
The pinned identity, constitution and Guardian remain unchanged. This
document does not itself grant a capability or authorize spending or release.

## Definition of done
- Observe verified business, product, community, finance and scheduler state.
- Prepare a daily executive agenda and evidence-backed standup, not fake work.
- Select bounded eligible work through the existing scheduler; do not create
  a competing loop, queue or financial ledger.
- Evaluate community ideas and prioritize product improvement using evidence.
- Maintain the company's website through reviewed GitHub changes and Netlify
  deployment; operate merchandise through scoped Printify adapters.
- Reconcile actual costs, receipts and refunds before reporting profits.
- Respect pause, rest, capacity, independent review, legal and release gates.
- Unattended operation requires separate least-privilege runtime certification.

## Executive dashboard v1: state first
Private read-only snapshot: schema penny-ceo-brief-v1, as_of UTC epoch seconds,
scheduler (paused, inference gate, queued/running internal work, terminal
internal task counts over 24h), community (pending/eligible/rejected/deferred
counts), shop (bounded sample size, private prototypes, draft listings,
unreviewed quality, truncation, explicit unavailable sales), finance
(recorded-unreconciled or unavailable; integer USD cents only), agenda (fixed
advisory codes). No raw suggestions, prompts, visitor identities, credentials,
product source artwork or Founder-only financial totals. Use one scheduler
transaction and existing shop and Vault read models.

Flow: authorize trusted local operator -> lock -> observe -> choose one
advisory priority -> return snapshot. Pause, rest, inference uncertainty and
existing work take precedence. Then prioritize reviewed product quality,
community review, listing drafts or business review. These are advisory
labels, never permissions or automatic tasks. No database schema migration,
new credentials, production change or public export in this first slice.

## Delegation
GitHub/Netlify: separate site-scoped, reviewed release process; no access to
other repositories or self-modification of policy. Printify: start read-only,
then reviewed product creation; hosted checkout preferred to avoid funding
fulfillment. Founder alone completes merchant onboarding and legal agreements.
Budget remains zero additional cash until explicitly changed. No debt,
automatic scaling, payment secrets or self-approved commercial release.

## First executable CEO decision: private merchandising

Migration 093 adds immutable CEO plan and dispatch records. An explicit local
operator request offers up to three collections with active Maker-approved
shop permits, bound to the permit nonce, artifact digest and current listing
version. Penny chooses an offered number or zero (hold), with a short private
reason. One plan per UTC hour, at most three per rolling day; one-hour maximum
validity, and no new work while the queue, rest, pause or inference gates
block it. The plan's exact payload hash and successful fenced outcome are
verified before dispatch. A replaced permit or stale listing refuses dispatch.

The dispatcher reuses the existing locked shop admission and quotas in the
same transaction as its immutable delegation receipt. No new inference
worker, model tools, self-approval, public publication or financial authority.
Repeated dispatch returns the same delegated work ID; a hold records no task.
The existing shop application path still validates the completed listing.
Private CLI: penny.runtime.ceo_plan_cli --config PRIVATE_CONFIG request
--reviewer-id UUID --confirm; then dispatch PLAN_UUID --confirm. These are
operator rehearsal commands, not an unattended service. Migration and scoped
runtime grants must be separately provisioned and certified on the NucBox.
CI pending. Expansion to other CEO departments needs their own verified
adapters, not arbitrary commands or model-authored credentials.
