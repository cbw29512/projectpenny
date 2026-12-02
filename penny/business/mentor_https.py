"""Restricted LAN HTTPS client candidate; never installed or invoked by a timer."""
import http.client
import ipaddress
import logging
import ssl
import time

from .mentor_wire import MAX_BYTES, seal_request, open_request, open_response

logger = logging.getLogger(__name__)
PATH = "/v1/mentor/assignment"
LAN = tuple(ipaddress.IPv4Network(net) for net in
            ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))


def private_host(host):
    """Require a fixed literal RFC1918 IPv4, not DNS, URL, or public address."""
    try:
        if type(host) is not str:
            return False
        ip=ipaddress.IPv4Address(host)
        return str(ip)==host and any(ip in network for network in LAN)
    except (ValueError,TypeError):
        return False


def tls_context(ca_pem):
    # Dedicated private CA, not the system trust store; the remote certificate
    # must include the configured IP in its SAN. Never disable peer checking.
    if type(ca_pem) is not str or not 1<=len(ca_pem)<=16384:
        raise ValueError("invalid mentor CA")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.check_hostname=True
    context.verify_mode=ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=ca_pem)
    return context


def exchange(host,port,ca_pem,key,assignment,nonce,deadline,*,timeout=30):
    """Single bounded exchange; caller must contain uncertainty, never retry.

    No redirects, DNS lookup by name, proxy, arbitrary URL or tools. Socket
    timeout is per operation, not a hard process deadline. An isolated runtime
    with an external wall-clock limit is required before enabling transport.
    """
    connection=None
    try:
        if (not private_host(host) or type(port) is not int or not 1024<=port<=65535
                or type(timeout) is not int or not 1<=timeout<=120):
            raise ValueError("invalid mentor endpoint")
        context=tls_context(ca_pem)
        now=int(time.time())
        packet=seal_request(key,assignment,nonce,deadline,now=now)
        request=open_request(key,packet,now=now)
        if request is None:
            raise ValueError("invalid local request")
        connection=http.client.HTTPSConnection(host,port,context=context,
            timeout=min(timeout,deadline-now))
        connection.request("POST",PATH,body=packet,headers={
            "Content-Type":"application/json","Accept":"application/json",
            "Connection":"close"})
        response=connection.getresponse()
        if response.status!=200:
            raise ValueError("unexpected mentor status")
        headers={}
        for name,value in response.getheaders():
            name=name.lower()
            if name in ("content-length","content-type","transfer-encoding","content-encoding"):
                if name in headers:
                    raise ValueError("duplicate mentor header")
                headers[name]=value
        size=headers.get("content-length","")
        if (headers.get("content-type")!="application/json"
                or "transfer-encoding" in headers or "content-encoding" in headers
                or not size.isascii() or not size.isdigit() or len(size)>4
                or not 1<=int(size)<=MAX_BYTES):
            raise ValueError("invalid mentor response headers")
        body=response.read(int(size))
        if len(body)!=int(size):
            raise ValueError("truncated mentor response")
        result=open_response(key,request,body,now=int(time.time()))
        if result is None:
            raise ValueError("unverified mentor response")
        return result
    except Exception as exc:
        # Do not log payloads, keys, private addresses, or agent output.
        logger.warning("Mentor exchange uncertain (%s)",type(exc).__name__)
        return None
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception as exc:
                logger.warning("Mentor connection cleanup failed (%s)",type(exc).__name__)
