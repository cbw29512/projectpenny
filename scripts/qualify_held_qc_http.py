"""Authenticate the held QC process without executing semantic inspection."""
from hashlib import sha256
import http.client
import json
import logging
from pathlib import Path
from time import monotonic, sleep, time
from uuid import uuid4

logger = logging.getLogger(__name__)


def request(token, path, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", 18883, timeout=2)
    try:
        headers = {"Authorization": "Bearer " + token}
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection.request("GET" if body is None else "POST", path,
                           body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read(16385)
        if len(raw) > 16384:
            raise ValueError("Oversized held health reply")
        return response.status, json.loads(raw)
    finally:
        connection.close()


def check(token, *, deadline=40, call=request):
    """A healthy held process stays non-ready and rejects inspections."""
    stop = monotonic() + deadline
    while monotonic() < stop:
        try:
            status, row = call(token, "/v1/health")
            if (status == 200 and row.get("schema") == "penny-qc-worker/v1"
                    and row.get("worker_id") == "nucbox-qc"
                    and row.get("status") == "failed"
                    and row.get("last_error_code") == "qualification-only"
                    and row.get("model") is None and row.get("model_digest") is None
                    and row.get("current_review_id") is None
                    and row.get("last_success_at") is None
                    and row.get("queue_depth") == 0
                    and type(row.get("checked_at")) is int
                    and 0 <= int(time()) - row["checked_at"] <= 90):
                break
            if status == 200 and row.get("status") in ("ready", "running"):
                raise ValueError("Inspection hold not enforced")
        except (OSError, http.client.HTTPException):
            pass
        sleep(0.5)
    else:
        raise RuntimeError("No fresh held dependency probe")
    wrong = "b" * 64 if token == "a" * 64 else "a" * 64
    if call(wrong, "/v1/health")[0] != 401:
        raise ValueError("Invalid credential accepted")
    if call(token, "/v1/inspect", b"{}")[0] != 400:
        raise ValueError("Malformed inspection accepted")
    artifact = "Held qualification only."
    body = json.dumps({"schema": "penny-qc-inspect/v1", "review_id": str(uuid4()),
                       "criterion": "Check text", "artifact": artifact,
                       "artifact_sha256": sha256(artifact.encode()).hexdigest()}).encode()
    if call(token, "/v1/inspect", body)[0] != 503:
        raise ValueError("Held inspection was not refused")


def main():
    try:
        with Path("/etc/penny-qc/token").open("rb") as stream:
            raw = stream.read(258)
        if len(raw) > 257:
            raise ValueError("Oversized credential")
        token = raw.decode("ascii").rstrip("\n")
        if not 32 <= len(token) <= 256:
            raise ValueError("Invalid credential length")
        check(token)
        print("Held QC authentication and dependency probe passed")
        return 0
    except Exception as exc:
        logger.error("Held QC qualification stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
