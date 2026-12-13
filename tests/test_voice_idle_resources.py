"""Idle-only cache reclamation must not consume a synthesis attempt."""
from unittest import TestCase
from unittest.mock import Mock
from scripts.voice_idle_resources import reclaim
from scripts.mlx_resident_monitor import AdmissionDeferred

class IdleVoiceResourcesTests(TestCase):
    def test_busy_queue_never_freed(self):
        transport=Mock(return_value={"queue_running":[1],"queue_pending":[]})
        observe=Mock(return_value={"free_percent":50,"swap_used_bytes":0})
        with self.assertRaises(AdmissionDeferred):
            reclaim("digest",observe=observe,transport=transport,pause=Mock())
        transport.assert_called_once_with("/queue")

    def test_idle_cleanup_and_stable_admission(self):
        transport=Mock(side_effect=[{"queue_running":[],"queue_pending":[]},b""])
        base={"free_percent":50,"swap_used_bytes":0}
        observe=Mock(side_effect=[base,{**base,"free_percent":24},base,base,base])
        pause=Mock()
        report=reclaim("digest",observe=observe,transport=transport,pause=pause)
        self.assertEqual(report["observations"],4)
        self.assertEqual(pause.call_count,3)
        self.assertEqual(transport.call_args_list[1].args,
                         ("/free",{"unload_models":True,"free_memory":True}))
        self.assertEqual(transport.call_args_list[1].kwargs,{"binary":True})

    def test_continuing_swap_growth_defers(self):
        transport=Mock(side_effect=[{"queue_running":[],"queue_pending":[]},b""])
        observe=Mock(side_effect=[{"free_percent":50,"swap_used_bytes":i*128*1024**2}
                                 for i in range(14)])
        with self.assertRaises(AdmissionDeferred):
            reclaim("digest",observe=observe,transport=transport,pause=Mock())
