#!/usr/bin/env python3
"""Read committed native Hermes route counters from an existing named profile."""
import argparse
from contextlib import closing
import json
import logging
from pathlib import Path
import sqlite3
import sys
from time import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.command_metrics_transport import validate_agent_usage

logger = logging.getLogger(__name__)
PROFILES = {"penny": "penny", "qc": "qc", "research": "penny-research"}


def read_usage(home, role, *, now):
    """Return one measured main-loop route; no prompt/message reads, no DB writes."""
    try:
        profile = PROFILES[role]
        root = Path(home).resolve(strict=True) / "profiles" / profile
        path = root / "state.db"
        if not path.is_file() or path.resolve(strict=True) != path:
            return None
        # A SQLite transaction context does not close its connection.
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            # Verified native schema: do not guess from a different storage version.
            result = db.execute("""
                SELECT u.model, u.input_tokens, u.output_tokens, u.api_call_count,
                       u.last_seen
                FROM session_model_usage AS u JOIN sessions AS s ON s.id=u.session_id
                WHERE s.profile_name=? AND u.task='' AND u.api_call_count>0
                      AND u.last_seen IS NOT NULL
                ORDER BY u.last_seen DESC, u.session_id, u.model,
                         u.billing_provider, u.billing_base_url, u.billing_mode
                LIMIT 1
            """, (profile,)).fetchone()
        if result is None:
            return None
        model, input_count, output_count, calls, observed = result
        row = {"schema": "penny-agent-usage/v1", "role": role,
               "source": "hermes-session-route", "model": model,
               "sampled_at": now, "observed_at": int(observed),
               "input_tokens": input_count, "output_tokens": output_count, "api_calls": calls}
        return validate_agent_usage(row, now, role)
    except Exception as exc:
        logger.warning("Native usage unavailable (%s)", type(exc).__name__)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True, choices=tuple(PROFILES))
    args = parser.parse_args()
    try:
        row = read_usage(Path.home()/".hermes", args.role, now=int(time()))
        print(json.dumps(row, allow_nan=False))
        return 0 if row is not None else 1
    except Exception as exc:
        logger.error("Usage read stopped (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
