"""Stage exact retained scene images with verified voice and captions."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.remux_timed_subtitles import checked_bytes,require_digest
from scripts.speech_aligned_opening import build

logger=logging.getLogger(__name__)


def prepare(plan,scene,voice_root,voice,timed,rows,root):
    try:
        root,voice_root=Path(root),Path(voice_root)
        audio=checked_bytes(voice_root/"speech/narration.wav",32*1024*1024)
        require_digest(audio,voice["mastered_sha256"])
        script=checked_bytes(voice_root/"script.json",16384)
        assets=[]
        for i,(shot,raw,decision) in enumerate(rows,1):
            if decision["action"]!="retain_candidate" or decision["shot"]!=shot:
                raise ValueError("Unretained artwork cannot enter assembly")
            require_digest(raw,decision["sha256"])
            assets.append((f"{i:02d}-{shot}-1.png",raw))
        report={"schema":"penny.private-opening-assembly/v1","voice":voice["mastered"],
                "images":[{"file":n,"sha256":sha256(raw).hexdigest()} for n,raw in assets],
                "private_visual_retained":True,"retained_decisions":[r[2] for r in rows],
                "artwork_accepted":False,"review_authenticated":False,
                "native_accepted":False,"publication_authorized":False}
        if root.exists():
            if (json.loads(checked_bytes(root/"report.json",65536))!=report
                    or checked_bytes(root/"speech/narration.wav",32*1024*1024)!=audio
                    or checked_bytes(root/"script.json",16384)!=script):
                raise ValueError("Existing scene preparation differs")
            for name,raw in assets:
                if checked_bytes(root/name,32*1024*1024)!=raw:
                    raise ValueError("Existing staged artwork differs")
        else:
            root.mkdir(mode=0o700)
            (root/"speech").mkdir()
            (root/"speech/narration.wav").write_bytes(audio)
            (root/"script.json").write_bytes(script)
            for name,raw in assets:
                (root/name).write_bytes(raw)
            (root/"report.json").write_text(json.dumps(report,indent=2))
        return build(plan,root,timed,scene=scene)
    except Exception:
        logger.exception("Scene preparation refused")
        raise
