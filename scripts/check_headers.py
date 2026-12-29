#!/usr/bin/env python3
"""Compare the embedded IKHEADERS archives in KYD9 kernels, without extracting files."""
from __future__ import annotations

import argparse
import io
import json
import lzma
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import zlib

from audit_boot import STOCK_SHA256, digest, kernel_details, read_image, require
from compare_q2q_crc import image_from

XZ = b"\xfd7zXZ\x00"
KNOWN_MISSING = "include/linux/input/sec_auto_input.h"
GENERATED = {"include/generated/compile.h", "include/generated/autoconf.h"}
OFFSETS = {"include/generated/asm-offsets.h", "include/generated/bounds.h"}
# IKHEADERS strips non-SPDX block comments before packing the source headers.
KSU_HEADERS = {
    "include/linux/susfs.h": "7cac54e0a89d5b343fb63ec2067891c0c569a64860245928302655cc1580d2e5",
    "include/linux/susfs_def.h": "4850504e0711be51c54b4e8fcf9de8ffaa37c7b9b9fe9391543fe814b5c63d48",
}


def hashes(data):
    """Hash each regular header, never following symbolic or hard links."""
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for index, member in enumerate(archive):
            require(index < 16000, "Unexpectedly large IKHEADERS index")
            if member.isdir() or member.issym() or member.islnk():
                continue
            path = PurePosixPath(member.name)
            name = str(path)
            require(member.isreg() and not member.issparse() and member.size <= (4 << 20)
                    and name.startswith(("include/", "arch/arm64/include/"))
                    and name.endswith(".h") and ".." not in path.parts and name not in result,
                    "Unexpected IKHEADERS member")
            with archive.extractfile(member) as stream:
                content = stream.read(member.size)
            require(len(content) == member.size, "Incomplete archived header")
            result[name] = digest(content)
    return result


def headers(path):
    image = image_from(path)
    info, cfg = kernel_details(image)
    require(cfg.get("CONFIG_IKHEADERS") == "y", "IKHEADERS is not enabled")
    candidates = list(re.finditer(re.escape(XZ), image))
    require(0 < len(candidates) <= 8, "Unexpected number of XZ signatures")
    matches = []
    for hit in candidates:
        offset = hit.start()
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 << 20)
        try:
            buf = decoder.decompress(image[offset:offset+(10 << 20)], max_length=64 << 20)
        except lzma.LZMAError:
            continue  # The kernel also contains the XZ magic as a string.
        if not decoder.eof or buf[257:262] != b"ustar":
            continue
        table = hashes(buf)
        if OFFSETS <= table.keys() and "include/linux/sched.h" in table:
            matches.append(table)
    require(len(matches) == 1, "Expected one embedded archive containing kernel headers")
    return info, matches[0]


def compare(ref, other, mode="stock"):
    def source(names):
        return {k for k in names if not k.startswith("include/config/") and "/generated/" not in k}

    def changes(a, b):
        return {"identical": sum(ref[k] == other[k] for k in a & b),
                "different": sorted(k for k in a & b if ref[k] != other[k]),
                "missing": sorted(a - b), "extra": sorted(b - a)}

    src = changes(source(ref), source(other))
    generated = changes({k for k in ref if "/generated/" in k},
                        {k for k in other if "/generated/" in k})
    errors = []
    expected = KSU_HEADERS if mode == "ksu" else {}
    if src["different"] or set(src["missing"]) - {KNOWN_MISSING}:
        errors.append("Unexpected change in source headers")
    if set(src["extra"]) != expected.keys():
        errors.append(f"Unexpected set of additional source headers for {mode}")
    for name, sha256 in expected.items():
        if name in other and other[name] != sha256:
            errors.append(f"Unexpected SHA-256 for {name}")
    if generated["missing"] or generated["extra"] or set(generated["different"]) - GENERATED:
        errors.append("Unexpected change in generated headers")
    offsets_match = all(k in ref and ref[k] == other.get(k) for k in OFFSETS)
    if not offsets_match:
        errors.append("The archived assembly offsets or compiler bounds differ")
    return {"mode": mode, "source_headers": src, "generated_headers": generated, "offsets_and_bounds_match": offsets_match,
            "errors": errors, "scope": "Regular .h files only. Skips include/config markers and links. "
            "Header equality does not prove runtime ABI compatibility or successful boot."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path, help="Original KYD9 boot.img or TAR")
    p.add_argument("candidate", type=Path, help="Image, boot.img or TAR")
    p.add_argument("--mode", choices=("stock", "ksu"), default="stock",
                   help="Expected candidate header set (default: stock)")
    p.add_argument("--json", type=Path, help="New report path")
    args = p.parse_args()
    try:
        require(digest(read_image(args.stock)) == STOCK_SHA256, "Unexpected stock boot image")
        baseline, ref = headers(args.stock)
        current, other = headers(args.candidate)
        report = compare(ref, other, args.mode)
        report.update(stock=baseline["kernel_sha256"], candidate=current["kernel_sha256"])
        if args.json:
            with args.json.open("x", encoding="utf-8") as output:
                json.dump(report, output, indent=2)
                output.write("\n")
    except (OSError, EOFError, ValueError, tarfile.TarError, zlib.error) as exc:
        print("Input error:", exc, file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    sys.exit(main())
