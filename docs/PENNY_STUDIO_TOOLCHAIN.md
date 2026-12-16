# Penny production studio — reuse before rebuilding (2026-12-16)

This extends [the existing quality contract](PENNY_ORIGINALS_QUALITY_RESEARCH.md); it does not replace the renderer, authorize purchases, alter the private/public separation, or create another AI. MacBookAI is the creative worker; Chris is the final reviewer. The NucBox/Pockets conversational system remains separate.

## Definition of done

Penny can take a written brief to a complete, technically validated, editable deliverable with source assets, a reproducible tool/model/workflow record, documented asset rights, evidence of applied lessons, and an owner-review candidate. Each selected engine must demonstrate actual running capability, a representative output, and acceptable resource use on MacBookAI before being called production-ready. The human determines creative quality and approves publication. The goal is reliable production, not maximum numbers of installed tools.

## Reuse decision matrix

| Stage | First choice | Status on MacBookAI | Integration decision |
| --- | --- | --- | --- |
| Planning, scheduling, job memory | Hermes + current Penny profile, Kanban, learning contract | Previously deployed | Reuse; no replacement orchestration service or extra QC model. |
| Illustrations, concept art, character reference sheets | Existing ComfyUI + SDXL | Previously MPS-tested; live revision/weights unknown | Recover saved working graphs and seeds; use the native graph API. Test reference-image conditioning with already-installed compatible nodes before adding plugins. |
| Short image-to-video shots | Existing LTX outputs / ComfyUI workflows | Prior research found candidates; exact versions and runtime unknown | Inspect the actual artifacts and pinned graphs first. Older LTX-Video documents MPS testing. Do not blindly install or switch to newer models. |
| Recurring characters, scenes, camera animation | Blender with a genuinely original reusable rig | Candidate; installed status unknown | Compare a scripted/rigged animation with generated shots. Blender has background frame rendering and Metal support; benchmark on M1 Max. No custom skeletal animation or rendering engine. |
| Voice/narration, transcription | Kokoro, whisper.cpp | Candidates for MacBookAI; do not assume NucBox services are Penny resources | Check actual local installations, voices, rights and quality. Whisper.cpp supports Apple Silicon acceleration. Use the already-authorized local tool when viable; no speculative download. |
| Audio mixing, subtitles, encoding, contact sheets, media verification | FFmpeg / FFprobe | Previously validated and already used by review preparation | Reuse built-in filtering, concatenation, loudness analysis, probing and progress. No custom codec/encoder. |
| Comic/coloring-book/print output | Current publishing environment: Pillow, ReportLab, pypdf, fonttools; DOCX/EPUB libraries as applicable | Previously verified on Dec 14; live versions unknown | Build from reusable templates and original artwork. Use installed libraries for PDF/page generation and inspection. |
| Human approval, regeneration, progress | Current Penny Review + durable learning records | Deployed feature branch | Preserve contract. Technical success is not owner approval. |

## Research evidence and limits

These are primary sources, checked 2026-12-16. A feature described upstream is not proof the installed revision supports it.

- [ComfyUI server API](https://docs.comfy.org/development/comfyui-server/comms_routes): existing workflow submission, queue, history, WebSocket feedback, node metadata and system statistics. Integrate native endpoints; do not write a second queue or diffusion engine. [Manual installation](https://docs.comfy.org/installation/manual_install): isolated dependency environments.
- [SDXL base model card](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0): use existing SDXL artwork pipeline; model license is OpenRAIL++, not a blanket right to every checkpoint, asset or LoRA. [IP-Adapter workflow examples](https://github.com/cubiq/ComfyUI_Workflows/tree/main/image_conditioning): conditioning candidate for stable character references; only use approved exact components.
- [LTX-Video official repository](https://github.com/Lightricks/LTX-Video): documents the older model's macOS MPS testing and image/video conditioning. [Official ComfyUI-LTXVideo repository](https://github.com/Lightricks/ComfyUI-LTXVideo): its newer LTX-2 workflow prerequisites specify CUDA and 32GB+ VRAM. The M1 Max's 64GB unified memory is not a 32GB CUDA device. Do not download newer large weights on that basis. The code and model weights have separate licensing; verify the exact revision/weight terms before commercial use.
- [Blender background rendering](https://docs.blender.org/manual/en/3.5/advanced/command_line/render.html) and [GPU rendering](https://docs.blender.org/manual/en/5.0/render/cycles/gpu_rendering.html): native headless rendering and Metal support, subject to machine test. Use rigged scenes where repeated character identity or precise camera movement is more important than generative motion.
- [FFmpeg documentation](https://ffmpeg.org/ffmpeg.html) and [FFprobe documentation](https://ffmpeg.org/ffprobe-all.html): built-in assembly, encoding and inspection; FFmpeg provides machine-readable progress. Report actual frames or completed milestones through the existing production_progress interface, never clock-derived fake percentages.
- [Kokoro](https://github.com/hexgrad/kokoro), [Kokoro weights](https://huggingface.co/hexgrad/Kokoro-82M), [whisper.cpp](https://github.com/ggml-org/whisper.cpp): voice synthesis and subtitle/transcription candidates. Validate actual voice quality, pronunciation and asset/model terms.
- [Pillow](https://pillow.readthedocs.io/), [ReportLab](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/), [pypdf](https://pypdf.readthedocs.io/): existing image manipulation, PDF generation and structural inspection.
- [Ollama loaded-model API](https://docs.ollama.com/api/ps), [local model inventory](https://docs.ollama.com/api/tags), [keep-alive/unloading](https://docs.ollama.com/faq), [Apple memory pressure guidance](https://support.apple.com/guide/activity-monitor/view-memory-usage-actmntr1004/mac): use measured state instead of guessing memory needs.

## Safe first action: observe the existing Mac

From the project checkout, run:

    /usr/bin/python3 -m penny_originals.studio_inventory

This uses only standard library code, fixed loopback HTTP GET requests, existing-path checks and lightweight system statistics. It neither starts nor stops rendering or other processes, loads models, installs software, changes configuration, submits jobs, nor requests paid generation. It never returns full prompts, environment variables or credentials. A failed port probe is unknown, not evidence of an absent installation. Pass --comfy-port or --ollama-port if the service is known to listen elsewhere. Optional --output writes the private JSON snapshot to an existing directory, not Git.

On MacBookAI, review physical memory, swap, VM statistics, biggest sampled RSS processes, loaded versus installed Ollama models, ComfyUI devices/queue/model filenames, publishing package metadata, available binaries and disk. RSS is not a complete unified GPU memory measurement. Observe several snapshots to distinguish current and historical swap pressure; no automatic process-killing policy is introduced.

Only after verification:
1. Keep one heavyweight inference stage active at a time while diagnosing memory warnings. Coordinate with the existing worker; do not unload an in-flight model. Ollama supports explicit unloading at a planned stage boundary when no other request needs that model.
2. Review existing LTX output files with the existing video_benchmark CLI and correlate recorded workflow/model/run logs. Do not run a recursive hash/probe across all deliverables while a render is memory- or I/O-constrained.
3. Benchmark the best already-present engine; introduce an existing alternative only when a measured limitation justifies it and exact rights, pinned revision, resource budget and rollback are known.
4. Never use pip upgrades, arbitrary custom nodes or model removals as troubleshooting guesses. Test an isolated environment or clone and preserve the working version.

## Reusable production sequence

1. **Brief and continuity:** define audience, purpose, story, shot/panel list, style and success criteria. Capture a reusable character bible (front/side/expressions, silhouette, proportions, fixed palette, materials, names, voice, approved references). Keep existing good assets; only revise what is defective.
2. **Previsualization:** create reference sheet, storyboard and first keyframes; verify visual continuity before generating expensive motion. For the robot, use distinctive construction, a consistent appealing palette and textured surfaces, expressive face, purposeful movement and cinematic lighting, not a generic monochrome primitive.
3. **Shot production:** reuse a pinned saved ComfyUI graph or a reusable rigged scene. Generate per shot; retain inputs, graph/scene, seeds, tool/model revision, output and logs. Replace only a failed shot when continuity permits.
4. **Assembly:** use existing audio and FFmpeg pipeline; captions, intelligible mix, pacing and intentional transitions. Print products instead use repeatable page templates, bleed/safe margins and retailer-specific export settings.
5. **Verification:** use current technical inspection, actual playback/contact sheets and published quality gates. For comics/coloring books check story readability, page order, text legibility, print size, margins, line clarity, page consistency, and PDF opening. Preserve editable masters. Never certify aesthetic quality from dimensions alone.
6. **Learning:** read relevant durable lessons before work; after a failure capture observed evidence, diagnose the root cause, implement and test a preventive check, and record the linked lesson. Where a cause remains unknown, record that instead of fabricating one.
7. **Delivery:** package the final candidate and source assets, with rights/provenance and validation evidence. Submit existing video review lineage. Publishing files need an explicit handoff until their own review adapter exists; do not pretend a video-only dashboard accepts them. No automatic public release.

## First controlled comparison (proposal, not a dispatched job)

Use the actual Garden Motion Story brief if recoverable; otherwise create an original three-shot robot test. Preserve the character reference across all options. Example: robot notices a wilted flower, carefully waters it, then responds with a warm expressive reaction. Same shot script, palette, aspect ratio, target duration, source references, and output-quality review across engines; keep camera and motion comparable, but let each engine use its documented native resolution.

Record before/after RAM/swap, prompt/graph/model versions and hashes, seed where applicable, wall time per shot, actual decoded dimensions/fps, failure logs and observed quality. First inspect existing LTX assets; then compare a small existing image-to-video workflow with a rigged Blender shot if Blender is present and genuinely suitable. Do not rerender the current active task or create duplicates for this experiment.

Pass criteria: consistent character identity and silhouette; genuine intentional character motion rather than only image pan/zoom; clear lighting and composition; no distracting morphs, flicker or text artifacts; intelligible audio and captions if part of the final; technical and licensing evidence. Chris makes the final selection. No qualifying engine means stop, identify the blocker and research only that blocker.

## Worker admission and containment

A host inventory is not proof that a restricted worker has access to a tool. Before starting an expensive job, confirm the required operation is actually exposed in the worker's authorized tool inventory. Check exact graph/checkpoint availability and use only documented inputs. Prefer the configured existing ComfyUI MCP integration if it exposes the needed capability; do not assume a process or server listing proves access inside a worker session.

A permissions denial is an operational capability blocker. Do not copy a protected helper into another directory, try alternate processes to evade the restriction, or disable containment. A missing CLI or checkpoint is also a capability blocker. Use permitted diagnostics once, preserve the observed evidence and promptly block if the capability cannot be resolved. The owner may separately qualify an approved integration. Do not repeatedly request the same failing action while the task's execution time expires.

Retain an immutable character reference, each verified shot and its production evidence. Resume only from verified artifacts on the next owner-authorized attempt. Existing blocked cards do not retroactively receive a new task body; inspect and update/reissue only the intended card after the approved capability is live-tested.

## Custom code boundary

Write only adapters and verifiable checks that the installed stack cannot provide: tool discovery, versioned workflow/asset manifests, progress bridges, durable state and review handoff. Reuse existing APIs and CLIs for the heavy creative work. No new renderer, model training framework, scheduler, editor, QC agent, codec or PDF engine.
