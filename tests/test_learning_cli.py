"""CLI refuses mutations without confirmation and reports real receipts."""
import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from penny.runtime.learning_cli import main
from penny.scheduler.storage_state import Receipt


class LearningCLITests(unittest.TestCase):
    def test_confirmation_precedes_config_access(self):
        with patch("penny.runtime.learning_cli.load_config") as config:
            self.assertEqual(main(["--config","unused","learn",str(uuid4()),
                "--reviewer-id",str(uuid4())]),1)
            config.assert_not_called()

    def test_request_reports_real_receipt(self):
        task,event,reviewer=uuid4(),uuid4(),uuid4()
        with patch("penny.runtime.learning_cli.load_config",return_value=SimpleNamespace(dsn="test")), \
             patch("penny.runtime.learning_cli.request_lesson",return_value=Receipt("accept",task)) as submit, \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--config","unused","learn",str(event),
                "--reviewer-id",str(reviewer),"--confirm"]),0)
            submit.assert_called_once_with("test",event,reviewer_id=reviewer,confirmed=True)
            self.assertIn(str(task),out.getvalue())

    def test_list_and_compare_are_read_only(self):
        a,b=uuid4(),uuid4()
        with patch("penny.runtime.learning_cli.load_config",return_value=SimpleNamespace(dsn="test")), \
             patch("penny.runtime.learning_cli.learning_worklist",return_value=[]) as work, \
             patch("penny.runtime.learning_cli.compare_measurements",return_value={"status":"not_comparable"}) as compare, \
             redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--config","unused","list"]),0)
            self.assertEqual(main(["--config","unused","compare",str(a),str(b)]),0)
            work.assert_called_once_with("test")
            compare.assert_called_once_with("test",a,b)
