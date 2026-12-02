# Private kiosk mailbox quick reference

Display only exact validated inbox records and exact sent, locally reviewed
replies. Show the actual GitHub creation timestamp in the viewer's local time,
direction, text and durable receipt state. The incoming text remains untrusted
and is displayed as text, never interpreted as markup or instructions. The
screen is local only; no raw model drafts, visitor data, credentials, or private
reasoning are included. Timestamp is message creation, not inference start.
The projection has a freshness timestamp. On failure retain the last snapshot
with stale labelling. The poller publishes atomically to a directory writable
only by the trusted operator and readable by the kiosk account. The kiosk
does not receive the token or operator credentials. This is not proof that
an admitted task is currently running. Existing runtime status remains the
authority for actual execution. No scheduler or financial changes.
