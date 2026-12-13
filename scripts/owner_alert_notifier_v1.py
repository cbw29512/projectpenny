"""Exact historical v1 notifier transform for safe upgrade reconciliation."""
import logging

logger=logging.getLogger(__name__)
MARKER="penny_owner_alerts"
VERSION="v1"
NATIVE="gateway/kanban_watchers_notifier.py"
PIN="a6d60eda2aa6d0bf59189a79647ca8e35600a141"

# Embedded in the pinned native notifier, without a new runtime import.
HELPER='''
def _penny_owner_alert_message(n, ev):
    """Only current terminal escalations, never deliverables or wake turns."""
    try:
        meta=n.sub.get("delivery_metadata") or {}
        if (meta.get("penny_owner_alerts")!="v1"
                or n.board_slug!="penny-business"
                or n.platform_str!="email"
                or n.sub.get("delivery_mode")!="notify"
                or n.sub.get("notifier_profile")!="default"
                or n.sub.get("thread_id")
                or n.task_id in ("t_7ebe22d4","t_c25152fe")
                or not n.task or n.task.status not in ("blocked","triage")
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
        if (ev.kind in ("blocked","block_loop_detected")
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
        # Owner opt-in to this specific terminal-alert channel is distinct
        # from ordinary suppressed diagnostic progress notifications.
        source=replace_one(source,"diagnostic=diagnostic_event(ev)):",
            "diagnostic=diagnostic_event(ev) and not self.penny_owner_alert):")
        compile(source,NATIVE,"exec")
        return source
    except Exception:
        logger.exception("Owner alert native patch refused")
        raise
