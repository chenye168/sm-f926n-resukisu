#!/usr/bin/env python3
"""Fail unless every built KO carries real MODVERSIONS CRCs from KYD9 symvers.

The checker is pure Python so it works on the macOS build host as well as on
the Linux CI runner (the host objcopy there is x86-64-only and cannot read an
aarch64 relocatable ELF).  It also verifies that the imported namespace (if
any) is declared in the module's modinfo.
"""

import struct
import sys
from pathlib import Path

# Linux 5.4 arm64: struct modversion_info { unsigned long crc;
# char name[MODULE_NAME_LEN]; }; MODULE_NAME_LEN = 64 - sizeof(unsigned long).
NAME_LEN = 56
RECORD = struct.calcsize("<Q") + NAME_LEN
SHT_SYMTAB = 2
SHN_UNDEF = 0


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
        table.setdefault(fields[1], []).append(
            (crc, fields[2], fields[3], fields[4] if len(fields) > 4 else "")
        )
    if not table:
        raise ValueError(f"{path}: empty Module.symvers")
    return table


def c_string(data, offset):
    end = data.find(b"\0", offset)
    if end < 0:
        raise ValueError("unterminated string in ELF string table")
    return data[offset:end].decode("utf-8", "replace")


def parse_elf(path):
    data = path.read_bytes()
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path}: not a little-endian ELF64 file")
    e_type, e_machine = struct.unpack_from("<HH", data, 0x10)
    if e_type != 1 or e_machine != 183:
        raise ValueError(
            f"{path}: expected aarch64 relocatable ELF (type {e_type}, machine {e_machine})"
        )
    shoff = struct.unpack_from("<Q", data, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    if shentsize < 64 or shnum == 0 or shstrndx >= shnum or shoff + shentsize * shnum > len(data):
        raise ValueError(f"{path}: malformed ELF section table")
    raw = [
        struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize)
        for i in range(shnum)
    ]
    strtab_off, strtab_size = raw[shstrndx][4], raw[shstrndx][5]
    shstrtab = data[strtab_off:strtab_off + strtab_size]
    sections = {}
    for entry in raw:
        name = c_string(shstrtab, entry[0])
        sections[name] = entry
    return data, sections


def section_bytes(data, entry):
    off, size = entry[4], entry[5]
    if off + size > len(data):
        raise ValueError("section extends past end of file")
    return data[off:off + size]


def parse_ko(path):
    data, sections = parse_elf(path)
    versions_sec = sections.get("__versions")
    if versions_sec is None:
        raise ValueError(f"{path}: no __versions section")
    versions_data = section_bytes(data, versions_sec)
    if not versions_data:
        raise ValueError(f"{path}: __versions is empty (no symbol version CRCs)")
    if len(versions_data) % RECORD:
        raise ValueError(
            f"{path}: __versions size {len(versions_data)} is not a multiple of {RECORD}"
        )
    records = []
    for off in range(0, len(versions_data), RECORD):
        crc = struct.unpack_from("<Q", versions_data, off)[0]
        raw_name = versions_data[off + 8:off + RECORD]
        if b"\0" not in raw_name:
            raise ValueError(f"{path}: unterminated version name at offset {off}")
        try:
            name = raw_name.split(b"\0", 1)[0].decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{path}: non-ASCII symbol at offset {off}") from exc
        records.append((name, crc))
    names = [name for name, _ in records]
    if len(set(names)) != len(names):
        raise ValueError(f"{path}: duplicate version record")
    if any(not name for name in names):
        raise ValueError(f"{path}: empty version record")
    if "module_layout" not in names:
        raise ValueError(f"{path}: no module_layout version record")

    symtab = sections.get(".symtab")
    if symtab is None or symtab[1] != SHT_SYMTAB:
        raise ValueError(f"{path}: no ELF symbol table")
    linked = symtab[6]
    if linked >= len(raw_sections(data)):
        raise ValueError(f"{path}: bad symtab string-table link")
    strtab = raw_sections(data)[linked]
    strdata = section_bytes(data, strtab)
    entsize = symtab[9] or 24
    if entsize < 24:
        raise ValueError(f"{path}: bad symbol entry size {entsize}")
    undefined = set()
    for off in range(0, symtab[5], entsize):
        st_name, _info, _other, st_shndx = struct.unpack_from("<IBBH", data, symtab[4] + off)
        if st_shndx == SHN_UNDEF and st_name:
            undefined.add(c_string(strdata, st_name))

    modinfo = sections.get(".modinfo")
    namespaces = set()
    if modinfo is not None:
        try:
            text = section_bytes(data, modinfo).decode("utf-8", "replace")
        except UnicodeDecodeError:
            text = section_bytes(data, modinfo).decode("latin1")
        for line in text.split("\0"):
            if line.startswith("import_ns="):
                namespaces.add(line.split("=", 1)[1])
    return records, undefined, namespaces


def raw_sections(data):
    shoff = struct.unpack_from("<Q", data, 0x28)[0]
    shentsize, shnum, _ = struct.unpack_from("<HHH", data, 0x3A)
    return [
        struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize)
        for i in range(shnum)
    ]


def check_ko(table, ko):
    records, undefined, namespaces = parse_ko(Path(ko))
    names = [name for name, _ in records]
    missing_imports = sorted(undefined - set(names))
    if missing_imports:
        raise ValueError(f"{ko}: imported symbols without a CRC record: {', '.join(missing_imports)}")
    extra_records = sorted(set(names) - undefined - {"module_layout"})
    if extra_records:
        raise ValueError(f"{ko}: CRC records for symbols not imported by module: {', '.join(extra_records)}")
    for name, crc in records:
        candidates = table.get(name)
        if not candidates:
            raise ValueError(f"{ko}: versioned symbol {name} is absent from authoritative Module.symvers")
        if crc not in [c[0] for c in candidates]:
            expected = ", ".join(f"0x{c[0]:08x}" for c in candidates)
            raise ValueError(f"{ko}: CRC mismatch for {name}: module 0x{crc:08x}, KYD9 {expected}")
        if not any(c[0] == crc and (not c[3] or c[3] in namespaces) for c in candidates):
            required = ", ".join(sorted({c[3] for c in candidates if c[3]})) or "(none)"
            raise ValueError(
                f"{ko}: symbol {name} CRC matches, but required namespace [{required}] "
                f"is not imported (module imports: {', '.join(sorted(namespaces)) or 'none'})"
            )
    print(
        f"OK {ko}: {len(records)} CRC/namespace-verified records, "
        f"{len(undefined)} undefined symbols, module_layout CRC verified"
    )
    return names


def main():
    if len(sys.argv) < 3:
        print(f"usage: {sys.argv[0]} Module.symvers foo.ko [bar.ko ...]", file=sys.stderr)
        return 2
    try:
        table = load_symvers(Path(sys.argv[1]))
        for arg in sys.argv[2:]:
            check_ko(table, arg)
    except (OSError, ValueError, struct.error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
