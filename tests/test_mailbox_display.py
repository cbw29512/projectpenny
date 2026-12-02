import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from penny.mailbox.display import project, publish
from penny.mailbox.ledger import Ledger
from penny.mailbox.protocol import VERSION, digest, wire


class DisplayTests(unittest.TestCase):
    def test_only_exact_inbox_and_sent_replies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = Ledger(root)
            key = str(uuid4())
            msg = {"protocol":VERSION,"message_id":key,"kind":"assignment",
                   "sender":"mentor","recipient":"penny","reply_to":None,"body":"Review a concept."}
            record = {"repo_id":1,"issue":3,"source_kind":"issue","source_id":4,"message":msg}
            ledger.put("inbox",key,record)
            task = str(uuid4())
            ledger.put("admitted",key,{"inbox_sha256":digest(record),"task_id":task})
            reply = dict(msg,message_id=str(uuid4()),kind="result",sender="penny",
                         recipient="mentor",reply_to=key,body="Reviewed result.")
            draft = {"task_id":task,"message":reply}
            ledger.put("draft",key,draft)
            client = Mock()
            client.config = {"repo_id":1,"issue":3,"actor_id":2}
            def item(id, message, stamp):
                return {"id":id,"user":{"id":2},"body":wire(message),"created_at":stamp}
            client.verify.return_value = item(4,msg,"2026-12-02T13:00:00Z")
            client.comments.return_value = [item(5,reply,"2026-12-02T13:01:00Z")]
            self.assertEqual(len(project(client,ledger)["rows"]),1)
            ledger.put("sent",key,{"comment_id":5,"draft":draft})
            state = project(client,ledger)
            self.assertEqual([r["text"] for r in state["rows"]],
                             ["Reviewed result.","Review a concept."])
            self.assertEqual(state["rows"][0]["at"]-state["rows"][1]["at"],60)
            publish(root/"screen.json",state)
            self.assertEqual((root/"screen.json").stat().st_mode & 0o777,0o640)
            self.assertNotIn("task_id", (root/"screen.json").read_text())
