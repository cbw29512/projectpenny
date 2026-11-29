"""A version-bound shop snapshot, without a public route or model access."""
import argparse
import json
import logging

from penny.business.shop_observation import observe
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        snapshot = observe(load_config(args.config, "operator").dsn, limit=args.limit)
        if snapshot is None:
            raise PermissionError("shop observation refused")
        print(json.dumps(snapshot, ensure_ascii=True, sort_keys=True, indent=2))
        return 0
    except Exception as exc:
        logger.error("Shop observation command refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
