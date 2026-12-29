#!/usr/bin/env python3
"""Offline ABI diagnostic for the q2q ARM64 Linux 5.4.274 KYD9 image layout.

Reads stock and candidate Image, Android boot.img v3 or Odin tar containing boot.img.
Candidate can also be Module.symvers (only built-in vmlinux exports are compared).
Writes no data, does not load modules, and never contacts a phone.
"""
import argparse
from pathlib import Path
import re
import struct
import sys
import tarfile
import zlib

from audit_boot import kernel_details, read_image as read_container

MAGIC = b"ARM\x64"
FIRST_NAMES = b"kimage_vaddr\0__arm_smccc_smc\0"
SYMBOL = re.compile(rb"[A-Za-z_][A-Za-z_0-9.]*")
RELATIVE = struct.pack("<Q", 1027)  # R_AARCH64_RELATIVE


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def image_from(path):
    data = read_container(path)
    if data.startswith(b"ANDROID!"):
        check(len(data) >= 4096 and struct.unpack_from("<I", data, 40)[0] == 3,
              "Only boot header v3 is supported")
        size = struct.unpack_from("<I", data, 8)[0]
        check(size + 4096 <= len(data), "Truncated boot image")
        data = data[4096:4096 + size]
    check(data[56:60] == MAGIC, "Expected uncompressed ARM64 Image")
    return data


def read_image(path):
    image = image_from(path)
    info, config = kernel_details(image)
    check(info["release"].startswith("5.4.274-qgki"), "Unsupported kernel version")
    check(config.get("CONFIG_MODVERSIONS") == "y", "No module version table")
    check("CONFIG_RELR" not in config and "CONFIG_MODULE_REL_CRCS" not in config,
          "Only the q2q RELA/direct-CRC layout is supported. Use Module.symvers for the candidate.")
    # The zeroed RELA table has three 8-byte slots per symbol. Four-byte
    # CRCs sit between that table and the symbol strings.
    strings = image.index(FIRST_NAMES)
    check(image.count(FIRST_NAMES) == 1 and strings % 4 == 0, "Invalid symbol string anchor")
    zeros = image.rfind(bytes(32), max(0, strings - 256*1024), strings)
    check(zeros >= 0, "No unrelocated kernel_symbol table found")
    crc_base = zeros + 32
    count, extra = divmod(strings - crc_base, 4)
    check(12000 <= count <= 16000 and not extra, "Unexpected CRC table size")
    symbols = crc_base - count * 24
    check(symbols % 8 == 0 and not any(image[symbols:crc_base]), "Unexpected kernel_symbol layout")
    # The first export's relocation identifies the link base. Check every
    # name slot against that base before trusting the CRCs.
    first = image.index(b"\0I_BDEV\0", strings) + 1
    relocations = {}
    candidates = set()
    for match in re.compile(RELATIVE).finditer(image, strings):
        at = match.start()
        if at % 8 or at+16 > len(image):
            continue
        slot, _, pointer = struct.unpack_from("<QQQ", image, at - 8)
        if slot >> 48 != 0xffff or pointer >> 48 != 0xffff:
            continue
        relocations[slot] = pointer
        if pointer - slot == first - (symbols + 8):
            base = slot - symbols - 8
            if base % 4096 == 0:
                candidates.add(base)
    check(len(candidates) == 1, "No unique q2q relocation layout")
    base = candidates.pop()
    result = {}
    order = []
    for i in range(count):
        slot = base + symbols + 24*i + 8
        offset = relocations.get(slot, 0) - base
        check(strings <= offset < strings + 1024*1024, "Name outside __ksymtab_strings")
        name = image[offset:image.index(b"\0", offset, offset + 512)]
        check(SYMBOL.fullmatch(name), "Invalid export name")
        name = name.decode("ascii")
        check(name not in result, "Duplicate export name")
        result[name] = struct.unpack_from("<I", image, crc_base + 4*i)[0]
        order.append(name)
    check(order[0] == "I_BDEV" and order[-1] == "zs_unmap_object" and "module_layout" in result,
          "Unexpected first/last kernel export")
    check(sum(a > b for a,b in zip(order, order[1:])) <= 5, "Unsorted exported-symbol tables")
    print(f"{path.name} {info['release']} | Image SHA256 {info['kernel_sha256']}")
    print(f"  {len(result)} vmlinux exports | __kcrctab file offset 0x{crc_base:x}")
    return result


def read_symvers(path):
    result = {}
    check(path.is_file() and 0 < path.stat().st_size < 16*1024*1024, "Invalid symvers size")
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        crc, name, obj, *_ = line.split()
        if Path(obj).name != "vmlinux":
            continue
        check(re.fullmatch(r"0x[0-9a-fA-F]{8}", crc) and SYMBOL.fullmatch(name.encode("ascii")),
              "Invalid vmlinux export")
        check(name not in result, "Duplicate symbol in Module.symvers")
        result[name] = int(crc, 16)
    check("module_layout" in result and len(result) > 10000, "Incomplete Module.symvers")
    print(f"{path.name} | {len(result)} vmlinux exports")
    return result


def fmt(value):
    return "-" if value is None else f"0x{value:08x}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--all", action="store_true", help="Print every changed or missing CRC and extra export")
    parser.add_argument("--mode", choices=("stock", "ksu"),
                        help="Require the pinned stock and candidate ABI fingerprints. "
                             "Without --mode, any difference fails.")
    args = parser.parse_args(argv)
    ref = read_image(args.stock)
    cur = read_symvers(args.candidate) if args.candidate.name.endswith(".symvers") else read_image(args.candidate)
    matched = set(ref) & set(cur)
    changed = {key for key in matched if ref[key] != cur[key]}
    missing = set(ref) - set(cur)
    extra = set(cur) - set(ref)
    print(f"Unchanged {len(matched)-len(changed)} | Different CRC {len(changed)} | Missing {len(missing)} | Extra {len(extra)}")
    print("symbol\tstock\tcandidate")
    for name in ["module_layout", "__stack_chk_guard", "__cfi_slowpath", "__ubsan_handle_cfi_check_fail_abort",
                 "module_put", "printk", "free_irq", "usb_alloc_urb", "__kmalloc", "kmalloc_caches"]:
        print(f"{name}\t{fmt(ref.get(name))}\t{fmt(cur.get(name))}")
    for label, keys in (("Different", changed), ("Missing", missing), ("Extra", extra)):
        count = len(keys) if args.all else 15
        for name in sorted(keys)[:count]:
            print(f"{label}\t{name}\t{fmt(ref.get(name))}\t{fmt(cur.get(name))}")
    print("Export CRCs only. No proof of module loading or boot. Compare against actual vendor module imports.")
    if args.mode:
        from check_image import EXPECTED_ABI, fingerprint

        failed = False
        for label, table, mode in (("Reference", ref, "stock"), ("Candidate", cur, args.mode)):
            digest = fingerprint(table)
            print(f"{label} ABI SHA-256 ({mode}): {digest}")
            if digest != EXPECTED_ABI[mode]:
                print(f"{label} does not match the pinned KYD9 {mode} ABI", file=sys.stderr)
                failed = True
        return int(failed)
    return int(bool(changed or missing or extra))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, tarfile.TarError, struct.error, zlib.error) as exc:
        sys.exit(f"Unsupported input: {exc}")
