"""Submit an existing Penny motion-story deliverable to owner review."""
import argparse
import logging
import subprocess
from pathlib import Path

from penny_originals.prepare_review import prepare
from penny_originals.learning_store import record_failure
from penny_originals.revision_link import make_revision
from penny_originals.render_validation import inspect_render

LOG = logging.getLogger(__name__)


def validate_render(render_root):
    """Backward-compatible path-only result; submission uses the verified hashes."""
    render = inspect_render(render_root)
    return render.video, render.captions


def submit(render_root, queue_root, job_id, title, parent_job_id=None, task_id=None):
    """Create a new immutable review package from an existing render."""
    try:
        render = inspect_render(render_root)
        video, captions = render.video, render.captions
        if bool(parent_job_id) != bool(task_id):
            raise ValueError("Revision requires both --parent-job-id and --task-id")
        revision = (make_revision(queue_root, parent_job_id, job_id, task_id, video, captions, verified=render)
                    if parent_job_id else None)
        return prepare(video, captions, queue_root, job_id, title,
                       "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe", revision=revision, verified=render)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        LOG.exception("Could not submit Penny render to owner review")
        try:
            record_failure(queue_root, job_id, "submission_failure",
                           type(exc).__name__ + ": " + str(exc)[:1800])
        except (OSError, ValueError, TypeError):
            LOG.exception("Failure evidence store unavailable; original submission exception retained")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-root", required=True, type=Path)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--parent-job-id")
    parser.add_argument("--task-id")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        package = submit(args.render_root, args.queue_root, args.job_id, args.title, args.parent_job_id, args.task_id)
        print(str(package))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        LOG.exception("Penny owner-review submission failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
