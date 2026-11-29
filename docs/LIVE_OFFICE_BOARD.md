# Live office: Think, Talk and Business Board

Maker-approved product requirements, 2026-11-28. Local NucBox first.
Preserve the physically accepted fixed-screen layout; no manual scrolling.
Public website/streaming remains disabled until separately authorized.

## Data and state contracts

Think: timestamp, source event identity, approved display summary, phase
(research, evaluation, decision, review, lesson, setback), evidence linkage.
Summaries describe observed work or stated plans, not raw private model
reasoning. Distinguish proposed actions, completed actions and verified results.

Talk: timestamp, conversation/message identity, display-safe participant label,
direction, approved display text, delivery state. Private messages are not
automatically public. Only consented, moderated public messages and eligible
Penny replies may enter a public projection. No raw prompts, credentials,
private contact data or unreviewed sensitive content. Until connected and
authorized, show unavailable; never generate pretend community traffic.

Business Board: stable opportunity identity, title, latest reviewed experiment
state, optional linked product identity, measurement/target, disposition,
recorded direct receipts/refunds/costs/fees/result, timestamps. Four lanes:
new ideas, working on ideas, failed ideas, succeeded ideas. Existing experiment
states are authoritative. Rejected/stopped/expired are not automatically
commercial failures; measured target attainment is not commercial success.
Keep unresolved/paused/closed-unmeasured labels explicit rather than forcing
an unsupported verdict. Require reviewed evidence for terminal dispositions.
Do not create a second mutable workflow competing with the experiment store.

Use existing business_product_finance attribution and Vault journal for linked
products; reversals count once, no unallocated shared costs invented. Missing
attribution is unavailable, not zero. Direct recorded result is not fully
allocated profit. Pre-product idea costs require an explicit reviewed attribution
contract before claiming idea-level totals. Do not count support as sales.
Keep commercial outcomes separate from prototype/experiment success.

## Acceptance and implementation order

1. Read-only local board projection, lifecycle labels and test coverage.
2. Evidence-based Think journal, tied to actual work, with bounded summaries.
3. Fixed viewport: pinned character, finances and status; separate Think,
   Talk and board panels that rotate independently, newest first on new events.
   Do not reset rotation on identical polling; label stale/unavailable data.
4. Verify physical screen readability and no page scroll before deployment.
5. Talk integration only when community connection is approved. Public
   projection must be separately allowlisted and privacy-tested.

Preserve personality: witty, snarky, optimistic, grounded. No fabricated
activity, fake earnings, implicit spending or publication authority.
This is a requirements contract, not an implemented or deployed feature.

## Pinned command center requirements
Think, Talk, Scrum Board, Money and Mission must remain visible without page
navigation. Mission displays provisional progress toward USD 1,000,000 using
net commercial receipts less recorded expenses and fees; exclude community
support and founder funding. This is a recorded commercial result, not fully
reconciled profit. Negative results increase the remaining target; unknown
records remain unknown. Show actual amount, percentage and remaining amount;
clamp only the visual bar, not the accounting. Pending hardware upgrade goals
remain separate from the million-dollar mission. No website activation.

V4 compacts historical measurement and planner status into one evidence row,
keeps Think and Talk in dedicated fixed tracks, and moves the expression label
into the current objective panel. Long Think commentary rotates within its own
viewport. The browser must not reset that viewport on identical polls.
Physical screen fit remains a required acceptance test. Talk remains an honest
disabled placeholder until approved conversations are available.

Think is the largest text track in the character column. Active/queued work
polls every second after the preceding response, idle every two seconds,
and failed reads retry after five seconds. This is snapshot freshness, not
streaming private reasoning or live model tokens. Recorded decision summaries
remain necessary; no synthetic intermediate updates. Physical fit and load
must be checked on the NucBox.

Migration 077 projects the latest 24 recorded planner, candidate-review,
experiment and internal business completion events into Think. It reuses
persistent records and excludes raw prompts, reviewer identities, private
messages and evidence bodies. The current commentary remains symbolic;
this journal is observed event metadata, not model-generated reasoning.
The original records remain stored beyond the bounded display window.

## Performance ranking
Each distinct reviewed measured experiment meeting its target awards +1 to its
stable business family. Failed/unmeasured work awards no point. A new trial
must be explicitly linked to its original business before review or start.
Rank by cumulative wins, then recent win, then newest creation and stable ID.
Retain misses and history; no deletion or automatic spending. A target win is
not a sale or proof of profit. Ranking is advisory, not a scheduler permission.

Migration 079 projects the top 32 business families by cumulative successful
experiments into a pinned ranked list. The existing recent activity history
remains in Think; the lower work panel prioritizes rankings over the redundant
activity feed. The highest ranks stay visible, without automatic rotation of
the top performers. Ranking is not a profit statement or execution authority.
