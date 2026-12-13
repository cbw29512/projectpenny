"""Assemble the first scene only; genuine motion and mastered original voice."""
import argparse
import json
import logging
from pathlib import Path
import subprocess

if __package__:
    from .master_opening_voice import master, run, measure
    from .opening_edit_contract import checked_clips, FPS
    from .inspect_animated_video import digest
else:
    from master_opening_voice import master, run, measure
    from opening_edit_contract import checked_clips, FPS
    from inspect_animated_video import digest

logger = logging.getLogger(__name__)


def verify_video(path, frames, seconds):
    try:
        result = json.loads(subprocess.check_output(
            ["/opt/homebrew/bin/ffprobe", "-v", "error", "-count_frames",
             "-show_streams", "-show_format", "-of", "json", str(path)], timeout=120))
        streams = result["streams"]
        by_type = {s["codec_type"]: s for s in streams}
        if len(streams) != 2 or set(by_type) != {"video", "audio"}:
            raise ValueError("Expected video and narration")
        v, a = by_type["video"], by_type["audio"]
        if (v["codec_name"], v["width"], v["height"], v["avg_frame_rate"],
                int(v["nb_read_frames"]), a["codec_name"], a["channels"]) != (
                "h264", 1920, 1080, "24/1", frames, "aac", 2):
            raise ValueError("Opening output format mismatch")
        if any(abs(float(s["duration"]) - seconds) > 0.08 for s in (v, a)):
            raise ValueError("Opening audio/video synchronization mismatch")
        run(["-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"])
        stats = measure(path)
        if abs(stats["input_i"] + 16) > 1.5 or stats["input_tp"] > -0.5:
            raise ValueError("Encoded output loudness or peak failed")
        return stats
    except Exception:
        logger.exception("Opening video verification failed")
        raise


def assemble(storyboard, plan, artwork, edit, reference, transcript, output):
    try:
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        voice = root / "mastered.wav"
        audio = master(storyboard, reference, transcript, voice)
        # Round only once; never change narration speed to fit picture.
        frames = (audio["samples"] * FPS + 47999) // 48000
        clips = checked_clips(plan, artwork, edit, frames)
        args, filters, labels = [], [], []
        for index, (row, clip) in enumerate(clips):
            args += ["-i", str(clip)]
            first = row["start_frame"]
            last = first + row["frames"]
            # Preserve aspect ratio via center crop; no stretched faces.
            filters.append(f"[{index}:v]trim=start_frame={first}:end_frame={last},"
                           "setpts=PTS-STARTPTS,scale=1920:1080:"
                           "force_original_aspect_ratio=increase:flags=lanczos,"
                           f"crop=1920:1080,setsar=1,format=yuv420p[v{index}]")
            labels.append(f"[v{index}]")
        filters.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[video]")
        target = root / "opening.mp4"
        run(["-v", "error", "-n", *args, "-i", str(voice),
             "-filter_complex", ";".join(filters), "-map", "[video]",
             "-map", f"{len(clips)}:a:0", "-c:v", "libx264", "-preset", "slow",
             "-crf", "17", "-r", "24", "-c:a", "aac", "-b:a", "256k",
             "-movflags", "+faststart", str(target)])
        stats = verify_video(target, frames, audio["seconds"])
        report = {"schema": "penny.cinematic-opening/v1", "frames": frames,
                  "width": 1920, "height": 1080, "fps": FPS,
                  "audio": audio, "encoded_audio": stats,
                  "video_sha256": digest(target), "voice_sha256": digest(voice),
                  "edit_sha256": digest(Path(edit)), "full_decode": True,
                  "captions_complete": False, "music_complete": False,
                  "creative_approved": False, "native_accepted": False,
                  "publication_authorized": False}
        (root / "report.json").write_text(json.dumps(report, indent=2))
        return report
    except Exception:
        logger.exception("Opening assembly stopped; preserve source assets")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard", "plan", "artwork", "edit", "reference", "transcript", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(assemble(args.storyboard, args.plan, args.artwork, args.edit,
                              args.reference, args.transcript, args.output), indent=2))
