"""Join distinct narrated LTX scenes into one private portrait story.

Reuses exact source motion, episode PCM joining and existing MP4 inspection.
Never loops footage, synthesizes speech, or approves publication.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot
from scripts.motion_story_contract import build, FPS, SIZE
from scripts.export_motion_previews import read, MAX_CLIP
from scripts.episode_audio_join import combine
from scripts.inspect_private_video import inspect
from scripts.run_owner_short_video import fingerprint
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)


def probe(path, binary_dir):
    raw = subprocess.check_output([str(Path(binary_dir)/"ffprobe"), "-v", "error",
        "-count_frames", "-show_streams", "-of", "json", str(path)], timeout=120)
    return json.loads(raw)["streams"]


def check_frames(stream, frames, size):
    if (stream["codec_type"] != "video" or [stream["width"],stream["height"]] != size
            or int(stream["nb_read_frames"]) != frames or Fraction(stream["avg_frame_rate"]) != FPS):
        raise ValueError("Video frame inventory differs from planned timeline")


def stage(row, root, binary_dir):
    try:
        staged = dict(row)
        for key, limit, suffix in (("video",MAX_CLIP,"mp4"),("audio",32*1024**2,"wav"),
                                   ("captions",65536,"srt")):
            raw = read(Path(row[key]), limit)
            if sha256(raw).hexdigest() != row[key+"_sha256"]:
                raise ValueError("Scene input changed: "+key)
            path = root/f"scene-{row['scene']:02d}.{suffix}"
            with path.open("xb") as stream:
                stream.write(raw)
            staged[key] = str(path)
        streams = probe(staged["video"],binary_dir)
        if len(streams) != 1:
            raise ValueError("Source motion must be silent video only")
        check_frames(streams[0],row["frames"],row["native_size"])
        return staged
    except Exception:
        logger.exception("Motion story staging failed")
        raise


def render(rows, root, binary_dir):
    try:
        args = [str(Path(binary_dir)/"ffmpeg"),"-nostdin","-v","error","-n"]
        filters = []
        for index,row in enumerate(rows):
            args += ["-i",row["video"]]
            filters.append(f"[{index}:v]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                           "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:white,setsar=1,"
                           f"format=yuv420p,setpts=PTS-STARTPTS[v{index}]")
        count = len(rows)
        filters.append("".join(f"[v{i}]" for i in range(count))+
                       f"concat=n={count}:v=1:a=0,setpts=N/({FPS}*TB)[story]")
        args += ["-i",str(root/"narration.wav"),"-i",str(root/"captions.srt"),
                 "-filter_complex_threads","2","-filter_complex",";".join(filters),
                 "-map","[story]","-map",f"{count}:a:0","-map",f"{count+1}:s:0",
                 "-r",str(FPS),"-c:v","libx264","-threads","2","-crf","18",
                 "-pix_fmt","yuv420p","-c:a","aac","-c:s","mov_text",
                 "-metadata:s:s:0","language=eng","-movflags","+faststart",
                 str(root/"preview.mp4")]
        subprocess.run(args,check=True,timeout=900)
    except Exception:
        logger.exception("Motion story encoding failed")
        raise


def execute(plan, expected, output, *, binary_dir="/opt/homebrew/bin"):
    try:
        if fingerprint(plan) != expected:
            raise ValueError("Exact story plan digest required")
        if binary_dir not in ("/opt/homebrew/bin","/usr/bin"):
            raise ValueError("Unsupported FFmpeg location")
        directories = [r["directory"] for r in plan["scenes"]]
        if build(directories) != plan:
            raise ValueError("Story source evidence changed")
        root = Path(output)
        if not root.is_absolute() or root.parent.resolve(strict=True) != root.parent:
            raise ValueError("Require canonical private output parent")
        with worker_slot("penny"):
            root.mkdir(mode=0o700,exist_ok=False)
            write(root/"plan.json",plan)
            rows = [stage(row,root,binary_dir) for row in plan["scenes"]]
            samples = combine(rows,root,fps=FPS)
            if samples != plan["frames"]*2000:
                raise ValueError("Combined PCM timeline differs")
            render(rows,root,binary_dir)
            checked = inspect(root/"preview.mp4",root/"captions.srt",
                              binary_dir=binary_dir,narration=root/"narration.wav")
            streams = probe(root/"preview.mp4",binary_dir)
            check_frames(next(s for s in streams if s["codec_type"]=="video"),plan["frames"],SIZE)
            if build(directories) != plan:
                raise ValueError("Story source evidence changed during assembly")
            result = {"schema":"penny.motion-story-result/v1","plan_sha256":expected,
                      "video":"preview.mp4","frames":plan["frames"],"fps":FPS,
                      "scene_count":len(rows),"technical_inspection":checked,
                      "state":"awaiting_owner","perceptual_review":"not_run",
                      "owner_approved":False,"publication_authorized":False}
            write(root/"result.json",result)
            return result
    except Exception:
        logger.exception("Motion story assembly stopped; preserve staged evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("scenes",nargs="+")
    parser.add_argument("--apply-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    plan = build(args.scenes)
    print(json.dumps(execute(plan,args.apply_plan_sha256,args.output) if args.apply_plan_sha256
                     else {"plan":plan,"plan_sha256":fingerprint(plan)},indent=2))
