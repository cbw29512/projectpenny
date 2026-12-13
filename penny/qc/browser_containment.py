"""Trusted pre-execution containment checks for the dedicated browser service.

No candidate navigation and no reading private file contents. This verifies
selected boundary properties, not complete hostile-code isolation.
"""
import logging
import os
from pathlib import Path
import socket

logger = logging.getLogger(__name__)


def verify_containment(config):
    """Run inside the actual transient service before reading candidate bytes."""
    try:
        status = {}
        for line in Path("/proc/self/status").read_text().splitlines():
            key, sep, value = line.partition(":")
            if sep:
                status[key] = value.strip()
        if status.get("NoNewPrivs") != "1" or int(status["CapEff"], 16) != 0:
            raise ValueError("Privilege confinement missing")
        if int(status["CapBnd"], 16) != 0:
            raise ValueError("Capability bounding set not empty")
        if os.readlink("/proc/self/ns/net") == config["host_netns"]:
            raise ValueError("Host network namespace visible")
        if any(name != "lo" for _, name in socket.if_nameindex()):
            raise ValueError("Unexpected network interface")
        # Check mount flags as well as ordinary account permissions.
        for path in ("/opt/penny-browser-link", "/usr", "/etc", "/run", "/var/lib"):
            if not os.statvfs(path).f_flag & os.ST_RDONLY:
                raise ValueError("Required read-only mount missing: " + path)
        for path in ("/srv", "/mnt", "/media", "/run/user", "/root"):
            if os.path.exists(path) and os.access(path, os.R_OK | os.X_OK):
                raise ValueError("Restricted directory accessible: " + path)
        # A read-only mount alone does not prevent connecting to host sockets.
        for path in ("/run/dbus/system_bus_socket", "/run/systemd/private",
                     "/run/docker.sock", "/run/containerd/containerd.sock",
                     "/dev/dri", "/dev/kvm", "/dev/nvidia0"):
            if os.path.lexists(path):
                raise ValueError("Host socket or device visible: " + path)
        if set(p.name for p in Path("/var/lib").iterdir()) != {"penny-browser-link"}:
            raise ValueError("Unexpected service data visibility")
        home = Path("/home")
        if set(p.name for p in home.iterdir()) != {"penny-browser-link"}:
            raise ValueError("Unexpected home directory visibility")
        for path in ("/home/penny-browser-link", "/var/lib/penny-browser-link", "/tmp"):
            if not os.access(path, os.W_OK | os.X_OK):
                raise ValueError("Dedicated writable storage unavailable")
        return True
    except Exception as exc:
        logger.warning("Browser containment preflight refused (%s): %s", type(exc).__name__, exc)
        raise
