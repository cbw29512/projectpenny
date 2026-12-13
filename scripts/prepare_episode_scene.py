"""Stage exact retained scene images with verified voice and captions."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.remux_timed_subtitles import checked_bytes,require_digest
from scripts.speech_aligned_opening import build
from scripts.cinematic_shot_graph import load_plan
from scripts.prepared_asset_staging import staged_directory

logger=logging.getLogger(__name__)


def prepare(plan,scene,voice_root,voice,timed,rows,root):
    try:
        root,voice_root=Path(root),Path(voice_root)
        audio=checked_bytes(voice_root/"speech/narration.wav",32*1024*1024)
        require_digest(audio,voice["mastered_sha256"])
        script=checked_bytes(voice_root/"script.json",16384)
        data=load_plan(plan)
        plan_hash=sha256(Path(plan).read_bytes()).hexdigest()
        expected=[s["id"] for s in data["shots"] if s["scene"]==scene]
        if not expected or [row[0] for row in rows]!=expected:
            raise ValueError("Retained artwork does not cover exact scene in order")
        assets=[]
        for i,(shot,raw,decision) in enumerate(rows,1):
            if (decision["action"]!="retain_candidate" or decision["shot"]!=shot
                    or decision["plan_sha256"]!=plan_hash
                    or decision["direction_sha256"]!=data["direction_sha256"]
                    or any(decision[k] is not False for k in
                           ("native_accepted","review_authenticated","publication_authorized"))):
                raise ValueError("Unretained artwork cannot enter assembly")
            require_digest(raw,decision["sha256"])
            assets.append((f"{i:02d}-{shot}-1.png",raw))
        report={"schema":"penny.private-opening-assembly/v1","voice":voice["mastered"],
                "images":[{"file":n,"sha256":sha256(raw).hexdigest()} for n,raw in assets],
                "private_visual_retained":True,"retained_decisions":[r[2] for r in rows],
                "artwork_accepted":False,"review_authenticated":False,
                "native_accepted":False,"publication_authorized":False}
        if root.is_symlink():
            raise ValueError("Unsafe prepared destination")
        if root.exists():
            if (json.loads(checked_bytes(root/"report.json",65536))!=report
                    or checked_bytes(root/"speech/narration.wav",32*1024*1024)!=audio
                    or checked_bytes(root/"script.json",16384)!=script):
                raise ValueError("Existing scene preparation differs")
            for name,raw in assets:
                if checked_bytes(root/name,32*1024*1024)!=raw:
                    raise ValueError("Existing staged artwork differs")
            return build(plan,root,timed,scene=scene)
        with staged_directory(root) as stage:
            (stage/"speech").mkdir()
            (stage/"speech/narration.wav").write_bytes(audio)
            (stage/"script.json").write_bytes(script)
            for name,raw in assets:
                (stage/name).write_bytes(raw)
            (stage/"report.json").write_text(json.dumps(report,indent=2))
            edit=build(plan,stage,timed,scene=scene)
            if edit["plan_sha256"]!=plan_hash:
                raise ValueError("Shot plan changed during staging")
        return edit
    except Exception:
        logger.exception("Scene preparation refused")
        raise
