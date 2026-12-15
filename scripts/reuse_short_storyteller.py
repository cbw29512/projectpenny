"""Reuse a completed Storyteller take only when exact evidence still matches."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.export_motion_previews import read, verified
from scripts.prepared_video_contract import speech_preflight
from scripts.prepare_short_storyteller import LINES
from scripts.episode_narration_contract import REVISION
from scripts.qualify_storyteller import REFERENCE_SHA, REFERENCE_TEXT, verify_reference
from scripts.audition_neural_voice import PACKAGE
from scripts.trial_ltx_motion import PROMPTS

logger = logging.getLogger(__name__)


def verify_voice(root, motion, asset):
    try:
        root = Path(root)
        if root.is_symlink() or not root.is_dir() or (root/"speech").is_symlink():
            raise ValueError("Unsafe prepared voice directory")
        trial, result, _ = verified(Path(motion))
        if trial["command"][trial["command"].index("--prompt")+1] != PROMPTS[asset]:
            raise ValueError("Narration asset differs from motion")
        raw = read(root/"trial.json",65536)
        voice = json.loads(raw)
        prepared = json.loads(read(root/"result.json",65536))
        if (voice["schema"] != "penny.short-storyteller-trial/v1"
                or prepared["schema"] != "penny.short-storyteller-result/v1"
                or voice["source_video_sha256"] != result["video_sha256"]
                or prepared["source_video_sha256"] != result["video_sha256"]
                or prepared["trial_sha256"] != sha256(raw).hexdigest()
                or voice["reference_sha256"] != REFERENCE_SHA
                or voice["model_revision"] != REVISION or voice["mlx_audio"] != PACKAGE
                or voice["text"] != LINES[asset] or prepared["state"] != "prepared"
                or any(row[key] is not False for row in (voice,prepared)
                       for key in ("owner_approved","publication_authorized"))):
            raise ValueError("Prepared voice identity differs")
        verify_reference(root/"reference.wav",root/"reference.txt",REFERENCE_TEXT)
        speech = root/"speech"
        for name,key,limit in (("narration.wav","speech_sha256",32*1024**2),
                               ("captions.srt","captions_sha256",65536)):
            if sha256(read(speech/name,limit)).hexdigest() != prepared[key]:
                raise ValueError("Prepared voice bytes changed: "+name)
        if json.loads(read(speech/"script.json",16384)) != [LINES[asset]]:
            raise ValueError("Prepared speech script differs")
        timing = speech_preflight(speech/"script.json",speech)
        if abs(timing["audio_seconds"]-result["frames"]/result["fps"]) > 0.0001:
            raise ValueError("Prepared voice timeline differs")
        return prepared
    except Exception:
        logger.exception("Completed voice checkpoint refused")
        raise


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("motion")
    parser.add_argument("asset",choices=tuple(LINES))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(verify_voice(**vars(args)),indent=2))
