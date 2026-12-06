"""Diagnostic-only progress checkpoint; never a production worker heartbeat."""
from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
from uuid import uuid4

logger = logging.getLogger(__name__)


@dataclass
class ExamProgress:
    path: Path
    case_count: int
    run_id: str = field(default_factory=lambda: str(uuid4()))
    started_at: int = field(default_factory=lambda: int(time()))
    state: str = "running"
    completed: int = 0
    correct: int = 0
    valid: int = 0
    grounded: int = 0
    critical_accepts: int = 0
    current_case: str | None = None

    def begin(self, case_id):
        if self.state != "running" or self.completed >= self.case_count:
            raise ValueError("Invalid diagnostic state transition")
        self.current_case = case_id
        self.publish()

    def record(self, result):
        if self.state != "running" or self.current_case != result["case_id"]:
            raise ValueError("Case result does not match outstanding case")
        self.completed += 1
        self.correct += int(result["correct"])
        self.valid += int(result["valid"])
        self.grounded += int(result["grounded"])
        self.critical_accepts += int(result["critical_accept"])
        self.current_case = None
        # Publish only on next begin or terminal completion. There is no
        # running checkpoint with a fabricated outstanding case.

    def finish(self, state):
        if state not in ("completed", "aborted"):
            raise ValueError("Invalid terminal state")
        if state == "completed" and self.completed != self.case_count:
            raise ValueError("Incomplete diagnostic cannot complete")
        self.state = state
        self.current_case = None
        self.publish()

    def snapshot(self):
        if self.case_count not in (1, 24):
            raise ValueError("Unsupported diagnostic suite size")
        if self.state == "running" and self.current_case is None:
            raise ValueError("Running checkpoint requires outstanding case")
        return {"schema": "penny-qc-exam/v1", "run_id": self.run_id,
                "state": self.state, "sampled_at": int(time()),
                "started_at": self.started_at, "case_count": self.case_count,
                "completed": self.completed, "correct": self.correct,
                "valid": self.valid, "grounded": self.grounded,
                "critical_accepts": self.critical_accepts,
                "current_case": self.current_case}

    def publish(self):
        tmp = None
        try:
            # Atomic replacement prevents a reader observing half a JSON file.
            path = Path(self.path)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                    prefix=".qc-exam-", delete=False) as stream:
                tmp = Path(stream.name)
                json.dump(self.snapshot(), stream, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        except Exception:
            logger.exception("Diagnostic checkpoint publication failed")
            raise
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
