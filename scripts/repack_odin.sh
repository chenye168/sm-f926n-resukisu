#!/usr/bin/env bash
# Build a local boot image without contacting a phone.
set -euo pipefail
source "$(dirname "$0")/env.sh"
[[ $# == 3 && ( $1 == stock || $1 == ksu ) ]] || die "Usage: repack_odin.sh stock|ksu original-boot.img new-output-directory"
mode=$1
original=$(realpath -e "$2")
dest=$(realpath -m "$3")
tool=$(realpath -e "${MAGISKBOOT_BIN:?Set MAGISKBOOT_BIN to a locally verified magiskboot binary}")
out="$root/out-$mode"
image="$out/arch/arm64/boot/Image"
audit_mode=control
if [[ $mode == ksu ]]; then audit_mode=ksu; fi
[[ $original == *.img && -f $original && -x $tool ]] || die "Expected stock boot.img and an executable magiskboot."
[[ ! -e $dest && ! -L $dest ]] || die "Output must be a new directory."
python3 "$here/check_image.py" --mode "$mode" "$image" "$out/Module.symvers" "$KERNEL_RELEASE"
python3 "$here/audit_boot.py" --stock "$original" --candidate "$image" --mode "$audit_mode"
python3 "$here/check_headers.py" "$original" "$image" --mode "$mode"
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
mkdir "$dest/edit" "$dest/check"
cd "$dest/edit"
# Keep the compressed ramdisk intact. Retain all other parts from the original.
"$tool" unpack -n "$original"
test -s kernel && test -s ramdisk.cpio
cp "$image" kernel
"$tool" repack -n "$original" "$dest/candidate.img"
cd "$dest/check"
"$tool" unpack -n "$dest/candidate.img"
cmp "$image" kernel
cmp "$dest/edit/ramdisk.cpio" ramdisk.cpio
python3 "$here/audit_boot.py" --stock "$original" --candidate "$dest/candidate.img" \
  --mode "$audit_mode" --repack --json "$dest/report.json"
echo "Offline candidate only. This test does not verify OEM signatures or establish that the phone will boot."
