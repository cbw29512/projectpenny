# Local compute inventory
Run python -m penny.progress.compute_inventory from a verified candidate release.
Reads Linux /proc/meminfo only. Values are bytes, unavailable fields are null.
This is host memory, not GPU memory or a measurement of model quality. No new
daemon, inference calls, subprocesses, database writes or external traffic.
Future GPU measurements and matched model benchmark results must be added
before recommending hardware. Do not infer model quality from memory alone.
