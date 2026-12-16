# Penny Originals — research and quality gates (v1)

## Production objective
Produce original, compelling vertical entertainment videos for Pennys Originals. Quality outranks cadence. Only the human owner may authorize public publication. No automatic release or quota-driven approval.

## Verified local capabilities and constraints (Dec 15, 2026)
- MacBookAI: Hermes gateway, ComfyUI and CartoonStudio collector running.
- Existing garden-motion-story-01: 1080x1920, 12.125s, three scenes, video/audio/subtitle streams, technical decode pass; perceptual review not run.
- Deployed truth-day renderer: 1920x1080, 12 FPS, 8–15 minutes, limited actions/locations. **Do not use this as the Shorts renderer.**
- Earlier owner short-video assembler supports 9:16 but reports motion=image_pan_zoom. Treat as a fallback, not proof of premium character animation.
- LTX candidate assets exist; assess quality and stability against actual source files before selection.

## Research protocol
For each candidate technique/model, record: official documentation/repository and revision; supported hardware and memory; license and commercial terms; model weights provenance; reference/identity conditioning; native output size/FPS/clip duration; measured generation time on M1 Max; artifacts; failure modes; date verified.
1. Start with primary documentation and reproducible repository examples.
2. Compare 2–3 locally runnable options on the **same** original 3-shot story and character reference.
3. Keep prompts, seeds, versions, machine metrics, outputs, and logs.
4. Evaluate identity, anatomy, temporal coherence, composition, motion, scene continuity, lip sync, and visual artifacts separately.
5. Never infer model suitability from leaderboard scores alone. If commercial rights or required hardware are uncertain, mark BLOCKED.
6. Record factual findings with URLs and verification dates. Separate hypotheses from measured results.

## Production acceptance gates
- STORY: original hook, clear stakes, meaningful progression, earned payoff, no unsupported factual claims.
- VISUAL: character identity and design consistent across shots; no unexplained morphs, flicker, deformities, or unwanted text.
- AUDIO: intelligible speech, correct pronunciation, natural timing, appropriate music/SFX levels, no clipping.
- EDIT: intentional pacing, transitions, legible captions, story and sound aligned.
- TECHNICAL: valid vertical MP4, full decode, correct duration, audio stream, caption evidence, media checksums.
- RIGHTS: commercially usable assets, voices, fonts, music and models documented.
- OWNER: user personally reviews final preview. No automatic acceptance or publication.

A failed gate creates a revision task with evidence; it does not trigger an indefinite blind rerender loop. Stop and escalate if repeated attempts cannot improve the identified defect.

## Workflow state and audit data
Job states: RESEARCHED -> SCRIPTED -> STORYBOARDED -> ASSETS_READY -> RENDERED -> TECHNICALLY_VALIDATED -> OWNER_REVIEW -> OWNER_ACCEPTED -> PRIVATE_UPLOADED -> OWNER_PUBLISHED (manual only).
Record: job_id, original premise, script_revision, storyboard_revision, model/revision, seed, shot IDs, asset hashes, render duration, issue list, technical checks, owner decision, upload ID/channel/privacy, source licenses.
Never mark technical validation as creative approval. Private upload may be prepared only for the verified Penny Originals channel, with owner-controlled review.

## Next experiments
1. Inspect existing LTX candidate MP4s and logs; compare quality to current garden preview.
2. Inspect local render scripts and identify actual model/conditioning inputs before editing.
3. Render a small **original** 3-shot benchmark using consistent character reference, same story and fixed prompts across candidates.
4. Review output and select a production engine based on evidence, not speed alone.
5. Integrate chosen renderer with existing Penny job system, retaining source assets and reversible changes.
