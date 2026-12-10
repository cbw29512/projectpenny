"""Upgrade the existing v2 SSH card projection without changing its authority."""
import ast
import logging

from patch_active_queue_admission import replace

logger=logging.getLogger(__name__)


def patch_evidence(source,helper):
    try:
        tree=ast.parse(source)
        remote=next(n for n in tree.body if isinstance(n,ast.Assign) and
            any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
        body=ast.literal_eval(remote.value)
        if "penny-native-cards/v2" not in body:
            raise ValueError("Expected deployed v2 native card reader")
        # Keep the established read-only SQLite and policy admission path.
        body=replace(body,"    rows = conn.execute(",
            "    conn.row_factory = None\n    conn.execute('BEGIN')\n    rows = conn.execute(")
        marker="    print(json.dumps(dict(schema='penny-native-cards/v2', sampled_at=int(time.time()), cards=cards)))"
        body=replace(body,marker,
            "    import sys\n"
            "    sys.path.insert(0,str(Path.home()/'.hermes/hermes-agent'))\n"
            "    from hermes_cli import kanban_db as kb\n"
            "    from penny.qc.bound_runtime_policy import load_policy\n"
            "    from penny.qc.review_recovery import reconcile_review\n"
            "    conn.row_factory=sqlite3.Row\n"
            "    sampled=int(time.time())\n"
            "    for card in cards:\n"
            "        card.update(card_evidence(conn,card,sampled,kb=kb,load=load_policy,reconcile=reconcile_review))\n"
            "    print(json.dumps(dict(schema='penny-native-cards/v3',sampled_at=sampled,cards=cards)))")
        body=helper+"\n"+body
        compile(body,"remote card evidence","exec")
        lines=source.splitlines(keepends=True)
        source="".join(lines[:remote.lineno-1])+ "REMOTE = "+repr(body)+"\n"+"".join(lines[remote.end_lineno:])
        source=source.replace("penny-native-cards/v2","penny-native-cards/v3")
        source=replace(source,'{"id","title","status","assignee","admission"}',
            '{"id","title","status","assignee","admission","receipt","input_requested"}')
        source=replace(source,'            if card["id"] in seen',
            '            if (card["receipt"] not in ("pass","fail","unverified","not_applicable")\n'
            '                    or type(card["input_requested"]) is not bool\n'
            '                    or (card["receipt"]=="pass" and card["status"]!="done")\n'
            '                    or (card["receipt"]=="fail" and card["status"] not in ("ready","todo"))\n'
            '                    or (card["input_requested"] and card["status"] not in ("blocked","triage"))):\n'
            '                raise ValueError("Invalid per-card evidence")\n'
            '            if card["id"] in seen')
        compile(source,"native card reader","exec")
        return source
    except Exception:
        logger.exception("Native evidence projection source refused")
        raise


def patch_lanes(js):
    """Keep native card status; move only independently verified verdicts."""
    js=replace(js,"feed?.schema==='penny-native-cards/v2'",
               "feed?.schema==='penny-native-cards/v3'")
    js=replace(js,"    buckets[lane].push(row);",
        "    if(status==='done'&&row.receipt==='pass')lane='pass';\n"
        "    if(['ready','todo'].includes(status)&&row.receipt==='fail')lane='rework';\n"
        "    buckets[lane].push(row);")
    js=replace(js,"(key==='pass'?'—':rows.length)","rows.length")
    js=replace(js,"    else if(key==='pass')lane.append(make('small','penny-flex-empty','Verified per-card receipts not connected'));\n","")
    js=replace(js,"const detail=row.status==='blocked'&&row.admission==='policy_missing'?",
        "const detail=row.receipt==='pass'?'QC accepted · receipt verified':\n"
        "          row.receipt==='fail'?'QC failed · correction requested':\n"
        "          row.status==='blocked'&&row.admission==='policy_missing'?")
    js=replace(js,"feed.cards.length+' native cards · '",
               "feed.cards.length+' production cards · '")
    return js
