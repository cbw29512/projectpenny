"""Advisory product economics from the existing attributed vault ledger."""
import logging
from .product_finance import summarize_product

logger = logging.getLogger(__name__)


def assess_product(dsn, product_id):
    """Do not infer repeatability, full profit or demand from direct receipts."""
    try:
        summary = summarize_product(dsn, product_id)
        if summary is None:
            return None
        result = summary["result"]
        assessment = dict(product_id=str(product_id), as_of=summary["as_of"],
                          finance_status=summary["status"], direct_result_cents=None,
                          repeatability_verified=False, full_profit_verified=False,
                          scale_authorized=False, authorized_cents=0)
        if result is None:
            return dict(assessment, next_step="collect_financial_evidence")
        net = result["recorded_direct_result"]
        assessment["direct_result_cents"] = net
        # Even one cent is a positive recorded contribution, but not proof
        # of complete costs, repeat sales or reconciled cash.
        if net > 0:
            step = "verify_costs_and_repeatability"
        elif net < 0:
            step = "review_losses_and_revise_or_stop"
        else:
            step = "review_break_even_and_demand"
        return dict(assessment, next_step=step)
    except Exception as exc:
        logger.error("Product economics assessment failed (%s)",type(exc).__name__)
        raise
