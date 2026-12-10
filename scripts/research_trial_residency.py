"""Operator-side temporary residency, not part of task dispatch."""
from contextlib import contextmanager
import logging
import subprocess
from time import monotonic, sleep

from penny.qc.ollama_transport import local_request
from penny.qc.semantic_adapter import validate_residency

logger = logging.getLogger(__name__)


class TrialResidency:
    def __init__(self, *, transport=local_request, clock=monotonic, pause=sleep,
                 idle=None):
        self.transport = transport
        self.clock = clock
        self.pause = pause
        self.idle = self.require_idle if idle is None else idle

    @staticmethod
    def require_idle():
        result = subprocess.run(
            ["ss", "-Htn", "state", "established",
             "( sport = :11434 or dport = :11434 )"],
            capture_output=True, text=True, check=True, timeout=10)
        if result.stdout.strip():
            raise RuntimeError("Ollama has active client connections")

    def request(self, path, payload=None, *, timeout=300):
        return self.transport(path, payload, timeout=timeout, max_response_bytes=2097152)

    def inventory(self):
        rows = self.request("/api/ps", timeout=5)["models"]
        if type(rows) is not list or any(type(row) is not dict for row in rows):
            raise ValueError("Invalid resident inventory")
        return rows

    def check(self, config):
        rows = self.inventory()
        validate_residency(config, rows, exclusive=True)
        return rows[0]

    @staticmethod
    def require_identity(config, rows):
        # A trial that loaded at the wrong context must still be removable.
        # Check only exact model identity here, never unload a foreign model.
        if (len(rows) != 1 or rows[0].get("name") != config.model
                or rows[0].get("digest") != config.model_digest):
            raise ValueError("Unexpected resident model")

    def unload(self, config):
        self.idle()
        self.require_identity(config, self.inventory())
        # No context option on the unload request; wait for actual removal.
        self.request("/api/chat", {"model":config.model, "messages":[],
                                   "stream":False, "keep_alive":0})
        deadline = self.clock()+60
        while self.clock() < deadline:
            rows = self.inventory()
            if not rows:
                return
            self.require_identity(config, rows)
            self.pause(1)
        raise TimeoutError("Model remained resident after unload request")

    def load(self, config):
        self.idle()
        if self.inventory():
            raise RuntimeError("Refusing to load alongside another resident model")
        self.request("/api/chat", {"model":config.model, "messages":[],
            "stream":False, "keep_alive":-1, "options":{"num_ctx":config.context}})
        return self.check(config)

    def preflight(self, previous, candidate):
        self.check(previous)
        installed = self.request("/api/tags", timeout=5)["models"]
        if not any(row.get("name")==candidate.model and
                   row.get("digest")==candidate.model_digest for row in installed):
            raise ValueError("Exact candidate not installed")
        self.idle()

    def restore(self, previous, candidate):
        """Restore only known identities; do not evict another workload."""
        print("=== RESTORE ORIGINAL MODEL ===", flush=True)
        try:
            self.idle()
            rows = self.inventory()
            if not rows:
                self.load(previous)
            elif len(rows)==1 and rows[0].get("digest")==candidate.model_digest:
                self.unload(candidate)
                self.load(previous)
            self.check(previous)
            print("ORIGINAL MODEL RESTORED", flush=True)
        except Exception:
            logger.exception("Original residency restoration failed; manual reconciliation required")
            raise

    def switch(self, previous, candidate):
        print("=== UNLOAD ORIGINAL MODEL ===", flush=True)
        self.unload(previous)
        print("=== LOAD EXACT RESEARCH CANDIDATE ===", flush=True)
        return self.load(candidate)

    def select(self, previous, candidate, *, accept):
        """Retain a candidate only after the operator's explicit acceptance check.

        Caller owns the existing admission lock and protected config update.
        No task or scheduler authority is granted.
        """
        self.preflight(previous, candidate)
        try:
            row = self.switch(previous, candidate)
            accept(row)
            return row
        except Exception:
            logger.exception("Research selection failed")
            self.restore(previous, candidate)
            raise

    @contextmanager
    def temporary(self, previous, candidate):
        """Caller holds existing Research admission lock. Never stop foreign models."""
        self.preflight(previous, candidate)
        try:
            yield self.switch(previous, candidate)
        except Exception:
            logger.exception("Research candidate trial failed")
            raise
        finally:
            self.restore(previous, candidate)
