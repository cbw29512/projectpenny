"""Read-only inventory of native deterministic QC adapters.

Source support is not installed-host, qualified, or commissioned evidence.
This is not a task store, scheduler, policy writer, or dynamic plugin loader.
"""
from dataclasses import asdict, dataclass
import logging

from .p01_edition import EDITION_CHECK_ID
from .p01_native_check import CHECK_ID as SCRIPTURE_CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID
from .text_structure_check import CHECK_ID as TEXT_CHECK_ID
from .archived_browser_comparison import FUNCTIONAL_CHECK, LAYOUT_CHECK

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Capability:
    check_id: str
    artifact_type: str
    method: str
    required_inputs: tuple[str, ...]
    limitations: str


# Only actual native adapters belong here. Do not list aspirational check IDs
# as executable or infer host readiness from import success.
_SCRIPTURE = (
    Capability(SCRIPTURE_CHECK_ID, "scripture JSON",
               "Independent exact chapter comparison",
               ("approved source bytes and digest", "publisher comparison and digest",
                "archived candidate"),
               "Does not prove puzzle solvability or the original crossword edition."),
    Capability(EDITION_CHECK_ID, "scripture reference",
               "Independent answer-key reconciliation",
               ("approved owner key and digest", "publisher comparison and digest"),
               "Does not validate the finished puzzle or replace source provenance."),
    Capability(BASELINE_CHECK_ID, "scripture JSON and manifest",
               "Independent exact publisher HTML and manifest comparison",
               ("approved publisher source and comparison", "archived chapter and manifest"),
               "Prospective P01 contract only; historical compatibility remains unresolved."),
    Capability(REVIEWED_TEST_ID, "reviewed P01 test and extractor",
               "Execute exactly the reviewed script hashes on archived copies",
               ("approved script digests", "archived bounded inputs", "trusted interpreter"),
               "Not a general code sandbox; target runtime qualification still required."),
)
_TEXT = (
    Capability(TEXT_CHECK_ID, "UTF-8 text",
               "Decode, word bounds and exact required lines",
               ("approved text specifications", "archived artifacts"),
               "Does not establish factual accuracy, application execution or media quality."),
)

_WEB = (
    Capability(FUNCTIONAL_CHECK, "self-contained calculator HTML",
               "Independent browser interaction and exact numeric comparison",
               ("archived HTML", "approved calculator interface", "commissioned browser runner"),
               "Requires physical host and reviewer isolation; not a general web application test."),
    Capability(LAYOUT_CHECK, "self-contained calculator HTML",
               "Responsive geometry, accessible names and keyboard reachability",
               ("archived HTML", "approved control mapping", "commissioned browser runner"),
               "Scoped viewport checks only; not full accessibility certification."),
)


def capabilities(family):
    """Return immutable descriptors for one trusted native adapter family."""
    try:
        if family == "scripture":
            return _SCRIPTURE
        if family == "text":
            return _TEXT
        if family == "web":
            return _WEB
        raise ValueError("Unknown native QC adapter family")
    except Exception as exc:
        logger.warning("QC capability lookup refused (%s)", type(exc).__name__)
        raise


def supported_checks(family):
    """Same check ID set used by native admission and review validators."""
    return frozenset(item.check_id for item in capabilities(family))


def coverage_report(family, required):
    """Read-only plan against source support; cannot authorize production."""
    try:
        if (type(required) is not frozenset or len(required) > 80
                or any(type(key) is not str or not key or len(key) > 80
                       or any(ord(ch) < 32 or ord(ch) == 127 for ch in key)
                       for key in required)):
            raise ValueError("Invalid requested capability IDs")
        available = supported_checks(family)
        return {
            "schema": "penny.qc-capability-coverage/v1",
            "family": family,
            "source_supported": sorted(required & available),
            "missing": sorted(required - available),
            "coverage_complete": bool(required) and required <= available,
            "qualification": "not_established",
            "production_authorized": False,
        }
    except Exception as exc:
        logger.warning("QC capability coverage refused (%s)", type(exc).__name__)
        raise


def inventory_report():
    """Bounded nonsecret source inventory for an owner or trusted observer."""
    try:
        return {
            "schema": "penny.qc-capability-inventory/v1",
            "families": {
                family: [asdict(item) for item in capabilities(family)]
                for family in ("scripture", "text", "web")
            },
            "qualification": "not_established",
            "production_authorized": False,
        }
    except Exception as exc:
        logger.warning("QC capability inventory refused (%s)", type(exc).__name__)
        raise


def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("scripture", "text", "web"))
    parser.add_argument("--require", action="append", default=[])
    args = parser.parse_args()
    try:
        if args.require and not args.family:
            raise ValueError("Required checks must specify an adapter family")
        if len(args.require) != len(set(args.require)):
            raise ValueError("Duplicate requested check")
        row = (inventory_report() if args.family is None else
               coverage_report(args.family, frozenset(args.require)))
        print(json.dumps(row, sort_keys=True, indent=2))
        return 0
    except Exception as exc:
        logger.error("QC capability inventory stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
