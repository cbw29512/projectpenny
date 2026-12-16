# Penny Originals control-plane audit — 2026-12-16

## Scope and definition of done

Audit baseline: `47b4948161267f68762e125d978eabd583fc6349` on `feature/penny-originals-foundation`. This is an audit of the private Penny Originals review, state, dispatch, learning, and deployment integration in the repository, not a claim to have audited every installed MacBookAI creative tool or benchmarked its models.

Penny remains the production worker on MacBookAI. Chris is the sole final owner reviewer; technical validation cannot approve publication. NucBox provides private SSH forwarding without a second QC agent. Preserve immutable source material, explicit revision lineage, existing credentials and port assignments, and the existing GitHub branch and deployment process. No additional dependencies or paid services are introduced.

## Findings and changes

| Priority | Finding | Remediation |
| --- | --- | --- |
| High | Concurrent owner decisions and interrupted multi-file regeneration writes could leave ambiguous state. | Cross-process package locks, durable regeneration intent, atomic JSON writes, and recovery on the existing periodic scan. |
| High | A disapproval could overstate cleanup success or expose rejected media before cleanup finishes. | Persist owner decision first; constrain cleanup to distinct generated assets; track PENDING/PARTIAL/COMPLETE with actual deletion evidence; block disapproved media. |
| High | Failed task dispatch could retry without a bound. | Three failed handoff attempts before DISPATCH_FAILED, visible on dashboard; record failure evidence; explicit owner retry with same idempotency key. |
| High | Review password inherited by worker processes; installer writes sensitive config in place. | Private atomic config replacement; strip the review token from worker subprocess environment and periodic dispatcher. Keep loopback binding and authenticated SSH forwarding. |
| Medium | Repeated SHA-256 passes over large revision files waste storage I/O. | Carry verified source hashes from technical validation into revision linkage and preparation; verify the copied video and caption bytes. |
| Medium | HTTP routing, file access, authentication and media streaming tightly coupled. | Separate repository, protocol/media and startup modules; restrict request inputs; support correct single-range, suffix-range and HEAD responses. |
| Medium | Repeated learning capture writes and dashboard reads were unnecessarily duplicative. | Skip already-recorded learning evidence; share bounded JSON reads, atomic persistence, streaming hashes and subprocess environment handling. |
| Medium | Stale documentation conflated the private implementation with the public application specification. | Clarify actual deployed scope, upgrade process and outstanding public implementation. |

## State and recovery

* Owner state: AWAITING_OWNER → APPROVED, DISAPPROVED, or CHANGES_REQUESTED; owner approval is not publication approval.
* Regeneration handoff: QUEUED → DISPATCHED or DISPATCH_FAILED. DISPATCHED means a task receipt exists, not that rendering has started. A matching validated replacement receipt moves the previous revision to finished and the new one to owner review.
* Disapproval: owner decision is durable before generated review copies are deleted. Cleanup status is recorded; pending or partial cleanup may be retried. Original creative sources remain intact.
* Learning: owner feedback, dispatch failures and submission failures are recorded as evidence, not falsely described as model retraining. Whether Penny applies each lesson must be verified in creative output.
* Progress uses measured worker reports when present; otherwise an indeterminate bar is shown. No fabricated percentages or ETA.

## Validation

- Baseline: 77 repository tests passed before changes.
- Refactored local Python 3.12 suite: 86 tests passed, including concurrent owner requests, interrupted intent recovery and cleanup, bounded dispatch failure, review-token isolation, media range/HEAD authentication and copied-byte validation.
- Real FFmpeg/FFprobe smoke: generated two distinct six-second synthetic MP4s, validated a replacement render and real contact sheet, linked the dispatched task, and confirmed the original in Finished and the replacement in Needs Your Review.
- Python compileall and both changed Bash script syntax checks passed.
- Production control-plane Python modules are at most 137 lines. No external Python dependencies added.
- Local tests are not a live MacBookAI/Hermes integration test. CI and the post-deployment smoke must still be checked.

## Deployment

Use the normal fast-forward pull and restart only the review server; the existing 60-second dispatcher will read the updated code at its next invocation. Do not rerun the installer just to upgrade, because it rotates the owner password. The changed Windows launcher can be fast-forwarded separately. Do not restart an in-flight creative worker.

After updating, refresh the dashboard and confirm the existing owner's session, active task visibility, and measured progress when the worker supplies it. Verify the next genuine replacement becomes reviewable and retains its owner feedback, technical evidence and lineage. Check log errors and learning records without printing credentials.

## Open work (not certified by this audit)

1. Verify the real MacBookAI creative worker emits measured stage/frame progress, uses prior learning evidence, submits explicit revision lineage, and captures render/validation failures. A legacy dispatched task predates newer instructions; do not assume it supports those contracts.
2. Benchmark actual creative rendering time and quality with Penny's installed local tooling. The I/O optimization is verified by hash-call tests, not a claimed render-speed improvement.
3. Test live macOS/Windows deployment, backup/restore and disaster recovery for the review queue and outside-repository learning data. The launcher is private-network-specific; improve host configuration if portability is needed. The local unit suite does not execute Windows PowerShell.
4. Keep the public business application and payments separate from this private deployment. Do not expose the review service on a public interface.
