"""Replace placeholder captions with verified timed captions; no video/audio encode."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import subprocess

from scripts.inspect_private_video import inspect, MAX_BYTES
from scripts.local_narration_captions import read_segments
from scripts.reuse_mpt_subtitles import validate, REV

logger=logging.getLogger(__name__)


def checked_bytes(path, maximum):
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe artifact")
    with path.open("rb") as src:
        raw=src.read(maximum+1)
    if not 0<len(raw)<=maximum:
        raise ValueError("Artifact outside bounded size")
    return raw


def require_digest(raw, expected):
    if not re.fullmatch(r"[0-9a-f]{64}",expected) or sha256(raw).hexdigest()!=expected:
        raise ValueError("Artifact digest mismatch")


def stream_hashes(ffmpeg, video):
    # Hash encoded packet payloads, not the changing MP4 container bytes.
    result=subprocess.check_output([ffmpeg,"-nostdin","-v","error","-i",str(video),
        "-map","0:v:0","-map","0:a:0","-c","copy","-f","streamhash","-hash","sha256","-"],
        timeout=120).decode("ascii").splitlines()
    if len(result)!=2 or any(not re.fullmatch(r"[01],[va],SHA256=[a-f0-9]{64}",x)
                             for x in result):
        raise ValueError("Unexpected encoded stream hashes")
    return result


def remux(video, old_srt, speech, script, timed, expected_sha, output, *, binary_dir="/opt/homebrew/bin"):
    try:
        if binary_dir not in ("/usr/bin","/opt/homebrew/bin"):
            raise ValueError("Unsupported FFmpeg location")
        ffmpeg=str(Path(binary_dir)/"ffmpeg")
        video=Path(video).absolute()
        timed=Path(timed)
        audio=Path(speech)/"narration.wav"
        original=checked_bytes(video,MAX_BYTES)
        require_digest(original,expected_sha)
        before=inspect(video,old_srt,aspect="16:9",binary_dir=binary_dir,narration=audio)
        report=json.loads(checked_bytes(timed/"report.json",65536))
        if (report["schema"]!="penny.private-timed-subtitles/v1"
                or report["backend_revision"]!=REV or report["faster_whisper"]!="1.1.0"
                or report["duration_ms"]!=before["duration_ms"]):
            raise ValueError("Subtitle evidence does not describe original preview")
        require_digest(checked_bytes(audio,MAX_BYTES),report["audio_sha256"])
        raw=checked_bytes(timed/"transcribed.srt",65536)
        final=checked_bytes(timed/"captions.srt",65536)
        require_digest(raw,report["raw_sha256"])
        require_digest(final,report["caption_sha256"])
        narration=" ".join(read_segments(script))
        validate(raw,narration,report["duration_ms"])
        if len(validate(final,narration,report["duration_ms"]))!=report["cues"]:
            raise ValueError("Caption evidence count differs")
        hashes=stream_hashes(ffmpeg,video)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        srt=root/"captions.srt"
        srt.write_bytes(final)
        target=root/"preview.mp4"
        subprocess.run([ffmpeg,"-nostdin","-v","error","-n","-i",str(video),
            "-i",str(srt),"-map","0:v:0","-map","0:a:0","-map","1:s:0",
            "-c:v","copy","-c:a","copy","-c:s","mov_text","-metadata:s:s:0",
            "language=eng","-movflags","+faststart",str(target)],check=True,timeout=120)
        after=inspect(target,srt,aspect="16:9",binary_dir=binary_dir,narration=audio)
        if (stream_hashes(ffmpeg,target)!=hashes or after["duration_ms"]!=before["duration_ms"]
                or checked_bytes(video,MAX_BYTES)!=original):
            raise ValueError("Original encoded media or duration changed")
        require_digest(checked_bytes(audio,MAX_BYTES),report["audio_sha256"])
        result={**after,"schema":"penny.private-caption-remux/v1",
                "source_video_sha256":expected_sha,"encoded_stream_hashes":hashes,
                "audio_video_stream_copy_verified":True,"perceptual_review":"not_run",
                "native_accepted":False,"publication_authorized":False}
        (root/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Caption remux stopped; original preview preserved")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("video","old_srt","speech","script","timed","expected_sha","output"):
        parser.add_argument(name)
    parser.add_argument("--binary-dir",choices=("/usr/bin","/opt/homebrew/bin"),
                        default="/opt/homebrew/bin")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(remux(a.video,a.old_srt,a.speech,a.script,a.timed,a.expected_sha,
                           a.output,binary_dir=a.binary_dir),indent=2))
