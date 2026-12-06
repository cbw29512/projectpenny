"""Collect one local, tool-free Hermes QC session, never scoring reasoning."""
import logging
from pathlib import Path
import re
import subprocess
from time import monotonic, sleep

from .ollama_transport import strict_json

logger = logging.getLogger(__name__)
MAX_EXPORT_BYTES = 8 * 1024 * 1024
MAX_CLI_BYTES = 4 * 1024 * 1024
SESSION_ID = re.compile(r"local-[a-f0-9]{64}")


def bounded_read(path, limit):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Diagnostic file exceeds byte limit")
    return data


def session_from_cli(data):
    # The observed CLI footer locates the export, not the answer.
    matches = re.findall(rb"(?m)^Session:[ \t]+(local-[a-f0-9]{64})[ \t]*\r?$", data)
    if len(matches) != 1:
        raise ValueError("Expected exactly one session footer")
    return matches[0].decode("ascii")


def extract(path, session_id, expected_prompt, model, *, profile="qc"):
    """Require one fresh, matching, tool-free session and exact final text."""
    try:
        if profile not in ("qc", "penny"):
            raise ValueError("Unapproved diagnostic profile")
        if not SESSION_ID.fullmatch(session_id):
            raise ValueError("Invalid QC session ID")
        records = bounded_read(path, MAX_EXPORT_BYTES).splitlines()
        if len(records) != 1:
            raise ValueError("Expected one exported session record")
        row = strict_json(records[0])
        if type(row) is not dict or row.get("id") != session_id:
            raise ValueError("Export session identity mismatch")
        if row.get("profile_name") != profile or row.get("model") != model:
            raise ValueError("Export profile or model mismatch")
        if (type(row.get("tool_call_count")) is not int or row["tool_call_count"] != 0
                or type(row.get("message_count")) is not int or row["message_count"] != 2):
            raise ValueError("Expected two messages and zero tool calls")
        messages = row.get("messages")
        if type(messages) is not list or len(messages) != 2:
            raise ValueError("Unexpected message count")
        for message, role in zip(messages, ("user", "assistant")):
            if (type(message) is not dict or message.get("role") != role
                    or message.get("session_id") != session_id
                    or type(message.get("content")) is not str
                    or message.get("tool_calls") not in (None, [], "[]")
                    or message.get("tool_call_id") not in (None, "")):
                raise ValueError("Unexpected message identity, role, content or tool call")
        if messages[0]["content"] != expected_prompt:
            raise ValueError("Exported prompt differs from submitted case")
        fingerprint = row.get("system_prompt_hash")
        if not isinstance(fingerprint, str) or not fingerprint:
            raise ValueError("Missing exported system prompt fingerprint")
        return messages[1]["content"], {"session_id": session_id,
                "model": model, "profile": profile, "tool_calls": 0,
                "system_prompt_hash": fingerprint}
    except Exception as exc:
        logger.warning("QC session rejected: %s", type(exc).__name__)
        raise


def run_cli(argv, log_path, timeout, heartbeat):
    """Bound the wait; cancellation only targets the launched CLI process."""
    log_path = Path(log_path)
    deadline = monotonic() + timeout
    with log_path.open("xb") as output:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=output,
                                 stderr=subprocess.STDOUT)
        try:
            next_heartbeat = 0
            while child.poll() is None:
                now = monotonic()
                if now >= deadline:
                    raise TimeoutError("QC CLI deadline exceeded")
                if log_path.stat().st_size > MAX_CLI_BYTES:
                    raise ValueError("QC CLI transcript exceeds limit")
                if now >= next_heartbeat:
                    heartbeat()
                    next_heartbeat = now + 5
                sleep(0.25)
            if child.returncode != 0:
                raise RuntimeError("QC CLI exited unsuccessfully")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
    return bounded_read(log_path, MAX_CLI_BYTES)


def collect(prompt, model, directory, timeout, heartbeat=lambda: None):
    """Run a fresh profile session and export only its exact ID locally."""
    try:
        directory = Path(directory)
        transcript = run_cli(["hermes", "-p", "qc", "chat", "--oneshot", "-q", prompt],
                             directory / "chat.log", timeout, heartbeat)
        session_id = session_from_cli(transcript)
        export = directory / "session.jsonl"
        run_cli(["hermes", "-p", "qc", "sessions", "export", "--session-id",
                 session_id, "--format", "jsonl", "--redact", "--yes", str(export)],
                directory / "export.log", min(timeout, 60), heartbeat)
        return extract(export, session_id, prompt, model)
    except Exception as exc:
        logger.error("QC collection aborted: %s", type(exc).__name__)
        raise
