"""Stage narrowly scoped kiosk routes; reject unrecognized deployed source."""
import argparse
import logging
from pathlib import Path
import re

def patch(source):
    try:
        replacements = {
            "json.dumps(self.server.brain_health.snapshot())":
                'json.dumps(with_department(self.server.brain_health.snapshot(), "research"))',
            "json.dumps(hermes_snapshot())":
                'json.dumps(with_department(hermes_snapshot(), "owner_escalations"))',
        }
        if "with_department" in source:
            raise ValueError("Department routes already installed")
        for old,new in replacements.items():
            if source.count(old)!=1:
                raise ValueError("Missing exact kiosk API anchor: "+old)
            source=source.replace(old,new,1)
        # Reuse the actual deployed static allowlist entry, never a broad directory route.
        matches=[line for line in source.splitlines(keepends=True)
                 if re.search(r'["\']/command-center-monitor\.mjs["\']\s*:',line)
                 and "kiosk/command-center-monitor.mjs" in line]
        if len(matches)!=1 or not matches[0].rstrip().endswith(","):
            raise ValueError("Static route anchor missing")
        anchor=matches[0]
        source=source.replace(anchor,anchor+anchor.replace("command-center-monitor","research-state")
                              +anchor.replace("command-center-monitor","research-view"),1)
        # The deployed module already imports its local Hermes adapter.
        lines=source.splitlines(keepends=True)
        anchors=[i for i,line in enumerate(lines) if re.match(r"^from \.kiosk_hermes import ",line)]
        if len(anchors)!=1:
            raise ValueError("Kiosk import anchor missing")
        lines.insert(anchors[0]+1,"from .department_feed import with_department\n")
        result="".join(lines)
        compile(result,"<staged kiosk>","exec")
        return result
    except Exception:
        logging.exception("Kiosk route staging failed")
        raise

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    try:
        result=patch(args.source.read_text(encoding="utf-8"))
        with args.output.open("x",encoding="utf-8") as stream:
            stream.write(result)
        return 0
    except Exception:
        return 1

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
