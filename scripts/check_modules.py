#!/usr/bin/env python3
"""Read-only import/export CRC check for the SM-F926N KYD9 qgki module set.

Usage: check_modules.py OUT_DIR_OR_BOOT_OR_IMAGE VENDOR_LIB_MODULES [--json PATH]
Only the root modules.load is used, never the separate vendor/5.4-gki tree.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tarfile
import zlib

from audit_boot import RELEASE
from compare_q2q_crc import read_image, read_symvers
from check_image import fingerprint

MAGIC = RELEASE + " SMP preempt mod_unload modversions aarch64"
MODULE_COUNT = 101
VENDOR_ONLY = {"qca_cld3_wlan.ko", "rmnet_core.ko", "rmnet_ctl.ko", "rmnet_offload.ko", "rmnet_shs.ko"}
MAX_SIZE = 128 * 1024**2


def require(cond, message):
    if not cond:
        raise ValueError(message)


def item(data, offset):
    require(0 <= offset < len(data), "Bad ELF string offset")
    end = data.find(b"\0", offset, offset + 4096)
    require(end >= 0, "Unterminated ELF string")
    return data[offset:end]


def module(path):
    require(not path.is_symlink() and path.is_file() and 64 <= path.stat().st_size <= MAX_SIZE,
            f"Invalid module file: {path.name}")
    data = path.read_bytes()
    require(data[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", data, 16) == (1, 183),
            f"{path.name}: expected ARM64 ELF64 relocatable module")
    shoff = struct.unpack_from("<Q", data, 40)[0]
    entsize, count, names_ix = struct.unpack_from("<HHH", data, 58)
    require(entsize == 64 and 0 < count <= 8192 and names_ix < count and
            64 <= shoff <= len(data) - 64 * count, "Bad ELF section table")
    sections = list(struct.iter_unpack("<IIQQQQIIQQ", data[shoff:shoff+64*count]))

    def body(index):
        require(0 <= index < count, "Bad ELF section index")
        start, size = sections[index][4:6]
        require(start + size <= len(data), "Truncated ELF section")
        return data[start:start + size]

    names = body(names_ix)
    by_name = {item(names, header[0]): i for i, header in enumerate(sections)}
    require(all(key in by_name for key in (b".modinfo", b"__versions", b".symtab")),
            f"{path.name}: incomplete module metadata")
    tags = body(by_name[b".modinfo"]).split(b"\0")
    version = [t[9:].decode("ascii").strip() for t in tags if t.startswith(b"vermagic=")]
    require(len(version) == 1, "Ambiguous vermagic")
    imports, exports = {}, {}
    versions = body(by_name[b"__versions"])
    require(versions and len(versions) % 64 == 0, "Unexpected __versions layout")
    for crc, field in struct.iter_unpack("<Q56s", versions):
        name = item(field, 0).decode("ascii")
        require(name and name not in imports and crc < 2**32, "Bad module import")
        imports[name] = crc

    # KYD9 uses ABS __crc_ records. Confirm each provider actually exports the
    # symbol via a __ksymtab entry before treating it as available to consumers.
    i = by_name[b".symtab"]
    require(sections[i][9] == 24, "Unexpected ELF symbol size")
    string_table = body(sections[i][6])
    exported = set()
    for offset, flags, _, sec, value, _ in struct.iter_unpack("<IBBHQQ", body(i)):
        if not offset:
            continue
        name = item(string_table, offset)
        if name.startswith(b"__ksymtab_") and sec < count and item(names, sections[sec][0]).startswith(b"__ksymtab"):
            exported.add(name[10:].decode("ascii"))
        if sec == 0xfff1 and (flags >> 4) in (1, 2) and name.startswith(b"__crc_"):
            require(value < 2**32, "Invalid export CRC")
            exports[name[6:].decode("ascii")] = value
    require(set(exports) <= exported, f"{path.name}: missing symbol provider record")
    return version[0], imports, exports, hashlib.sha256(data).hexdigest()


def modules_at(root):
    listing = root / "modules.load"
    require(listing.is_file() and not listing.is_symlink(), "Need the original root modules.load")
    names = [s.strip() for s in listing.read_text(encoding="ascii").splitlines()
             if s.strip() and not s.strip().startswith("#")]
    require(len(set(names)) == len(names) == MODULE_COUNT, "Need the 101 modules from vendor/lib/modules")
    require(all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*\.ko", n) for n in names),
            "Invalid module name in modules.load")
    return {n: module(root / n) for n in names}


def built_at(out):
    """Read only the modules that this specific Kbuild invocation lists."""
    out = out.resolve(strict=True)
    listing = out / "modules.order"
    require(listing.is_file() and not listing.is_symlink() and listing.stat().st_size < 2**20,
            "Expected modules.order in the completed build directory")
    files = {}
    for entry in listing.read_text(encoding="ascii").splitlines():
        rel = Path(entry)
        require(entry and not rel.anchor and "\\" not in entry and ":" not in entry and ".." not in rel.parts
                and rel.suffix == ".ko" and rel.name not in files, "Invalid or duplicate module path")
        path = out / rel
        require(out in path.resolve(strict=True).parents, "Module path points outside build directory")
        files[rel.name] = module(path)
    require(files, "Empty modules.order")
    return files


def compare_built(vendor, built):
    shared = vendor.keys() & built.keys()
    changed = {}
    for name in sorted(shared):
        fields = [tag for index, tag in enumerate(("vermagic", "imports", "exports"))
                  if vendor[name][index] != built[name][index]]
        if fields:
            changed[name] = fields
    return {"total": len(built), "matching_tables": len(shared) - len(changed),
            "vendor_only": sorted(vendor.keys() - built.keys()),
            "build_only": sorted(built.keys() - vendor.keys()), "changed": changed}


def compare(kernel, modules):
    errors, checks = [], []
    provider = {key: ("vmlinux", value) for key, value in kernel.items()}
    counts = Counter()
    for name, (version, _, exports, _) in modules.items():
        if version != MAGIC:
            errors.append(f"{name}: unexpected module set or vermagic")
        for symbol, value in exports.items():
            if symbol in provider:
                errors.append(f"{name}: ambiguous provider for {symbol}")
            provider[symbol] = (name, value)
    unique = set()
    for name, (_, imports, exports, filehash) in modules.items():
        own = Counter()
        for symbol, crc in imports.items():
            source, expected = provider.get(symbol, (None, None))
            unique.add(symbol)
            if expected is None:
                errors.append(f"{name}: unknown provider for {symbol}")
                own["unresolved"] += 1
            elif crc != expected:
                errors.append(f"{name}: {symbol} needs {crc:#010x}, {source} exports {expected:#010x}")
                own["crc_mismatch"] += 1
            else:
                own["kernel" if source == "vmlinux" else "peer_module"] += 1
        counts.update(own)
        checks.append(dict(name=name, imports=len(imports), exports=len(exports),
                           sha256=filehash, **own))
    return {"modules": len(checks), "references": sum(counts.values()),
            "unique_symbols": len(unique), "matches_by_source": dict(counts),
            "vmlinux_fingerprint": fingerprint(kernel), "errors": errors, "details": checks}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path, help="Build directory, Module.symvers, raw Image, boot.img or Odin TAR")
    p.add_argument("modules", type=Path, help="Stock vendor/lib/modules containing modules.load and 101 .ko")
    p.add_argument("--built-dir", type=Path, help="Also compare locally built module metadata from modules.order")
    p.add_argument("--json", type=Path, help="New report path")
    args = p.parse_args()
    source = args.candidate
    if source.is_dir():
        source = source / "Module.symvers"
    try:
        kernel = read_symvers(source) if source.name.endswith(".symvers") else read_image(source)
        vendor = modules_at(args.modules)
        report = compare(kernel, vendor)
        if args.built_dir:
            metadata = compare_built(vendor, built_at(args.built_dir))
            report["built_modules"] = metadata
            if metadata["changed"] or metadata["build_only"] or set(metadata["vendor_only"]) != VENDOR_ONLY:
                report["errors"].append("Unexpected differences in locally built modules")
        if args.json:
            with args.json.open("x", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
                f.write("\n")
    except (OSError, ValueError, struct.error, tarfile.TarError, zlib.error) as exc:
        print("Input error:", exc, file=sys.stderr)
        return 2
    print(f"{report['modules']} modules, {report['references']} references, "
          f"{report['unique_symbols']} unique symbols")
    print(report["matches_by_source"])
    if args.built_dir:
        print("Built module comparison:", report["built_modules"])
    for issue in report["errors"][:20]:
        print(issue)
    print("Import CRC checks only. Module loading, structure layouts and boot are not proven.")
    return int(bool(report["errors"]))


if __name__ == "__main__":
    sys.exit(main())
