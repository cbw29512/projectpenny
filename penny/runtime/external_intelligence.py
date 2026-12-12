"""Validate research intelligence; never fetch, execute or authorize external content."""
import logging
from urllib.parse import urlsplit

from penny.qc.common import canonical_sha256, digest, exact_object, integer, text

logger = logging.getLogger(__name__)
KINDS = frozenset(("opportunity", "failure", "workflow", "market_signal"))
LEVELS = frozenset(("lead", "source_reported", "corroborated"))
FIELDS = ("id", "task_id", "run_id", "kind", "title", "claim", "lesson",
          "level", "sources", "next_step")
SOURCE_FIELDS = ("url", "retrieved_at", "content_sha256")


def project_intelligence(rows, *, retrieved_receipts, reviewed_receipts, now):
    """Trusted adapters supply exact receipt digests, never model pass flags.

    No raw post text or URL is exported to the kiosk. Corroborated means QC
    checked the specific claim, not audited financial results or authorized work.
    """
    try:
        integer(now, "now")
        if type(rows) is not list or len(rows) > 100:
            raise ValueError("Invalid intelligence slice")
        if not all(isinstance(s, (set, frozenset))
                   for s in (retrieved_receipts, reviewed_receipts)):
            raise ValueError("Missing independent receipt sets")
        counts = {level: 0 for level in LEVELS}
        seen, latest = set(), []
        for row in rows:
            exact_object(row, FIELDS, "intelligence record")
            for field in ("id", "task_id", "run_id", "title"):
                text(row[field], field, 160)
            for field in ("claim", "lesson", "next_step"):
                text(row[field], field, 1200)
            if row["id"] in seen:
                raise ValueError("Duplicate intelligence record")
            seen.add(row["id"])
            if row["kind"] not in KINDS or row["level"] not in LEVELS:
                raise ValueError("Invalid intelligence classification")
            sources = row["sources"]
            if type(sources) is not list or not 1 <= len(sources) <= 8:
                raise ValueError("Invalid sources")
            urls = set()
            for source in sources:
                exact_object(source, SOURCE_FIELDS, "source")
                url = text(source["url"], "source URL", 2048)
                parsed = urlsplit(url)
                if (parsed.scheme != "https" or not parsed.hostname
                        or parsed.username or parsed.password or parsed.fragment
                        or url in urls):
                    raise ValueError("Invalid or duplicate source URL")
                urls.add(url)
                integer(source["retrieved_at"], "retrieval time", now)
                if row["level"] == "lead":
                    if source["content_sha256"] is not None:
                        digest(source["content_sha256"], "source digest")
                else:
                    digest(source["content_sha256"], "source digest")
                    if canonical_sha256(source) not in retrieved_receipts:
                        raise ValueError("Missing retrieval receipt")
            if row["level"] == "corroborated":
                if len(urls) < 2 or canonical_sha256(row) not in reviewed_receipts:
                    raise ValueError("Missing independent corroboration receipt")
            counts[row["level"]] += 1
            latest.append((max(s["retrieved_at"] for s in sources), row["id"], row["kind"], row["level"]))
        latest.sort(reverse=True)
        return {"schema": "penny-external-intelligence/v1", "sampled_at": now,
                "counts": counts,
                "recent": [{"kind": kind, "level": level, "retrieved_at": timestamp}
                           for timestamp, _, kind, level in latest[:5]]}
    except Exception as exc:
        logger.warning("External intelligence rejected (%s)", type(exc).__name__)
        raise
