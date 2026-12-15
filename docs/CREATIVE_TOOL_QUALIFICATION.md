# Creative production tool qualification

Scope: MacBookAI only. Owner-led contract is authoritative. Chris is the sole
human QC. Penny's technical checks and draft choices never constitute approval.
No new spend, service restart, model unloading, unattended package installation,
cloud fallback, or external publication. Do not interrupt the model examinations.

## Reuse first

Existing visual-story compiler, local ComfyUI client, SDXL print graph, print
candidate verifier, interior exporter, Poppler inspector, reference graphs,
MLX shot renderers, narration/caption and episode assembly scripts are the
baseline. Do not replace these just because another GitHub project exists.

## Research register (2026-12-14)

| Candidate / evidence | Use | Decision |
| --- | --- | --- |
| https://github.com/NousResearch/hermes-agent/blob/main/optional-skills/creative/comfyui/SKILL.md | Official Hermes ComfyUI skill | Inspect against installed Hermes version; stage locally before enabling; reuse existing local ComfyUI transport. No cloud jobs. |
| https://github.com/Comfy-Org/docs/blob/main/development/comfyui-server/comms_routes.mdx | Documented API | Read-only inventory via system_stats, object_info, queue; no POST until admission. |
| https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0 | Existing still image baseline | Use installed exact digest, retain model terms. |
| https://huggingface.co/black-forest-labs/FLUX.2-klein-4B | Reference/edit candidate | 4B Apache-2.0 per model card; 9B non-commercial, not eligible for commercial pipeline without separate rights. Verify exact variant and all dependencies. |
| https://github.com/drawthingsai/draw-things-community | Alternate native still image runtime | Compare isolated CLI/API only if baseline insufficient. Review GPL obligations before code reuse. |
| https://github.com/dgrauet/ltx-2-mlx | Local video candidate | Compare against existing working LTX path, same still, prompt, clip length, peak memory, quality. M1 Max results not established here. |
| https://github.com/tanis2000/comfyui-ltx2-mlx | MLX ComfyUI integration | Candidate only; inspect dependencies, version and code before installation. |
| https://github.com/McMuff86/ComicMaster | Comic orchestration reference | Compare reference sheets, layout and lettering against existing implementation. No unreviewed code import. |
| https://github.com/HarisUmer/artikon-comic-genai | Reference-conditioning architecture | Evaluate existing character graphs before adding new tools. |
| https://github.com/ml-explore/mlx-lm | LLM inference alternative | Benchmark only after current exams; no migration on external performance claims. |
| https://www.reddit.com/r/StableDiffusion/comments/1uhp0jw/looking_for_tools_for_comic_creation/ | Community reference-based comic workflows | Hypothesis: reference poses plus deterministic editing can improve panel continuity. |
| https://www.reddit.com/r/MacLocalLLM/comments/1xoyauk/m5_pro_local_video_generation_experience/ | Community hardware experience | One M1 Max 64 GB user reports 10–15 minutes for five seconds of 468p at eight steps; unverified on Penny. Start with short drafts. |

Research claims are leads, not installed or qualified capabilities. Before any
candidate installation, record exact revision, model license, source hashes,
dependency changes, rollback plan, actual disk/memory requirements and owner
authorization where required. Benchmark one change at a time on this MacBook.
Do not treat newer M5 performance as evidence of M1 performance.

## Owner-led print draft workflow

Use the existing compiler, renderer and verifier. Commands below are repository
module invocations, not authorization to run GPU work during exams.

1. Validate project and compile via scripts.visual_story_compile.
2. Generate candidates via scripts.generate_print_artwork.
3. Run scripts.verify_print_candidates and retain the returned exact integrity record.
4. Penny views candidate PNGs and records explicit draft choices, one per asset.
   The choice schema is penny.print-draft-choices/v1 with job_sha256,
   report_sha256 and choices (array of asset, sha256 records).
5. Run:
   python -m scripts.select_print_draft JOBS KIND ARTWORK CHOICES NEW_SELECTION
6. Reuse scripts.export_story_interior and scripts.inspect_story_interior.
   If actual resolution is insufficient, qualify existing enhancement path;
   don't claim that increasing metadata or pixels creates native detail.
7. Deliver candidate PDF, source artwork, provenance and technical evidence
   to Chris. Cover, actual artistic quality, readable lettering, print-ready
   status and character continuity still require the applicable assignment gates.

The selection adapter re-verifies all original candidates, rejects stale,
incomplete or cross-asset choices, preserves layout order and refuses to
overwrite an existing selection. It never sets owner approval. No independent
AI review is required for this draft route. Legacy review code is preserved
but must not be reactivated.

## Lean print draft entrypoint

Once the current examination is finished and the MacBook is idle, use the
existing Python environments and the same compiled job. For a first draft:

```bash
python -m scripts.run_print_draft prepare JOBS coloring_book sd_xl_base_1.0.safetensors ARTWORK
```

This submits one candidate per asset instead of two, keeps the original seed
sequence, verifies the actual image bytes and returns the integrity record.
Run with `--variants 2` only when comparison is needed. Legacy two-candidate
reports remain valid. An existing complete exact candidate set is reused;
partial or mismatched directories are refused rather than blindly re-rendered.
The render stage uses the shared MacBook worker slot and initial idle/memory
checks. No model is unloaded; no active exam is interrupted.

Penny inspects candidate images, then records explicit draft choices using
the choice schema above. Export without any new inference:

```bash
python -m scripts.run_print_draft finish JOBS coloring_book ARTWORK CHOICES NEW_DRAFT
```

Use the existing book-engine environment for finish (Pillow and ReportLab).
The optional `--binary-dir /absolute/poppler/bin` enables the existing PDF
inspection. If Poppler is unavailable, the result is a draft with independent
inspection marked not_run, never a print-ready product. The delivery record
binds the PDF hash, pages and resolution results. Separate output directories
preserve previous drafts. Do not set owner approval from a technical check.

The lean first pass cuts planned SDXL candidate submissions from 2N to N.
Actual time savings and quality must be measured on the MacBook. This route
does not yet automate visual candidate judgment, partial-render recovery,
cover generation or Hermes task dispatch.

## Selective illustration correction

If Penny rejects a first-pass candidate, create a new artwork revision and
render only that asset's alternate, using the exact verified report hash:

```bash
python -m scripts.repair_print_draft JOBS coloring_book ARTWORK NEW_ARTWORK \
    --asset ASSET_ID --source-sha256 REPORT_SHA256
```

Repeat the asset flag for multiple rejected pages. The command preserves
every prior candidate, validates the source hash, schedules only unused
alternate slots in compiler order, and verifies the resulting mixed candidate
set. Select again using the new report hash, then export a new draft. Original
PDFs and source artwork are unchanged. This is an alternate SDXL seed, not
a prompt edit or a character-consistency correction. Each asset currently
has one additional slot; an exhausted slot or interrupted run requires
explicit reconciliation, not another automatic render. No new model or
dependency is required.

## Penny's visual draft choices

After the current model comparison completes and in an idle maintenance
window, the provisional Gemma primary can make its own draft choices using
the existing vision-capable Ollama model and exact installed model digest:

```bash
python -m scripts.review_print_draft JOBS coloring_book ARTWORK NEW_REVIEW \
    --model-digest INSTALLED_GEMMA_DIGEST
```

This sends the actual hash-verified candidate image bytes, scene instructions
and character description to Gemma. It uses one local vision batch, an
8192-token context and a 1024-token response budget. The runner retains the
model for intermediate requests and requests release after the final request.
No extra model, agent, cloud service or Python environment is needed.
The local metadata preflight uses the existing loopback transport, falling back
to the documented read-only model details endpoint if the tags response omits
vision capabilities. No model pull or deletion route is enabled.

A complete set of valid selections produces choices.json for the existing
finish stage. Rejected single candidates produce repair_assets in result.json
for the selective repair command. A rejected two-candidate set or uncertain
visual observation produces blocked_assets; it never silently picks an image.
Raw responses, candidate hashes and elapsed/memory observations are retained.
After a repair, run selection on the new report revision. Pass the completed
parent review with `--prior-review` to reuse exact unchanged selected images.

These are producer draft choices, not a second QC agent or owner approval.
Comparisons are limited to the supplied candidates and character descriptions;
cross-page visual continuity is not yet independently established. The live
Gemma vision call still requires MacBook qualification. Offline test doubles
do not prove actual image understanding, context sufficiency or throughput.

## Combined print production command

The owner-side entrypoint now connects the existing stage implementations:

```bash
python -m scripts.produce_print_draft JOBS coloring_book CHECKPOINT NEW_OUTPUT \
    --model-digest INSTALLED_GEMMA_DIGEST
```

Use the existing book-engine Python environment containing Pillow and
ReportLab. For independent PDF inspection, pass the existing Poppler binary
directory with `--binary-dir`; absence of this option leaves inspection
explicitly unrun. Use an idle MacBook after the current examination.
No extra environment, service, scheduler or model is installed.

The command validates the compiled job, checks existing tools and installed
model identity, generates one candidate per illustration, performs local
Gemma draft selection, renders only requested alternates, and exports a
candidate interior PDF if every illustration has a valid choice. The second
review reuses exact unchanged selected-image decisions from the completed
parent report, with matching job, model digest, instructions, and raw
response. Only changed or previously rejected groups receive new inference.
An uncertain image or exhausted alternate slot blocks export rather than
silently choosing it. The output preserves stage artifacts and a result
record: `awaiting_owner` for a produced draft, or `blocked` with asset IDs.
Exceptions preserve evidence and exit nonzero; no automatic resubmission.

The command is not yet a native Hermes task integration: its stages acquire
the existing worker slot individually and must run outside an already-held
native worker slot. Another workload may defer a later stage. Interrupted
runs require reconciliation using the explicit stage commands; the combined
command never overwrites an existing output. Cover generation, effective
300 DPI, live vision/render qualification and subjective owner acceptance
remain separate gates.

## Learning from completed print assignments

Production results retain first-pass selections, rework, timing and tool
identity in their existing private run directory. New assignments include
a learning scope (format, layout fingerprint, checkpoint, model digest and
publishing-tool versions). Keep these records private.

After inspecting the exact delivered PDF, the owner can enter local feedback:

```bash
python -m scripts.print_feedback PREVIOUS_RUN \
    --pdf-sha256 PDF_SHA256 --decision changes_requested \
    --note "Use larger open coloring regions."
```

Use accepted instead of changes_requested when appropriate. The command
binds the feedback to the exact PDF and production result hashes, using
existing private-record storage in the run directory. It refuses duplicate
or stale entries. This is owner-entered learning evidence, not authenticated
Hermes approval; the native authority boundary remains to be deployed.
Feedback never changes print_ready or publication authorization.

For a new comparable assignment, pass the relevant existing run paths:

```bash
python -m scripts.produce_print_draft JOBS coloring_book CHECKPOINT NEW_OUTPUT \
    --model-digest GEMMA_DIGEST --learn-from PREVIOUS_RUN
```

Repeat the flag for up to four runs. Retrieval is explicit and bounded to
4000 UTF-8 bytes; mismatched scopes, same-job records and changed PDFs are
refused. The prior outcomes enter Gemma's visual review as historical data,
not replacement assignment criteria. Both review passes use the same context;
a different history invalidates reuse of prior visual selections. Missing
owner feedback remains unknown. No model weight updates, automatic approval,
global filesystem scan or new database is needed.

The standalone compiled-job route preserves its job. The brief-driven route
below now retrieves history before generating a plan. Native Hermes dispatch,
owner authentication and lessons for video are separate integration work.
Actual learning improvement requires comparable future productions and
human-reviewed outcomes. No live inference or production success is implied
by the offline tests.

## Brief-to-product assignment with automatic learning

Use the existing owner-controlled private production workspace (mode 0700,
canonical absolute path). No new service or archive. Each unique brief ID
gets an isolated assignment directory. The sample brief is
examples/visual_story/garden-print-brief.json; it requests an original
three-page coloring interior. The first pilot supports one to six pages,
at most twelve illustrations and exactly one requested print format.

```bash
python -m scripts.run_print_assignment BRIEF_JSON PRIVATE_WORKSPACE CHECKPOINT \
    --model-digest INSTALLED_GEMMA_DIGEST
```

Use the existing book-engine environment and an idle MacBook, after model
examinations. Optional --binary-dir enables existing Poppler inspection.
The command validates the owner brief, retrieves up to four recent compatible
completed runs from immediate workspace children (or their production
subdirectory), generates a new project with Gemma, verifies its exact scope,
compiles real jobs and invokes the existing print production workflow. The
same prior outcomes are pinned for planning and visual selection; changed
history or mismatched scope stops production. The search examines at most
256 immediate entries, skips unrelated/partial runs and never follows
directory symlinks. Notes are bounded to 4000 UTF-8 bytes collectively; only
whole notes are retained. No benchmark prompts or fixtures are changed.

A finished draft is under ASSIGNMENT_ID/production/draft/export/interior.pdf.
Enter owner feedback using scripts.print_feedback on
ASSIGNMENT_ID/production; subsequent comparable assignments discover it
automatically. The current implementation does not derive a reusable method
from a planning failure or interrupted run, and does not authenticate
human feedback against the native Hermes worker. Owner-entered feedback
is learning evidence only. Cross-page visual continuity, covers,
print-ready DPI, video and native Hermes dispatch remain separate gates.
The local planning and production commands must not be called while the
same native worker slot is already held. No live MacBook result is inferred
from offline tests.

## Acceptance ladder

First complete a small owner-approved coloring book, then a comic with
recurring characters, then a short video with narration and captions.
For every run retain source brief, tool/model versions and digest, stage
outputs, timings, measured memory if available, failures, exact artifact
hashes and owner feedback. A synthetic print qualification already exists;
the missing test is real production artwork and human review.

State: planned -> candidate generated -> technical checks -> awaiting_owner.
Only Chris may approve the finished product. Current GitHub changes are not
a live MacBook deployment.
