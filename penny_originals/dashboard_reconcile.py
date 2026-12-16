"""Combine review receipts, job handoffs and the read-only Hermes status feed."""
from penny_originals.dashboard_board import load_board, status_label, TERMINAL
from penny_originals.dashboard_schema import DashboardItem
from penny_originals.production_progress import read_progress
from penny_originals.revision_link import matching_replacements
from penny_originals.worker_failure_view import latest_failures

# Only recognized non-blocked, non-terminal worker states enter the working queue.
WORK_STATES = frozenset({"todo", "scheduled", "ready", "running", "review"})


def apply_worker_state(item, task, fresh):
    """A stale snapshot cannot establish that a job is working now."""
    if not task:
        item.worker_status = "unknown"
        item.status = "Dispatched to Penny - worker status unconfirmed"
        return False
    state = task["status"]
    if not fresh:
        item.worker_status = "unknown"
        item.status = "Status unconfirmed - last reported: " + status_label(state)
        return False
    item.worker_status = state
    item.status = status_label(state)
    return state in WORK_STATES


def reconcile(root, result, records):
    """Only a verified replacement submission completes an owner regeneration."""
    replacements = matching_replacements(root, records)
    verified_children = {job_id for children in replacements.values() for job_id in children}
    linked_children = {record["job_id"] for record in records if "revision" in record}
    awaiting = []
    for item in result.review:
        if item.job_id in linked_children and item.job_id not in verified_children:
            item.status = "Needs attention - invalid or incomplete revision receipt"
            result.attention.append(item)
        else:
            awaiting.append(item)
    result.review = awaiting
    tasks, result.board_note = load_board(root)
    fresh = result.board_note.startswith("Worker board refreshed ")
    pending = []
    for item in result.working:
        task = tasks.pop(item.task_id, None)
        # A submitted replacement is the deliverable evidence, even if the
        # worker has not closed yet. Owner acceptance stays with the new review.
        if item.job_id in replacements:
            item.replacement_job_ids = replacements[item.job_id]
            item.status = "Revised video submitted - owner decision separate"
            result.finished.append(item)
            continue
        if not item.task_id:
            active = item.status == "Queued for Penny"
        else:
            active = apply_worker_state(item, task, fresh)
            if fresh and task and task["status"] in TERMINAL:
                item.status = "Needs attention - worker closed without a verified revision submission"
        (pending if active else result.attention).append(item)
    result.working = pending
    for task in tasks.values():
        state = task["status"]
        item = DashboardItem("", task["title"], "TASK_" + state.upper(), "",
                             detail="Assigned to " + task["assignee"] if task["assignee"] else "Unassigned",
                             task_id=task["id"])
        active = apply_worker_state(item, task, fresh)
        if task["title"].casefold().startswith(("penny originals production:", "penny originals regeneration:")):
            if fresh and state in TERMINAL:
                item.status = "Needs attention - worker closed without a linked owner-review receipt"
            (result.working if active else result.attention).append(item)
        else:
            result.other.append(item)
    failures = latest_failures(root) if result.attention else {}
    for item in result.working + result.attention:
        item.progress = read_progress(root, item.task_id)
        item.failure_note = failures.get((item.job_id, item.task_id), "")
    for items in (result.review, result.working, result.attention, result.finished, result.other):
        items.sort(key=lambda item: (item.updated_at, item.job_id), reverse=True)
    return result
