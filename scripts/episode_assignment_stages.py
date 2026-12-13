"""Derive a fixed stage plan. No producer-supplied command strings."""
import logging
from pathlib import Path

logger=logging.getLogger(__name__)


def stages(job,root):
    try:
        p=job.profile
        root=Path(root)
        # Snapshot names are fixed by the assignment boundary.
        story=root/"inputs/storyboard.json"
        directions=root/"inputs/direction.json"
        n,c,s,f,r=(root/name for name in ("narration","captions","scenes","final","review"))
        return [
            ("narration",n/"report.json","complete",
             [p["voice_python"],"-m","scripts.run_episode_narration",story,p["reference"],
              p["transcript"],p["voice_model"],n,p["model_digest"],"--sequential","--apply"]),
            ("captions",c/"report.json","complete",
             [p["mpt_python"],"-m","scripts.run_episode_captions",story,n,p["mpt"],p["whisper"],c,"--apply"]),
            ("scenes",s/"report.json","complete",
             [p["mlx_python"],"-m","scripts.run_episode_scenes",story,directions,p["opening"],
              p["originals"],p["reviews"],"-","-","-",n,c,p["whisper"],p["mlx_model"],
              p["checkpoint"],p["mpt"],p["mpt_python"],s,"--successor","--apply"]),
            ("assembly",f/"report.json","complete",
             [p["mpt_python"],"-m","scripts.assemble_private_episode",story,n,c,p["whisper"],
              s/"report.json",f,"--apply"]),
            ("review",r/"report.json","all_samples_pass",
             [p["mlx_python"],"-m","scripts.review_private_episode",f,s/"report.json",
              p["model_digest"],r,"--apply"])]
    except Exception:
        logger.exception("Episode stage plan refused")
        raise
