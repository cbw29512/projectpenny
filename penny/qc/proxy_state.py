"""One inspection slot and a sampled heartbeat; no scheduler."""
import logging
from threading import Lock
from time import monotonic, time

from .common import uuid_text
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


class ProxyUnavailable(RuntimeError):
    pass


class ProxyBusy(RuntimeError):
    pass


class ProxyState:
    def __init__(self, adapter, *, max_idle_age, clock=time, steady=monotonic):
        if not isinstance(adapter, SemanticAdapter):
            raise ValueError("Semantic adapter required")
        if type(max_idle_age) is not int or not 1 <= max_idle_age <= 300:
            raise ValueError("Invalid heartbeat age")
        self.adapter = adapter
        self.max_idle_age = max_idle_age
        self.clock, self.steady = clock, steady
        self._lock = Lock()
        self._operation = None
        self._sample = None
        self._checked_at = int(clock())
        self._success = None
        self._error = "unprobed"

    def _finish(self, error, *, success=False):
        with self._lock:
            self._sample = self.steady()
            self._checked_at = int(self.clock())
            self._error = error
            if success:
                self._success = self._checked_at
            self._operation = None

    def probe(self):
        """Sample actual resident model; never compete with active inspection."""
        with self._lock:
            if self._operation is not None:
                return False
            self._operation = "probe"
        try:
            self.adapter._check_resident()
        except Exception as exc:
            logger.warning("QC dependency probe failed (%s)", type(exc).__name__)
            self._finish("dependency")
            return False
        self._finish(None)
        return True

    def _stale(self):
        return self._sample is None or self.steady() - self._sample > self.max_idle_age

    def inspect(self, review_id, criterion, artifact):
        uuid_text(review_id, "review ID")
        with self._lock:
            if self._operation is not None:
                raise ProxyBusy("QC is busy")
            if self._error is not None or self._stale():
                raise ProxyUnavailable("QC dependencies are not ready")
            self._operation = review_id
        try:
            result = self.adapter.inspect(criterion, artifact)
        except Exception as exc:
            logger.warning("QC inspection failed (%s)", type(exc).__name__)
            self._finish("inspection")
            raise ProxyUnavailable("QC inspection failed") from exc
        self._finish(None, success=True)
        return result

    def heartbeat(self):
        with self._lock:
            running = self._operation not in (None, "probe")
            error = self._error or ("stale-probe" if self._stale() else None)
            status = "running" if running else ("failed" if error else "ready")
            cfg = self.adapter.config
            # A live running sample reflects this process, not a finished review.
            checked = int(self.clock()) if running else self._checked_at
            return {
                "schema": "penny-qc-worker/v1", "worker_id": "nucbox-qc",
                "status": status, "checked_at": checked,
                "model": cfg.model if status != "failed" else None,
                "model_digest": cfg.model_digest if status != "failed" else None,
                "queue_depth": 0, "current_review_id": self._operation if running else None,
                "last_success_at": self._success,
                "last_error_code": error if status == "failed" else None,
            }
