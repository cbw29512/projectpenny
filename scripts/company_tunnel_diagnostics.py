"""Safe diagnostic categories for a disposable SSH transport qualification."""
FAILURE_CODES = frozenset(("remote-forward-refused","remote-python-missing",
    "remote-python-version","bundle-import-failed","remote-connection-refused",
    "remote-timeout","remote-http-error","ssh-authentication-failed",
    "ssh-host-key-failed","ssh-connection-failed","remote-execution-failed",
    "oversized-remote-response"))


def failure_code(returncode, stderr):
    # Classify bounded text locally. Never emit raw remote stderr, command
    # arguments, artifact bytes, credentials or a remote traceback.
    raw = stderr[-16384:].lower()
    for patterns, code in (
        ((b"remote port forwarding failed",b"remote forward failure",
          b"administratively prohibited"),"remote-forward-refused"),
        ((b"no such file or directory",b"command not found"),"remote-python-missing"),
        ((b"expected macbook python",),"remote-python-version"),
        ((b"modulenotfounderror",b"importerror"),"bundle-import-failed"),
        ((b"connection refused",),"remote-connection-refused"),
        ((b"timed out",b"timeouterror"),"remote-timeout"),
        ((b"qc proxy returned http",),"remote-http-error"),
        ((b"permission denied",),"ssh-authentication-failed"),
        ((b"host key verification failed",b"remote host identification has changed"),"ssh-host-key-failed")):
        if any(pattern in raw for pattern in patterns):
            return code
    return "ssh-connection-failed" if returncode == 255 else "remote-execution-failed"
