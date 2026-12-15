"""Find comparable completed runs inside one explicitly authorized private directory."""
import logging
import os
from pathlib import Path

from penny.qc.private_record import open_private_root
from scripts.print_feedback import load_run
from scripts.print_learning import collect, encode, MAX_PREDECESSORS, MAX_CONTEXT_BYTES

logger = logging.getLogger(__name__)
MAX_ENTRIES = 256


def discover(directory, current_scope, project_id):
    """Select recent compatible runs; never search other folders or partial runs."""
    try:
        root = Path(directory).absolute()
        fd = open_private_root(root)
        os.close(fd)
        candidates = []
        with os.scandir(root) as entries:
            for index, entry in enumerate(entries, 1):
                if index > MAX_ENTRIES:
                    raise ValueError("History directory exceeds bounded inventory; narrow the scope")
                if not entry.is_dir(follow_symlinks=False):
                    continue
                # Existing standalone print runs and new brief-driven runs share
                # the same result contract; no new database or index.
                child = Path(entry.path)
                for run in (child, child / "production"):
                    if run.is_symlink() or not run.is_dir():
                        continue
                    result = run / "result.json"
                    assignment = run / "assignment.json"
                    if (result.is_symlink() or assignment.is_symlink()
                            or not result.is_file() or not assignment.is_file()):
                        continue
                    # Ignore unrelated run types (e.g. qualification exams).
                    from scripts.print_story_contract import read_record
                    row, _ = read_record(assignment)
                    if row.get("schema") != "penny.print-production/v1":
                        continue
                    if (row.get("learning_scope") != current_scope
                            or row.get("project_id") == project_id):
                        continue
                    _, _, _, digest = load_run(run)
                    candidates.append((result.stat().st_mtime_ns, str(run), digest))
        paths, lessons, seen = [], [], set()
        for _, path, digest in sorted(candidates, reverse=True):
            if digest in seen:
                continue
            lesson = collect([path], current_scope, None)[0]
            if lesson["result_sha256"] != digest:
                raise ValueError("Historical result changed during discovery")
            # Skip a whole note if it cannot fit; never cut its text.
            import json
            size = len(json.dumps(lessons + [lesson], sort_keys=True,
                                  ensure_ascii=False, allow_nan=False).encode("utf-8"))
            if size > MAX_CONTEXT_BYTES:
                logger.info("History budget reached; retaining complete earlier notes")
                continue
            paths.append(path)
            lessons.append(lesson)
            seen.add(digest)
            if len(paths) == MAX_PREDECESSORS:
                break
        encode(lessons)
        return paths, lessons
    except Exception:
        logger.exception("Automatic private production history selection stopped")
        raise
