"""Fixed production inputs for a trusted caller of the existing episode tools.

A workspace contains data only. Executables and reference evidence are
selected by a separately approved host profile, never by the producer.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import os

from scripts.animated_story_contract import story
from scripts.episode_direction import direction
from scripts.remux_timed_subtitles import checked_bytes
from penny.qc.common import exact_object,digest
from penny.qc.ollama_transport import strict_json

logger=logging.getLogger(__name__)
PROFILE_FIELDS=("schema","voice_python","voice_model","reference","transcript",
                "mpt_python","mpt","whisper","mlx_python","mlx_model",
                "opening","originals","reviews","model_digest","checkpoint")


@dataclass(frozen=True)
class EpisodeInputs:
    task_id: str
    workspace: Path
    storyboard: Path
    directions: Path
    identity: dict
    profile: dict


def canonical_dir(path):
    try:
        root=Path(path)
        if not root.is_absolute() or root==Path("/") or root.resolve(strict=True)!=root or not root.is_dir():
            raise ValueError("Expected canonical task directory")
        return root
    except Exception:
        logger.exception("Episode task directory refused")
        raise


def load(task_id,workspace,profile_path,profile_digest):
    try:
        if not re.fullmatch(r"t_[a-f0-9]{8}",task_id):
            raise ValueError("Existing native task identifier required")
        root=canonical_dir(workspace)
        config=Path(profile_path)
        if not config.is_absolute() or config.resolve(strict=True)!=config or config.is_relative_to(root):
            raise ValueError("Host profile must be canonical and outside producer workspace")
        raw=checked_bytes(config,65536)
        if sha256(raw).hexdigest()!=digest(profile_digest,"approved host profile"):
            raise ValueError("Host profile digest differs")
        p=exact_object(strict_json(raw),PROFILE_FIELDS,"episode host profile")
        if p["schema"]!="penny.episode-host-profile/v1" or p["checkpoint"]!="sd_xl_base_1.0.safetensors":
            raise ValueError("Unqualified host profile")
        digest(p["model_digest"],"resident model digest")
        for key in PROFILE_FIELDS[1:-2]:
            path=Path(p[key])
            if not path.is_absolute() or path.resolve(strict=True).is_relative_to(root):
                raise ValueError("Host tool/reference must be outside producer workspace")
            if key.endswith("_python"):
                # Keep the approved venv invocation path; resolving a Python
                # symlink would lose its virtual environment.
                if not path.is_file() or not os.access(path,os.X_OK):
                    raise ValueError("Approved interpreter unavailable")
            elif key in ("reference","transcript","opening"):
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Approved reference unavailable")
            elif not path.is_dir():
                raise ValueError("Approved tool/reference directory unavailable")
        storyboard=root/"storyboard.json"
        directions=root/"direction.json"
        first=checked_bytes(storyboard,65536)
        second=checked_bytes(directions,65536)
        direction(story(storyboard),directions,successor=True)
        if checked_bytes(storyboard,65536)!=first or checked_bytes(directions,65536)!=second:
            raise ValueError("Workspace inputs changed during validation")
        identity={"schema":"penny.private-episode-assignment/v1","task_id":task_id,
                  "story_sha256":sha256(first).hexdigest(),"direction_sha256":sha256(second).hexdigest(),
                  "host_profile_sha256":profile_digest,"native_accepted":False,
                  "publication_authorized":False}
        return EpisodeInputs(task_id,root,storyboard,directions,identity,p)
    except Exception:
        logger.exception("Episode assignment inputs refused")
        raise
