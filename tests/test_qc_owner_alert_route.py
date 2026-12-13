"""Restricted owner alerts never expose ordinary native handoffs."""
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace as R
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from owner_alert_notifier import HELPER,patch_notifier
from install_owner_alert_route import subscription_plan,configure


class OwnerAlertTests(unittest.TestCase):
    def setUp(self):
        self.ns={"_safe_review_reason":lambda s,n:s[:n],"logger":Mock()}
        exec(HELPER,self.ns)
        self.sub={"task_id":"t_a","delivery_mode":"notify",
            "notifier_profile":"default","chat_id":"owner@example.org",
            "delivery_metadata":{"penny_owner_alerts":"v1"}}
        self.n=R(sub=self.sub,board_slug="penny-business",platform_str="email",
                 task_id="t_a",task=R(status="blocked"),d={},platform_cls=lambda s:s,
                 runner=R(config=R(platforms={"email":R(enabled=True,
                     home_channel=R(chat_id="owner@example.org"))})))

    def message(self,kind,payload,*,latest=True):
        event=R(id=10,kind=kind,payload=payload)
        self.n.d["events"]=[event] if latest else [event,R(id=11,kind="unblocked")]
        return self.ns["_penny_owner_alert_message"](self.n,event)

    def test_only_current_genuine_escalations(self):
        self.assertIn("Input request",self.message("blocked",{"kind":"needs_input","reason":"Need owner access"}))
        self.assertIn("AI recovery limit",self.message("gave_up",{}))
        for kind in ("completed","review_requested","changes_requested","crashed","timed_out","unblocked"):
            self.assertIsNone(self.message(kind,{"kind":"needs_input","reason":"Do not send"}))
        self.assertIsNone(self.message("blocked",{"kind":"needs_input","requested_kind":"dependency","reason":"No parent"}))
        self.assertIsNone(self.message("blocked",{"reason":"initial_status"}))
        self.assertIsNone(self.message("gave_up",{},latest=False))
        self.n.task.status="ready"
        self.assertIsNone(self.message("gave_up",{}))

    def test_tag_never_wakes_or_sends_wrong_platform(self):
        self.sub["delivery_mode"]="notify+wake"
        self.assertIsNone(self.message("gave_up",{}))
        self.sub["delivery_mode"]="notify"
        self.n.platform_str="slack"
        self.assertIsNone(self.message("gave_up",{}))
        self.n.platform_str="email"
        self.n.runner.config.platforms["email"].home_channel.chat_id="different@example.org"
        self.assertIsNone(self.message("gave_up",{}))

    def test_patch_anchors_and_normal_path(self):
        fixture='''def claim(sub,slug):
    return native_claim(kinds=TERMINAL_KINDS,)
class _KanbanNotification:
    def __init__(self,sub):
        mode = sub.get("delivery_mode") or "notify"
    def format_event(self,ev):
        formatter = _EVENT_FORMATTERS.get(ev.kind)
        return formatter
    async def _send_event(self,ev):
        if not await present_notification(send_ping, platform=self.platform_str, diagnostic=diagnostic_event(ev)):
            return False
'''
        result=patch_notifier(fixture)
        self.assertIn('mode = "notify" if self.penny_owner_alert',result)
        self.assertIn("and not self.penny_owner_alert",result)
        self.assertIn('kinds=TERMINAL_KINDS + (("penny_nas_delivered",)',result)
        self.assertIn("formatter = _EVENT_FORMATTERS.get(ev.kind)",result)
        with self.assertRaises(ValueError):
            patch_notifier(result)

    def test_existing_native_subscriptions_preserved(self):
        with sqlite3.connect(":memory:") as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("CREATE TABLE tasks(id,status)")
            conn.executemany("INSERT INTO tasks VALUES(?,?)",[
                ("t_a","blocked"),("t_b","ready"),("t_7ebe22d4","blocked"),("t_done","done")])
            kb=Mock()
            rows={}
            kb.list_notify_subs.side_effect=lambda c,tid:rows.get(tid,[])
            def add(c,**kw):
                rows[kw["task_id"]]=[{"platform":kw["platform"],"chat_id":kw["chat_id"],
                    "delivery_mode":kw["delivery_mode"],"notifier_profile":kw["notifier_profile"],
                    "delivery_metadata":kw["delivery_metadata"]}]
            kb.add_notify_sub.side_effect=add
            plan=subscription_plan(conn,kb,"owner@example.org")
            self.assertEqual(plan,[("t_a",True),("t_b",True)])
            self.assertEqual(configure(conn,kb,"owner@example.org",plan),2)
            self.assertEqual(configure(conn,kb,"owner@example.org",subscription_plan(conn,kb,"owner@example.org")),2)
            self.assertEqual(kb.add_notify_sub.call_count,2)
            rows["t_a"][0]["delivery_metadata"]={}
            with self.assertRaises(ValueError):
                subscription_plan(conn,kb,"owner@example.org")


    def test_terminal_qc_failure_notifies_but_first_rejection_does_not(self):
        self.n.task.assignee="qc"
        ref="a"*64
        reason="Approved correction budget exhausted; finding-1: Missing page; QC result sha256:"+ref
        payload={"reason":reason,"kind":None,"source_status":"review"}
        self.assertIsNone(self.message("changes_requested",payload))
        alert=self.message("blocked",payload)
        self.assertIn("QC correction exhausted",alert)
        self.assertIn("Missing page",alert)
        self.assertIn(ref,alert)
        self.assertIn("No automatic third submission",alert)
        self.assertIsNone(self.message("blocked",payload,latest=False))
        self.assertIsNone(self.message("blocked",{**payload,"source_status":"ready"}))
        self.assertIsNone(self.message("blocked",{**payload,"reason":reason[:-1]+"z"}))
        self.n.task.assignee="penny"
        self.assertIsNone(self.message("blocked",payload))

    def test_blocked_review_distinct_from_confirmed_product_failure(self):
        self.n.task.assignee="qc"
        alert=self.message("blocked",{"source_status":"review","reason":
            "Review evidence or dependency unavailable; Missing decoder; QC result sha256:"+"b"*64})
        self.assertIn("QC review blocked",alert)
        self.assertNotIn("QC correction exhausted",alert)
