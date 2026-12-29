#!/usr/bin/env python3
"""Check that a BOOT-only release embeds the Image from a specific Actions run."""

import argparse
from pathlib import Path
import re
import struct
import sys
import tarfile
import zlib

from audit_boot import audit, digest, read_image, require, require_repack

VBMETA_DISABLED_SHA256 = "8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33"
VBMETA_SIZE = 4096


def verify_vbmeta(package):
    require(package.is_file() and package.name.lower().endswith(".tar"),
            "Expected an uncompressed vbmeta TAR")
    with tarfile.open(package, mode="r:") as tar:
        members = tar.getmembers()
        require(len(members) == 1 and members[0].name in ("vbmeta.img", "./vbmeta.img"),
                "Expected a TAR containing only vbmeta.img")
        member = members[0]
        require(member.isreg() and not member.issparse() and member.size == VBMETA_SIZE,
                f"Expected a regular {VBMETA_SIZE}-byte vbmeta.img member")
        with tar.extractfile(member) as stream:
            data = stream.read(VBMETA_SIZE)
    require(len(data) == VBMETA_SIZE, "Incomplete vbmeta.img in TAR")
    magic, maj, min_, auth_sz, aux_sz, alg, *_ = struct.unpack_from(">4sIIQQI", data, 0)
    desc_sz, = struct.unpack_from(">Q", data, 104)
    flags, = struct.unpack_from(">I", data, 120)
    require(magic == b"AVB0" and (maj, min_) == (1, 0), "Invalid AVB0 header")
    require(auth_sz == 0 and aux_sz == 0 and alg == 0 and desc_sz == 0 and flags == 0x03,
            "Expected an empty disabled vbmeta image (alg=0, flags=0x03)")
    actual = digest(data)
    require(actual == VBMETA_DISABLED_SHA256, "vbmeta.img SHA-256 differs from the verified image")
    return actual


def verify(stock, package, image, checksum, mode):
    require(package.name.lower().endswith(".tar"), "Expected an uncompressed BOOT-only TAR")
    require(checksum.is_file() and checksum.stat().st_size <= 256, "Expected the Actions Image.sha256")
    fields = checksum.read_text(encoding="ascii").split()
    require(len(fields) == 2 and fields[1] == "Image" and re.fullmatch("[a-f0-9]{64}", fields[0]),
            "Expected a single SHA-256 entry for Image")
    expected = fields[0]
    require(digest(read_image(image)) == expected, "Raw Image differs from the Actions checksum")
    report = audit(read_image(stock), read_image(package, boot_only=True), mode)
    require_repack(report)
    require(not report["errors"], "\n".join(report["errors"]))
    # Two different builds can share the release string, ABI and configuration.
    require(report["candidate"]["kernel_sha256"] == expected, "TAR contains a different kernel")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path, help="Original KYD9 boot.img")
    parser.add_argument("package", type=Path, help="Release TAR containing only boot.img")
    parser.add_argument("image", type=Path, help="Raw Image from the successful build")
    parser.add_argument("checksum", type=Path, help="Image.sha256 from the same run's diagnostics")
    parser.add_argument("--mode", choices=("control", "ksu"), required=True)
    parser.add_argument("--vbmeta", type=Path, help="Optional TAR containing only disabled vbmeta.img")
    args = parser.parse_args()
    try:
        report = verify(args.stock, args.package, args.image, args.checksum, args.mode)
        vbmeta_hash = verify_vbmeta(args.vbmeta) if args.vbmeta else None
    except (OSError, EOFError, ValueError, struct.error, tarfile.TarError, zlib.error) as exc:
        sys.exit(f"Release check failed: {exc}")
    print("Image and packaged kernel match the Actions SHA-256:", report["candidate"]["kernel_sha256"])
    if vbmeta_hash:
        print("Disabled vbmeta.img verified (AVB0 v1.0, alg=0, flags=0x03):", vbmeta_hash)
    for warning in report["warnings"]:
        print("Warning:", warning)
    print(report["scope"])


if __name__ == "__main__":
    main()
