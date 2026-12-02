"""One trusted child exchange. Secrets are accepted on stdin, never argv."""
import json
import logging
import sys

from .mentor_supervisor import MAX_INPUT
from .mentor_https import exchange
from .mentor_wire import _unique

logger = logging.getLogger(__name__)


def main():
    try:
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        if not 1<=len(raw)<=MAX_INPUT:
            raise ValueError("invalid transport input")
        data=json.loads(raw.decode("ascii"),object_pairs_hook=_unique)
        if type(data) is not dict or set(data)!={"host","port","ca","key",
                "assignment","nonce","deadline","timeout"}:
            raise ValueError("invalid transport envelope")
        if type(data["key"]) is not str or len(data["key"])!=64:
            raise ValueError("invalid transport key")
        reply=exchange(data["host"],data["port"],data["ca"],bytes.fromhex(data["key"]),
            data["assignment"],data["nonce"],data["deadline"],timeout=data["timeout"])
        if reply is None:
            return 1
        print(json.dumps(reply,ensure_ascii=True))
        return 0
    except Exception as exc:
        logger.error("Mentor child failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
