"""Use the same local-forward lifecycle as the native review worker."""
from penny.qc.local_forward import command, local_forward


def inspect_over_local_forward(cfg,inspect):
    with local_forward(cfg) as port:
        return inspect(port,cfg["token"],cfg["artifact"].encode("ascii"))
