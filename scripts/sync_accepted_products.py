"""One bounded delivery pass for an existing owner-controlled sync job.

No scheduler, no new state store, no board mutation and no product release.
Configuration belongs to the owner, not to the producer or review model.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.deliver_accepted_product import deliver, TASK_PATTERN
from penny.qc.ollama_transport import strict_json
from penny.qc.containment_audit import read_bounded

logger = logging.getLogger(__name__)
MAX_TASKS = 4
FIELDS = {"schema", "tasks", "root", "python", "exporter", "identity", "known_hosts"}


def delivery_pass(config, *, sender=deliver):
    """Try each explicitly authorized task independently; never lose a failure."""
    try:
        if (type(config) is not dict or set(config) != FIELDS
                or config["schema"] not in ("penny.accepted-delivery-scope/v1",
                                            "penny.accepted-delivery-scope/v2")):
            raise ValueError("Invalid owner delivery scope")
        tasks = config["tasks"]
        if (type(tasks) is not list or not 1 <= len(tasks) <= MAX_TASKS
                or any(type(t) is not str or not re.fullmatch(TASK_PATTERN, t)
                       for t in tasks) or len(set(tasks)) != len(tasks)):
            raise ValueError("Invalid explicit task scope")
        opts = {key: config[key] for key in ("root", "python", "exporter",
                                             "identity", "known_hosts")}
        for key, value in opts.items():
            if type(value) is not str or not Path(value).is_absolute():
                raise ValueError("Explicit absolute delivery configuration required")
        for key in ("root", "identity", "known_hosts"):
            opts[key] = Path(opts[key])
        outcomes = {}
        for task in tasks:
            try:
                # Existing installed v1 scope remains compatible until the
                # receipt-capable exporter is explicitly deployed.
                options={"acknowledge":True} if config["schema"].endswith("/v2") else {}
                target = sender(task, **opts, if_ready=True, **options)
                outcomes[task] = "pending" if target is None else "delivered"
            except Exception as exc:
                logger.warning("Delivery failed for %s (%s)", task, type(exc).__name__)
                outcomes[task] = "failed"
        return {"schema": "penny.delivery-pass/v1", "outcomes": outcomes}
    except Exception as exc:
        logger.warning("Delivery pass refused (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        path = args.config
        if (not path.is_absolute() or path.resolve(strict=True) != path
                or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077
                or path.stat().st_nlink != 1 or path.parent.stat().st_uid != os.getuid()
                or path.parent.stat().st_mode & 0o077):
            raise ValueError("Private owner configuration required")
        report = delivery_pass(strict_json(read_bounded(path, 16384)))
        print(json.dumps(report, sort_keys=True))
        return int("failed" in report["outcomes"].values())
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
