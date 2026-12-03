# Command Center mailbox reconciliation

The local kiosk mailbox projection, private reader, timestamped mentor
messages and persistent objective were previously built on separate runtime
backport branches. The unified candidate 6e17c3b omitted them. Reuse
4ea4c4d display/status and tests, 5af8203 screen reader/CSS, and c085199
persistent objective rather than introducing a second display system.
Place the mailbox in the existing inactive Talk panel and keep mentor
objective separate from observed runtime status within the existing objective
panel, so no additional top-level grid row is introduced. Community remains
disabled. Retain actual message times and reviewed sent-reply evidence.
Five-second local file polling; no inference or extra database reads.
The existing remote projector still needs its current scheduled refresh;
use its explicit transport root with separated credentials when rehearsing.
Do not install a second poller or copy the private display to the public site.
The projection still uses the existing bounded 12-message history view,
not a second authoritative memory. Existing live kiosk configuration and
layout must be inventoried before replacing it; physical resolution and
scrolling acceptance remain pending. No deployment or MacBook changes.
Baseline 6e17c3b passed 828 Python/PostgreSQL and 163 web tests in
46957527191. New combined CI required.

## Single-scan refresh
The existing poll command accepts optional --display-output PATH. It obtains
one verified complete thread scan, commits exact inbox receipts under the
existing lock, then publishes the same private kiosk projection atomically.
No second remote enumeration, scheduler, database query or inference call.
Ordinary manual polling and the standalone recovery projector still work.
When deploying, replace the separate display ExecStartPost with this option
on the existing poll invocation, after recording and rehearsing the actual
unit and paths. Do not enable both paths. If scanning or receipt validation
fails, no new projection is published; existing stale handling remains.
No live timer change. Three synthetic regression tests require CI.
