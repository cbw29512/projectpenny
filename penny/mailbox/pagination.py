"""Bounded complete comment enumeration; never follow provider-supplied URLs."""
import logging

logger = logging.getLogger(__name__)
PAGE_SIZE = 100
MAX_PAGES = 8


def all_comments(read_page):
    """Return only a complete scan; a partial scan cannot authorize a POST."""
    try:
        collected = []
        seen = set()
        for page in range(1, MAX_PAGES + 1):
            rows, more = read_page(page)
            if (type(rows) is not list or len(rows) > PAGE_SIZE
                    or type(more) is not bool
                    or (more and not rows)):
                raise ValueError("invalid comment page")
            for row in rows:
                if (type(row) is not dict or type(row.get("id")) is not int
                        or row["id"] <= 0 or row["id"] in seen):
                    raise ValueError("invalid or repeated comment identity")
                seen.add(row["id"])
                collected.append(row)
            if not more:
                return collected
        raise RuntimeError("mailbox thread needs reviewed rollover")
    except Exception as exc:
        logger.error("Complete mailbox scan refused (%s)", type(exc).__name__)
        raise
