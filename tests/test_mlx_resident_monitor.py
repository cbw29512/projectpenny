"""Verify resource guards without requiring Apple Silicon in CI."""
from unittest import TestCase
from scripts.mlx_resident_monitor import parse_memory,guard


class MLXResidentGuardTests(TestCase):
    def test_observed_memory_and_swap(self):
        base=parse_memory("System-wide memory free percentage: 53%",
                          "total = 2048.00M used = 32.00M free = 2016.00M")
        self.assertEqual(base,{"free_percent":53,"swap_used_bytes":32*1024**2})
        guard(base,base)
        with self.assertRaises(ValueError):
            guard({**base,"free_percent":9},base)
        with self.assertRaises(ValueError):
            guard({**base,"swap_used_bytes":base["swap_used_bytes"]+1024**3+1},base)
        with self.assertRaises(ValueError):
            parse_memory("unknown","unknown")


class MLXPrecisionTests(TestCase):
    def test_exact_explicit_precision(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.mlx_reference_models import MODELS,pinned_snapshot
        with TemporaryDirectory() as tmp:
            for precision,(name,revision) in MODELS.items():
                path=Path(tmp)/("models--"+name.replace("/","--"))/"snapshots"/revision
                path.mkdir(parents=True)
                self.assertEqual(pinned_snapshot(path,precision),(path.resolve(),name,revision))
                with self.assertRaises(ValueError):
                    pinned_snapshot(path,"q6" if precision=="q8" else "q8")
            with self.assertRaises(ValueError):
                pinned_snapshot(path,"q4")


class MLXAdmissionTests(TestCase):
    def test_headroom_recovers_without_weakening_guard(self):
        from scripts.mlx_resident_monitor import wait_for_headroom
        from unittest.mock import Mock
        samples=iter([{"free_percent":24},{"free_percent":23},{"free_percent":25}])
        pause=Mock()
        self.assertEqual(wait_for_headroom(lambda:next(samples),pause=pause)["free_percent"],25)
        self.assertEqual(pause.call_count,2)

    def test_admission_timeout_never_stages_or_launches(self):
        from pathlib import Path
        from unittest.mock import patch,Mock
        from scripts.mlx_resident_monitor import supervised,AdmissionDeferred
        with patch("scripts.mlx_resident_monitor.wait_for_headroom",
                   side_effect=AdmissionDeferred("fixture")), \
             patch("scripts.mlx_resident_monitor.subprocess.Popen") as child:
            prepare,record=Mock(),Mock()
            with self.assertRaises(AdmissionDeferred):
                supervised(["fixture"],env={},log=Path("unused.log"),
                           record=record,observe=Mock(),prepare=prepare)
            prepare.assert_not_called()
            record.assert_not_called()
            child.assert_not_called()

    def test_bounded_admission_refusal(self):
        from scripts.mlx_resident_monitor import wait_for_headroom,AdmissionDeferred
        from unittest.mock import Mock
        observe=Mock(return_value={"free_percent":24})
        pause=Mock()
        with self.assertRaises(AdmissionDeferred):
            wait_for_headroom(observe,retries=2,pause=pause)
        self.assertEqual(observe.call_count,3)
        self.assertEqual(pause.call_count,2)


class MLXPostExitTests(TestCase):
    def test_completed_voice_waits_against_original_baseline(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock,patch
        from scripts.mlx_resident_monitor import supervised
        base={"free_percent":50,"swap_used_bytes":0}
        high={**base,"swap_used_bytes":1024**3+1}
        child=Mock(returncode=0)
        child.poll.return_value=0
        with TemporaryDirectory() as tmp, \
             patch("scripts.mlx_resident_monitor.subprocess.Popen",return_value=child) as launch, \
             patch("scripts.mlx_resident_monitor.sleep") as pause:
            record=Mock()
            supervised(["fixture"],env={},log=Path(tmp)/"voice.log",record=record,
                       observe=Mock(side_effect=[base,high,base]),settle_after_exit=True)
            self.assertEqual(launch.call_count,1)
            self.assertEqual(record.call_count,3)
            pause.assert_called_once_with(10)

    def test_completed_voice_does_not_reset_baseline(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock,patch
        from scripts.mlx_resident_monitor import supervised,MemoryBudgetExceeded
        base={"free_percent":50,"swap_used_bytes":0}
        high={**base,"swap_used_bytes":1024**3+1}
        child=Mock(returncode=0)
        child.poll.return_value=0
        with TemporaryDirectory() as tmp, \
             patch("scripts.mlx_resident_monitor.subprocess.Popen",return_value=child), \
             patch("scripts.mlx_resident_monitor.sleep") as pause:
            with self.assertRaises(MemoryBudgetExceeded):
                supervised(["fixture"],env={},log=Path(tmp)/"voice.log",record=Mock(),
                           observe=Mock(side_effect=[base]+[high]*13),settle_after_exit=True)
            self.assertEqual(pause.call_count,12)
