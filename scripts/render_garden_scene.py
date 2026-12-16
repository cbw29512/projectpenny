"""Render one planned garden scene using the existing local FLUX admission path."""
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from penny.qc.macbook_admission import worker_slot
from scripts.compare_print_reference import inspect, digest
from scripts.mlx_reference_models import pinned_snapshot
from scripts.mlx_resident_monitor import supervised
from scripts.plan_garden_continuity import fingerprint
from scripts.print_reference_fixture import SIZE, preview
from scripts.run_print_draft import require_idle
from scripts.trial_print_reference import VERSION, command_for, observe_idle, write

logger = logging.getLogger(__name__)


def scene_identity(plan, scene):
    return {"job_sha256": plan["job_sha256"], "source_report_sha256": plan["source_report_sha256"],
            "anchor_sha256": plan["anchor_sha256"], "composition_sha256": scene["source_sha256"],
            "anchor_status": "synthetic_test_fixture", "asset": scene["asset"],
            "model": plan["model"], "revision": plan["revision"], "mflux": plan["mflux"],
            "reference_mode": "anchor_only", "reference_count": 1,
            "composition_used_for_inference": False, "steps": scene["steps"],
            "seed": scene["seed"], "continuity_plan_sha256": fingerprint(plan),
            "owner_approved": False}


def completed(root, plan, scene):
    try:
        trial, result = inspect(root)
        if any(trial.get(k) != v for k, v in scene_identity(plan, scene).items()):
            raise ValueError("Completed scene belongs to a different plan")
        command = trial["command"]
        if command[command.index("--prompt")+1] != scene["prompt"]:
            raise ValueError("Completed scene prompt changed")
        return result
    except Exception:
        logger.exception("Cannot reuse scene %s", scene["asset"])
        raise


def render(plan, scene, water, artwork, model_path, root):
    try:
        if platform.system() != "Darwin" or platform.machine() != "arm64" or version("mflux") != VERSION:
            raise ValueError("Require installed Apple Silicon MFlux 0.24.0")
        if scene["method"] != "anchor_only" or scene not in plan["scenes"]:
            raise ValueError("Scene is not an authorized render entry")
        root = Path(root).absolute()
        model, name, revision = pinned_snapshot(model_path, "q8")
        if (name, revision) != (plan["model"], plan["revision"]):
            raise ValueError("Model differs from continuity plan")
        cli = Path(sys.executable).parent/"mflux-generate-flux2-edit"
        if not cli.is_file() or not os.access(cli, os.X_OK):
            raise ValueError("Installed FLUX edit executable missing")
        sources = {"anchor.png": Path(water)/"anchor.png",
                   "composition.png": Path(artwork)/(scene["asset"]+"-1.png")}
        expected = {"anchor.png": plan["anchor_sha256"],
                    "composition.png": scene["source_sha256"]}
        raw = {}
        for name, path in sources.items():
            if digest(path) != expected[name]:
                raise ValueError("Scene source hash differs")
            raw[name] = path.read_bytes()
            if sha256(raw[name]).hexdigest() != expected[name]:
                raise ValueError("Scene input changed during read")
        command = command_for(cli, model, root, scene["prompt"], steps=scene["steps"],
                              seed=scene["seed"], anchor_only=True)
        trial = {"schema": "penny.print-reference-trial/v1",
                 **scene_identity(plan, scene), "command": command}
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
               "HF_HUB_DISABLE_TELEMETRY": "1"}

        def prepare():
            root.mkdir(mode=0o700, exist_ok=False)
            for name, data in raw.items():
                with (root/name).open("xb") as stream:
                    stream.write(data)
            write(root/"trial.json", trial)

        def record(row):
            with (root/"memory.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row)+"\n")

        started = monotonic()
        with worker_slot("penny"):
            require_idle()
            supervised(command, env=env, log=root/"renderer.log", record=record,
                       observe=observe_idle, prepare=prepare, settle_after_exit=True)
        from PIL import Image
        path = root/"candidate.png"
        candidate_hash = digest(path)
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != SIZE:
                raise ValueError("Unexpected scene output")
            image.load()
            hist = image.convert("L").histogram()
        preview(root)
        result = {"schema": "penny.print-reference-result/v1", "asset": scene["asset"],
                  "candidate_sha256": candidate_hash, "trial_sha256": digest(root/"trial.json"),
                  "preview_sha256": digest(root/"preview.jpg"),
                  "mid_gray_percent": round(100*sum(hist[40:216])/sum(hist), 2),
                  "elapsed_seconds": round(monotonic()-started, 2),
                  "state": "awaiting_owner", "owner_approved": False,
                  "publication_authorized": False}
        write(root/"result.json", result)
        return completed(root, plan, scene)
    except Exception:
        logger.exception("Scene rendering stopped; retain partial output")
        raise
