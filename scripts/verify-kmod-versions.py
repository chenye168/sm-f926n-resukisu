#!/usr/bin/env python3
"""Fail unless every built KO carries real MODVERSIONS CRCs from KYD9 symvers."""

import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

# Linux 5.4 arm64: struct modversion_info { unsigned long crc;
# char name[MODULE_NAME_LEN]; }; MODULE_NAME_LEN = 64 - sizeof(unsigned long).
NAME_LEN = 56
RECORD = struct.calcsize("<Q") + NAME_LEN


def load_symvers(path):
    table = {}
    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        fields = raw.split("\t")
        if len(fields) < 4:
            raise ValueError(f"{path}:{lineno}: malformed Module.symvers row")
        try:
            crc = int(fields[0], 16)
        except ValueError as exc:
            raise ValueError(f"{path}:{lineno}: bad CRC {fields[0]!r}") from exc
        table.setdefault(fields[1], []).append((crc, fields[2], fields[3]))
    if not table:
        raise ValueError(f"{path}: empty Module.symvers")
    return table


def dump_versions(objcopy, ko, dest):
    subprocess.run(
        [objcopy, "--dump-section", f"__versions={dest}", str(ko)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def check_ko(objcopy, table, ko):
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "versions.bin"
        dump_versions(objcopy, ko, dump)
        data = dump.read_bytes()
    if not data:
        raise ValueError(f"{ko}: __versions is empty (no symbol version CRCs)")
    if len(data) % RECORD:
        raise ValueError(f"{ko}: __versions size {len(data)} is not a multiple of {RECORD}")
    names = []
    for off in range(0, len(data), RECORD):
        crc = struct.unpack_from("<Q", data, off)[0]
        raw_name = data[off + 8:off + RECORD].split(b"\0", 1)[0]
        try:
            name = raw_name.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{ko}: non-ASCII symbol at offset {off}") from exc
        if not name or name in names:
            raise ValueError(f"{ko}: empty or duplicate version record {name!r}")
        candidates = table.get(name)
        if not candidates:
            raise ValueError(f"{ko}: versioned symbol {name} is absent from authoritative Module.symvers")
        if crc not in [c[0] for c in candidates]:
            expected = ", ".join(f"0x{c[0]:08x}" for c in candidates)
            raise ValueError(f"{ko}: CRC mismatch for {name}: module 0x{crc:08x}, KYD9 {expected}")
        names.append(name)
    if "module_layout" not in names:
        raise ValueError(f"{ko}: no module_layout version record")
    print(f"OK {ko}: {len(names)} versioned imports, module_layout CRC verified")
    return names


def main():
    if len(sys.argv) < 3:
        print(f"usage: {sys.argv[0]} Module.symvers foo.ko [bar.ko ...]", file=sys.stderr)
        return 2
    objcopy = shutil.which("objcopy") or shutil.which("llvm-objcopy")
    if not objcopy:
        print("ERROR: neither objcopy nor llvm-objcopy was found", file=sys.stderr)
        return 2
    try:
        table = load_symvers(Path(sys.argv[1]))
        for arg in sys.argv[2:]:
            check_ko(objcopy, table, arg)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
