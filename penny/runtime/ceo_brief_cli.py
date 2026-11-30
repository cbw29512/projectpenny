"""Local Maker read-only executive brief; never publishes or executes an agenda."""
import argparse
import json
import logging

from penny.business.ceo_brief import executive_brief
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    try:
        result = executive_brief(load_config(args.config, "operator").dsn)
        if result is None:
            raise PermissionError("CEO brief refused")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0
    except Exception as exc:
        logger.error("CEO brief command refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
