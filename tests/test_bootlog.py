import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_bootlog import scan, image_banner


class BootLogTests(unittest.TestCase):
    def test_prefix_and_redaction(self):
        banner = b"Linux version 5.4.274-qgki (local@private-buildhost) #1"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "Image"
            path.write_bytes(bytes(56) + b"ARMd" + bytes(4) + banner + b"\n")
            self.assertEqual(image_banner(path), banner)
        log = (b"<6>[    0.000000] " + banner + b"\n"
               b"[    4.1] init: init first stage started!\n"
               b"[  77.2] CFI failure at synthetic symbol\n"
               b"[  80.0] Kernel panic - not syncing: private data\n")
        result = scan(log, banner)
        self.assertEqual(result["banner_check"], "exact_banner")
        self.assertEqual(result["counts"], {"init_stage": 1, "cfi_failure": 1, "panic": 1})
        self.assertEqual(result["first_four_per_marker"][-1]["kernel_seconds"], "80.0")
        self.assertNotIn("private", json.dumps(result))

    def test_missing_or_multiple_banners(self):
        b = b"Linux version 5.4.274-qgki (sample) #1"
        report = scan(b"[ 80.0] watchdog initialized\n", b)
        self.assertEqual(report["banner_check"], "no_banner")
        self.assertEqual(report["counts"], {})
        self.assertEqual(scan(b[:-3], b)["banner_check"], "different_or_truncated")
        self.assertEqual(scan(b + b"\n" + b + b"2", b)["banner_check"], "multiple_banners")

    def test_repeat_limit_and_line_numbers(self):
        result = scan(b"noise\n" + b"snd: disagrees about version of symbol private\n" * 8)
        self.assertEqual(result["counts"], {"module_error": 8})
        self.assertEqual([item["line"] for item in result["first_four_per_marker"]], [2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
