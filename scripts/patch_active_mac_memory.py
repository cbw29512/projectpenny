"""Extend the verified v3 physical screen with read-only Mac memory evidence."""
import argparse
import ast
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from active_screen_install import checked,install
from stage_active_command_center import replace

logger=logging.getLogger(__name__)
REPO=Path(__file__).resolve().parents[1]
CARD="studio/active_company_cards.py"
JS="web/app.js"
SUPPORT="studio/mac_memory_telemetry.py"


def patch_card(source,helper):
    try:
        tree=ast.parse(source)
        remote=next(n for n in tree.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
        body=ast.literal_eval(remote.value)
        marker="    print(json.dumps(dict(schema='penny-native-cards/v3',sampled_at=sampled,cards=cards)))"
        body=replace(body,"with sqlite3.connect(p.as_uri()",
            "mac_memory=observe_mac_memory()\nwith sqlite3.connect(p.as_uri()")
        body=replace(body,marker,
            "    print(json.dumps(dict(schema='penny-native-cards/v4',sampled_at=sampled,cards=cards,mac_memory=mac_memory)))")
        body=helper+"\n"+body
        compile(body,"remote memory/card sample","exec")
        lines=source.splitlines(keepends=True)
        source="".join(lines[:remote.lineno-1])+"REMOTE = "+repr(body)+"\n"+"".join(lines[remote.end_lineno:])
        source=replace(source,"from threading import Lock, Thread",
            "from threading import Lock, Thread\nfrom mac_memory_telemetry import validate_memory")
        source=replace(source,'{"schema", "sampled_at", "cards"}',
            '{"schema", "sampled_at", "cards", "mac_memory"}')
        source=replace(source,'row["schema"] != "penny-native-cards/v3"',
            'row["schema"] != "penny-native-cards/v4"')
        # Bad memory data must never invalidate independently verified task data.
        source=replace(source,"        return row\n",
            '        return {**row,"mac_memory":validate_memory(row["mac_memory"],now) if row["mac_memory"] is not None else None}\n')
        compile(source,CARD,"exec")
        return source
    except Exception:
        logger.exception("Card memory extension refused")
        raise


def patch_display(source,helper):
    try:
        marker="feed?.schema==='penny-native-cards/v3'"
        if source.count(marker)!=2 or "function pennyRenderMacMemory(" in source:
            raise ValueError("Expected two active v3 renderer checks")
        source=source.replace(marker,"feed?.schema==='penny-native-cards/v4'")
        source=replace(source,"  pennyOpsHideBusiness();",
            "  pennyRenderMacMemory(view.feed?.mac_memory,Math.floor(Date.now()/1000));\n  pennyOpsHideBusiness();")
        return helper+"\n"+source
    except Exception:
        logger.exception("Memory display extension refused")
        raise


def stage(root,previous,work,*,apply=False):
    try:
        if root==work or work.is_relative_to(root) or root.is_relative_to(work):
            raise ValueError("Use a separate private stage directory")
        original={name:checked(root,name).read_bytes() for name in (CARD,JS)}
        for name,raw in original.items():
            if (previous/"stage"/name).read_bytes()!=raw:
                raise ValueError("Installed verified predecessor differs: "+name)
        helper=(REPO/"scripts/mac_memory_telemetry.py").read_text()
        desired={CARD:patch_card(original[CARD].decode(),helper),
            JS:patch_display(original[JS].decode(),(REPO/"scripts/mac_memory_display.js").read_text()),
            SUPPORT:helper}
        folder=work/"stage"
        folder.mkdir(mode=0o700)
        for name,value in desired.items():
            dest=folder/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(value,encoding="utf-8")
            if name.endswith(".py"):
                compile(value,name,"exec")
        subprocess.run(["node","--check",str(folder/JS)],check=True,timeout=15)
        (work/"files.json").write_text(json.dumps(list(desired)))
        if apply:
            install(root,work,originals={name:sha256(raw).hexdigest() for name,raw in original.items()})
        return {"status":"installed" if apply else "staged","schema":"penny-native-cards/v4",
                "files":list(desired),"ai_services_changed":False}
    except Exception:
        logger.exception("Memory-only screen update stopped")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","previous","work"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    try:
        print(json.dumps(stage(*(getattr(args,k).resolve(strict=True)
            for k in ("root","previous","work")),apply=args.apply)))
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
