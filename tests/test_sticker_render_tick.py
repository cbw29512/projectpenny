"""Validate the isolated artwork runtime receipt contract without a live database."""
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from penny.runtime.sticker_render_tick import tick, LOGIN

DSN = f"postgresql://{LOGIN}@127.0.0.1/penny"


class RenderTickTests(unittest.TestCase):
    def test_exact_receipts_and_fail_closed(self):
        task = uuid4()
        with patch("penny.runtime.sticker_render_tick.psycopg.connect") as connect, \
             patch("penny.runtime.sticker_render_tick._verify_scoped_login",return_value=True):
            conn = MagicMock()
            connect.return_value.__enter__.return_value = conn
            cursor = conn.execute.return_value
            for status in ("staged_private_artwork","already_staged"):
                cursor.fetchall.return_value = [(status,task)]
                self.assertEqual(tick(DSN),(status,task))
            cursor.fetchall.return_value = [("permit_required",None)]
            self.assertEqual(tick(DSN),("permit_required",None))
            for row in (("accept",task),("staged_private_artwork",None),
                        ("blocked",task),("already_staged",str(task))):
                cursor.fetchall.return_value = [row]
                with self.assertRaises(RuntimeError):
                    tick(DSN)
        with patch("penny.runtime.sticker_render_tick.psycopg.connect") as connect:
            with self.assertRaises(PermissionError):
                tick("postgresql://penny_rehearsal@127.0.0.1/penny")
            connect.assert_not_called()
