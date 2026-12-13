"""Repair only observed zero-duration cues by joining adjacent recognized text."""
import logging
import re
from scripts.inspect_private_video import millis,cues

logger=logging.getLogger(__name__)
MAX_GAP_MS=500
MAX_JOIN_CHARS=160


def stamp(value):
    seconds,ms=divmod(value,1000)
    minutes,seconds=divmod(seconds,60)
    hours,minutes=divmod(minutes,60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def normalize(raw):
    """Return unchanged bytes if strict timing already passes.

    A zero-length cue cannot stand alone. Merge it with an adjacent
    observed interval, never invent words or extend beyond observed ends.
    Reject reversed, overlapping, distant or oversized joins.
    """
    try:
        if not 0<len(raw)<=65536:
            raise ValueError("Caption byte limit exceeded")
        rows=[]
        for block in re.split(r"\n[ \t]*\n",raw.decode("utf-8-sig").replace("\r\n","\n").strip()):
            lines=block.splitlines()
            if len(lines)<3 or lines[0]!=str(len(rows)+1):
                raise ValueError("Invalid caption sequence")
            start,end=map(millis,lines[1].split(" --> "))
            body="\n".join(lines[2:])
            if end<start or (rows and start<rows[-1][1]) or not body.strip():
                raise ValueError("Invalid or overlapping observed interval")
            rows.append((start,end,body))
        if not 1<=len(rows)<=60:
            raise ValueError("Caption count outside pilot bounds")
        if all(a<b for a,b,_ in rows):
            cues(raw)
            return raw
        out=[]
        for start,end,body in rows:
            if out and out[-1][0]==out[-1][1]:
                a,b,text=out.pop()
                if end==start or start-b>MAX_GAP_MS or len(text)+1+len(body)>MAX_JOIN_CHARS:
                    raise ValueError("Zero cue lacks nearby usable interval")
                out.append((a,end,text+" "+body))
            else:
                out.append((start,end,body))
        if out[-1][0]==out[-1][1]:
            a,b,text=out.pop()
            if not out or a-out[-1][1]>MAX_GAP_MS:
                raise ValueError("Trailing zero cue lacks nearby interval")
            p,q,prior=out.pop()
            if len(prior)+1+len(text)>MAX_JOIN_CHARS:
                raise ValueError("Joined caption too long")
            out.append((p,b,prior+" "+text))
        result=("\n".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
                            for i,(a,b,text) in enumerate(out,1))).encode("utf-8")
        cues(result)
        logger.info("Normalized %d observed cues to %d valid intervals",len(rows),len(out))
        return result
    except Exception:
        logger.exception("Caption timing normalization refused")
        raise
