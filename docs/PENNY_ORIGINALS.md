# Penny Originals — production integration contract v1

## Objective
Build a research-led original Shorts studio using the existing MacBook Penny pipeline. Do not replace working renderers or the general Penny constitution.

## Verified channel
- YouTube channel: Pennys Originals (@pennysoriginal)
- Channel ID: UCBsWJscuqxZDuTm4QB8582w
- vidIQ channel connection verified 2026-12-15.
- Do not upload to RogueAI, Stop Scams Academy, or Ember & Stone.
- vidIQ connectivity inside ChatGPT does **not** establish OAuth availability on the MacBook. Verify local credential access separately.

## Definition of Done
1. Gather 100 unique, dated, attributed recent Shorts with observed performance and evidence.
2. Filter ads, reuploads, low-engagement anomalies, unsuitable rights and unrelated formats.
3. Compare and rank 10 repeatable formats; record missing fields as null.
4. Produce 3 original 9:16 pilots with story arc, hook, payoff, captions and audible narration.
5. Validate technical output and rights; private-upload to the verified channel exactly once.
6. User is sole final QC; publication is manual and never delegated to Penny.

## Schema
ResearchCandidate: video_id, channel_id, title, published_at?, observed_at, views?, subscribers?, engagement_rate?, views_per_hour?, breakout_score?, format_tags[], hook?, structure?, payoff?, source, suitability, exclusion_reason?.
ProductionJob: job_id, candidate_ids[], concept, original_script, storyboard[], assets[], provenance[], state, outputs[], checks[], upload_attempts, youtube_video_id?, privacy_status, owner_approved_at?.

## State machine
DISCOVERED -> FILTERED -> ANALYZED -> SELECTED -> SCRIPTED -> STORYBOARDED -> RENDERED -> VALIDATED -> PRIVATE_UPLOADED -> OWNER_REVIEW -> OWNER_PUBLISHED (manual).
Failures: BLOCKED, RETRY_PENDING, FAILED. External uploads require an idempotency key and reconciliation.

## Non-negotiable upload gate
- Require exact channel ID UCBsWJscuqxZDuTm4QB8582w.
- Require privacyStatus=private. Reject public and unlisted.
- Require media decode, dimensions, sound, caption and provenance checks.
- Never silently switch channels or privacy status.
- Never log OAuth tokens; store credentials outside Git.
- Owner alone changes privacy to public.

## Research baseline (2026-12-15)
- vidIQ outliers search: requested 100 English Shorts from past three months; returned 94 breakout results.
- vidIQ trending Shorts: returned 50 recent high-velocity results.
- These sets can overlap. Unique count not yet reconciled; no claim that 100 qualified candidates have been analyzed.
- Example candidates for manual scene-level review:
  - Animated moral narrative: https://www.youtube.com/watch?v=vS8BYQWDlJM (42,033,258 observed views)
  - Visual puzzle loop: https://www.youtube.com/watch?v=jV-fTHgKU6Y (8,861,396 observed views)
  - Animal explainer: https://www.youtube.com/watch?v=ODyUFkzCE9M (2,549,924 observed views)
- Public performance signals are not access to competitors' retention analytics. Do not confuse a high view count with a validated reproducible format.

## Implementation checklist
- Inspect deployed MacBook files and existing video generator before code changes.
- Research collector: source adapters, normalized records, dedupe, evidence timestamp.
- Scoring: relative breakout, engagement, velocity, feasibility, originality risk.
- Production: reuse current LTX/ffmpeg/narration/captions workflow.
- Upload: channel verification, private-only API policy, idempotency, failure logging.
- Tests: wrong-channel block, public/unlisted block, missing-audio block, duplicate retry, missing research fields.
- Each Python module <=150 lines; try/except and meaningful logging at I/O boundaries.
