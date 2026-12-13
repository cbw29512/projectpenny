"""Exact prior voice reuse and bounded recovery of memory-aborted scenes."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.audition_neural_voice import measure,PACKAGE
from scripts.qualify_storyteller import MODEL,REFERENCE_SHA,DESIGN_REV,verify_reference
from scripts.episode_narration_contract import REVISION
from scripts.remux_timed_subtitles import checked_bytes
from scripts.mlx_resident_monitor import guard,MemoryBudgetExceeded

logger=logging.getLogger(__name__)


def trial_sample(root,index,narration,reference_text):
    try:
        root=Path(root)
        raw=checked_bytes(root/"report.json",65536)
        report=json.loads(raw)
        expected={"schema":"penny.narrator-consistency/v1","profile":"storyteller",
                  "reference_sha256":REFERENCE_SHA,"design_revision":DESIGN_REV,
                  "model":MODEL,"model_revision":REVISION,"mlx_audio":PACKAGE,
                  "perceptual_approved":False,"native_accepted":False,"publication_authorized":False}
        if any(report.get(k)!=v for k,v in expected.items()):
            raise ValueError("Prior voice trial identity differs")
        verify_reference(root/"reference.wav",root/"reference.txt",reference_text)
        name=f"scene-{index:02d}"
        rows=[r for r in report["samples"] if r["scene"]==index and r["file"]==name+".wav"]
        if len(rows)!=1 or checked_bytes(root/(name+".txt"),16384)!=narration.encode():
            raise ValueError("Prior voice does not match exact scene")
        path=root/(name+".wav")
        data=checked_bytes(path,8*1024*1024)
        metrics=measure(path)
        if any(rows[0].get(k)!=v for k,v in metrics.items()) or sha256(data).hexdigest()!=metrics["sha256"]:
            raise ValueError("Prior recording differs from measured evidence")
        return data,{"kind":"prior_storyteller_trial","report_sha256":sha256(raw).hexdigest(),
                     "file":name+".wav","raw_sha256":metrics["sha256"]}
    except Exception:
        logger.exception("Existing voice trial refused")
        raise


def archive_memory_failure(root,narration):
    """Preserve the whole failed attempt; permit at most one subsequent retry."""
    try:
        root=Path(root)
        if (root.is_symlink() or not root.is_dir() or (root/"report.json").exists()
                or (root/"raw.wav").exists() or (root/"speech").exists()
                or checked_bytes(root/"narration.txt",16384)!=narration.encode()):
            raise ValueError("Not an uncommitted narration attempt")
        checked_bytes(root/"voice.log",8*1024*1024)
        samples=[json.loads(line) for line in checked_bytes(root/"memory.jsonl",262144).splitlines()]
        if len(samples)<2:
            raise ValueError("Insufficient resource evidence")
        try:
            guard(samples[-1],samples[0])
        except MemoryBudgetExceeded:
            pass
        else:
            raise ValueError("No recorded terminal memory violation")
        for index in (1,2):
            target=root.with_name(root.name+f".memory-aborted-{index}")
            if not target.exists():
                root.rename(target)
                logger.warning("Preserved memory-aborted attempt at %s",target)
                return index
        raise ValueError("Bounded voice retry exhausted")
    except Exception:
        logger.exception("Partial voice recovery refused")
        raise
