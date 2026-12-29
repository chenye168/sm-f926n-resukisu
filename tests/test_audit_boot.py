"""Small synthetic fixtures. No Android device or bootloader is required."""
import contextlib
import gzip
import io
import json
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

if not (Path(__file__).parent / "audit_boot.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_boot as mod


def kernel(release=mod.RELEASE, skip=(), extra=()):
    keys = [k for k in (*mod.REQUIRED, "SEC_AUTO_INPUT") if k not in skip]
    cfg = "".join(f"CONFIG_{k}=y\n" for k in keys + list(extra))
    return (bytes(56) + b"ARMd" + bytes(4) + b"Linux version " + release.encode()
            + b" (test)\x00IKCFG_ST" + gzip.compress(cfg.encode(), mtime=0) + b"IKCFG_ED")


def boot(image=None, ramdisk=b"070701synthetic", mtime=0, cmdline=b"synthetic"):
    image = image if image is not None else kernel()
    packed = gzip.compress(ramdisk, mtime=mtime)
    head = struct.pack("<8s9I", b"ANDROID!", len(image), len(packed), 0x16000194,
                       1580, 0, 0, 0, 0, 3) + cmdline
    return (head.ljust(mod.PAGE, b"\0") + image.ljust(mod.align(len(image)), b"\0")
            + packed.ljust(mod.align(len(packed)), b"\0"))


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.ref = boot()
        expected = patch.object(mod, "STOCK_SHA256", mod.digest(self.ref))
        expected.start()
        self.addCleanup(expected.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)

    def test_formats_and_mode(self):
        self.assertFalse(mod.audit(self.ref, self.ref, "control")["errors"])
        self.assertTrue(mod.audit(self.ref, self.ref, "ksu")["errors"])
        report = mod.audit(
            self.ref,
            kernel(skip=["FASTUH_RKP", "FASTUH_KDP"], extra=["KSU", "KSU_SUSFS", "TMPFS_XATTR"]),
            "ksu",
        )
        self.assertFalse(report["errors"])
        self.assertTrue(mod.audit(self.ref, kernel(extra=["KSU"]), "ksu")["errors"])
        self.assertEqual(report["candidate"]["format"], "Image")
        self.assertNotIn("cmdline_sha256", report["candidate"])
        with self.assertRaises(ValueError):
            mod.audit(boot(mtime=1), self.ref)

    def test_normalized_ramdisk_and_config(self):
        report = mod.audit(self.ref, boot(kernel(skip=["SEC_AUTO_INPUT"]), mtime=1))
        self.assertFalse(report["errors"])
        self.assertEqual(len(report["warnings"]), 2)
        self.assertEqual(report["stock"]["cpio_sha256"], report["candidate"]["cpio_sha256"])
        self.assertNotEqual(report["stock"]["ramdisk_sha256"], report["candidate"]["ramdisk_sha256"])
        self.assertTrue(mod.audit(self.ref, boot(ramdisk=b"070701other"))["errors"])
        self.assertTrue(mod.audit(self.ref, boot(cmdline=b"changed"))["errors"])

    def test_repack_checks_header_padding_and_compressed_bytes(self):
        report = mod.audit(
            self.ref,
            boot(kernel(skip=["FASTUH_RKP", "FASTUH_KDP"], extra=["KSU", "KSU_SUSFS", "TMPFS_XATTR"])),
            "ksu",
        )
        mod.require_repack(report)
        self.assertEqual(report["errors"], [])
        changed = bytearray(self.ref)
        changed[2000] = 1
        for data in (bytes(changed), boot(mtime=2), self.ref + bytes(mod.PAGE)):
            report = mod.audit(self.ref, data)
            self.assertFalse(report["errors"])
            mod.require_repack(report)
            self.assertTrue(report["errors"])
        with self.assertRaises(ValueError):
            mod.require_repack(mod.audit(self.ref, kernel()))

    def test_valid_metadata_bounds_and_unchanged_bytes(self):
        end = len(self.ref)
        meta = end + mod.PAGE
        footer = struct.pack(">4sIIQQQ", b"AVBf", 1, 0, end + 528, meta, 256).ljust(64, b"\0")
        ref = (self.ref + b"SEANDROIDENFORCESignerVer02".ljust(mod.PAGE, b"\0")
               + b"AVB0".ljust(mod.PAGE - 64, b"\0") + footer)
        with patch.object(mod, "STOCK_SHA256", mod.digest(ref)):
            for index in (end + 48, meta + 180):
                altered = bytearray(ref)
                altered[index] ^= 1
                report = mod.audit(ref, bytes(altered))
                mod.require_repack(report)
                self.assertTrue(report["errors"])
            bad = bytearray(ref)
            struct.pack_into(">Q", bad, len(bad) - 44, len(bad) + mod.PAGE)
            with self.assertRaises(ValueError):
                mod.inspect(bytes(bad))

    def test_required_flags_and_release(self):
        for opt in mod.REQUIRED:
            with self.subTest(option=opt):
                self.assertTrue(mod.audit(self.ref, kernel(skip=[opt]))["errors"])
        for opt in mod.FORBIDDEN:
            with self.subTest(option=opt):
                self.assertTrue(mod.audit(self.ref, kernel(extra=[opt]))["errors"])
        report = mod.audit(self.ref, kernel("5.4.274-qgki"))
        self.assertTrue(report["errors"])

    def test_malformed_images(self):
        for offset, value in ((8, 0xFFFFFFFF), (12, 0), (20, 1000), (24, 1), (40, 4),
                              (mod.PAGE + 56, 0)):
            broken = bytearray(self.ref)
            struct.pack_into("<I", broken, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                mod.inspect(bytes(broken))
        for broken in (b"", self.ref[:-1], self.ref[:-mod.PAGE],
                       self.ref.replace(b"IKCFG_ST", bytes(8)),
                       self.ref.replace(b"IKCFG_ED", bytes(8))):
            with self.assertRaises(ValueError):
                mod.inspect(broken)
        with self.assertRaises(ValueError):
            mod.inflate(gzip.compress(bytes(5000)), 1024, "large stream")

    def test_tar_member_policy(self):
        source = self.path / "input.tar"
        for names in (["boot.img"], ["./boot.img"], ["boot.img", "./boot.img"],
                      ["../boot.img"], ["subdir/boot.img"]):
            with tarfile.open(source, "w") as archive:
                for name in names:
                    member = tarfile.TarInfo(name)
                    member.size = len(self.ref)
                    archive.addfile(member, io.BytesIO(self.ref))
            if len(names) == 1 and names[0] in ("boot.img", "./boot.img"):
                self.assertEqual(mod.read_image(source), self.ref)
            else:
                with self.assertRaises(ValueError):
                    mod.read_image(source)
        with tarfile.open(source, "w") as archive:
            member = tarfile.TarInfo("boot.img")
            member.type = tarfile.SYMTYPE
            member.linkname = "target"
            archive.addfile(member)
        with self.assertRaises(ValueError):
            mod.read_image(source)

    def test_cli_and_no_overwrite(self):
        ref = self.path / "boot.img"
        raw = self.path / "Image"
        report = self.path / "result.json"
        ref.write_bytes(self.ref)
        raw.write_bytes(kernel())
        opts = ["--stock", str(ref), "--candidate", str(raw)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mod.main(opts + ["--json", str(report)]), 0)
            self.assertFalse(json.loads(report.read_text())["errors"])
            self.assertEqual(mod.main(opts + ["--json", str(ref)]), 2)
            self.assertEqual(ref.read_bytes(), self.ref)
            raw.write_bytes(kernel(skip=["FIVE"]))
            self.assertEqual(mod.main(opts), 1)
            raw.write_bytes(b"broken")
            self.assertEqual(mod.main(opts), 2)

    def test_only_candidate_repack_tar_must_be_boot_only(self):
        def make_tar(name, members):
            path = self.path / name
            with tarfile.open(path, "w") as archive:
                for member in members:
                    entry = tarfile.TarInfo(member)
                    entry.size = len(self.ref)
                    archive.addfile(entry, io.BytesIO(self.ref))
            return str(path)

        stock = make_tar("stock.tar", ["boot.img", "vbmeta.img"])
        opts = ["--stock", stock, "--mode", "control", "--candidate"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mod.main(opts + [stock]), 0)
            self.assertEqual(mod.main(opts + [stock, "--repack"]), 2)
            for names, status in ((["boot.img"], 0), (["./boot.img"], 0),
                                  (["vendor.img", "boot.img"], 2), (["boot.img", "extra"], 2),
                                  (["boot.img", "./boot.img"], 2)):
                with self.subTest(names=names):
                    candidate = make_tar("candidate.tar.md5", names)
                    self.assertEqual(mod.main(opts + [candidate, "--repack"]), status)


if __name__ == "__main__":
    unittest.main()
