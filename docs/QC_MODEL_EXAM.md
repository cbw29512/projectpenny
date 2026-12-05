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
