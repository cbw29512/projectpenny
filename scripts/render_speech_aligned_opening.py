"""Reuse upstream per-image zoom; FFmpeg only for precise measured shot cuts."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

from scripts.speech_aligned_opening import build, FPS
from scripts.remux_timed_subtitles import checked_bytes, require_digest
from scripts.reuse_mpt_subtitles import REV
from scripts.inspect_private_video import inspect

logger=logging.getLogger(__name__)
FF="/opt/homebrew/bin/ffmpeg"
PROBE="/opt/homebrew/bin/ffprobe"


def render(source, plan, prepared, timed, output, *, scene=1):
    try:
        source,prepared,timed=map(lambda p:Path(p).resolve(strict=True),(source,prepared,timed))
        if (subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],
                                    text=True).strip()!=REV
                or subprocess.check_output(["git","-C",str(source),"status","--porcelain",
                                            "--untracked-files=no"],text=True)):
            raise ValueError("Expected clean pinned MoneyPrinterTurbo")
        edit=build(plan,prepared,timed,scene=scene)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        (root/"edit.json").write_text(json.dumps(edit,indent=2))
        runtime=root/"runtime"
        runtime.mkdir()
        (runtime/"config.toml").write_text(
            '[app]\nffmpeg_path = "/opt/homebrew/bin/ffmpeg"\n'
            'upload_post_auto_upload = false\nenable_redis = false\n')
        os.environ.update(MPT_HOME=str(runtime),IMAGEIO_FFMPEG_EXE=FF,
                          HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
        sys.path.insert(0,str(source))
        from app.services.video import render_image_zoom_video
        from app.models.schema import ImageMotion
        args,filters,labels=[],[],[]
        for index,row in enumerate(edit["shots"]):
            raw=checked_bytes(prepared/row["image"],32*1024*1024)
            require_digest(raw,row["image_sha256"])
            image=root/row["image"]
            image.write_bytes(raw)
            clip=Path(render_image_zoom_video(str(image),row["zoom_seconds"],ImageMotion.zoom))
            if not clip.is_file() or clip.parent.resolve()!=root:
                raise ValueError("Unexpected upstream clip output")
            args+=["-i",str(clip)]
            # Upstream outputs 30fps. Trim to the observed beat, preserve composition.
            filters.append(f"[{index}:v]fps={FPS},trim=end_frame={row['frames']},"
                           "setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=decrease:"
                           "force_divisible_by=2,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,"
                           f"setsar=1,format=yuv420p[v{index}]")
            labels.append(f"[v{index}]")
        filters.append("".join(labels)+f"concat=n={len(labels)}:v=1:a=0[video]")
        voice=root/"narration.wav"
        raw=checked_bytes(prepared/"speech/narration.wav",64*1024*1024)
        require_digest(raw,edit["audio_sha256"])
        voice.write_bytes(raw)
        srt=root/"captions.srt"
        raw=checked_bytes(timed/"captions.srt",65536)
        require_digest(raw,edit["caption_sha256"])
        srt.write_bytes(raw)
        target=root/"preview.mp4"
        n=len(labels)
        subprocess.run([FF,"-nostdin","-v","error","-n",*args,"-i",str(voice),
                        "-i",str(srt),"-filter_complex",";".join(filters),"-map","[video]",
                        "-map",f"{n}:a:0","-map",f"{n+1}:s:0","-c:v","libx264",
                        "-preset","slow","-crf","17","-r",str(FPS),"-c:a","aac",
                        "-b:a","256k","-c:s","mov_text","-metadata:s:s:0","language=eng",
                        "-movflags","+faststart",str(target)],check=True,timeout=300)
        result=inspect(target,srt,aspect="16:9",binary_dir="/opt/homebrew/bin",narration=voice)
        probe=json.loads(subprocess.check_output([PROBE,"-v","error","-count_frames",
            "-select_streams","v:0","-show_entries","stream=nb_read_frames,avg_frame_rate",
            "-of","json",str(target)],timeout=120))["streams"][0]
        if (int(probe["nb_read_frames"])!=sum(row["frames"] for row in edit["shots"])
                or probe["avg_frame_rate"]!=f"{FPS}/1"):
            raise ValueError("Rendered frame count differs from speech-aligned edit")
        if build(plan,prepared,timed,scene=scene)!=edit:
            raise ValueError("Source evidence changed during render")
        result.update(schema="penny.speech-aligned-preview/v1",shots=n,
                      edit_sha256=sha256((root/"edit.json").read_bytes()).hexdigest(),
                      frames=int(probe["nb_read_frames"]),perceptual_review="not_run",
                      native_accepted=False,publication_authorized=False)
        (root/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Speech-aligned render stopped; retain original preview")
        raise


def main(argv=None):
    try:
        parser=argparse.ArgumentParser(description=__doc__)
        for name in ("source","plan","prepared","timed","output"):
            parser.add_argument(name)
        parser.add_argument("--scene",type=int,default=1,
                            help="Storyboard scene number; default preserves opening behavior")
        args=parser.parse_args(argv)
        if args.scene<1:
            parser.error("--scene must be positive")
        logging.basicConfig(level=logging.INFO)
        result=render(args.source,args.plan,args.prepared,args.timed,args.output,scene=args.scene)
        print(json.dumps(result,indent=2))
    except Exception:
        logger.exception("Scene renderer command failed")
        raise


if __name__=="__main__":
    main()
