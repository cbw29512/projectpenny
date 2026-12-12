"""Inspect an authorized web candidate as static bytes, never run its scripts.

Use the existing secure workspace snapshot. Static control identities guide
a future trusted browser case mapping; they are not evidence of execution.
"""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
import logging
from pathlib import Path
import sys

logger=logging.getLogger(__name__)
MAX_BYTES=256*1024
MAX_CONTROLS=200


class Controls(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]
        self.ids=set()
        self.duplicates=set()

    def handle_starttag(self,tag,attrs):
        fields=dict(attrs)
        ident=fields.get("id")
        if ident is not None:
            if ident in self.ids:
                self.duplicates.add(ident)
            self.ids.add(ident)
        if ident is not None or tag in ("input","button","select","textarea","form","output","label"):
            if len(self.rows)>=MAX_CONTROLS:
                raise ValueError("Too many static controls")
            row={"tag":tag}
            for key in ("id","name","type","for","role","aria-label","aria-live"):
                value=fields.get(key)
                if value is not None:
                    if len(value)>160 or any(ord(c)<32 or ord(c)==127 for c in value):
                        raise ValueError("Invalid static control metadata")
                    row[key]=value
            self.rows.append(row)


def inspect_candidate(artifacts,entry):
    try:
        if entry not in artifacts or not entry.lower().endswith(".html"):
            raise ValueError("Explicit HTML entry required")
        if not 1<=len(artifacts)<=8 or any(type(raw) is not bytes for raw in artifacts.values()):
            raise ValueError("Bounded immutable artifact snapshot required")
        if sum(map(len,artifacts.values()))>MAX_BYTES:
            raise ValueError("Snapshot exceeds inspection limit")
        parser=Controls()
        parser.feed(artifacts[entry].decode("utf-8",errors="strict"))
        parser.close()
        return {"schema":"penny.web-candidate-controls/v1","entry":entry,
            "artifacts":[{"path":p,"bytes":len(raw),"sha256":sha256(raw).hexdigest()}
                         for p,raw in sorted(artifacts.items())],
            "controls":parser.rows,"duplicate_ids":sorted(parser.duplicates),
            "execution_verified":False,"product_accepted":False}
    except Exception:
        logger.exception("Static web candidate inspection refused")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",type=Path,required=True)
    parser.add_argument("--entry",required=True)
    parser.add_argument("--artifact",action="append",default=[])
    args=parser.parse_args()
    try:
        live=Path.home()/".hermes/hermes-agent"
        if live.resolve(strict=True)!=live:
            raise ValueError("Unexpected installed runtime")
        sys.path.insert(0,str(live))
        from penny.qc.common import ValidationLimits
        from penny.qc.workspace_capture import snapshot_workspace
        paths=[args.entry,*args.artifact]
        if len(paths)!=len(set(paths)):
            raise ValueError("Duplicate artifact path")
        limits=ValidationLimits(MAX_BYTES,8,MAX_BYTES,MAX_BYTES,32,32,32,32,32,1000,240)
        captured=snapshot_workspace(args.workspace,frozenset(paths),limits=limits)
        print(json.dumps(inspect_candidate(captured,args.entry),indent=2))
        return 0
    except Exception:
        logger.exception("Owner web inspection stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
