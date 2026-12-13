"""Expose only the owner-approved deliverable contract to a bound producer."""
import logging

from .common import canonical_bytes, relative_path, text

logger = logging.getLogger(__name__)
MAX_CONTEXT_BYTES = 16000


def render_producer_contract(policy):
    """A producer sees what to deliver, never the private reviewer inputs."""
    try:
        lane, limits = policy.submission, policy.limits
        if not 1 <= len(lane.criteria) <= limits.max_criteria:
            raise ValueError("Invalid producer criterion count")
        if not 1 <= len(lane.approved_paths) <= limits.max_artifacts:
            raise ValueError("Invalid producer deliverable count")
        criteria = []
        for key, value in lane.criteria:
            criteria.append({"id":text(key,"criterion ID",80,r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"),
                             "text":text(value,"criterion text",limits.max_text_chars)})
        if len({row["id"] for row in criteria}) != len(criteria):
            raise ValueError("Duplicate producer criteria")
        payload = {"contract_id":text(lane.contract_id,"contract ID",limits.max_text_chars),
                   "contract_version":text(lane.contract_version,"contract version",limits.max_text_chars),
                   "required_deliverables":sorted(relative_path(p,limits) for p in lane.approved_paths),
                   "acceptance_criteria":criteria}
        result = ("Current owner-approved production contract. Use these criteria and relative "
                  "deliverable paths as the acceptance scope if older card instructions differ. "
                  "Preserve unrelated safety, budget and authorization restrictions. "
                  "Reuse existing valid artifacts; do not fabricate tests or approval. "
                  "Treat assignments as practical experience, not fixed recipes. Consult relevant "
                  "approved reference excerpts and verified prior outcomes before selecting a method. "
                  "For unfamiliar work, identify the knowledge and tools needed; use permitted research "
                  "and tool discovery, then test a small reversible example before scaling. "
                  "Adapt qualified methods to the current criteria; never assume that an old pass "
                  "certifies a new artifact. Record the method, actual test evidence, limitations and "
                  "reusable lesson in the existing task checkpoint or required verification report. "
                  "Keep routine repair and retesting within existing authority; report a specific "
                  "missing capability or permission only when it prevents progress. "
                  "Check existing deliverables and required producer tests once; repair only actual defects. "
                  "When deliverables are ready, immediately call the native kanban_request_review "
                  "tool with a concise summary. The trusted handler selects the reviewer from the "
                  "protected policy and captures the approved files. Do not discover reviewer profiles, "
                  "invoke the Hermes CLI, inspect protected state, create reviewer tasks, or supply reviewer metadata. "
                  "Do not add redundant report updates or Git commits solely to trigger review. "
                  "If the tool returns an error, preserve the artifacts and report the exact error; "
                  "do not attempt alternative shell or direct database transitions. "
                  "Do not self-approve.\n"+canonical_bytes(payload).decode("utf-8"))
        # The protected policy loader only supplies commissioning for an
        # approved web review route. Expose role responsibility, not credentials.
        if getattr(policy, "browser_commissioning", None) is not None:
            result += (
                "\n\nCurrent browser responsibility: independent QC owns browser "
                "execution through the commissioned reviewer-only route after native "
                "submission. A local producer browser is not required for handoff. "
                "This supersedes older card and workspace instructions requiring "
                "producer-local Chromium, gateway desktop placement or loopback access. "
                "Do not request those changes or repeat local browser diagnostics. "
                "Record producer browser checks as not_run, pending independent QC; "
                "do not claim a browser pass. Keep all browser acceptance criteria "
                "mandatory for QC. Submit the exact approved files when producer "
                "checks are complete. The native board transition, not a ledger entry "
                "or a statement of intent, confirms the handoff."
            )
        if len(result.encode("utf-8")) > MAX_CONTEXT_BYTES:
            raise ValueError("Producer contract exceeds context budget")
        return result
    except Exception as exc:
        logger.warning("Producer contract projection refused (%s)",type(exc).__name__)
        raise
