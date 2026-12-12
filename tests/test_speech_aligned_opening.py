"""Speech alignment must use actual cue boundaries, not equal image durations."""
import unittest
from scripts.speech_aligned_opening import align

class SpeechAlignmentTests(unittest.TestCase):
    def test_actual_opening_timing(self):
        beats=["Maya wakes up to a message from her brother.",
               "He asks if she liked his birthday gift.",
               "She types the usual polite reply, but her fingers stop.",
               "Instead, she writes that the sweater is itchy and she has already put it in a drawer.",
               "Something is very wrong."]
        shots=[{"id":str(i),"beat":b} for i,b in enumerate(beats)]
        cues=[(0,2320,beats[0]),(2960,5100,beats[1]),
              (5740,7700,"She types the usual polite reply"),
              (8160,9360,"but her fingers stop"),(10220,10700,"Instead"),
              (10920,13100,"she writes that the sweater is itchy"),
              (13100,15340,"and she has already put it in a drawer"),
              (16080,18320,beats[4])]
        rows=align(shots,cues,18720)
        self.assertEqual([r["start_frame"] for r in rows],[0,89,172,307,482])
        self.assertEqual(sum(r["frames"] for r in rows),562)
        self.assertEqual(rows[3]["zoom_seconds"],6)
        with self.assertRaises(ValueError):
            align(shots,[(0,5100,beats[0]+" "+beats[1])]+cues[2:],18720)
