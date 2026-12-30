#!/usr/bin/env bash
# Build out-of-tree modules against the exact prepared SM-F926N KYD9 tree.
set -uo pipefail
source "$(dirname "$0")/env.sh"

out="$root/out-ksu"
ksrc="$root/ksu"
jobs=${JOBS:-4}
symvers="$repo/kyd9-authority/Module.symvers"
symvers_sha256="19b86c519bf96dd1e16c3bc66dd54e7fb4a69457809ad4be8839f1066fd14293"
export ARCH=arm64 PROJECT_NAME=q2q LC_ALL=C
export TARGET_BUILD_VARIANT=user SEC_BUILD_OPTION_PRODUCT_SHIP=true
export SEC_BUILD_OPTION_VTS=false SEC_BUILD_OPTION_SELINUX_ENFORCE=true
export PATH="$root/clang/bin:$root/gcc/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONUTF8=1
export KBUILD_BUILD_USER="${KBUILD_BUILD_USER:-q2q}"
export KBUILD_BUILD_HOST="${KBUILD_BUILD_HOST:-kyd9-ksu}"
unset LOCALVERSION KCONFIG_CONFIG KBUILD_OUTPUT LLVM_IAS KBUILD_MODPOST_WARN

args=(O="$out" ARCH=arm64 LLVM=1 CC=clang REAL_CC=clang LD=ld.lld
      CROSS_COMPILE="$root/gcc/bin/aarch64-linux-android-" CLANG_TRIPLE=aarch64-linux-gnu-
      DTC_EXT="$ksrc/tools/dtc" CONFIG_BUILD_ARM64_DT_OVERLAY=y)

[[ -f "$out/.config" && -f "$ksrc/Makefile" ]] || die "Cây nguồn chưa được chuẩn bị."

mkdir -p "$repo/artifacts"
printf 'prepared-from %s\n' "$(git -C "$ksrc" rev-parse HEAD 2>/dev/null || echo unknown)" > "$repo/artifacts/build-info.txt"

echo "=== verify authoritative KYD9 Module.symvers ==="
[[ -s "$symvers" ]] || { echo "ERROR: authoritative Module.symvers is missing"; exit 1; }
echo "$symvers_sha256  $symvers" | sha256sum -c -
actual_symvers_sha256=$(sha256sum "$symvers" | awk '{print $1}')
printf 'authority-symvers sha256=%s entries=%s\n' "$actual_symvers_sha256" "$(wc -l < "$symvers")" >> "$repo/artifacts/build-info.txt"
grep -qx 'CONFIG_MODVERSIONS=y' "$out/.config" || { echo "ERROR: CONFIG_MODVERSIONS is not enabled in $out/.config"; exit 1; }

echo "=== modules_prepare ==="
make -j"$jobs" "${args[@]}" -C "$ksrc" modules_prepare > "$repo/prepare-modules.log" 2>&1
prep_rc=$?
echo "modules_prepare rc=$prep_rc"
tail -40 "$repo/prepare-modules.log"
printf 'modules_prepare rc=%s\n' "$prep_rc" >> "$repo/artifacts/build-info.txt"
if [[ $prep_rc -ne 0 ]]; then
    echo "ERROR: modules_prepare failed"
    exit "$prep_rc"
fi

# modpost consumes the kernel's own Module.symvers from the output tree.
# Inject the verified artifact *after* modules_prepare so the build can emit
# real __versions CRC records instead of an empty version section.
install -m 0644 "$symvers" "$out/Module.symvers"
printf 'injected-module-symvers %s\n' "$out/Module.symvers" >> "$repo/artifacts/build-info.txt"

overall=0

build_one() {
    local name=$1 dir=$2
    shift 2
    echo "=== build $name ==="
    make -j"$jobs" "${args[@]}" -C "$ksrc" M="$dir" "$@" modules > "$repo/build-$name.log" 2>&1
    local rc=$?
    if grep -q 'Symbol version dump .* is missing' "$repo/build-$name.log"; then
        echo "ERROR: $name was built without Module.symvers"
        rc=1
    fi
    echo "$name rc=$rc"
    printf '%s rc=%s\n' "$name" "$rc" >> "$repo/artifacts/build-info.txt"
    tail -60 "$repo/build-$name.log"
    local ko="$dir/${name}.ko"
    if [[ -s $ko ]]; then
        cp "$ko" "$repo/artifacts/${name}.ko"
        ls -l "$repo/artifacts/${name}.ko"
    else
        rc=1
        echo "ERROR: $name.ko was not produced"
        grep -n -E 'error:|Error [0-9]|fatal error|undefined event' "$repo/build-$name.log" | head -80 || true
    fi
    [[ $rc -eq 0 ]] || overall=1
}

build_one rkpvb "$repo/modules/rkpvb" CONFIG_RKPVB=m
build_one fgetpriority "$repo/modules/fgetpriority" CONFIG_FGETPRIORITY=m
build_one nomount "$repo/modules/nomount" CONFIG_NOMOUNT=m

for name in rkpvb fgetpriority nomount; do
    ko="$repo/artifacts/$name.ko"
    if [[ -s $ko ]]; then
        echo "--- modinfo $name ---"
        modinfo "$ko" 2>&1 | head -12 || true
        grep -c '^__versions' <(readelf -S "$ko") 2>/dev/null || true
    fi
done
exit "$overall"
