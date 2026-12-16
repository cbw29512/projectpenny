"""Exercise the Gemma draft runner against fake local API responses."""
import base64
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.review_print_draft import review, MODEL, CONTEXT
from scripts.local_visual_observer import model_preflight

DIGEST = "a" * 64
MEMORY = {"free_percent": 80, "swap_used_bytes": 0}


class VisionDraftRunnerTests(TestCase):
    def test_metadata_fallback(self):
        calls = []
        def transport(route, payload=None, **kwargs):
            calls.append((route, payload))
            if route == "/api/tags":
                return {"models": [{"name": MODEL, "digest": DIGEST}]}
            if route == "/api/show":
                return {"capabilities": ["vision", "completion"]}
            if route == "/api/ps":
                return {"models": []}
            raise AssertionError(route)
        self.assertEqual(model_preflight(DIGEST, transport, model=MODEL), DIGEST)
        self.assertIn(("/api/show", {"model": MODEL}), calls)

    def test_full_batch_uses_real_bytes_and_exact_choices(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "art"
            source.mkdir()
            output = Path(tmp) / "review"
            evidence = {"integrity_pass": True, "job_sha256": "job",
                        "report_sha256": "report", "candidates": []}
            job = {"characters": [{"id": "keeper", "description": "Robot"}],
                   "assets": [{"id": k, "prompt": k, "characters": ["keeper"]} for k in ("a", "b")],
                   "layout": {"style": "line art"}}
            for k in ("a", "b"):
                raw = k.encode()
                name = k + "-1.png"
                (source / name).write_bytes(raw)
                evidence["candidates"].append({"asset": k, "file": name, "sha256": sha256(raw).hexdigest()})
            sent = []
            def transport(route, payload=None, **kwargs):
                if route == "/api/tags":
                    return {"models": [{"name": MODEL, "digest": DIGEST, "capabilities": ["vision"]}]}
                if route == "/api/ps":
                    return {"models": ([{"name": MODEL, "digest": DIGEST, "context_length": CONTEXT}]
                                       if len(sent) == 1 else [])}
                if route != "/api/chat":
                    raise AssertionError(route)
                sent.append(payload)
                return {"model": MODEL, "done": True, "done_reason": "stop",
                        "prompt_eval_count": 200, "eval_count": 20,
                        "message": {"role": "assistant", "content": json.dumps(
                            {"decision": "select", "candidate": 1, "reason": "Clean outlines"})}}
            with patch("scripts.review_print_draft.load_job", return_value=(job, "job")), \
                    patch("scripts.review_print_draft.verify", return_value=evidence), \
                    patch("scripts.review_print_draft.worker_slot", return_value=nullcontext()), \
                    patch("scripts.review_print_draft.require_idle"), \
                    patch("scripts.review_print_draft.memory_sample", return_value=MEMORY):
                result = review("jobs", "coloring_book", source, output,
                                model_digest=DIGEST, transport=transport)
            self.assertEqual(len(sent), 2)
            self.assertEqual([p["keep_alive"] for p in sent], ["5m", 0])
            self.assertEqual([base64.b64decode(p["messages"][1]["images"][0]) for p in sent], [b"a", b"b"])
            self.assertFalse(result["owner_approved"])
            self.assertEqual(result["choices_file"], "choices.json")
            choices = json.loads((output / "choices.json").read_text())
            self.assertEqual(choices["report_sha256"], "report")
            self.assertEqual(choices["choices"], [
                {"asset": r["asset"], "sha256": r["sha256"]} for r in evidence["candidates"]])

            # Simulate a repaired revision: A is unchanged, B has an alternate.
            revised = Path(tmp) / "repaired"
            revised.mkdir()
            for row in evidence["candidates"]:
                (revised / row["file"]).write_bytes((source / row["file"]).read_bytes())
            (revised / "b-2.png").write_bytes(b"alternate")
            parent = json.dumps({"source_report_sha256": "report"}).encode()
            (revised / "report.json").write_bytes(parent)
            updated = {**evidence, "report_sha256": sha256(parent).hexdigest(),
                       "candidates": [*evidence["candidates"],
                                      {"asset": "b", "file": "b-2.png",
                                       "sha256": sha256(b"alternate").hexdigest()}]}
            with patch("scripts.review_print_draft.load_job", return_value=(job, "job")), \
                    patch("scripts.review_print_draft.verify", return_value=updated), \
                    patch("scripts.review_print_draft.worker_slot", return_value=nullcontext()), \
                    patch("scripts.review_print_draft.require_idle"), \
                    patch("scripts.review_print_draft.memory_sample", return_value=MEMORY):
                repaired = review("jobs", "coloring_book", revised, Path(tmp) / "review-2",
                                  model_digest=DIGEST, transport=transport, prior_review=output)
            self.assertEqual(repaired["reviewed_assets"], 1)
            self.assertEqual(repaired["reused_assets"], 1)
            self.assertEqual(len(sent), 3)
            self.assertEqual(sent[-1]["keep_alive"], 0)
            self.assertEqual([base64.b64decode(i) for i in sent[-1]["messages"][1]["images"]],
                             [b"b", b"alternate"])
            self.assertEqual(repaired["choices_file"], "choices.json")
