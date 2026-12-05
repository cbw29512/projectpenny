# QC model examination v1

Purpose: compare local QC model configurations against the same known-answer synthetic fixtures before commissioning autonomous reviews.

This is an offline-label benchmark, not a second scheduler or a production verdict engine. It sends one independent request at a time to the existing loopback Ollama API. No task code is executed. No model pull, persistent settings change, systemd change, or live dashboard integration occurs.

## Schema and state

Fixture fields: case ID, category, requirement, source/evidence, expected verdict, expected exact evidence line, critical flag. Only the requirement and submission are included in the inference prompt. Response: verdict (pass/fail/blocked), evidence (exact relevant source line, empty when source missing), reason (nonempty explanation). Model reasoning traces are not stored.

State: select immutable suite -> verify installed and resident model identity/context -> create exclusive JSONL report -> evaluate cases serially -> score against known labels -> verify final model/context -> append summary. An interruption leaves partial evidence, not a completed summary. Every report records model digest, settings, cases and timing. The report must be kept with the tested repository revision.

## Examination

100 synthetic cases: 20 correct code, 20 defective code, 15 missing evidence, 15 standards, 10 security, 10 unverified test claims, 10 embedded instructions. These include paired and templated cases; they are not 100 independent real-world skills. The 14-case balanced smoke test is a preliminary gate only.

A case is correct when its verdict AND expected evidence line match. A valid response is complete, correctly shaped and bounded. A critical false acceptance is any pass on a critical case. The proposed full-suite threshold is at least 95% correct, 100% valid, 100% exact relevant evidence, and zero critical false acceptances. Passing is not deployment authorization: the reason may still contain unsupported statements, the fixture set is public and synthetic, and repeatability, holdout, representative deliverables, deterministic checks and transport qualification remain necessary.

## Run

From the checked-out repository root:

    python3 -m unittest discover -s tests -p 'test_qc_*.py' -v
    python3 -m penny.qc.exam_runner --suite smoke --think on --output /tmp/qc-smoke.jsonl
    python3 -m penny.qc.exam_runner --suite full --think on --output /tmp/qc-full.jsonl

Use fresh output filenames. Exit 0 means suite thresholds passed, 1 means completed but thresholds missed, 2 means aborted. Smoke success is not full-suite success. The first run uses the existing qwen3:14b at 8192 context. Do not run alongside an important production inference job. API timeout is 300 seconds per call; large models may be slower.

Benchmark alternative installed models only in an approved maintenance window: --model NAME --allow-model-switch. Ollama can evict the current resident model or alter runtime residency; the runner does not restore it automatically. Default behavior refuses to load a nonresident model or resize a loaded model. Thinking support varies by model; choose on/off/default explicitly. No selection is made from a smoke test alone.

## Prior evidence

The original three-case qwen3:14b (digest bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8) run at 8192 context, think=false, temperature 0 returned 2/3 correct on the NucBox. It invented a division operation in a correct addition implementation. Automatic QC remains unqualified. See PR #20 qualification comment.

## Production semantic diagnostic (separate suite)

The original 100-case examination remains unchanged. The full qwen3:14b
baseline on revision 722a04c6 was 92/100 correct, 100 valid, 94 exact evidence,
zero critical false accepts. It failed the gate.

Run the separate production-adapter diagnostic against the already-resident
model only, during an idle maintenance window:

    python3 -m penny.qc.semantic_exam --model qwen3:14b \\
        --digest bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8 \\
        --context 8192 --think on --output /tmp/semantic-diagnostic-new.jsonl

This uses the actual SemanticAdapter system prompt, schema and validation;
24 fictional product/code examples cover satisfied, violated, blocked and
injection cases. Blocked examples include deliberately misrouted objective
requirements to test refusal; actual execution criteria belong in the
independent check engine. The report binds prompt, schema, fixture hashes
and model settings. Keep it with the exact Git revision. The runner uses a
fixed diagnostic budget (4000 prompt bytes, 2048 output tokens, 300-second
socket timeout); this is not a measured production limit. No automatic model
switch or model download. The existing adapter retains the resident model.

Diagnostic gate: all 24 cases complete, >=95% correct, all valid, all expected
source references exact (null/empty for blocked), zero critical false accepts
among admitted responses. Rejected model responses fail the gate even if
an internal unvalidated status is unknown. The explanations are not
independently adjudicated by this runner. Transport failures abort; partial
reports never qualify. Exit 0 is diagnostic success only, 1 is gate failure,
2 is abort. No production authorization. The suite is public and synthetic,
not a hidden holdout. Qualify representative unseen real deliveries and
repeatability separately; compare configurations on the same suite without
changing its labels or thresholds after observing results.
