#!/usr/bin/env bash
# Run after the vendor defconfig so Kbuild keeps the local overrides.
set -euo pipefail
source "$(dirname "$0")/env.sh"
[[ $# == 1 && ( $1 == stock || $1 == ksu ) ]] || die "Usage: configure_defconfig.sh stock|ksu"
mode=$1
out="$root/out-$mode"
test -s "$out/.config" || die "Run the vendor defconfig first."
config=("$root/$mode/scripts/config" --file "$out/.config")
# Stock KYD9 does not use RELR. Leave the compiler feature probe untouched.
"${config[@]}" -d RELR
if [[ $mode == ksu ]]; then
    "${config[@]}" \
        -d FASTUH_RKP -d FASTUH_KDP \
        -e TMPFS_XATTR -e TMPFS_POSIX_ACL \
        -e KSU -d KSU_TRACEPOINT_HOOK -d KSU_MANUAL_HOOK \
        -e KSU_SUSFS -e KALLSYMS_ALL \
        -e KSU_SUSFS_SUS_PATH \
        -e KSU_SUSFS_SUS_MOUNT \
        -e KSU_SUSFS_SUS_KSTAT \
        -e KSU_SUSFS_SPOOF_UNAME \
        -e KSU_SUSFS_ENABLE_LOG \
        -e KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS \
        -e KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG \
        -e KSU_SUSFS_OPEN_REDIRECT \
        -e KSU_SUSFS_SUS_MAP \
        -e KSU_SUSFS_PRIORITY_UID_FILTER
fi
