"""Stage one explicit private assembly audition from existing verified opening assets."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import textwrap

from scripts.animated_story_contract import story
from scripts.cinematic_shot_graph import load_plan
from scripts.master_opening_voice import master
from scripts.selected_shot_artwork import selected
from scripts.local_narration_captions import stamp, RATE

logger=logging.getLogger(__name__)


def prepare(storyboard, plan_path, artwork, reference, transcript, output, choices):
    try:
        plan=load_plan(plan_path)
        shots=[s for s in plan["shots"] if s["scene"]==1]
        if len(choices)!=len(shots) or any(x not in ("1","2") for x in choices):
            raise ValueError("Choose one explicit original candidate per opening shot")
        report=json.loads((Path(artwork)/"report.json").read_text())
        images=[]
        for shot,variant in zip(shots,choices):
            filename=shot["id"]+"-"+variant+".png"
            rows=[r for r in report["candidates"] if r["shot"]==shot["id"] and r["file"]==filename]
            if len(rows)!=1:
                raise ValueError("Missing explicit candidate")
            raw=selected(plan_path,artwork,shot["id"],rows[0]["sha256"])
            images.append((filename,raw))
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        speech=root/"speech"
        speech.mkdir()
        stats=master(storyboard,reference,transcript,speech/"narration.wav")
        text=story(storyboard)["scenes"][0]["narration"]
        lines=textwrap.wrap(text,width=78,break_long_words=False,break_on_hyphens=False)
        (root/"script.json").write_text(json.dumps(lines),encoding="utf-8")
        # Only exact whole-clip timing is known for this previously generated
        # voice sample. Do not fabricate sentence/word alignment.
        end=stamp(int(stats["seconds"]*RATE))
        (speech/"captions.srt").write_text("1\n00:00:00,000 --> "+end+"\n"+
                                           "\n".join(lines)+"\n",encoding="utf-8")
        for index,(name,raw) in enumerate(images,1):
            (root/f"{index:02d}-{name}").write_bytes(raw)
        result={"schema":"penny.private-opening-assembly/v1","voice":stats,
                "images":[{"file":f"{index:02d}-{name}","sha256":sha256(raw).hexdigest()}
                          for index,(name,raw) in enumerate(images,1)],
                "caption_alignment":"whole_clip_only","artwork_accepted":False,
                "native_accepted":False,"publication_authorized":False}
        (root/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Private opening staging stopped; original assets retained")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","plan","artwork","reference","transcript","output"):
        parser.add_argument(name)
    parser.add_argument("choices",nargs="+")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(prepare(args.storyboard,args.plan,args.artwork,args.reference,
                             args.transcript,args.output,args.choices),indent=2))
