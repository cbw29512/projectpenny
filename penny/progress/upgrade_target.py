"""Read-only compute upgrade funding target from existing reviewed vault records."""
import logging
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.vault.budget import _budget

logger = logging.getLogger(__name__)


def upgrade_target(dsn, request_id):
    """A current compute quote is a target, not purchase authorization.

    Unknown available funding stays unknown. Existing held funds for this
    exact request are counted once; other reservations reduce capacity.
    """
    try:
        if not _valid_id(request_id):
            raise ValueError("invalid upgrade request")
        if not authorize(Actor.ADMIN, Capability.REVIEW_SPEND_REQUEST).allowed:
            return None
        with locked(dsn) as (conn, _, now):
            row = conn.execute("""SELECT q.cents,q.expires_at,
                r.request_id AS rejected,h.request_id AS held,x.request_id AS released
                FROM vault_spend_request q
                LEFT JOIN vault_spend_rejection r ON r.request_id=q.id
                LEFT JOIN vault_reservation h ON h.request_id=q.id
                LEFT JOIN vault_reservation_release x ON x.request_id=q.id
                WHERE q.id=%s AND q.purpose='compute'""",(request_id,)).fetchone()
            if not row:
                return None
            result = dict(request_id=str(request_id), target_cents=row["cents"],
                          planning_capacity_cents=None, funding_gap_cents=None,
                          authorized_cents=0, purchase_authorized=False)
            if row["rejected"] or row["released"] or row["expires_at"]<=now:
                return dict(result,status="quote_unavailable")
            _,_,capacity,valid = _budget(conn,now)
            if not valid:
                return dict(result,status="funding_unverified")
            # Capacity excludes all held reservations, including this one.
            # Do not add back a hold: it is not new available spending capacity.
            if row["held"]:
                return dict(result,status="reservation_requires_review")
            gap = max(0,row["cents"]-capacity)
            return dict(result,status="funding_gap" if gap else "funded_for_review",
                        planning_capacity_cents=capacity,funding_gap_cents=gap)
    except Exception as exc:
        logger.error("Upgrade target unavailable (%s)",type(exc).__name__)
        raise
