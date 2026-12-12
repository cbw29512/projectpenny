"""Assemble verified scene videos with the existing FFmpeg backend."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot
from scripts.episode_scene_evidence import reconcile
from scripts.episode_audio_join import combine
from scripts.inspect_private_video import compare
from scripts.inspect_animated_video import digest
from scripts.remux_timed_subtitles import checked_bytes

logger=logging.getLogger(__name__)
FF="/opt/homebrew/bin/ffmpeg"
PROBE="/opt/homebrew/bin/ffprobe"
MAX_EPISODE_BYTES=1024**3


def run_ff(args):
    try:
        subprocess.run([FF,"-nostdin","-v","error",*args],check=True,timeout=900)
    except Exception:
        logger.exception("Episode FFmpeg operation failed")
        raise


def probe(path):
    return json.loads(subprocess.check_output([PROBE,"-v","error","-count_frames",
                      "-show_streams","-show_format","-of","json",str(path)],timeout=300))


def assemble(storyboard,narration,captions,model,manifest,output,*,apply=False):
    try:
        story_hash,rows=reconcile(storyboard,narration,captions,model,manifest)
        frames=sum(r["frames"] for r in rows)
        if not 480*30<=frames<=900*30:
            raise ValueError("Episode duration outside existing 8–15 minute contract")
        result={"schema":"penny.private-episode-assembly/v1","story_sha256":story_hash,
                "frames":frames,"scenes":rows,"native_accepted":False,
                "publication_authorized":False,"perceptual_review":"not_run","complete":False}
        if not apply:
            return result
        root=Path(output).resolve()
        with worker_slot("penny"):
            root.mkdir(mode=0o700,exist_ok=False)
            samples=combine(rows,root)
            entries=[]
            for row in rows:
                # Strip individual AAC and subtitle streams. Encode audio once
                # from exact PCM to avoid per-scene AAC priming drift.
                name=f"scene-{row['scene']:02d}.mp4"
                run_ff(["-n","-i",row["video"],"-map","0:v:0","-c:v","copy",str(root/name)])
                v=probe(root/name)["streams"]
                if len(v)!=1 or int(v[0]["nb_read_frames"])!=row["frames"] or v[0]["avg_frame_rate"]!="30/1":
                    raise ValueError("Scene video frame count differs")
                entries.append(f"file '{name}'\n")
            (root/"scenes.txt").write_text("".join(entries))
            target=root/"episode.mp4"
            run_ff(["-n","-f","concat","-safe","1","-i",str(root/"scenes.txt"),
                    "-i",str(root/"narration.wav"),"-i",str(root/"captions.srt"),
                    "-map","0:v:0","-map","1:a:0","-map","2:s:0",
                    "-c:v","copy","-c:a","aac","-b:a","256k","-c:s","mov_text",
                    "-metadata:s:s:0","language=eng","-movflags","+faststart",str(target)])
            before=digest(target,max_bytes=MAX_EPISODE_BYTES)
            info=probe(target)
            streams={s["codec_type"]:s for s in info["streams"]}
            if len(info["streams"])!=3 or set(streams)!={"video","audio","subtitle"}:
                raise ValueError("Expected exact episode streams")
            v,a,s=(streams[k] for k in ("video","audio","subtitle"))
            if (v["codec_name"],v["width"],v["height"],v["avg_frame_rate"],
                    int(v["nb_read_frames"]),a["codec_name"],s["codec_name"])!=(
                    "h264",1920,1080,"30/1",frames,"aac","mov_text"):
                raise ValueError("Final episode format or frame count differs")
            duration=round(float(info["format"]["duration"])*1000)
            if abs(duration-samples*1000/48000)>100:
                raise ValueError("Final episode duration differs")
            raw=checked_bytes(root/"captions.srt",65536)
            embedded=subprocess.check_output([FF,"-nostdin","-v","error","-i",str(target),
                          "-map","0:s:0","-f","srt","-"],timeout=120)
            count=compare(raw,embedded,duration,max_cues=3000)
            run_ff(["-xerror","-i",str(target),"-map","0:v:0","-map","0:a:0","-f","null","-"])
            if digest(target,max_bytes=MAX_EPISODE_BYTES)!=before or reconcile(storyboard,narration,captions,model,manifest)!=(story_hash,rows):
                raise ValueError("Episode source evidence changed")
            result.update(complete=True,video_sha256=before,duration_ms=duration,
                          captions=count,captions_sha256=sha256(raw).hexdigest(),
                          full_decode=True)
            (root/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Private episode assembly stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","narration","captions","model","manifest","output"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(assemble(a.storyboard,a.narration,a.captions,a.model,a.manifest,a.output,
                              apply=a.apply),indent=2))
