#!/usr/bin/env python3
"""Verify the KYD9 kernel release and ABI after linking."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import tarfile
import zlib

from audit_boot import RELEASE, kernel_details, read_image
from compare_q2q_crc import read_symvers, read_image as linked_exports

# SHA-256 of sorted 'name<TAB>lowercase-8-digit-crc<LF>' from __kcrctab,
# independent of vmlinux layout, kernel compression and the order in Module.symvers.
STOCK_ABI_SHA256 = "69ef3b793459a036e0d0ee7ddcc27da51d1249a878e99aa46caa44e53d21f34b"
# BakaSU v1.0.0 + SUSFS v2.4.0 with FASTUH_RKP/FASTUH_KDP disabled:
# 13,736/13,746 exports unchanged; 10 rt_mutex/ww_mutex CRCs differ (0/101 vendor .ko imports).
SUSFS_ABI_SHA256 = "abc0ae11777c051171f503de4b6cd9f500d449d6fe141aa1ade80659dc5a9b79"
EXPECTED_ABI = {
    "stock": STOCK_ABI_SHA256,
    "ksu": SUSFS_ABI_SHA256,
}


def fingerprint(table):
    rows = "".join(f"{name}\t{crc:08x}\n" for name, crc in sorted(table.items()))
    return hashlib.sha256(rows.encode("ascii")).hexdigest()


def verify(image, symvers, release, mode="stock"):
    expected_digest = EXPECTED_ABI[mode]
    info, _ = kernel_details(read_image(image))
    if info["release"] != release:
        raise ValueError(f"Unexpected release in Image: {info['release']}")
    table = read_symvers(symvers)
    digest = fingerprint(table)
    print(f"vmlinux export CRC fingerprint ({mode}):", digest)
    if len(table) != 13746 or digest != expected_digest:
        raise ValueError(
            f"Export table differs from expected KYD9 {mode} ABI. "
            "Compare boot.img and Module.symvers with compare_q2q_crc.py."
        )
    if linked_exports(image) != table:
        raise ValueError("Image does not match Module.symvers. Check for mixed or stale build outputs.")
    print(f"KYD9 release and 13,746 export CRCs ({mode}) match in Image and Module.symvers. Hardware boot remains untested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("symvers", type=Path)
    parser.add_argument("release", choices=[RELEASE])
    parser.add_argument("--mode", choices=["stock", "ksu"], default="stock")
    args = parser.parse_args()
    try:
        verify(args.image, args.symvers, args.release, mode=args.mode)
    except (OSError, ValueError, struct.error, tarfile.TarError, zlib.error) as exc:
        sys.exit(f"Build verification failed: {exc}")


if __name__ == "__main__":
    main()
