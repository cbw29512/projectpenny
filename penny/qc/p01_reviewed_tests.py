"""Narrow P01 reviewed-test runner; never executes arbitrary submitted code.

Only the two exact owner-reviewed script digests can execute. This is not a
general security sandbox or authorization for other producer code. Runtime
qualification must verify the trusted interpreter and containment separately.
"""
from base64 import b64encode
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .p01_scripture_check import MAX_BYTES

logger = logging.getLogger(__name__)
CHECK_ID = "p01-reviewed-tests-v1"
TEST = "scripts/test_p01_source.py"
EXTRACTOR = "scripts/extract_p01_source.py"
APPROVED_CODE = {
    TEST: "07dee095175df772e9ae45a2d57c8f8e868b917b5f7c37a239d2a335fd75f5a1",
    EXTRACTOR: "d5831b95e30e7745143167e07f996150c7ce46ccc56878fbc8548766d9e974cc",
}
INPUTS = frozenset((*APPROVED_CODE, "scripture/source/GEN01.htm",
                    "scripture/genesis-01.json", "scripture/source-manifest.json"))
_RUNNER = """
import json
import runpy
import unittest
ns = runpy.run_path("scripts/test_p01_source.py", run_name="reviewed_p01_test")
suite = unittest.defaultTestLoader.loadTestsFromTestCase(ns["P01SourceValidation"])
result = unittest.TextTestRunner(verbosity=2).run(suite)
print(json.dumps({"tests":result.testsRun,"failures":len(result.failures),
                  "errors":len(result.errors),"skipped":len(result.skipped),
                  "expected_failures":len(result.expectedFailures),
                  "unexpected_successes":len(result.unexpectedSuccesses)}))
"""


def inspect_reviewed_tests(artifacts):
    """Execute only known code on bounded archived inputs; retain exact evidence."""
    try:
        raw = {name: artifacts[name] for name in INPUTS}
        if any(type(value) is not bytes or not 0<len(value)<=MAX_BYTES
               for value in raw.values()):
            raise ValueError("Invalid reviewed test inputs")
        digests = {name:sha256(value).hexdigest() for name,value in raw.items()}
        changed = sorted(name for name,key in APPROVED_CODE.items() if digests[name]!=key)
        if changed:
            return {"schema":"penny.p01-reviewed-tests/v1","status":"failed",
                    "findings":["unreviewed-code:"+name for name in changed],
                    "executed":False,"input_digests":digests,"production_authorized":False}
        with TemporaryDirectory(prefix="penny-reviewed-p01-") as folder:
            root = Path(folder)
            for name,value in raw.items():
                path = root/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(value)
            result = subprocess.run([sys.executable,"-I","-B","-c",_RUNNER],
                cwd=root, env={"HOME":folder,"PATH":"/usr/bin:/bin"},
                stdin=subprocess.DEVNULL,capture_output=True,timeout=30,check=True)
            if len(result.stdout)>4096 or len(result.stderr)>65536:
                raise ValueError("Oversized reviewed test output")
            counts = json.loads(result.stdout)
            names = {"tests","failures","errors","skipped","expected_failures","unexpected_successes"}
            if (type(counts) is not dict or set(counts)!=names
                    or any(type(x) is not int or not 0<=x<=7 for x in counts.values())):
                raise ValueError("Unexpected reviewed test counters")
            if any(sha256((root/name).read_bytes()).hexdigest()!=key
                   for name,key in digests.items()):
                raise ValueError("Reviewed test inputs changed during execution")
            passed = counts["tests"]==7 and all(counts[key]==0 for key in names-{"tests"})
            return {"schema":"penny.p01-reviewed-tests/v1",
                    "status":"passed" if passed else "failed",
                    "findings":[] if passed else ["reviewed-validation-tests-not-all-passed"],
                    "executed":True,"input_digests":digests,"counts":counts,
                    "stdout_sha256":sha256(result.stdout).hexdigest(),
                    "stderr_sha256":sha256(result.stderr).hexdigest(),
                    # Retain actual bounded output inside the protected execution log.
                    "stdout_base64":b64encode(result.stdout).decode("ascii"),
                    "stderr_base64":b64encode(result.stderr).decode("ascii"),
                    "production_authorized":False}
    except Exception as exc:
        logger.warning("Reviewed P01 execution unavailable (%s)",type(exc).__name__)
        raise
