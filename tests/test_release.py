import io
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_boot import digest
from check_release import VBMETA_SIZE, verify, verify_vbmeta
from test_audit_boot import boot, kernel


def make_vbmeta(flags=0x03, size=VBMETA_SIZE, alg=0):
    buf = bytearray(size)
    struct.pack_into(">4sIIQQI", buf, 0, b"AVB0", 1, 0, 0, 0, alg)
    struct.pack_into(">I", buf, 120, flags)
    return bytes(buf)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stock = self.root / "stock.img"
        self.image = self.root / "Image"
        self.checksum = self.root / "Image.sha256"
        self.package = self.root / "AP.tar"
        self.stock.write_bytes(boot())
        self.image.write_bytes(kernel())
        self.checksum.write_text(f"{digest(kernel())}  Image\n", encoding="ascii")
        self.pack(kernel())

    def pack(self, raw, extra=False):
        data = boot(image=raw)
        with tarfile.open(self.package, "w") as archive:
            member = tarfile.TarInfo("boot.img")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
            if extra:
                archive.addfile(tarfile.TarInfo("unexpected.img"))

    def pack_vbmeta(self, data, extra=False):
        tar_path = self.root / "vbmeta.tar"
        with tarfile.open(tar_path, "w") as archive:
            member = tarfile.TarInfo("vbmeta.img")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
            if extra:
                archive.addfile(tarfile.TarInfo("unexpected.img"))
        return tar_path

    def check(self):
        with patch("audit_boot.STOCK_SHA256", digest(boot())):
            return verify(self.stock, self.package, self.image, self.checksum, "control")

    def test_matching_release(self):
        self.assertEqual(self.check()["candidate"]["kernel_sha256"], digest(kernel()))

    def test_same_config_different_build(self):
        self.pack(kernel() + b"other build")
        with self.assertRaisesRegex(ValueError, "different kernel"):
            self.check()

    def test_mixed_artifacts(self):
        self.image.write_bytes(kernel() + b"wrong run")
        with self.assertRaisesRegex(ValueError, "Actions checksum"):
            self.check()

    def test_ambiguous_checksum(self):
        self.checksum.write_text(self.checksum.read_text() * 2)
        with self.assertRaisesRegex(ValueError, "single SHA-256"):
            self.check()

    def test_extra_partition(self):
        self.pack(kernel(), extra=True)
        with self.assertRaisesRegex(ValueError, "only boot.img"):
            self.check()

    def test_vbmeta_valid_disabled(self):
        data = make_vbmeta(flags=0x03)
        tar_path = self.pack_vbmeta(data)
        with patch("check_release.VBMETA_DISABLED_SHA256", digest(data)):
            self.assertEqual(verify_vbmeta(tar_path), digest(data))

    def test_vbmeta_wrong_flags(self):
        tar_path = self.pack_vbmeta(make_vbmeta(flags=0x00))
        with self.assertRaisesRegex(ValueError, "flags=0x03"):
            verify_vbmeta(tar_path)

    def test_vbmeta_extra_member(self):
        tar_path = self.pack_vbmeta(make_vbmeta(flags=0x03), extra=True)
        with self.assertRaisesRegex(ValueError, "only vbmeta.img"):
            verify_vbmeta(tar_path)

    def test_vbmeta_wrong_size(self):
        tar_path = self.pack_vbmeta(make_vbmeta(flags=0x03, size=8192))
        with self.assertRaisesRegex(ValueError, "4096-byte"):
            verify_vbmeta(tar_path)


if __name__ == "__main__":
    unittest.main()
