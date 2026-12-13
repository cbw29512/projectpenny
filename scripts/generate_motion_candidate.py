"""Owner-side single-shot motion trial from explicitly selected local art."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import time
from uuid import UUID, uuid4

if __package__:
    from .cinematic_shot_graph import load_plan
    from .cinematic_motion_graph import workflow, preflight, WIDTH, HEIGHT, FRAMES, FPS
    from .selected_shot_artwork import selected
    from .local_comfy_client import request
else:
    from cinematic_shot_graph import load_plan
    from cinematic_motion_graph import workflow, preflight, WIDTH, HEIGHT, FRAMES, FPS
    from selected_shot_artwork import selected
    from local_comfy_client import request

logger = logging.getLogger(__name__)


def inspect_clip(path):
    try:
        ffprobe = "/opt/homebrew/bin/ffprobe"
        ffmpeg = "/opt/homebrew/bin/ffmpeg"
        probe = json.loads(subprocess.check_output(
            [ffprobe, "-v", "error", "-count_frames", "-show_streams", "-of", "json",
             str(path)], timeout=120))
        streams = probe["streams"]
        if len(streams) != 1:
            raise ValueError("Motion candidate must contain exactly one video stream")
        stream = streams[0]
        if (stream["codec_type"], stream["width"], stream["height"],
                int(stream["nb_read_frames"]), stream["avg_frame_rate"]) != (
                "video", WIDTH, HEIGHT, FRAMES, f"{FPS}/1"):
            raise ValueError("Unexpected motion candidate format")
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-xerror",
                        "-i", str(path), "-f", "null", "-"], check=True, timeout=120)
    except Exception:
        logger.exception("Motion candidate decode rejected")
        raise


def generate(plan_path, artwork, shot_id, digest, comfy, output):
    try:
        plan = load_plan(plan_path)
        shot = next(row for row in plan["shots"] if row["id"] == shot_id)
        raw = selected(plan_path, artwork, shot_id, digest)
        comfy = Path(comfy).resolve(strict=True)
        inputs = (comfy / "input").resolve(strict=True)
        outputs = (comfy / "output").resolve(strict=True)
        if not inputs.is_relative_to(comfy) or not outputs.is_relative_to(comfy):
            raise ValueError("ComfyUI directories must remain inside its workspace")
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        run = uuid4().hex
        name = f"penny-motion-{run}.png"
        prefix = f"penny/motion/{run}/clip"
        with (inputs / name).open("xb") as target:
            target.write(raw)
        graph = workflow(shot, name, prefix, 982310)
        (root / "workflow.json").write_text(json.dumps(graph, indent=2))
        preflight(graph, request)
        result = request("/prompt", {"prompt": graph})
        if result.get("node_errors"):
            raise ValueError("ComfyUI refused motion graph")
        prompt_id = str(UUID(result["prompt_id"]))
        (root / "prompt-id.txt").write_text(prompt_id)
        logger.info("Motion submitted: %s", prompt_id)
        deadline = time.monotonic() + 6 * 3600
        while time.monotonic() < deadline:
            entry = request("/history/" + prompt_id).get(prompt_id)
            if entry:
                if entry.get("status", {}).get("status_str") != "success":
                    raise ValueError("Motion generation failed")
                folder = outputs / "penny" / "motion" / run
                clips = list(folder.glob("clip_*.mp4"))
                if len(clips) != 1 or clips[0].is_symlink():
                    raise ValueError("Expected exactly one local MP4")
                clip = clips[0].resolve(strict=True)
                if not clip.is_relative_to(outputs) or not 0 < clip.stat().st_size <= 256*1024*1024:
                    raise ValueError("Invalid motion clip")
                data = clip.read_bytes()
                target = root / "candidate.mp4"
                target.write_bytes(data)
                inspect_clip(target)
                report = {"schema": "penny.motion-candidate/v1", "shot": shot_id,
                          "artwork_sha256": digest, "prompt_id": prompt_id,
                          "video_sha256": sha256(data).hexdigest(),
                          "width": WIDTH, "height": HEIGHT, "frames": FRAMES,
                          "fps": FPS, "full_decode": True, "creative_approved": False,
                          "native_accepted": False, "publication_authorized": False}
                (root / "report.json").write_text(json.dumps(report, indent=2))
                return report
            time.sleep(10)
        raise TimeoutError("Motion prompt still outstanding; inspect before resubmitting")
    except Exception:
        logger.exception("Motion trial stopped; preserve evidence and do not auto-resubmit")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "artwork", "shot_id", "sha256", "comfy_workspace", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(generate(args.plan, args.artwork, args.shot_id, args.sha256,
                              args.comfy_workspace, args.output), indent=2))
