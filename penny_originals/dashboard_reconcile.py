"""Combine review receipts, job handoffs and the read-only Hermes status feed."""
from penny_originals.dashboard_board import load_board, status_label, TERMINAL
from penny_originals.dashboard_schema import DashboardItem
from penny_originals.production_progress import read_progress
from penny_originals.revision_link import matching_replacements


def reconcile(root, result, records):
    """Only a verified replacement submission completes an owner regeneration."""
    replacements = matching_replacements(root, records)
    verified_children = {job_id for children in replacements.values() for job_id in children}
    linked_children = {record["job_id"] for record in records if "revision" in record}
    awaiting = []
    for item in result.review:
        if item.job_id in linked_children and item.job_id not in verified_children:
            item.status = "Needs attention - invalid or incomplete revision receipt"
            result.working.append(item)
        else:
            awaiting.append(item)
    result.review = awaiting
    tasks, result.board_note = load_board(root)
    pending = []
    for item in result.working:
        task = tasks.pop(item.task_id, None)
        # A submitted replacement is the deliverable evidence, even if the task
        # board has not yet updated or the operator already reviewed the new video.
        if item.job_id in replacements:
            item.replacement_job_ids = replacements[item.job_id]
            item.status = "Revised video submitted - owner decision separate"
            result.finished.append(item)
            continue
        if task:
            item.status = status_label(task["status"])
            item.worker_status = task["status"]
            if task["status"] in TERMINAL:
                item.status = "Needs attention - worker closed without a verified revision submission"
        pending.append(item)
    result.working = pending
    for task in tasks.values():
        state = task["status"]
        item = DashboardItem("", task["title"], "TASK_" + state.upper(), status_label(state),
                             detail="Assigned to " + task["assignee"] if task["assignee"] else "Unassigned",
                             task_id=task["id"], worker_status=state)
        if task["title"].casefold().startswith(("penny originals production:", "penny originals regeneration:")):
            (result.finished if state in TERMINAL else result.working).append(item)
        else:
            result.other.append(item)
    for item in result.working:
        if not result.board_note.startswith("Worker board refreshed "):
            item.worker_status = "unknown"
        item.progress = read_progress(root, item.task_id)
    for items in (result.review, result.working, result.finished, result.other):
        items.sort(key=lambda item: (item.updated_at, item.job_id), reverse=True)
    return result
