#!/usr/bin/env python3
"""Read-only comparison of a KYD9 boot image, uncompressed Odin TAR, or arm64 Image.

Exit 0 means the checks performed here passed, 1 means a comparison failed,
2 means an input was malformed or unreadable. No image or partition is written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tarfile
import zlib


PAGE = 4096
PARTITION = 96 * 1024 * 1024
STOCK_SHA256 = "29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55"
RELEASE = "5.4.274-qgki-30958977-abF926NKSU7KYD9"
REQUIRED = (
    "MACH_Q2Q_KOR_SINGLEX FASTUH FASTUH_RKP FASTUH_KDP SECURITY_DEFEX FIVE "
    "PROCA MODULES MODVERSIONS ASM_MODVERSIONS LTO LTO_CLANG THINLTO "
    "CFI_CLANG CFI_CLANG_SHADOW SECURITY_SELINUX STACKPROTECTOR_STRONG"
).split()
FORBIDDEN = "RELR CFI_PERMISSIVE STACKPROTECTOR_PER_TASK".split()
NOTICE = ("Offline checks only. Signatures, device state, module ABI and actual "
          "boot have not been validated by this tool.")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def align(size):
    return (size + PAGE - 1) // PAGE * PAGE


def read_image(path, *, boot_only=False):
    """Read a bounded regular file or one root boot.img member. Never extract a TAR."""
    require(path.is_file(), f"Not a regular file: {path.name}")
    if path.name.lower().endswith((".tar", ".tar.md5")):
        with tarfile.open(path, mode="r:") as tar:
            member = None
            for entry in tar:
                if entry.name not in ("boot.img", "./boot.img"):
                    require(not boot_only, "Candidate TAR must contain only boot.img at the root")
                    continue
                require(member is None, "Duplicate boot.img in TAR")
                member = entry
            require(member is not None, "Missing boot.img at TAR root")
            require(member.isreg() and not member.issparse(), "Invalid boot.img member")
            require(0 < member.size <= PARTITION, "Invalid TAR member size")
            with tar.extractfile(member) as stream:
                data = stream.read(member.size)
            require(len(data) == member.size, "Incomplete boot.img in TAR")
            require(data.startswith(b"ANDROID!"), "Invalid boot.img in TAR")
            return data
    require(0 < path.stat().st_size <= PARTITION, "Expected a file up to 96 MiB")
    return path.read_bytes()


def inflate(data, limit, label):
    stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
    result = stream.decompress(data, limit + 1)
    require(stream.eof and len(result) <= limit, f"Invalid or oversized {label}")
    require(not stream.unused_data.strip(b"\x00"), f"Extra data after {label}")
    return result


def kernel_details(image):
    require(len(image) >= 64 and image[56:60] == b"ARMd", "Expected raw ARM64 Image")
    banner = re.search(rb"Linux version ([A-Za-z0-9_.+~-]{1,128}) ", image)
    require(banner, "Missing Linux release")
    begin = image.find(b"IKCFG_ST\x1f\x8b\x08")
    require(begin >= 0, "Missing embedded IKCONFIG")
    stop = image.find(b"IKCFG_ED", begin + 8)
    require(stop > begin and stop - begin < 1024 * 1024, "Invalid IKCONFIG range")
    raw = inflate(image[begin + 8:stop], 4 * 1024 * 1024, "IKCONFIG")
    cfg = {}
    for line in raw.decode("utf-8").splitlines():
        if not line.startswith("CONFIG_"):
            continue
        key, sep, value = line.partition("=")
        require(sep and re.fullmatch(r"CONFIG_[A-Za-z0-9_]+", key), "Malformed config key")
        require(key not in cfg, "Duplicate config key")
        if value != "n":
            cfg[key] = value
    require(cfg, "Empty configuration")
    info = {
        "release": banner[1].decode("ascii"),
        "kernel_size": len(image),
        "kernel_sha256": digest(image),
        "config_sha256": digest(raw),
        "ksu": cfg.get("CONFIG_KSU") == "y",
    }
    return info, cfg


def inspect(data):
    if not data.startswith(b"ANDROID!"):
        info, cfg = kernel_details(data)
        info["format"] = "Image"
        return info, cfg
    require(PAGE <= len(data) <= PARTITION and len(data) % PAGE == 0,
            "Invalid boot size or page alignment")
    ksize, rsize, osver, hsize, *reserved, version = struct.unpack_from("<9I", data, 8)
    require(version == 3 and hsize == 1580, "Expected Android boot header v3 (1580 bytes)")
    require(not any(reserved), "Nonzero reserved header fields")
    roff = PAGE + align(ksize)
    end = roff + align(rsize)
    require(ksize >= 64 and rsize > 0 and end <= len(data), "Invalid section bounds")
    info, cfg = kernel_details(data[PAGE:PAGE + ksize])
    packed = data[roff:roff + rsize]
    ramdisk = inflate(packed, 32 << 20, "ramdisk")
    require(ramdisk.startswith((b"070701", b"070702")), "Expected a CPIO ramdisk")
    info.update({
        "format": "boot.img", "boot_size": len(data), "boot_sha256": digest(data),
        "header_version": version, "page_size": PAGE, "os_field": f"0x{osver:08x}",
        "header_except_kernel_length_sha256": digest(data[:8] + data[12:PAGE]),
        "cmdline_sha256": digest(data[44:hsize]),
        "ramdisk_offset": roff, "ramdisk_size": rsize,
        "ramdisk_sha256": digest(packed), "cpio_sha256": digest(ramdisk),
        "avb_footer_present": len(data) >= end + 64 and data[-64:-60] == b"AVBf",
        "seandroid_marker_present": data.startswith(b"SEANDROIDENFORCE", end),
        "samsung_signer_marker_present": data.startswith(b"SignerVer02", end + 16),
        "samsung_block_sha256": None, "avb_metadata_sha256": None,
    })
    if info["avb_footer_present"]:
        # Check offsets in the v1 footer before reading the preserved metadata.
        # Hashes show whether bytes were copied. They never attest an OEM signature.
        major, minor, payload, offset, size = struct.unpack_from(">IIQQQ", data, len(data) - 60)
        require((major, minor) == (1, 0) and end <= payload <= offset and offset % PAGE == 0
                and 256 <= size <= len(data) - offset - 64 and data[offset:offset+4] == b"AVB0",
                "Invalid KYD9 footer or metadata bounds")
        info["samsung_block_sha256"] = digest(data[end:offset])
        info["avb_metadata_sha256"] = digest(data[offset:offset+size])
    return info, cfg


def audit(stock, candidate, mode=None):
    ref, old = inspect(stock)
    require(ref.get("boot_sha256") == STOCK_SHA256 and ref["release"] == RELEASE,
            "The reference is not the verified SM-F926N KYD9 boot image")
    new, cfg = inspect(candidate)
    failures, warnings = [], []
    if new["release"] != RELEASE:
        failures.append("Kernel release differs from KYD9")
    if mode and new["ksu"] != (mode == "ksu"):
        failures.append(f"CONFIG_KSU does not match --mode {mode}")
    if mode == "ksu":
        required = [k for k in REQUIRED if k not in ("FASTUH_RKP", "FASTUH_KDP")]
        required.extend(("KSU_SUSFS", "TMPFS_XATTR"))
        for key in ("FASTUH_RKP", "FASTUH_KDP"):
            if "CONFIG_" + key in cfg:
                failures.append(f"Unexpected CONFIG_{key} in ksu SUSFS mode")
    else:
        required = REQUIRED
    for key in required:
        if cfg.get("CONFIG_" + key) != "y":
            failures.append(f"Expected CONFIG_{key}=y")
    for key in FORBIDDEN:
        if "CONFIG_" + key in cfg:
            failures.append(f"Unexpected CONFIG_{key}")
    if cfg.get("CONFIG_CC_VERSION_TEXT") != old.get("CONFIG_CC_VERSION_TEXT"):
        failures.append("Compiler differs from the stock compiler")
    if new["format"] == "boot.img":
        for field in ("cmdline_sha256", "os_field", "cpio_sha256"):
            if new[field] != ref[field]:
                failures.append(f"Changed {field}")
        if new["ramdisk_sha256"] != ref["ramdisk_sha256"] and new["cpio_sha256"] == ref["cpio_sha256"]:
            warnings.append("Compressed ramdisk changed. Decompressed CPIO is identical")
        for field in ("boot_size", "avb_footer_present", "seandroid_marker_present",
                      "samsung_signer_marker_present"):
            if ref[field] != new[field]:
                warnings.append(f"Different {field}")
        if new["boot_sha256"] != ref["boot_sha256"] and new["avb_footer_present"]:
            warnings.append("Changed boot with AVB metadata. Footer and signer markers do not certify a new image")
    else:
        warnings.append("Raw Image only. Boot header, ramdisk and footer were not checked")
    changes = sorted(k for k in old.keys() | cfg.keys() if old.get(k) != cfg.get(k))
    if "CONFIG_SEC_AUTO_INPUT" in changes:
        warnings.append("CONFIG_SEC_AUTO_INPUT differs from stock")
    # Do not print command lines, configuration values or embedded key material.
    return {"stock": ref, "candidate": new, "changed_options": changes,
            "errors": failures, "warnings": warnings, "scope": NOTICE}


def require_repack(report):
    """Require the unmodified KYD9 template, apart from the kernel and its length."""
    ref, new = report["stock"], report["candidate"]
    require(new["format"] == "boot.img", "Repack validation requires a boot image")
    for field in ("boot_size", "header_except_kernel_length_sha256", "ramdisk_sha256",
                  "avb_footer_present", "seandroid_marker_present", "samsung_signer_marker_present",
                  "samsung_block_sha256", "avb_metadata_sha256"):
        if new[field] != ref[field]:
            report["errors"].append(f"Repack did not preserve {field}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stock", required=True, type=Path)
    ap.add_argument("--candidate", required=True, type=Path)
    ap.add_argument("--mode", choices=("control", "ksu"))
    ap.add_argument("--repack", action="store_true",
                    help="Require a full-size KYD9 boot image with the original compressed ramdisk. "
                         "A candidate TAR must contain only boot.img.")
    ap.add_argument("--json", type=Path, help="Save a new report, without overwriting an existing file")
    args = ap.parse_args(argv)
    try:
        report = audit(read_image(args.stock), read_image(args.candidate, boot_only=args.repack), args.mode)
        if args.repack:
            require_repack(report)
        if args.json:
            with args.json.open("x", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
                f.write("\n")
    except (OSError, EOFError, ValueError, tarfile.TarError, zlib.error) as exc:
        print(f"Invalid input or output: {exc}", file=sys.stderr)
        return 2
    for key in ("stock", "candidate"):
        entry = report[key]
        print(key, entry["format"], entry["release"], entry["kernel_sha256"])
    print("Changed active options:", ", ".join(report["changed_options"]) or "none")
    for kind in ("warnings", "errors"):
        for item in report[kind]:
            print(kind.upper(), item)
    print(NOTICE)
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
