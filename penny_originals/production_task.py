"""Versioned regeneration task guidance; orchestration is separate from text."""
import shlex
from pathlib import Path


def build_regeneration_body(root, review, validated):
    """Pass the owner feedback and concrete production contracts to the worker."""
    return (
        "OWNER-REQUESTED REGENERATION.\n"
        "Use the existing Penny Originals creative-production workflow and its installed skills. "
        "Do not replace or bypass the existing renderer.\n"
        "Read docs/PENNY_STUDIO_TOOLCHAIN.md and docs/PENNY_ORIGINALS_QUALITY_RESEARCH.md "
        "in the project checkout before selecting tools. Reuse saved, verified workflows and assets; "
        "use penny_originals.studio_inventory when current capabilities are unknown. "
        "Do not install new models or custom nodes, spend money, or unload active models based on guesses. "
        "CAPABILITY PREFLIGHT: before generating, verify the authorized tool is exposed in your actual "
        "worker tool inventory, the workflow and all required model files are available, and the output "
        "directory is writable through that authorized tool. Prefer the configured ComfyUI MCP tool "
        "if it exposes the required action; use only its documented arguments. Do not assume a saved "
        "workflow template implies its checkpoint is installed. "
        "If a protected path or tool is denied, treat that denial as a security boundary: do not copy "
        "protected scripts into the workspace, invoke alternate executables to bypass it, or disable "
        "containment. If a required tool/model is missing, diagnose once using permitted read-only "
        "capability checks; if unresolved, record the evidence and promptly block the task via "
        "the available Kanban block tool. Do not continue a tool-failure loop or wait for the timeout. "
        "Save and validate each completed shot and intermediate asset before starting the next, "
        "and resume from verified checkpoints on retries instead of recreating good assets. "
        "Lock character references, shot plans, and palette before expensive motion; refine only deficient "
        "assets and shots where possible. Retain the exact tool/model/graph versions, source assets, "
        "render evidence, and rights provenance. Coordinate heavyweight stages to avoid memory pressure.\n\n"
        "OWNER'S EXACT REASON:\n" + validated["reason"] + "\n\n"
        "REVIEW PACKAGE: " + str(root) + "\n"
        "ORIGINAL VIDEO: " + str(validated["video"]) + "\n"
        "ORIGINAL VIDEO SHA-256: " + validated["video_sha256"] + "\n\n"
        "Create a new, uniquely named deliverable; preserve the original source and review package. "
        "Read the durable Penny learning records before beginning. Use /usr/bin/python3 -m "
        "penny_originals.learning_cli --queue-root " + shlex.quote(str(root.parent)) +
        " list from the project checkout. Apply relevant preventive checks to this job. "
        "For EVERY technical or creative-production failure record observed evidence with the learning_cli "
        "failure command (use --help); diagnose a root cause based on evidence, implement a reusable preventive check, "
        "apply it to the existing reusable workflow or checklist, verify it with real test evidence, and record the linked lesson via learning_cli lesson (use --help). "
        "Do not invent a diagnosis or claim owner approval. Preserve the owner's exact feedback. "
        "Address the owner's stated defect, then run the existing technical and caption validation. "
        "Report measured progress after completed production milestones or batches of frames/scenes. "
        "Use the actual Hermes task ID from your task context and never estimate counts or completion. "
        "From " + shlex.quote(str(Path(__file__).resolve().parent.parent)) +
        ", run /usr/bin/python3 -m penny_originals.production_progress --queue-root " +
        shlex.quote(str(root.parent)) +
        " --task-id YOUR_ACTUAL_TASK_ID --stage STAGE --completed COUNT --total TOTAL --unit UNIT --scope job. "
        "Define the job milestones before beginning and report completed verified milestones against that fixed total (unit milestones). For a stage-only measurement, change scope to stage and report actual batches/frames/scenes completed. "
        "100 percent of any reported units is not owner approval. "
        "Submit the new completed render to owner review with penny_originals.submit_render using "
        "--parent-job-id " + review["job_id"] + " --task-id YOUR_ACTUAL_TASK_ID in addition to the usual "
        "render-root, queue-root, new job-id and title. A completed task without a linked review submission "
        "is not a completed regeneration. "
        "Do not upload, publish, overwrite, or approve anything. The owner is the sole final reviewer.\n"
        )
