"""Compile a unified project into existing video and explicit print jobs."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.visual_story_project import load

logger = logging.getLogger(__name__)


def indexes(project):
    return {key: {row["id"]: row for row in project[key]}
            for key in ("characters", "environments", "props", "beats", "assets")}


def prompt(asset, tables):
    # Character identity stays separate from the existing video graph's character field.
    location = tables["environments"][asset["environment"]]["description"]
    props = "; ".join(tables["props"][key]["description"] for key in asset["props"])
    return ". ".join(part for part in (asset["prompt"], location, props) if part)


def video_plan(project, tables):
    try:
        output = project["outputs"]["comic_video"]
        assets = tables["assets"]
        # The current Qwen reference renderer supports one character. Refuse
        # unsupported multi-cast video rather than silently omit identities.
        ids = {key for row in output["shots"] for key in assets[row["asset"]]["characters"]}
        if len(ids) != 1 or len(output["shots"]) > 24:
            raise ValueError("Current video adapter requires one character and at most 24 shots")
        character = tables["characters"][next(iter(ids))]
        shots, anchor, mapping = [], None, []
        for index, row in enumerate(output["shots"], 1):
            asset = assets[row["asset"]]
            shot_id = f"{index:02d}-{asset['id']}"
            if asset["id"] == output["anchor_asset"]:
                anchor = shot_id
            shots.append({"id": shot_id, "scene": index,
                          "beat": row["narration"], "prompt": prompt(asset, tables),
                          "motion": row["camera"], "subject_motion": row["subject_motion"],
                          "character_visible": bool(asset["characters"]), "correction": ""})
            mapping.append({"shot": shot_id, "asset": asset["id"], "beat": asset["beat"]})
        return {"schema": "penny.video-shot-plan/v2", "status": "candidate",
                "episode": project["id"], "style": output["style"],
                "character": {"id": character["id"], "description": character["description"]},
                "anchor_shot": anchor, "continuity": character["continuity"],
                "shots": shots}, mapping
    except Exception:
        logger.exception("Video projection refused")
        raise


def compile_project(path, output):
    try:
        project, raw = load(path)
        tables = indexes(project)
        digest = sha256(raw).hexdigest()
        jobs = {}
        if "comic_video" in project["outputs"]:
            video, mapping = video_plan(project, tables)
            jobs["video-shots.json"] = video
            jobs["video-assets.json"] = {"schema": "penny.story-video-map/v1",
                                        "project_sha256": digest, "shots": mapping}
        for kind in ("coloring_book", "comic_book"):
            if kind not in project["outputs"]:
                continue
            spec = project["outputs"][kind]
            keys = [panel["asset"] for page in spec["pages"] for panel in page["panels"]]
            jobs[kind + ".json"] = {"schema": "penny.story-print-job/v1",
                                    "project_sha256": digest, "project": project["id"],
                                    "title": project["title"], "audience": project["audience"],
                                    "kind": kind, "layout": spec,
                                    "assets": [{**tables["assets"][key],
                                                "prompt": prompt(tables["assets"][key], tables)}
                                               for key in keys],
                                    "characters": project["characters"],
                                    "native_accepted": False, "publication_authorized": False}
        # Complete validation and serialization before creating any output.
        payloads = {name: json.dumps(row, indent=2, ensure_ascii=False).encode("utf-8")
                    for name, row in jobs.items()}
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        for name, data in payloads.items():
            (root / name).write_bytes(data)
        manifest = {"schema": "penny.story-job-set/v1", "project_sha256": digest,
                    "jobs": {name: sha256(data).hexdigest() for name, data in payloads.items()},
                    "native_accepted": False, "publication_authorized": False}
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return manifest
    except Exception:
        logger.exception("Unified story compilation refused")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("output")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(compile_project(args.project, args.output), indent=2))
