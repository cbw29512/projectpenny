"""Narrow native notifier extension; no new scheduler or transport."""
import logging

logger=logging.getLogger(__name__)
MARKER="penny_owner_alerts"
VERSION="v1"
NATIVE="gateway/kanban_watchers_notifier.py"
PIN="a6d60eda2aa6d0bf59189a79647ca8e35600a141"

# Embedded in the pinned native notifier, without a new runtime import.
HELPER='''
def _penny_owner_alert_message(n, ev):
    """Current escalations or verified NAS delivery; never attachments or wake turns."""
    try:
        meta=n.sub.get("delivery_metadata") or {}
        if (meta.get("penny_owner_alerts")!="v1"
                or n.board_slug!="penny-business"
                or n.platform_str!="email"
                or n.sub.get("delivery_mode")!="notify"
                or n.sub.get("notifier_profile")!="default"
                or n.sub.get("thread_id")
                or n.task_id in ("t_7ebe22d4","t_c25152fe")
                or not n.task
                or n.task_id!=n.sub["task_id"]):
            return None
        # A changed owner home must not silently keep emailing the old route.
        cfg=n.runner.config.platforms.get(n.platform_cls("email"))
        if not cfg or not cfg.enabled or not cfg.home_channel or cfg.home_channel.chat_id!=n.sub["chat_id"]:
            return None
        # A claimed batch can include an old failure followed by recovery.
        # Only the newest lifecycle event of the batch can prompt an alert.
        if ev.id!=max(e.id for e in n.d["events"]):
            return None
        payload=ev.payload or {}
        if ev.kind=="penny_nas_delivered":
            if n.task.status!="done" or getattr(n.task,"current_run_id",None) is not None:
                return None
            from penny.qc.bound_runtime_policy import load_policy
            from penny.qc.nas_delivery_event import delivery_message
            return delivery_message(n.task_id,getattr(ev,"run_id",None),payload,load_policy=load_policy)
        if n.task.status not in ("blocked","triage"):
            return None
        raw_reason=payload.get("reason")
        # Native review finalizer writes the exact transition reason and
        # result digest. The pinned kernel carries source_status in block
        # events. Do not treat ordinary producer blocks as review verdicts.
        if (ev.kind in ("blocked","block_loop_detected")
                and payload.get("source_status")=="review"
                and getattr(n.task,"assignee",None)=="qc"
                and isinstance(raw_reason,str)
                and raw_reason.startswith(("Approved correction budget exhausted; ",
                                          "Review evidence or dependency unavailable; ",
                                          "Approved correction budget missing; "))
                and "; QC result sha256:" in raw_reason):
            prefix,ref=raw_reason.rsplit("; QC result sha256:",1)
            if len(ref)!=64 or any(c not in "0123456789abcdef" for c in ref):
                return None
            kind=("QC correction exhausted" if prefix.startswith("Approved correction budget exhausted; ")
                  else "QC review blocked")
            reason=(_safe_review_reason(prefix,160)+"\\nQC result sha256:"+ref+
                    "\\nOwner decision required. No automatic third submission.")
        elif (ev.kind in ("blocked","block_loop_detected")
                and payload.get("kind")=="needs_input"
                and payload.get("requested_kind")!="dependency"
                and payload.get("reason")):
            kind="Input request"
            reason=_safe_review_reason(payload["reason"],160)
        elif ev.kind in ("gave_up","block_loop_detected"):
            kind="AI recovery limit reached"
            reason="Engineering attention required; owner decision not established."
        else:
            return None
        return ("Penny | "+kind+"\\nTask: "+n.task_id+
                "\\nEvent: "+str(ev.id)+"\\n"+reason+
                "\\nInspect this card on the private production board.")
    except Exception as exc:
        logger.warning("Penny owner alert formatting refused (%s)",type(exc).__name__)
        return None

'''


def replace_one(source,old,new):
    if source.count(old)!=1:
        raise ValueError("Unexpected pinned notifier anchor")
    return source.replace(old,new,1)


def patch_notifier(source):
    try:
        if "_penny_owner_alert_message" in source:
            raise ValueError("Use exact upstream predecessor, not a modified notifier")
        source=replace_one(source,"class _KanbanNotification:",
            HELPER+"class _KanbanNotification:")
        source=replace_one(source,'        mode = sub.get("delivery_mode") or "notify"',
            '        self.penny_owner_alert = "penny_owner_alerts" in (sub.get("delivery_metadata") or {})\n'
            '        mode = "notify" if self.penny_owner_alert else (sub.get("delivery_mode") or "notify")')
        source=replace_one(source,"        formatter = _EVENT_FORMATTERS.get(ev.kind)",
            "        if self.penny_owner_alert:\n"
            "            return _penny_owner_alert_message(self,ev)\n"
            "        formatter = _EVENT_FORMATTERS.get(ev.kind)")
        # Only tagged owner subscriptions claim the separate delivery event.
        # Ordinary completion notifications and wake kinds remain unchanged.
        source=replace_one(source,"kinds=TERMINAL_KINDS,",
            'kinds=TERMINAL_KINDS + (("penny_nas_delivered",) if '
            '(sub.get("delivery_metadata") or {}).get("penny_owner_alerts")=="v1" '
            'and slug=="penny-business" else ()),')
        # Owner opt-in to this specific terminal-alert channel is distinct
        # from ordinary suppressed diagnostic progress notifications.
        source=replace_one(source,"diagnostic=diagnostic_event(ev)):",
            "diagnostic=diagnostic_event(ev) and not self.penny_owner_alert):")
        compile(source,NATIVE,"exec")
        return source
    except Exception:
        logger.exception("Owner alert native patch refused")
        raise
