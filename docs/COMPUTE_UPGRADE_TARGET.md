# Compute upgrade target
The private read-only upgrade target adapter uses a current compute spend
request as the goal and existing reconciled budget capacity as the available
planning amount. It does not create another ledger or count owner funds.
Unknown funding is null; stale/rejected/released quotes cannot be used.
An existing reservation requires review rather than being counted twice.
A zero gap means funded for review, not purchase approval. No purchasing,
reservation, website projection or hardware benchmark is performed here.
