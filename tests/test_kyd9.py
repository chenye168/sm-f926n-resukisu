import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from patch_vendor_compat import KSU_REQUIRED_DISABLED, KSU_REQUIRED_Y, active, check_config, check_product
from check_image import EXPECTED_ABI, STOCK_ABI_SHA256, SUSFS_ABI_SHA256, fingerprint
import compare_q2q_crc
from check_modules import MAGIC, compare, compare_built, built_at, modules_at, module
from compare_q2q_crc import read_symvers, image_from


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.ref = {"CONFIG_SECURITY_DEFEX":"y", "CONFIG_FASTUH_KDP":"y",
                    "CONFIG_MODVERSIONS":"y", "CONFIG_SEC_AUTO_INPUT":"y"}
        self.generated = dict(self.ref)
        self.generated.pop("CONFIG_SEC_AUTO_INPUT")
        self.generated["CONFIG_TOOLS_SUPPORT_RELR"] = "y"

    def test_source_only_options_are_accounted_for(self):
        self.assertFalse(list(check_config(self.ref, self.generated, "stock")))

    def test_no_mechanism_to_ignore_unrelated_changes(self):
        for key in ("CONFIG_SECURITY_DEFEX", "CONFIG_FASTUH_KDP", "CONFIG_MODVERSIONS"):
            with self.subTest(key=key):
                cfg = dict(self.generated)
                cfg.pop(key)
                self.assertTrue(list(check_config(self.ref, cfg, "stock")))
        for key in ("CONFIG_KSU", "CONFIG_RELR", "CONFIG_CFI_PERMISSIVE"):
            with self.subTest(key=key):
                self.assertTrue(list(check_config(self.ref, dict(self.generated, **{key:"y"}), "stock")))

    def test_pinned_ksu_profile(self):
        cfg = dict(self.generated)
        self.assertTrue(list(check_config(self.ref, cfg, "ksu")))
        for opt in KSU_REQUIRED_Y:
            cfg[opt] = "y"
        for opt in KSU_REQUIRED_DISABLED:
            cfg.pop(opt, None)
        self.assertFalse(list(check_config(self.ref, cfg, "ksu")))
        self.assertTrue(list(check_config(self.ref, dict(cfg, CONFIG_FASTUH_RKP="y"), "ksu")))
        self.assertTrue(list(check_config(self.ref, dict(cfg, CONFIG_KSU_MANUAL_HOOK="y"), "ksu")))
        missing_tmpfs = dict(cfg)
        missing_tmpfs.pop("CONFIG_TMPFS_XATTR")
        self.assertTrue(list(check_config(self.ref, missing_tmpfs, "ksu")))
        self.assertNotEqual(STOCK_ABI_SHA256, SUSFS_ABI_SHA256)

    def test_read_quoted_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".config"
            path.write_text('CONFIG_X="a=b"\n# CONFIG_Y is not set\n')
            self.assertEqual(active(path), {"CONFIG_X":'"a=b"'})

    def test_product_flags_and_linked_debug_symbol(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            de = root / "security/samsung/defex_lsm/core/.defex_common.o.cmd"
            se = root / "security/selinux/.hooks.o.cmd"
            symbols = root / "System.map"
            de.parent.mkdir(parents=True)
            se.parent.mkdir(parents=True)
            de.write_text("cmd := clang -DDEFEX_DSMS_ENABLE\n")
            se.write_text("cmd := clang -DCONFIG_ALWAYS_ENFORCE=true\n")
            symbols.write_text("ffffffff T _start\n")
            self.assertEqual(list(check_product(root)), [])
            de.write_text("cmd := clang -DDEFEX_DEBUG_ENABLE\n")
            se.write_text("cmd := clang\n")
            symbols.write_text("ffffffff T defex_create_debug.llvm.123\n")
            self.assertEqual(len(list(check_product(root))), 3)

    def test_crc_hash_detects_changes_ignores_order(self):
        original = {"foo":1, "bar":2}
        self.assertEqual(fingerprint(original), fingerprint(dict(reversed(list(original.items())))))
        self.assertNotEqual(fingerprint(original), fingerprint({"bar":2}))
        self.assertNotEqual(fingerprint(original), fingerprint({"foo":3, "bar":2}))

    def test_crc_strict_default_and_pinned_profiles(self):
        stock = {"foo": 1, "bar": 2}
        ksu = {"foo": 3, "bar": 2}
        other = {"foo": 4, "bar": 2}
        profiles = {"stock": fingerprint(stock), "ksu": fingerprint(ksu)}

        def run(reference, candidate, *args):
            with patch.object(compare_q2q_crc, "read_image", side_effect=[reference, candidate]):
                return compare_q2q_crc.main(["stock.img", "candidate.img", *args])

        with patch.dict(EXPECTED_ABI, profiles), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run(stock, stock), 0)
            self.assertEqual(run(stock, ksu, "--all"), 1)
            self.assertEqual(run(stock, stock, "--mode", "stock"), 0)
            self.assertEqual(run(stock, ksu, "--mode", "ksu", "--all"), 0)
            self.assertEqual(run(stock, ksu, "--mode", "stock"), 1)
            self.assertEqual(run(stock, other, "--mode", "ksu"), 1)
            self.assertEqual(run(other, ksu, "--mode", "ksu"), 1)
            self.assertEqual(run(other, other, "--mode", "stock"), 1)


class ModuleTests(unittest.TestCase):
    def test_built_modules_are_compared_as_metadata(self):
        vendor = {"a.ko": (MAGIC, {"a": 1}, {"b": 2}, "hash1"),
                  "z.ko": (MAGIC, {}, {}, "hash2")}
        new = {"a.ko": (MAGIC, {"a": 1}, {"b": 2}, "hash3")}
        report = compare_built(vendor, new)
        self.assertEqual(report["matching_tables"], 1)
        self.assertEqual(report["vendor_only"], ["z.ko"])
        self.assertFalse(report["changed"])
        new["a.ko"] = (MAGIC, {"a": 3}, {}, "hash4")
        self.assertEqual(compare_built(vendor, new)["changed"], {"a.ko": ["imports", "exports"]})

    def test_built_module_paths_are_confined(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for entry in ("../file.ko", "/tmp/x.ko", "file.o", ""):
                (root / "modules.order").write_text(entry)
                with self.subTest(entry=entry), self.assertRaises(ValueError):
                    built_at(root)

    def test_malformed_symbol_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "Module.symvers"
            for text in ("0x123456789 name vmlinux", "0xabcd name vmlinux",
                         "0x12345678 name vmlinux\n0x87654321 name vmlinux", ""):
                path.write_text(text)
                with self.subTest(data=text), self.assertRaises(ValueError):
                    read_symvers(path)
            path.write_bytes(b"ANDROID!")
            with self.assertRaises(ValueError):
                image_from(path)

    def test_peer_and_kernel_providers(self):
        modules = {
            "a.ko": (MAGIC, {"kernel_file": 1, "other": 2}, {}, ""),
            "b.ko": (MAGIC, {"kernel_file": 1}, {"other": 2}, ""),
        }
        report = compare({"kernel_file": 1}, modules)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["matches_by_source"], {"kernel": 2, "peer_module": 1})
        self.assertEqual(report["unique_symbols"], 2)
        self.assertEqual(report["references"], 3)

    def test_abi_failures(self):
        modules = {"x.ko": ("wrong", {"a": 2, "b": 3}, {}, "")}
        report = compare({"a": 1}, modules)
        self.assertEqual(len(report["errors"]), 3)
        self.assertEqual(report["matches_by_source"], {"unresolved": 1, "crc_mismatch": 1})

    def test_bad_inventory_or_malformed_elf_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "modules.load").write_text("bad.ko\n")
            (root / "bad.ko").write_bytes(b"?" * 64)
            with self.assertRaises(ValueError):
                modules_at(root)
            with self.assertRaises(ValueError):
                module(root / "bad.ko")


if __name__ == "__main__":
    unittest.main()
