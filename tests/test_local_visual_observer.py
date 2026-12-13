"""Test actual image transport shape, digest pinning and malformed model replies."""
import base64
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.local_visual_observer import observe, MODEL, parse_observation, CRITERIA, model_preflight

DIGEST = "a" * 64


def good_reply():
    return {"model": MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps(
                {"criteria": {key: {"status": "pass", "observation": "fixture"}
                              for key in CRITERIA}, "correction": ""})}}


class VisionTransportTests(TestCase):
    def test_actual_bytes_and_distinct_reference_are_sent(self):
        with TemporaryDirectory() as tmp:
            entries = []
            for role, raw in (("candidate", b"candidate"), ("reference", b"reference")):
                path = Path(tmp) / (role + ".png")
                path.write_bytes(raw)
                entries.append({"path": str(path), "role": role,
                                "sha256": sha256(raw).hexdigest()})
            sent = []
            def request(path, payload=None, **kwargs):
                if path == "/api/tags":
                    return {"models": [{"name": MODEL, "digest": DIGEST, "capabilities": ["vision"]}]}
                if path == "/api/ps":
                    return {"models": []}
                sent.append(payload)
                return good_reply()
            brief = {"instructions": "Inspect pixels.", "context": {"project": "fixture"}}
            result = observe(brief, {"images": entries}, DIGEST, request)
            self.assertEqual(set(result["criteria"]), set(CRITERIA))
            self.assertEqual(len(sent), 1)
            self.assertEqual([base64.b64decode(i) for i in sent[0]["messages"][1]["images"]],
                             [b"candidate", b"reference"])
            self.assertEqual(sent[0]["keep_alive"], 0)
            Path(entries[0]["path"]).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                observe(brief, {"images": entries}, DIGEST, request)
            self.assertEqual(len(sent), 1)
            with self.assertRaises(ValueError):
                observe(brief, {"images": entries}, "b" * 64, request)

    def test_missing_or_truncated_response_rejected(self):
        reply = good_reply()
        reply["done_reason"] = "length"
        with self.assertRaises(ValueError):
            parse_observation(reply)
        reply = good_reply()
        reply["message"]["content"] = '{"criteria":{},"correction":""}'
        with self.assertRaises(ValueError):
            parse_observation(reply)

    def test_installed_vision_model_requires_idle_window(self):
        model = "penny:latest"
        resident = []
        def request(path, **kwargs):
            if path == "/api/tags":
                return {"models": [{"name": model, "digest": DIGEST,
                                    "capabilities": ["completion", "vision"]}]}
            return {"models": resident}
        self.assertEqual(model_preflight(DIGEST, request, model=model), DIGEST)
        resident.append({"name": model, "digest": DIGEST})
        with self.assertRaises(ValueError):
            model_preflight(DIGEST, request, model=model)
        with self.assertRaises(ValueError):
            model_preflight(DIGEST, request, model="unapproved:cloud")
        reply = good_reply()
        reply["model"] = model
        self.assertEqual(set(parse_observation(reply, model=model)["criteria"]), set(CRITERIA))

    def test_installed_candidate_observe_uses_model_at_both_boundaries(self):
        model = "penny:latest"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.png"
            path.write_bytes(b"fixture")
            payloads = []
            def request(endpoint, payload=None, **kwargs):
                if endpoint == "/api/tags":
                    return {"models": [{"name": model, "digest": DIGEST,
                                        "capabilities": ["vision"]}]}
                if endpoint == "/api/ps":
                    return {"models": ([{"name": model, "digest": DIGEST}]
                                       if payloads else [])}
                payloads.append(payload)
                reply = good_reply()
                reply["model"] = model
                return reply
            brief = {"instructions": "Inspect.", "context": {}}
            entry = {"images": [{"role": "candidate", "path": str(path),
                                  "sha256": sha256(b"fixture").hexdigest()}]}
            self.assertEqual(set(observe(brief, entry, DIGEST, request,
                                         model=model)["criteria"]), set(CRITERIA))
            self.assertEqual(payloads[0]["model"], model)

    def test_explicit_resident_reuse_keeps_existing_context_and_lifetime(self):
        model = "penny:latest"
        resident = [{"name": model, "digest": DIGEST, "context_length": 131072,
                     "expires_at": "2319-03-22T21:21:05-04:00"}]
        sent = []
        def request(path, payload=None, **kwargs):
            if path == "/api/tags":
                return {"models": [{"name": model, "digest": DIGEST,
                                    "capabilities": ["vision"]}]}
            if path == "/api/ps":
                return {"models": resident}
            sent.append(payload)
            reply = good_reply()
            reply["model"] = model
            return reply
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"image.png"
            path.write_bytes(b"fixture")
            entry={"images":[{"role":"candidate","path":str(path),
                              "sha256":sha256(b"fixture").hexdigest()}]}
            brief={"instructions":"Inspect.","context":{}}
            observe(brief,entry,DIGEST,request,model=model,resident_context=131072)
            self.assertEqual(sent[0]["keep_alive"],-1)
            self.assertEqual(sent[0]["options"]["num_ctx"],131072)
            with self.assertRaises(ValueError):
                observe(brief,entry,DIGEST,request,model=model,resident_context=8192)
            resident[0]["expires_at"]="2000-01-01T00:00:00Z"
            with self.assertRaises(ValueError):
                observe(brief,entry,DIGEST,request,model=model,resident_context=131072)
            resident.clear()
            with self.assertRaises(ValueError):
                observe(brief,entry,DIGEST,request,model=model,resident_context=131072)
            self.assertEqual(len(sent),1)
