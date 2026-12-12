"""Bounded public HTTPS source retrieval; never follows redirects or proxies."""
from hashlib import sha256
from html.parser import HTMLParser
import http.client
import ipaddress
import logging
import re
import socket
import ssl
from time import monotonic, time
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)
MAX_BYTES = 128 * 1024
TIMEOUT = 15


def source_url(value):
    if type(value) is not str or not 1<=len(value)<=2048 or not value.isascii():
        raise ValueError("Invalid approved URL")
    if any(ord(c)<=32 or ord(c)==127 for c in value):
        raise ValueError("Invalid URL whitespace")
    url=urlsplit(value)
    if (url.scheme!="https" or url.username is not None or url.password is not None
            or url.port not in (None,443) or url.query or url.fragment
            or not url.hostname or not re.fullmatch(r"[a-zA-Z0-9.-]+",url.hostname)
            or "." not in url.hostname or url.hostname.endswith(".")):
        raise ValueError("Only approved public HTTPS URLs without query or fragment")
    # Require a DNS name rather than an address literal.
    if not re.search(r"[a-zA-Z]",url.hostname.rsplit(".",1)[-1]):
        raise ValueError("Numeric source address forbidden")
    return url


def public_address(host):
    rows=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    addresses=[ipaddress.ip_address(row[4][0]) for row in rows]
    if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                           or ip.is_loopback or ip.is_link_local for ip in addresses):
        raise ValueError("Source DNS includes a nonpublic address")
    # Connect to this checked address, never resolve the hostname a second time.
    return str(addresses[0])


class SourceHTML(HTMLParser):
    """Extract bounded text, not a browser rendering or a factual verdict."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=[]
        self.parts=[]

    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","noscript","template"):
            self.skip.append(tag)
        elif not self.skip and tag in ("p","div","li","br","h1","h2","h3","tr","section"):
            self.parts.append("\n")

    def handle_endtag(self,tag):
        if self.skip and self.skip[-1]==tag:
            self.skip.pop()
        elif not self.skip and tag in ("p","div","li","h1","h2","h3","tr","section"):
            self.parts.append("\n")

    def handle_data(self,data):
        if not self.skip:
            self.parts.append(data)


def extract_text(raw,media):
    text=raw.decode("utf-8",errors="strict")
    if media=="text/html":
        parser=SourceHTML()
        parser.feed(text)
        parser.close()
        text="".join(parser.parts)
    elif media!="text/plain":
        raise ValueError("Unsupported source media type")
    text="\n".join(line for line in (" ".join(s.split()) for s in text.splitlines()) if line)
    if not text or len(text.encode("utf-8"))>MAX_BYTES:
        raise ValueError("Empty or oversized extracted source")
    return text


def read_body(response, tls, deadline):
    """Reject ambiguous framing and incomplete declared bodies before archival."""
    length = response.getheader("Content-Length")
    transfer = response.getheader("Transfer-Encoding")
    expected = None
    if transfer is not None:
        if transfer.lower().strip() != "chunked" or length is not None:
            raise ValueError("Unsupported or ambiguous source body framing")
    if length is not None:
        if not re.fullmatch(r"[0-9]+", length):
            raise ValueError("Invalid source content length")
        expected = int(length)
        if expected > MAX_BYTES:
            raise ValueError("Source body exceeds byte limit")
    chunks = []
    size = 0
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError("Source body deadline exceeded")
        tls.settimeout(remaining)
        chunk = response.read1(min(16384, MAX_BYTES + 1 - size))
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_BYTES:
            raise ValueError("Source body exceeds byte limit")
        chunks.append(chunk)
    if expected is not None and size != expected:
        raise ValueError("Incomplete source body")
    return b"".join(chunks)


def capture_source(source_id,value,*,clock=time):
    """Return exact raw-body evidence and a reproducible normalized snapshot."""
    conn=None
    try:
        url=source_url(value)
        address=public_address(url.hostname)
        deadline=monotonic()+TIMEOUT
        with socket.create_connection((address,443),timeout=TIMEOUT) as raw_socket:
            with ssl.create_default_context().wrap_socket(
                    raw_socket,server_hostname=url.hostname) as tls:
                conn=http.client.HTTPSConnection(url.hostname,443,timeout=TIMEOUT)
                conn.sock=tls
                conn.request("GET",url.path or "/",headers={"Accept":"text/plain, text/html",
                    "Accept-Encoding":"identity","User-Agent":"PennySourceReview/1"})
                response=conn.getresponse()
                if response.status!=200 or response.getheader("Content-Encoding","identity").lower()!="identity":
                    raise ValueError("Source retrieval refused status or encoding")
                media=response.headers.get_content_type()
                if response.headers.get_content_charset("utf-8").lower()!="utf-8":
                    raise ValueError("Unsupported source charset")
                body=read_body(response,tls,deadline)
        content=extract_text(body,media)
        return {"source_id":source_id,"url":value,"captured_at":int(clock()),
                "sha256":sha256(content.encode("utf-8")).hexdigest(),"content":content},media,body
    except Exception as exc:
        logger.warning("Public source capture stopped (%s)",type(exc).__name__)
        raise
    finally:
        if conn is not None:
            conn.close()
