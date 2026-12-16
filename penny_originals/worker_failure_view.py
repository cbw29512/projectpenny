"""Project confirmed historical worker outcomes without exposing session logs."""
import logging

from penny_originals.learning_store import list_records

LOG = logging.getLogger(__name__)
LABELS = {"timed_out": "Timed out", "crashed": "Crashed",
          "failed": "Failed", "blocked": "Worker blocked"}


def latest_failures(root):
    """Index the highest confirmed closed failure run for each exact job/task pair."""
    latest = {}
    try:
        for record in list_records(root):
            run = record.get("worker_run")
            if (record.get("schema") != "penny.learning-failure/v1"
                    or record.get("category") != "production_failure"
                    or not isinstance(run, dict)):
                continue
            job_id, task_id, run_id, outcome = (record.get("job_id"), run.get("task_id"),
                                                 run.get("run_id"), run.get("outcome"))
            if (not isinstance(job_id, str) or not isinstance(task_id, str)
                    or type(run_id) is not int or run_id < 1
                    or not isinstance(outcome, str) or outcome not in LABELS
                    or record.get("occurrence") != f"hermes:{task_id}:run:{run_id}"):
                continue
            key = (job_id, task_id)
            if key not in latest or run_id > latest[key][0]:
                latest[key] = (run_id, LABELS[outcome])
        return {key: f"Last confirmed failed attempt: run #{run_id} - {outcome}"
                for key, (run_id, outcome) in latest.items()}
    except (OSError, ValueError, TypeError):
        LOG.warning("Worker failure evidence unavailable", exc_info=True)
        return {}
