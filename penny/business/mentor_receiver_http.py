"""Fixed HTTPS receiver handler; no listener, agent, credentials or timer setup."""
from http.server import BaseHTTPRequestHandler
import ipaddress
import logging
import ssl

from .mentor_https import PATH
from .mentor_receiver_service import process
from .mentor_wire import MAX_BYTES

logger = logging.getLogger(__name__)
STATUS = {"rejected":403,"conflict":409,"busy":409,"reserved":409,
          "uncertain":409,"closed":409,"capacity":503,"unavailable":503}


def handler_for(directory,key,executor,*,peer):
    """Trusted startup selects the peer and executor; requests cannot change them."""
    if type(peer) is not str or str(ipaddress.IPv4Address(peer))!=peer:
        raise ValueError("literal peer IPv4 required")
    if type(key) is not bytes or len(key)!=32 or not callable(executor):
        raise ValueError("invalid receiver configuration")

    class Handler(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.0"
        timeout=10
        server_version="PennyMentor"
        sys_version=""

        def log_message(self,format,*args):
            # Default logging can include attacker-controlled paths or headers.
            return

        def send_error(self,code,message=None,explain=None):
            self._reply(code,b"{}")

        def _reply(self,status,body):
            self.close_connection=True
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Connection","close")
            self.end_headers()
            if self.command!="HEAD":
                self.wfile.write(body)

        def do_POST(self):
            try:
                if not isinstance(self.connection,ssl.SSLSocket) or self.client_address[0]!=peer:
                    self._reply(403,b"{}")
                    return
                if self.path!=PATH:
                    self._reply(404,b"{}")
                    return
                lengths=self.headers.get_all("Content-Length",[])
                types=self.headers.get_all("Content-Type",[])
                if (len(lengths)!=1 or types!=["application/json"]
                        or any(self.headers.get_all(h) for h in (
                            "Transfer-Encoding","Content-Encoding","Expect"))
                        or not lengths[0].isascii() or not lengths[0].isdigit()
                        or not 1<=len(lengths[0])<=4
                        or not 1<=int(lengths[0])<=MAX_BYTES):
                    self._reply(400,b"{}")
                    return
                packet=self.rfile.read(int(lengths[0]))
                if len(packet)!=int(lengths[0]):
                    self._reply(400,b"{}")
                    return
                result=process(directory,key,packet,executor)
                if result["status"]=="completed":
                    body=result["reply"]
                    if type(body) is bytes and 1<=len(body)<=MAX_BYTES:
                        self._reply(200,body)
                        return
                self._reply(STATUS.get(result["status"],503),b"{}")
            except Exception as exc:
                # Never retry a processing call after an I/O failure.
                self.close_connection=True
                logger.warning("Mentor handler failed (%s)",type(exc).__name__)

    return Handler
