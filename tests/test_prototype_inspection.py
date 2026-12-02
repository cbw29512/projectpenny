"""Inspection uses exact artifact identity and never confers approval."""
import unittest
from contextlib import contextmanager
from hashlib import sha256
from unittest.mock import patch
from uuid import uuid4
from penny.business.prototype_inspection import inspect_requirements
from penny.business.requirement_coverage import Requirement


@contextmanager
def fake_lock(dsn):
    yield object(), {}, 100


class PrototypeInspectionTests(unittest.TestCase):
    def test_missing_requirements_and_digest(self):
        content = "Pack a charger and passport."
        task = uuid4()
        record = {"status":"private_prototype","artifact":{
            "content":content,"content_sha256":sha256(content.encode()).hexdigest()}}
        requirements = (Requirement("documents",("passport",)),
                        Requirement("payment",("money","credit card")))
        with patch("penny.business.prototype_inspection.locked",fake_lock), \
             patch("penny.business.prototype_inspection.read_locked",return_value=record):
            result=inspect_requirements("private",task,requirements)
            self.assertEqual(result["task_id"],str(task))
            self.assertEqual(result["research_gaps"],["payment"])
            self.assertFalse(result["semantic_quality_verified"])
            self.assertFalse(result["commercial_release_authorized"])
            record["artifact"]["content_sha256"]="a"*64
            self.assertIsNone(inspect_requirements("private",task,requirements))

    def test_unstaged_prototype_refused(self):
        with patch("penny.business.prototype_inspection.locked",fake_lock), \
             patch("penny.business.prototype_inspection.read_locked",
                   return_value={"status":"not_staged","artifact":None}):
            self.assertIsNone(inspect_requirements("private",uuid4(),()))
