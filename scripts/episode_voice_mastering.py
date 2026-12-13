"""Master a verified scene and persist its exact source identity."""
from hashlib import sha256
import json
import logging
import textwrap

from scripts.audition_neural_voice import measure
from scripts.master_opening_voice import master_recording
from scripts.episode_narration_contract import verify_scene

logger=logging.getLogger(__name__)


def finish(root,expected,narration,provenance,resources):
    try:
        raw=measure(root/"raw.wav")
        (root/"speech").mkdir()
        target=root/"speech/narration.wav"
        mastered=master_recording(root/"raw.wav",target)
        lines=textwrap.wrap(" ".join(narration.split()),width=78,
                            break_long_words=False,break_on_hyphens=False)
        if not lines or any(len(line)>84 for line in lines):
            raise ValueError("Unsupported narration caption width")
        (root/"script.json").write_text(json.dumps(lines),encoding="utf-8")
        row={**expected,"raw":raw,"mastered":mastered,
             "mastered_sha256":sha256(target.read_bytes()).hexdigest(),
             "transcript_verified":False,"perceptual_approved":False}
        if provenance is not None:
            row["reused_voice"]=provenance
        if resources is not None:
            row["idle_resource_reclamation"]=resources
        (root/"report.json").write_text(json.dumps(row,indent=2))
        return verify_scene(root,expected,narration)
    except Exception:
        logger.exception("Scene voice mastering stopped")
        raise
