"""Offline graph and resolution safeguards for learned print enhancement."""
from unittest import TestCase
from scripts.print_enhancement_graph import workflow, scale_needed, validate_size


class PrintEnhancementTests(TestCase):
    def test_native_graph_reuses_source_and_explicit_model(self):
        graph=workflow("penny/source.png","approved.pth","penny/trial")
        self.assertEqual(graph["1"]["inputs"]["image"],"penny/source.png")
        self.assertEqual(graph["2"]["inputs"]["model_name"],"approved.pth")
        self.assertEqual(graph["3"]["inputs"]["image"],["1",0])
        self.assertEqual(graph["7"]["inputs"]["images"],["3",0])

    def test_resolution_aspect_and_size_bounds(self):
        box=(0,0,540,720)
        self.assertGreater(scale_needed(box,768,1024),1)
        self.assertGreaterEqual(validate_size((768,1024),(3072,4096),box),300)
        for dimensions in ((1536,2048),(3072,4095),(6144,8192),(768,1024)):
            with self.assertRaises(ValueError):
                validate_size((768,1024),dimensions,box)
