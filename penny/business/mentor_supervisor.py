"""Wall-clock bounded trusted transport child; no database or agent access API."""
import json
import logging
import subprocess
import sys
import time
from dataclasses import dataclass, field

from .mentor_contract import quarantine, valid_assignment
from .mentor_https import exchange, private_host, tls_context
from .mentor_wire import _unique

logger = logging.getLogger(__name__)
MAX_INPUT = 40000
MAX_OUTPUT = 8192


@dataclass(frozen=True,slots=True)
class Endpoint:
    host: str
    port: int
    ca_pem: str = field(repr=False)
    key: bytes = field(repr=False)

    def validate(self):
        if (not private_host(self.host) or type(self.port) is not int
                or not 1024<=self.port<=65535 or type(self.key) is not bytes
                or len(self.key)!=32):
            raise ValueError("invalid mentor endpoint")
        tls_context(self.ca_pem)


def supervised(endpoint,assignment,nonce,deadline,*,budget=45):
    """One child process with a hard parent timeout; no retry on uncertainty."""
    try:
        if type(endpoint) is not Endpoint or not valid_assignment(assignment):
            raise ValueError("invalid transport request")
        endpoint.validate()
        if type(budget) is not int or not 1<=budget<=120 or type(deadline) is not int:
            raise ValueError("invalid transport budget")
        remaining=min(budget,deadline-int(time.time()))
        if remaining<=0:
            return None
        data={"host":endpoint.host,"port":endpoint.port,"ca":endpoint.ca_pem,
              "key":endpoint.key.hex(),"assignment":assignment,"nonce":nonce,
              "deadline":deadline,"timeout":remaining}
        wire=json.dumps(data,ensure_ascii=True).encode("ascii")
        if len(wire)>MAX_INPUT:
            raise ValueError("oversized transport input")
        result=subprocess.run([sys.executable,"-E","-s","-B","-m",
            "penny.business.mentor_transport_child"],input=wire,
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8"},
            capture_output=True,timeout=remaining,check=True)
        if len(result.stdout)>MAX_OUTPUT:
            raise ValueError("oversized transport reply")
        response=json.loads(result.stdout,object_pairs_hook=_unique)
        if int(time.time())>=deadline or quarantine(assignment,response) is None:
            return None
        return response
    except Exception as exc:
        logger.warning("Supervised mentor exchange uncertain (%s)",type(exc).__name__)
        return None
