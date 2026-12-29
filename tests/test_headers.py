import io
import lzma
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_headers as hdr
from test_audit_boot import kernel


def archive(names):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name in names:
            entry = tarfile.TarInfo(name)
            entry.size = 1
            tar.addfile(entry, io.BytesIO(b"x"))
        link = tarfile.TarInfo("include/linux/link.h")
        link.type = tarfile.SYMTYPE
        link.linkname = "ignore"
        tar.addfile(link)
    return buf.getvalue()


class HeaderChecks(unittest.TestCase):
    def test_only_known_omission_is_accepted(self):
        ref = {name: "A" for name in hdr.OFFSETS | hdr.GENERATED | {
            "include/linux/cred.h", hdr.KNOWN_MISSING, "include/config/probe.h"}}
        other = {k: v for k, v in ref.items() if k != hdr.KNOWN_MISSING}
        other["include/generated/compile.h"] = "B"
        other["include/config/probe.h"] = "C"
        result = hdr.compare(ref, other)
        self.assertEqual(result["source_headers"]["identical"], 1)
        self.assertFalse(result["errors"])
        for k in ("include/linux/cred.h", "include/generated/asm-offsets.h", "include/generated/bounds.h"):
            with self.subTest(name=k):
                self.assertTrue(hdr.compare(ref, {**other, k: "changed"})["errors"])

    def test_only_ksu_accepts_the_two_pinned_headers(self):
        ref = {name: "A" for name in hdr.OFFSETS | {"include/linux/sched.h"}}
        candidate = {**ref, **hdr.KSU_HEADERS}
        self.assertEqual(set(hdr.KSU_HEADERS), {"include/linux/susfs.h", "include/linux/susfs_def.h"})
        self.assertTrue(hdr.compare(ref, candidate)["errors"])
        self.assertFalse(hdr.compare(ref, candidate, "ksu")["errors"])
        for name in candidate:
            with self.subTest(name=name):
                missing = candidate.copy()
                del missing[name]
                self.assertTrue(hdr.compare(ref, missing, "ksu")["errors"])
                changed = {**candidate, name: "tampered"}
                self.assertTrue(hdr.compare(ref, changed, "ksu")["errors"])
        extra = {**candidate, "include/linux/unexpected.h": "A"}
        self.assertTrue(hdr.compare(ref, extra, "ksu")["errors"])

    def test_archived_header_digests_match_the_patch(self):
        patch = Path(__file__).resolve().parents[1] / "patches/q2q-kyd9-susfs-v2.4.0.patch"
        data = patch.read_bytes()
        for name, expected in hdr.KSU_HEADERS.items():
            with self.subTest(name=name):
                section = data.split(f"+++ ksu/{name}\t".encode(), 1)[1].split(b"\ndiff ", 1)[0]
                added = section.splitlines()[2:]
                self.assertTrue(all(line.startswith(b"+") for line in added))
                source = b"".join(line[1:] + b"\n" for line in added)
                stripped = re.sub(rb"/\*(?![^*]*SPDX).*?\*/", b"", source, flags=re.S)
                self.assertEqual(hdr.digest(stripped), expected)

    def test_bad_archive_paths_and_duplicates_fail(self):
        for names in (["../file.h"], ["include/linux/../../escape.h"], ["include/1.h", "include/1.h"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                hdr.hashes(archive(names))

    def test_exactly_one_embedded_archive(self):
        names = hdr.OFFSETS | {"include/linux/sched.h"}
        compressed = lzma.compress(archive(sorted(names)), preset=0)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "Image"
            base = kernel(extra=["IKHEADERS"]) + hdr.XZ + bytes(16)
            path.write_bytes(base + compressed)
            self.assertEqual(set(hdr.headers(path)[1]), names)
            for bad in (compressed[:-20], compressed * 2):
                path.write_bytes(base + bad)
                with self.assertRaises(ValueError):
                    hdr.headers(path)


if __name__ == "__main__":
    unittest.main()
