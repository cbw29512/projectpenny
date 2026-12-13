"""The exclusive voice phase restores Penny even when narration fails."""
import json
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch,Mock

from scripts.voice_exclusive_phase import voice_phase,exclusive_sample,allocation

P="scripts.voice_exclusive_phase."


class ExclusiveVoiceTests(TestCase):
    def test_restores_on_body_failure_and_removes_marker(self):
        with TemporaryDirectory() as tmp, \
             patch(P+"worker_slot",return_value=nullcontext()), \
             patch(P+"model_preflight"), \
             patch(P+"memory_sample"), \
             patch(P+"allocation") as allocate, \
             patch(P+"inventory",return_value=[]), \
             patch(P+"reclaim",return_value={"fixture":1}):
            with self.assertRaisesRegex(RuntimeError,"voice failed"):
                with voice_phase(tmp,"a"*64):
                    self.assertTrue((Path(tmp)/"penny-restore-required.json").is_file())
                    raise RuntimeError("voice failed")
            self.assertEqual([c.args for c in allocate.call_args_list],[("a"*64,0),("a"*64,-1)])
            self.assertFalse((Path(tmp)/"penny-restore-required.json").exists())

    def test_restore_failure_keeps_marker(self):
        with TemporaryDirectory() as tmp, \
             patch(P+"worker_slot",return_value=nullcontext()), \
             patch(P+"model_preflight",side_effect=[None,ValueError("wrong context")]), \
             patch(P+"memory_sample"), \
             patch(P+"allocation"), \
             patch(P+"inventory",return_value=[]), \
             patch(P+"reclaim",return_value={}):
            with self.assertRaisesRegex(ValueError,"wrong context"):
                with voice_phase(tmp,"a"*64):
                    pass
            self.assertTrue((Path(tmp)/"penny-restore-required.json").is_file())

    def test_unexpected_model_stops_voice(self):
        with patch(P+"inventory",return_value=[{"name":"penny:latest"}]), \
             patch(P+"memory_sample") as memory:
            with self.assertRaises(ValueError):
                exclusive_sample("a"*64,131072)
            memory.assert_not_called()

    def test_exact_empty_chat_allocation(self):
        with patch(P+"inventory"), \
             patch(P+"local_request",return_value={"model":"penny:latest","done":True}) as request:
            allocation("a"*64,-1)
            self.assertEqual(request.call_args.args,("/api/chat",{"model":"penny:latest",
                "messages":[],"stream":False,"keep_alive":-1,"options":{"num_ctx":131072}}))
