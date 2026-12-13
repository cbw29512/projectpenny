"""Versioned structural text check; does not certify narrative or factual quality."""
from dataclasses import dataclass
import logging

from .common import exact_object, integer, relative_path, text

logger = logging.getLogger(__name__)
CHECK_ID = "text-structure-v1"


@dataclass(frozen=True)
class TextSpec:
    path: str
    min_words: int
    max_words: int
    required_lines: tuple


def parse_text_specs(raw, lane, *, limits):
    """Protected contract inputs only; no regex, code or paths outside manifest."""
    try:
        if type(raw) is not list or not 1 <= len(raw) <= limits.max_artifacts:
            raise ValueError("Missing bounded text check specifications")
        specs, seen = [], set()
        for row in raw:
            exact_object(row, ("path","min_words","max_words","required_lines"),"text specification")
            path = relative_path(row["path"],limits)
            if path not in lane.approved_paths or path in seen:
                raise ValueError("Unapproved or duplicate text artifact")
            low = integer(row["min_words"],"minimum words",limits.max_file_bytes)
            high = integer(row["max_words"],"maximum words",limits.max_file_bytes)
            if not 1 <= low <= high:
                raise ValueError("Invalid word range")
            lines = row["required_lines"]
            if type(lines) is not list or len(lines) > limits.max_criteria:
                raise ValueError("Invalid required text lines")
            for line in lines:
                text(line,"required exact line",limits.max_text_chars)
            if len(set(lines)) != len(lines):
                raise ValueError("Duplicate required line")
            specs.append(TextSpec(path,low,high,tuple(lines)))
            seen.add(path)
        if seen != set(lane.approved_paths):
            raise ValueError("Text-only contract requires explicit check coverage of every artifact")
        return tuple(specs)
    except Exception as exc:
        logger.warning("Text contract refused (%s)",type(exc).__name__)
        raise


def inspect_text(specs, artifacts):
    """Check actual archived bytes; malformed data is an evidenced defect."""
    try:
        findings, counts = [], []
        for spec in specs:
            raw = artifacts[spec.path]
            if type(raw) is not bytes:
                raise ValueError("Expected immutable artifact bytes")
            try:
                body = raw.decode("utf-8",errors="strict")
            except UnicodeError:
                findings.append({"path":spec.path,"code":"invalid-utf8"})
                continue
            if any(ord(ch)<32 and ch not in "\n\r\t" or ord(ch)==127 for ch in body):
                findings.append({"path":spec.path,"code":"invalid-control-character"})
            words = len(body.split())
            counts.append({"path":spec.path,"words":words})
            if not spec.min_words <= words <= spec.max_words:
                findings.append({"path":spec.path,"code":"word-count-out-of-range"})
            lines = set(body.splitlines())
            for i,line in enumerate(spec.required_lines):
                if line not in lines:
                    findings.append({"path":spec.path,"code":"missing-required-line","index":i})
        return {"schema":"penny.text-structure-report/v1",
                "status":"failed" if findings else "passed",
                "counts":counts,"findings":findings,"production_authorized":False}
    except Exception as exc:
        logger.warning("Text structure check stopped (%s)",type(exc).__name__)
        raise
