"""Server-rendered, authenticated dashboard; no external scripts or services."""
import html
import logging
from urllib.parse import quote

from penny_originals.dashboard_state import load_dashboard
from penny_originals.progress_view import render_progress, PROGRESS_STYLE

LOG = logging.getLogger(__name__)
STYLE = """
:root{color-scheme:dark;--base:#0b111c;--panel:#141d2b;--line:#293649;
--ink:#eef4ff;--muted:#a6b7ce;--accent:#78cbb5}
*{box-sizing:border-box}body{margin:0;background:var(--base);color:var(--ink);
font:15px/1.5 system-ui,-apple-system,BlinkMacSystemFont,sans-serif}
main{max-width:1200px;margin:auto;padding:32px 24px 60px}header{display:flex;
gap:24px;align-items:center;justify-content:space-between;margin-bottom:30px}
h1{font-size:32px;line-height:1.1;letter-spacing:-.03em;margin:0}
.subtitle{margin:8px 0 0;color:var(--muted)}.refresh{border:1px solid var(--line);
border-radius:9px;padding:9px 14px;color:var(--ink);text-decoration:none;white-space:nowrap}
.summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:28px}
.metric{display:block;padding:16px 19px;background:var(--panel);border:1px solid var(--line);
border-radius:13px;text-decoration:none;color:var(--ink)}.metric strong{display:block;font-size:30px}
.metric span{color:var(--muted);font-weight:600}.metric:hover,.refresh:hover{border-color:var(--accent)}
section{margin:26px 0}h2{display:flex;align-items:center;gap:10px;font-size:21px;margin:0 0 12px}
.count{border-radius:99px;padding:2px 9px;font-size:13px;background:#273449;color:var(--ink)}
.list{display:grid;gap:10px}.card{display:flex;gap:16px;align-items:center;
background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;color:var(--ink)}
.thumb{width:112px;height:75px;object-fit:cover;background:#0b111c;border-radius:7px;flex:none}
.content{min-width:0;flex:1}.title{font-size:17px;font-weight:650;color:var(--ink);
text-decoration:none;overflow-wrap:anywhere}.title:hover{text-decoration:underline}
.detail{margin:7px 0 0;color:var(--muted);overflow-wrap:anywhere;white-space:pre-wrap}
.meta{font-size:12px;color:var(--muted);margin-top:8px;overflow-wrap:anywhere}
.status{display:inline-block;font-size:12px;font-weight:700;border-radius:7px;padding:5px 9px;
white-space:normal;background:#26354a;color:#c3d8f2}
.status.awaiting_owner{background:#20483c;color:#a9efcc}
.status.changes_requested{background:#493b20;color:#ffdb97}
.status.running{background:#21483c;color:#a9efcc}
.status.blocked,.status.triage,.status.unknown{background:#493b20;color:#ffdb97}
.status.approved{background:#20483c;color:#a9efcc}
.status.disapproved,.status.rejected{background:#412f38;color:#f2b9c7}
.open{color:var(--accent);font-weight:650;text-decoration:none;white-space:nowrap}
.empty{padding:21px;color:var(--muted);border:1px dashed var(--line);border-radius:12px;margin:0}
.other{margin:28px 0;color:var(--muted)}.other summary{cursor:pointer;padding:10px 0;font-weight:600}
.other .list{margin-top:10px}
.notice{border-left:3px solid #ffdb97;padding:10px 13px;background:#2e2923;color:#ffdb97}
@media(max-width:620px){main{padding:20px 14px}h1{font-size:27px}.summary{gap:7px;grid-template-columns:repeat(2,minmax(0,1fr))}
.metric{padding:12px}.metric strong{font-size:24px}.card{flex-wrap:wrap;gap:10px}
.thumb{width:86px;height:59px}.content{flex-basis:65%}.detail{font-size:14px}}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def card(item):
    """Show the persisted owner decision and handoff, not invented production progress."""
    url = "/review/" + quote(item.job_id, safe="") if item.job_id else ""
    img = ""
    if item.thumbnail:
        src = "/asset/" + quote(item.job_id, safe="") + "/" + quote(item.thumbnail, safe="/")
        img = f'<a href="{esc(url)}"><img class="thumb" src="{esc(src)}" alt="Contact sheet" loading="lazy"></a>'
    detail = f'<p class="detail">{esc(item.detail)}</p>' if item.detail else ""
    failure = f'<p class="notice">{esc(item.failure_note)}</p>' if item.failure_note else ""
    metadata = " · ".join(esc(value) for value in (item.task_id, item.updated_at) if value)
    if metadata:
        metadata = f'<p class="meta">{metadata}</p>'
    action = "Review" if item.status == "Ready for review" else "View details"
    title = (f'<a class="title" href="{esc(url)}">{esc(item.title)}</a>'
             if url else f'<span class="title">{esc(item.title)}</span>')
    link = f'<a class="open" href="{esc(url)}">{action} &rarr;</a>' if url else ""
    replacements = "".join(
        f'<p><a class="open" href="/review/{esc(quote(replacement, safe=""))}">Open revised video: {esc(replacement)} &rarr;</a></p>'
        for replacement in item.replacement_job_ids
    )
    return (
        f'<article class="card" data-state="{esc(item.state)}">{img}<div class="content">'
        f'{title}<div>'
        f'<span class="status {esc(item.worker_status or item.state.lower())}">{esc(item.status)}</span></div>'
        f'{detail}{failure}{render_progress(item)}{metadata}{replacements}</div>{link}</article>'
    )


def section(section_id, title, items, empty):
    body = "".join(card(item) for item in items) if items else f'<p class="empty">{esc(empty)}</p>'
    return (f'<section id="{section_id}"><h2>{esc(title)} <span class="count">{len(items)}</span></h2>'
            f'<div class="list">{body}</div></section>')


def render_dashboard(root):
    try:
        data = load_dashboard(root)
        sections = (
            ("review", "Needs Your Review", data.review, "No videos waiting for review."),
            ("working", "Working Queue", data.working, "No confirmed working or queued production jobs."),
            ("attention", "Needs Attention", data.attention, "No known blocked or unconfirmed production jobs."),
            ("finished", "Finished", data.finished, "No verified revision handoffs or closed owner reviews yet."),
        )
        stats = "".join(f'<a class="metric" href="#{key}"><strong>{len(items)}</strong>'
                        f'<span>{esc(title)}</span></a>' for key, title, items, _ in sections)
        running = sum(item.worker_status == "running" for item in data.working)
        fresh = data.board_note.startswith("Worker board refreshed ")
        summary = (f"{running} running reported; {len(data.working) - running} waiting or in worker review."
                   if fresh else "Current running count unavailable. Only recorded queued requests are shown.")
        content = "".join(section(*entry) for entry in sections)
        notice = (f'<p class="notice">{data.unreadable} unreadable review package(s). Check server logs.</p>'
                  if data.unreadable else "")
        other_running = sum(item.worker_status == "running" for item in data.other)
        other_status = f"{other_running} running" if fresh else "current status unconfirmed"
        other = (
            f'<details class="other"><summary>Other Hermes board tasks ({len(data.other)})'
            f' - {other_status}</summary><p class="meta">These tasks are outside the current production review queue. No tasks were cancelled or changed.</p>'
            f'<div class="list">{"".join(card(item) for item in data.other)}</div></details>'
            if data.other else ""
        )
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="refresh" content="15"><title>Penny Review</title>'
            f'<style>{STYLE}{PROGRESS_STYLE}</style></head><body><main>'
            '<header><div><h1>Penny Review</h1><p class="subtitle">Production and owner review</p></div>'
            '<a class="refresh" href="/">Refresh</a></header>'
            f'<nav class="summary" aria-label="Queue totals">{stats}</nav>{notice}'
            f'<p class="meta">{esc(data.board_note.rstrip("."))}. {esc(summary)}</p>'
            '<p class="meta">Page refreshes every 15 seconds. Running is a worker report, not proof of rendering.</p>'
            f'{content}{other}' 
            '</main></body></html>'
        )
    except (OSError, ValueError, TypeError):
        LOG.exception("Dashboard rendering failed")
        raise
