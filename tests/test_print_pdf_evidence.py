"""Exercise strict independent PDF evidence parsing without optional libraries."""
from unittest import TestCase
from scripts.print_pdf_evidence import verify_info, image_records, normalized

INFO = """Pages: 1
Encrypted: no
JavaScript: no
Form: none
Page    1 rot:   0
Page    1 MediaBox: 0.00 0.00 612.00 792.00
Page    1 CropBox: 0.00 0.00 612.00 792.00
Page    1 TrimBox: 0.00 0.00 612.00 792.00
"""
IMAGES = """page num type width height color comp bpc enc interp object ID x-ppi y-ppi size ratio
-----
1 0 image 1000 1200 rgb 3 8 image no 3 0 133 133 10K 0.3%
"""


class PrintPDFEvidenceTests(TestCase):
    def test_geometry_and_active_content(self):
        verify_info(INFO,1,(612,792))
        for bad in (INFO.replace("612.00","600.00"),
                    INFO.replace("JavaScript: no","JavaScript: yes"),
                    INFO.replace("rot:   0","rot:   90")):
            with self.assertRaises(ValueError):
                verify_info(bad,1,(612,792))

    def test_actual_image_resolution_and_count(self):
        expected=[{"page":1,"width":1000,"height":1200,"effective_dpi":133.333}]
        result=image_records(IMAGES,expected)
        self.assertEqual(result[0]["x_ppi"],133)
        for bad in (IMAGES.replace("133 133","300 300"),
                    IMAGES.replace("1000 1200","2000 2400"),
                    IMAGES.splitlines()[0]+"\n-----\n"):
            with self.assertRaises(ValueError):
                image_records(bad,expected)
        self.assertEqual(normalized("a\n b\f"),"a b")
