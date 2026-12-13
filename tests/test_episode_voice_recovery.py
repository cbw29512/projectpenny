"""Recover exact memory failures without relaxing thresholds or deleting data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.episode_voice_recovery import archive_memory_failure,trial_sample
from scripts.mlx_resident_monitor import MemoryBudgetExceeded,guard


class VoiceRecoveryTests(TestCase):
    def test_archive_only_observed_memory_failure(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"scene-02"
            root.mkdir()
            (root/"narration.txt").write_text("original")
            (root/"voice.log").write_text("fixture")
            base={"free_percent":50,"swap_used_bytes":0}
            end={**base,"swap_used_bytes":1024**3+1}
            (root/"memory.jsonl").write_text("\n".join(map(json.dumps,[base,end])))
            with self.assertRaises(ValueError):
                archive_memory_failure(root,"different")
            self.assertTrue(root.exists())
            self.assertEqual(archive_memory_failure(root,"original"),1)
            self.assertFalse(root.exists())
            self.assertTrue((root.with_name(root.name+".memory-aborted-1")/"voice.log").is_file())

    def test_guard_typed_without_relaxing_limit(self):
        base={"free_percent":50,"swap_used_bytes":0}
        with self.assertRaises(MemoryBudgetExceeded):
            guard({**base,"swap_used_bytes":1024**3+1},base)

    def test_trial_wrong_identity_refused_before_audio(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"report.json").write_text("{}")
            with patch("scripts.episode_voice_recovery.measure") as measure:
                with self.assertRaises(ValueError):
                    trial_sample(root,2,"scene","reference")
                measure.assert_not_called()
