"""Owner-only review page; reuse dashboard styling and existing decision endpoint."""
import logging
from urllib.parse import quote

from penny_originals.dashboard_view import STYLE, esc

LOG = logging.getLogger(__name__)
DETAIL_STYLE = """
.review-head{margin:0 0 20px}.review-head h1{margin-top:12px}
.review-grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(260px,1fr);gap:18px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:18px}
video,.contact-sheet{width:100%;max-height:66vh;object-fit:contain;background:#080c13;border-radius:8px}
textarea{display:block;border:1px solid var(--line);background:#0e1623;color:var(--ink);
width:100%;min-height:90px;padding:10px;border-radius:8px;font:inherit;resize:vertical}
button{display:block;width:100%;padding:11px;border:0;border-radius:8px;
font:inherit;font-weight:700;cursor:pointer;background:#83d0b7;color:#13281f}
button.secondary{background:#31445e;color:var(--ink)}button.danger{background:#522e3a;color:#ffd8e1}
form{margin-bottom:15px}label{display:block;font-weight:600;margin:0 0 6px}
form textarea+button{margin-top:10px}.assets{display:flex;gap:12px;flex-wrap:wrap}
.assets a,.back{color:var(--accent);text-decoration:none}.assets a:hover,.back:hover{text-decoration:underline}
@media(max-width:760px){.review-grid{grid-template-columns:1fr}}
"""


def render_detail(review, single, reviewable=True, assets_available=True):
    """Render read-only review assets and the existing audited decision forms."""
    try:
        title = esc(review["title"])
        job_id = review["job_id"]
        prefix = "/asset" if single else "/asset/" + quote(job_id, safe="")

        def asset(key):
            return esc(prefix + "/" + quote(review[key], safe="/"))

        state = review["state"]
        closed = state in ("APPROVED", "DISAPPROVED", "CHANGES_REQUESTED", "REJECTED")
        if state == "DISAPPROVED":
            if review.get("cleanup_status") in ("PENDING", "PARTIAL"):
                media = '<p class="notice">Disapproved. Generated output cleanup is pending. Original sources are retained.</p>'
            elif review.get("cleanup_status") == "COMPLETE":
                media = '<p>Generated review outputs were removed. Original sources are retained.</p>'
            else:
                media = '<p>Generated review outputs are no longer accessible. Original sources are retained.</p>' 
        else:
            media = (
                f'<video controls preload="metadata" src="{asset("video")}"></video>'
                f'<h2>Contact sheet</h2><img class="contact-sheet" src="{asset("contact_sheet")}" alt="Video contact sheet">'
                f'<p class="assets"><a href="{asset("captions")}">Captions</a>'
                f'<a href="{asset("technical_report")}">Technical report</a></p>'
            )
        reason = review.get("owner_reason", "")
        owner_note = f'<p class="detail">{esc(reason)}</p>' if reason else ""
        hidden = "" if single else f'<input type="hidden" name="job_id" value="{esc(job_id)}">'
        if not assets_available:
            controls = '<p class="notice">Review assets are missing or inaccessible. Owner decisions are disabled until the package is repaired.</p>'
        elif not reviewable:
            controls = '<p class="notice">Revision evidence is incomplete. Owner decisions are disabled until the replacement is verified.</p>'
        elif closed:
            controls = f'<p>This review is closed.</p>{owner_note}'
            if state == "CHANGES_REQUESTED" and not single:
                controls += '<p><a class="back" href="/">See current regeneration status on the dashboard</a></p>' 
        else:
            controls = (
                '<form method="post" action="/decision">' + hidden +
                '<button name="action" value="approve">Approve</button></form>'
                '<form method="post" action="/decision">' + hidden +
                '<label for="regenerate-reason">What should Penny improve?</label>'
                '<textarea id="regenerate-reason" name="reason" required minlength="5" maxlength="2000"></textarea>'
                '<button class="secondary" name="action" value="regenerate">Regenerate with reason</button></form>'
                '<form method="post" action="/decision">' + hidden +
                '<label for="disapprove-reason">Disapproval note (optional)</label>'
                '<textarea id="disapprove-reason" name="reason" maxlength="2000"></textarea>'
                '<button class="danger" name="action" value="disapprove" '
                'onclick="return confirm(&quot;Delete generated review outputs? Original sources are retained.&quot;)">'
                'Disapprove and delete outputs</button></form>'
            )
        labels = {
            "AWAITING_OWNER": "Ready for review", "CHANGES_REQUESTED": "Changes requested",
            "APPROVED": "Approved - not published", "DISAPPROVED": "Disapproved",
            "REJECTED": "Rejected",
        }
        back = "" if single else '<a class="back" href="/">&larr; Back to dashboard</a>'
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title} - Penny Review</title><style>{STYLE}{DETAIL_STYLE}</style></head>'
            f'<body><main><div class="review-head">{back}<h1>{title}</h1>'
            f'<span class="status {esc(state.lower())}">{esc(labels[state])}</span></div>'
            f'<div class="review-grid"><div class="panel">{media}</div><aside class="panel">'
            f'<h2>Owner decision</h2>{controls}'
            '<p class="meta">Approval does not publish. Disapproval removes generated review outputs only.</p>'
            '</aside></div></main></body></html>'
        )
    except (TypeError, ValueError, KeyError):
        LOG.exception("Unable to render review detail")
        raise
