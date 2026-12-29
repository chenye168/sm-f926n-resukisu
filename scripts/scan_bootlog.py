#!/usr/bin/env python3
"""Locate boot and crash markers in a saved text log. No phone or network access."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import tarfile
import zlib

from audit_boot import digest, inflate, require
from compare_q2q_crc import image_from

LIMIT = 32 << 20
BANNER = re.compile(rb"Linux version [^\r\n\0]{1,1024}")
CLOCK = re.compile(rb"\[\s*(\d{1,8}\.\d{1,9})\s*\]")
RULES = {
    "panic": rb"Kernel panic - not syncing|Kernel panic:",
    "oops": rb"Internal error: Oops|Unable to handle kernel |kernel BUG at |BUG: (?:KASAN|unable to handle)",
    "cfi_failure": rb"CFI failure|CFI check failed|__ubsan_handle_cfi_check_fail_abort\+",
    "watchdog_event": rb"watchdog (?:bark|bite|timeout|triggered)|watchdog: BUG:|soft lockup|hard LOCKUP",
    "module_error": rb"disagrees about version of symbol|Unknown symbol .*?\(err |version magic .*? should be|invalid module format",
    "mount_error": rb"Failed to mount |Failed to create logical partition|VFS: Unable to mount",
    "init_failure": rb"Attempted to kill init|init: (?:Rebooting into|Fatal )|No working init found",
    "init_stage": rb"init: init (?:first|second) stage started|Run /init as init process",
    "post_fs_data": rb"init: processing action \(post-fs-data(?:\)| &&)",
    "boot_completed_property": rb"sys\.boot_completed=1\b",
    "restart": rb"reboot: Restarting system|Restarting system with command",
}
PATTERNS = {name: re.compile(expr, re.I) for name, expr in RULES.items()}


def image_banner(path):
    banners = {m.group().rstrip() for m in BANNER.finditer(image_from(path))
               if m.group().startswith(b"Linux version 5.4.274-qgki")}
    require(len(banners) == 1, "No unique qgki banner in Image")
    return banners.pop()


def scan(log, expected=None):
    """Do not repeat raw text, build account names or device identifiers."""
    seen, hits, counts = set(), [], Counter()
    for number, raw in enumerate(log.splitlines(), 1):
        line = raw[:8192]
        if match := BANNER.search(line):
            seen.add(match.group().rstrip())
        for key, pattern in PATTERNS.items():
            if not pattern.search(line):
                continue
            counts[key] += 1
            if counts[key] <= 4:
                clock = CLOCK.search(line)
                hits.append({"line": number, "marker": key,
                             "kernel_seconds": clock[1].decode() if clock else None})
    if expected is None:
        state = "no_image"
    elif not seen:
        state = "no_banner"
    elif len(seen) > 1:
        state = "multiple_banners"
    elif expected in seen:
        state = "exact_banner"
    else:
        state = "different_or_truncated"
    return {"banner_check": state, "observed_distinct_banners": len(seen),
            "image_banner_sha256": digest(expected) if expected else None,
            "counts": dict(counts), "first_four_per_marker": hits,
            "scope": "Text markers only. A matching banner is not a unique kernel hash. "
                     "Missing log lines cannot establish a successful boot or a failure cause."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path, help="Saved console-ramoops, dmesg or kernel log in text or gzip")
    p.add_argument("--image", type=Path, help="Compare the kernel banner to this Image, boot.img or TAR")
    p.add_argument("--json", type=Path, help="New, redacted report file")
    args = p.parse_args()
    try:
        require(args.log.is_file() and 0 < args.log.stat().st_size <= LIMIT, "Expected a saved log up to 32 MiB")
        data = args.log.read_bytes()
        if data.startswith(b"\x1f\x8b"):
            data = inflate(data, LIMIT, "log")
        report = scan(data, image_banner(args.image) if args.image else None)
        if args.json:
            with args.json.open("x", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
                f.write("\n")
    except (OSError, ValueError, tarfile.TarError, zlib.error) as exc:
        print("Input error:", exc, file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
