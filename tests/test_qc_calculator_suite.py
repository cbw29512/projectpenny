"""Known calculator suite output cannot be replaced by an aggregate claim."""
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from types import SimpleNamespace
from penny.qc.calculator_suite_execution import child_environment

from penny.qc.calculator_suite import CASES, classify_output, verify_suite, verify_execution_task


def report(names, failed=(), summary=None):
    lines=["PASS: "+name for name in names]
    lines.extend("FAIL: "+name+": actual mismatch" for name in failed)
    return "\n".join([*lines,summary or f"{len(names)} passed, {len(failed)} failed"])


class CalculatorSuiteTests(unittest.TestCase):
    def test_child_environment_does_not_inherit_managed_worker_or_credentials(self):
        with patch.dict("os.environ",{"HERMES_KANBAN_TASK":"t_foreign",
                "HERMES_HOME":"/foreign","HERMES_PROFILE":"qc",
                "TERMINAL_ENV":"local","EMAIL_PASSWORD":"secret"},clear=True):
            env=child_environment(Path("/owner"))
        self.assertEqual(env["HERMES_HOME"],"/owner/.hermes/profiles/penny")
        self.assertEqual(env["HERMES_PROFILE"],"penny")
        self.assertNotIn("HERMES_KANBAN_TASK",env)
        self.assertNotIn("TERMINAL_ENV",env)
        self.assertNotIn("EMAIL_PASSWORD",env)

    def test_held_qc_probe_is_explicit_idle_only(self):
        task=SimpleNamespace(status='blocked',assignee='qc',workspace_path='/product',
                             current_run_id=None,claim_lock=None)
        conn=Mock()
        conn.execute.return_value.fetchone.return_value=None
        verify_execution_task(task,Path('/product'),'held-probe',conn)
        with self.assertRaises(ValueError):
            verify_execution_task(task,Path('/product'),'native',conn)
        for active in (True,False):
            task.current_run_id=None if active else 9
            conn.execute.return_value.fetchone.return_value=(1,) if active else None
            with self.assertRaises(ValueError):
                verify_execution_task(task,Path('/product'),'held-probe',conn)

    def test_exact_existing_suite_and_distinct_product_failure(self):
        result=classify_output(report(CASES),0)
        self.assertEqual((result["status"],result["passed"],result["failed"]),("passed",18,0))
        result=classify_output(report(CASES[1:],CASES[:1]),1)
        self.assertEqual((result["status"],result["passed"],result["failed"]),("failed",17,1))

    def test_missing_duplicate_or_contradictory_evidence_refused(self):
        for output,code in (("18 passed, 0 failed",0),
                            (report((*CASES[:-1],CASES[0])),0),
                            (report(CASES),1),
                            (report(CASES[1:],("unknown test",)),1),
                            (report(CASES,summary="19 passed, 0 failed"),0)):
            with self.subTest(code=code),self.assertRaises(ValueError):
                classify_output(output,code)
        with self.assertRaises(ValueError):
            verify_suite(b"substituted tests")


if __name__=="__main__":
    unittest.main()
