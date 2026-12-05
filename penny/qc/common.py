"""Shared strict validators for the independent QC contract."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from uuid import UUID


@dataclass(frozen=True)
class ValidationLimits:
    """Deployment-measured limits; deliberately no guessed defaults."""
    max_payload_bytes: int
    max_artifacts: int
    max_file_bytes: int
    max_total_bytes: int
    max_criteria: int
    max_checks: int
    max_findings: int
    max_limitations: int
    max_queue_depth: int
    max_text_chars: int
    max_path_chars: int

    def __post_init__(self):
        values = self.__dict__.values()
        if any(type(value) is not int or value <= 0 for value in values):
            raise ValueError("QC validation limits must be positive integers")
        if self.max_file_bytes > self.max_total_bytes:
            raise ValueError("Per-file limit exceeds total package limit")


def exact_object(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"Invalid {label} fields")
    return value


def text(value, label, limit, pattern=None):
    if (type(value) is not str or not value or value != value.strip()
            or len(value) > limit or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError(f"Invalid {label}")
    if pattern is not None and re.fullmatch(pattern, value) is None:
        raise ValueError(f"Invalid {label}")
    return value


def integer(value, label, maximum=None):
    if type(value) is not int or value < 0 or (maximum is not None and value > maximum):
        raise ValueError(f"Invalid {label}")
    return value


def digest(value, label, lengths=(64,)):
    if (type(value) is not str or len(value) not in lengths
            or re.fullmatch(r"[a-f0-9]+", value) is None):
        raise ValueError(f"Invalid {label}")
    return value


def uuid_text(value, label):
    text(value, label, 36)
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid {label}") from exc
    if str(parsed) != value:
        raise ValueError(f"Invalid {label}")
    return value


def relative_path(value, limits):
    value = text(value, "artifact path", limits.max_path_chars)
    parts = value.split("/")
    if (value.startswith("/") or "\\" in value or re.match(r"^[A-Za-z]:", value)
            or any(part in ("", ".", "..") for part in parts)):
        raise ValueError("Unsafe artifact path")
    return value


def canonical_bytes(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ValueError("Value is not canonical JSON") from exc


def canonical_sha256(value):
    return sha256(canonical_bytes(value)).hexdigest()
