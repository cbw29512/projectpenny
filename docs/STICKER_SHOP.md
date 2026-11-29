# Penny's Sticker Shop — first revenue MVP

Maker direction (2026-11-29): focus the first public business on original digital
stickers, with community influence over the design and a shop Penny can operate
within approved boundaries. Retain NucBox-first security and local certification;
no authorization to publish a specific asset, activate live payments or spend.

## State and ownership

Reuse workshop sticker artifacts, exact reviewed previews, member feedback,
feedback moderation, revisions, branding, product catalog and financial vault.
The proposed commercial edition must bind the immutable source and approved
brand, individual PNG/SVG and ZIP manifest, approved preview/listing, exact
price/currency, seller identity, release review and withdrawal state. A separate
order record must bind the payment provider's verified paid order to the exact
edition, amount, fees, refunds and scoped delivery. Orders and votes are
distinct; a vote is not a purchase, and model-generated metrics are not evidence.

## Smallest useful release

1. Prepare one original, visually distinctive sticker collection and review
   exact safe excerpts. The operator can now use
   `python -m penny.runtime.sticker_showroom_cli --config PRIVATE_OPERATOR_CONFIG --help`
   to approve a bounded text preview, inspect it, read the private feedback
   summary or withdraw it. The actual image is not disclosed by this CLI.
2. Connect authenticated version-bound feedback through the existing outbound
   bridge; enforce shared quotas, consent, withdrawal and moderation. Rehearse
   with real invited testers only after review. No arbitrary user prompts.
3. Produce one branded downloadable pack with individual transparent PNGs,
   SVGs, a preview and a deterministic manifest; independently verify the files.
4. Show approved previews and listings in a single Shop section of Penny's
   existing website. Distinguish voting from buying. No fake ratings, sales,
   checkout availability or public source assets.
5. Prefer existing hosted checkout plus verified webhook and scoped delivery
   rather than a custom payment processor. Provider, final prices, licensing,
   tax/refund terms and seller identity require Maker review. No secrets on
   the model or browser; no payment authority from feedback.
6. Track actual net receipts, fees, refunds and costs in the existing vault;
   let Penny propose changes based on real outcomes.

Acceptance: one real collection proceeds from exact review to verified
community feedback, a revised version, commercial authorization, tested
payment/delivery and the first reconciled sale. Do not claim these gates
passed merely because private artifacts or CI tests exist.

## Maker-approved shop manager direction

Penny must monitor and modify her own shop through narrow typed APIs, not
unrestricted credentials or browser automation. Routine merchandising includes
copy, featuring and display order; pricing/discounts require a configured
profit floor, price limits and a verified checkout mapping before activation.
Penny may develop new private products; public release, equipment purchases,
refund authority and payment account changes remain independently controlled.

Implemented candidate: `penny.runtime.shop_observation_cli` produces a bounded
local view of verified sticker artifacts, private listing drafts and reviewed
feedback aggregates. No customer identities, raw comments, or artwork bytes.
Traffic, orders and sticker revenue remain unavailable until evidence adapters
exist; do not substitute the global vault or fabricate zero sales.
Migration 091 and `sticker_listing.save_draft` store append-only versions of
private titles, descriptions, featured flags and display order, bound to exact
artifact digest, expected version and request key. Trusted operator confirmation
is currently required; no model access, public listing mutation or pricing
mutation is authorized by this implementation. Next: scoped observation and
edit executor with a revocable permit, per-edit audit and replay/race tests;
connect to an approved shop projection only after local certification.

## Model-authored private merchandising rehearsal (092)

A collection-specific Maker permit (maximum 24 hours) is bound to a fresh
nonce, reviewer and expiry. A trusted local controller requests one model
edit via the existing fenced inference queue, using the exact verified
sticker specification, listing version and reviewed aggregate feedback only.
At most one request per collection per rolling hour, three globally per day;
no overlapping queued/running work. The application adapter accepts only a
successful internal task's exact JSON outcome, rechecks the original permit,
identity, pause/rest/inference gates, artifact digest and listing version,
and records immutable application lineage in the same transaction as the edit.
Revocation/rearm never revives an unapplied old decision. A replay is not an
additional edit. No pricing, public listing or financial changes.

Local rehearsal CLI: `python -m penny.runtime.shop_edit_cli --config
PRIVATE_OPERATOR_CONFIG --help`. Explicit confirmation is required for arm,
request, apply and revoke. This is **not** a restricted unattended runtime;
never install it as a timer with operator credentials. Next gate: actual CI
and protected-clone rehearsal, then separate least-privilege planner/executor
and completion coordination. Live data, checkout and public shop remain off.
