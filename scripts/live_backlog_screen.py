"""Update only the deployed v4 floor; keep all native tasks and AI services intact."""
import argparse
import ast
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from active_screen_install import checked, install
from extend_active_backlog import extend
from patch_active_card_evidence import patch_lanes
from patch_active_queue_admission import patch_js
from stage_active_command_center import replace

logger=logging.getLogger(__name__)
SCRIPTS=Path(__file__).resolve().parent
CARD="studio/active_company_cards.py"
JS="web/app.js"
CSS="web/style.css"


def card_source(source):
    # Keep the exact v4 schema and evidence fields; sort by native priority.
    source=extend(source)
    tree=ast.parse(source)
    node=next(n for n in tree.body if isinstance(n,ast.Assign)
        and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
    body=ast.literal_eval(node.value)
    body=replace(body,"ORDER BY id LIMIT 201","ORDER BY priority DESC,title,id LIMIT 201")
    compile(body,"live backlog remote","exec")
    lines=source.splitlines(keepends=True)
    source="".join(lines[:node.lineno-1])+"REMOTE = "+repr(body)+"\n"+"".join(lines[node.end_lineno:])
    # Single-flight SSH fetch: a new observation may start every five seconds,
    # never overlap, and do not change the underlying time of observation.
    source=replace(source,"tick-_last_attempt>=15","tick-_last_attempt>=5")
    compile(source,CARD,"exec")
    return source


def floor_source():
    # Exact active renderer reconstructed from the already deployed v4 pipeline.
    return patch_lanes(patch_js((SCRIPTS/"active_company_cards.js").read_text())).replace(
        "feed?.schema==='penny-native-cards/v3'","feed?.schema==='penny-native-cards/v4'").rstrip()


def live_floor(prior):
    js=replace(prior,"if(status==='blocked'&&row.admission==='policy_missing')",
        "if(status==='blocked'&&row.admission==='policy_missing'&&!row.input_requested)")
    js=replace(js,"    if(status==='done'&&row.receipt==='pass')",
        "    if(row.input_requested)lane='attention';\n    if(status==='done'&&row.receipt==='pass')")
    js=replace(js,"feed.cards.length+' production cards · '+new Date(feed.sampled_at*1000).toLocaleTimeString()",
        "feed.cards.length+' production cards · '+buckets.queue.length+' queued / held · '+"
        "((now-feed.sampled_at>15)?'DELAYED · ':'LIVE · ')+Math.max(0,now-feed.sampled_at)+'s old · '+"
        "new Date(feed.sampled_at*1000).toLocaleTimeString()")
    js=replace(js,"  for(const [key,label] of lanes){",
        "  let queueList=null,queuePage=null;\n  for(const [key,label] of lanes){")
    js=replace(js,"    else{\n      // Rotate overflow",
        """    else if(key==='queue'){
      queueList=make('div','penny-live-queue-list');
      queuePage=make('small','penny-flex-page');
      lane.append(queueList,queuePage);
    }
    else{
      // Rotate overflow""")
    js=replace(js,"  root.replaceChildren(fragment);",
        """  root.replaceChildren(fragment);
  // Measure after layout so a small physical screen cannot hide overflow.
  // Compact fixed-height rows fit as many titles as the actual queue permits.
  if(queueList){
    const rows=buckets.queue;
    const width=queueList.clientWidth,height=queueList.clientHeight;
    const columns=width>=680?3:width>=340?2:1;
    const capacity=Math.max(1,Math.floor((height+4)/44))*columns;
    const pages=Math.max(1,Math.ceil(rows.length/capacity));
    const key=JSON.stringify([capacity,rows.map(c=>c.id)]);
    if(!pennyLiveQueueRotation||pennyLiveQueueRotation.key!==key){
      pennyLiveQueueRotation={key,page:0,at:now};
    }else if(now-pennyLiveQueueRotation.at>=5){
      pennyLiveQueueRotation.page=(pennyLiveQueueRotation.page+1)%pages;
      pennyLiveQueueRotation.at=now;
    }
    const page=pennyLiveQueueRotation.page;
    queueList.style.gridTemplateColumns='repeat('+columns+',minmax(0,1fr))';
    const start=page*capacity,end=Math.min(start+capacity,rows.length);
    for(const row of rows.slice(start,end)){
      const item=make('article','penny-live-queue-card');
      item.dataset.taskKey=JSON.stringify(['penny-business',row.id]);
      item.title=row.title;
      const held=row.status==='blocked';
      item.append(make('strong','',row.title),
        make('small','',held?'HELD · awaiting QC policy':row.status.toUpperCase()));
      queueList.append(item);
    }
    queuePage.textContent=(start+1)+'–'+end+' of '+rows.length+
      (pages>1?' · Page '+(page+1)+' / '+pages+' · auto-rotate':' · all queued cards');
  }""")
    return "let pennyLiveQueueRotation=null;\n"+js


def stage(root,previous,work,*,apply=False):
    try:
        if root==work or work.is_relative_to(root) or root.is_relative_to(work):
            raise ValueError("Separate private stage required")
        original={name:checked(root,name).read_bytes() for name in (CARD,JS,CSS)}
        for name in (CARD,JS):
            if original[name]!=(previous/"stage"/name).read_bytes():
                raise ValueError("Installed v4 predecessor differs: "+name)
        prior=floor_source()
        desired={CARD:card_source(original[CARD].decode()),
                 JS:replace(original[JS].decode(),prior,live_floor(prior)),
                 CSS:original[CSS].decode()+"\n"+(SCRIPTS/"live_backlog_screen.css").read_text()}
        # Keep Research role attribution aligned with the native profile name.
        desired[JS]=replace(desired[JS],"c.status==='running'&&c.assignee===role",
            "c.status==='running'&&c.assignee===(role==='research'?'penny-research':role)")
        desired[JS]=replace(desired[JS],"c.assignee===role&&['ready','todo','scheduled','triage']",
            "c.assignee===(role==='research'?'penny-research':role)&&['ready','todo','scheduled','triage']")
        for name,value in desired.items():
            target=work/"stage"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(value,encoding="utf-8")
        subprocess.run(["node","--check",str(work/"stage"/JS)],check=True,timeout=15)
        (work/"files.json").write_text(json.dumps(list(desired)))
        if apply:
            install(root,work,originals={n:sha256(b).hexdigest() for n,b in original.items()})
        return {"status":"installed" if apply else "staged","files":list(desired),
                "schema":"penny-native-cards/v4","min_refresh_seconds":5,
                "native_tasks_changed":False,"ai_services_changed":False}
    except Exception:
        logger.exception("Live backlog screen update refused")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","previous","work"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    try:
        print(json.dumps(stage(*(getattr(args,n).resolve(strict=True)
            for n in ("root","previous","work")),apply=args.apply)))
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
