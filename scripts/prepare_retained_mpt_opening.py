"""Reuse qualified narration/captions and stage the exact retained opening."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.mlx_retained_opening import retained
from scripts.speech_aligned_opening import build
from scripts.prepared_asset_staging import staged_directory
from scripts.remux_timed_subtitles import checked_bytes,require_digest

logger=logging.getLogger(__name__)


def prepare(plan,originals,reviews,batch,previous_prepared,timed,previous_edit,output,
            *,retained_shot,retained_first,retained_second):
    try:
        options=dict(retained_shot=retained_shot,retained_first=retained_first,
                     retained_second=retained_second)
        rows=retained(plan,originals,reviews,batch,**options)
        old=Path(previous_prepared)
        # Exact historical edit validates the already qualified voice, cue
        # mapping, captions and original image evidence, without inference.
        edit_raw=checked_bytes(previous_edit,65536)
        old_edit=json.loads(edit_raw)
        if build(plan,old,timed)!=old_edit:
            raise ValueError("Previous speech alignment evidence differs")
        prep_raw=checked_bytes(old/"report.json",65536)
        require_digest(prep_raw,old_edit["prepared_report_sha256"])
        prep=json.loads(prep_raw)
        script=checked_bytes(old/"script.json",65536)
        audio=checked_bytes(old/"speech/narration.wav",64*1024*1024)
        require_digest(audio,old_edit["audio_sha256"])
        if [r[0] for r in rows]!=[r["shot"] for r in old_edit["shots"]]:
            raise ValueError("Retained artwork does not match speech beats")
        root=Path(output)
        with staged_directory(root) as stage:
            (stage/"speech").mkdir()
            (stage/"speech/narration.wav").write_bytes(audio)
            (stage/"script.json").write_bytes(script)
            images=[]
            for index,(shot,raw,decision) in enumerate(rows,1):
                name=f"{index:02d}-{shot}-1.png"
                require_digest(raw,decision["sha256"])
                (stage/name).write_bytes(raw)
                images.append({"file":name,"sha256":decision["sha256"]})
            result={**prep,"images":images,"artwork_accepted":False,
                    "native_accepted":False,"publication_authorized":False,
                    "private_visual_retained":True,"review_authenticated":False,
                    "source_edit_sha256":sha256(edit_raw).hexdigest(),
                    "source_batch_sha256":sha256(checked_bytes(Path(batch)/"report.json",262144)).hexdigest(),
                    "retained_decisions":[r[2] for r in rows]}
            (stage/"report.json").write_text(json.dumps(result,indent=2))
            new_edit=build(plan,stage,timed)
            if any(new_edit[k]!=old_edit[k] for k in
                   ("fps","duration_ms","plan_sha256","audio_sha256",
                    "caption_sha256","subtitle_report_sha256")):
                raise ValueError("Speech or caption evidence changed")
            def timing(edit):
                return [{k:v for k,v in r.items() if k not in ("image","image_sha256")}
                        for r in edit["shots"]]
            if timing(new_edit)!=timing(old_edit):
                raise ValueError("Speech-derived cut timing changed")
            if retained(plan,originals,reviews,batch,**options)!=rows:
                raise ValueError("Retained artwork changed during staging")
            (stage/"verified-edit.json").write_text(json.dumps(new_edit,indent=2))
        return result
    except Exception:
        logger.exception("Retained opening staging stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","batch","previous_prepared",
                 "timed","previous_edit","output"):
        parser.add_argument(name)
    for name in ("retained-shot","retained-first","retained-second"):
        parser.add_argument("--"+name,required=True)
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(prepare(a.plan,a.originals,a.reviews,a.batch,a.previous_prepared,
         a.timed,a.previous_edit,a.output,retained_shot=a.retained_shot,
         retained_first=a.retained_first,retained_second=a.retained_second),indent=2))
