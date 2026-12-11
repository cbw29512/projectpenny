"""Owner-side animated story renderer, with exact sample-derived scene durations."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import textwrap
import wave

from local_narration_captions import synthesize, RATE, stamp
from inspect_private_video import cues
from animated_story_frames import frame

logger=logging.getLogger(__name__)
FPS=12
FF="/opt/homebrew/bin/ffmpeg"
PROBE="/opt/homebrew/bin/ffprobe"


def story(path):
    with Path(path).open("rb") as src:
        raw=src.read(65537)
    if len(raw)>65536:
        raise ValueError("Story exceeds input limit")
    row=json.loads(raw)
    if (row.get("schema")!="penny.animated-story/v1" or row.get("fiction") is not True
            or not 8<=len(row["scenes"])<=50):
        raise ValueError("Invalid original fictional story")
    for scene in row["scenes"]:
        if (set(scene)!={"title","location","action","narration"}
                or scene["location"] not in {"home","street","cafe","office","shop","court","news"}
                or scene["action"] not in {"wake","walk","talk","react","phone"}
                or not 1<=len(scene["title"])<=45
                or not 40<=len(scene["narration"])<=1200):
            raise ValueError("Unsupported scene")
    return row


def render_scene(scene, speech, target, start, samples, index, total):
    """Render real animation to a bounded local encoder, without a shell."""
    count=((start+samples)*FPS+RATE-1)//RATE-(start*FPS+RATE-1)//RATE
    if not 1<=count<=FPS*90:
        raise ValueError("Scene duration outside bounds")
    rows=cues((speech/"captions.srt").read_bytes())
    cmd=[FF,"-nostdin","-v","error","-n","-f","rawvideo","-pixel_format","rgb24",
         "-video_size","960x540","-framerate",str(FPS),"-i","-","-an",
         "-vf","scale=1920:1080:flags=lanczos","-c:v","libx264","-preset","veryfast",
         "-crf","21","-threads","2","-pix_fmt","yuv420p",str(target)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(count):
            t=i/FPS
            beat=next((j for j,(a,b,_) in enumerate(rows) if a<=t*1000<b),len(rows)-1)
            proc.stdin.write(frame(scene,t,rows[beat][2],beat,index,total,samples/RATE).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120)!=0:
            raise RuntimeError("Scene encoding failed")
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    return rows


def render(path, output):
    try:
        data=story(path)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        total=0
        captions=[]
        video_files=[]
        with wave.open(str(root/"narration.wav"),"wb") as wav:
            wav.setparams((1,2,RATE,0,"NONE","not compressed"))
            for idx,scene in enumerate(data["scenes"],1):
                logger.info("Scene %d/%d: %s",idx,len(data["scenes"]),scene["title"])
                name=f"scene-{idx:02d}"
                script=root/(name+".json")
                lines=textwrap.wrap(scene["narration"],width=78,break_long_words=False,
                                    break_on_hyphens=False)
                script.write_text(json.dumps(lines),encoding="utf-8")
                speech=root/(name+"-speech")
                info=synthesize(script,speech)
                samples=info["samples"]
                target=root/(name+".mp4")
                rows=render_scene(scene,speech,target,total,samples,idx,len(data["scenes"]))
                with wave.open(str(speech/"narration.wav"),"rb") as src:
                    wav.writeframesraw(src.readframes(samples))
                offset=total*1000//RATE
                for a,b,line in rows:
                    # Cues are rounded down by the original PCM-based generator.
                    captions.append(f"{len(captions)+1}\n{stamp((offset+a)*RATE//1000)} --> "
                                    f"{stamp((offset+b)*RATE//1000)}\n{line}\n")
                total+=samples
                video_files.append(target.name)
        if not 480*RATE<=total<=900*RATE:
            raise ValueError(f"Actual narration is {total/RATE:.2f}s, outside 8–15 min")
        (root/"captions.srt").write_text("\n".join(captions),encoding="utf-8")
        (root/"scenes.txt").write_text("".join(f"file '{name}'\n" for name in video_files))
        final=root/"truth-day.mp4"
        subprocess.run([FF,"-nostdin","-v","error","-n","-f","concat","-safe","1",
                        "-i",str(root/"scenes.txt"),"-i",str(root/"narration.wav"),
                        "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac",
                        "-b:a","160k","-movflags","+faststart",str(final)],
                        check=True,timeout=300)
        subprocess.run([FF,"-nostdin","-v","error","-xerror","-i",str(final),
                        "-f","null","-"],check=True,timeout=300)
        meta=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams",
                    "-show_format","-of","json",str(final)],timeout=30))
        streams={s["codec_type"]:s for s in meta["streams"]}
        duration=float(meta["format"]["duration"])
        if (not 480<=duration<=900.2 or abs(duration-total/RATE)>1
                or (streams["video"]["width"],streams["video"]["height"])!=(1920,1080)):
            raise ValueError("Final media does not match duration and resolution contract")
        with final.open("rb") as src:
            digest=sha256()
            for chunk in iter(lambda:src.read(1024*1024),b""):
                digest.update(chunk)
        report={"title":data["title"],"seconds":duration,"scenes":len(video_files),
                "captions":len(captions),"sha256":digest.hexdigest(),"preview":str(final),
                "native_accepted":False,"publication_authorized":False}
        (root/"report.json").write_text(json.dumps(report,indent=2))
        return report
    except Exception:
        logger.exception("Private animated story stopped; retain scene evidence")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("story")
    parser.add_argument("output")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(render(args.story,args.output),indent=2))
