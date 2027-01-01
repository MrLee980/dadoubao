"""The selector and request counters belong to one gateway worker."""

import sys


def worker_exit(server, worker):
    gateway = sys.modules.get("maintenance.gateway")
    if gateway and hasattr(gateway, "control"):
        gateway.control.shutdown()
