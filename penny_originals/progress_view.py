"""Accessible progress display with a genuinely indeterminate fallback."""
import html
from datetime import datetime, timedelta, timezone

PROGRESS_STYLE = """
.work-progress{margin-top:12px;max-width:540px}.progress-label{display:flex;gap:8px;
justify-content:space-between;align-items:center;font-size:13px;color:var(--muted)}
.work-progress progress{display:block;width:100%;height:12px;accent-color:#78cbb5;margin-top:6px}
.progress-note{color:var(--muted);font-size:12px;margin:4px 0 0}
@media(prefers-reduced-motion:reduce){.work-progress progress:indeterminate{animation:none}}
"""


def render_progress(item):
    """Use a measured ratio only when an actual report exists."""
    report = item.progress
    if report is not None:
        stage = html.escape(report.stage, quote=True)
        unit = html.escape(report.unit, quote=True)
        observed = datetime.fromisoformat(report.observed_at).astimezone(timezone.utc)
        stamp = observed.strftime("%Y-%m-%d %H:%M UTC")
        scope = "job milestones" if report.scope == "job" else "stage"
        age = datetime.now(timezone.utc) - observed
        recent = timedelta(seconds=-30) <= age <= timedelta(minutes=3)
        if item.worker_status != "running" or not recent:
            if item.worker_status == "unknown":
                qualifier = "current worker status unconfirmed"
            elif item.worker_status == "running":
                qualifier = "not recently updated"
            else:
                qualifier = "not active"
            return (f'<p class="progress-note">Last reported progress ({qualifier}): ' 
                    f'{stage}, {report.completed}/{report.total} {unit} '
                    f'({report.percent}% of {scope}) - {stamp}</p>')
        return (
            '<div class="work-progress"><div class="progress-label">' 
            f'<span>{stage}: {report.completed}/{report.total} {unit}</span>'
            f'<strong>{report.percent}% of {scope}</strong></div>'
            f'<progress max="{report.total}" value="{report.completed}" aria-label="{stage}"></progress>'
            f'<p class="progress-note">Last reported {stamp}</p></div>'
        )
    if item.worker_status == "running":
        return (
            '<div class="work-progress"><div class="progress-label">'
            '<span>Working - measured progress not reported yet</span></div>'
            '<progress aria-label="Working, percentage unavailable"></progress></div>'
        )
    return ""
