#!/usr/bin/env bash
# Keep the stock tree available for a control build.
source "$(dirname "$0")/env.sh"
cd "$root"
[[ -f stock/arch/arm64/configs/vendor/q2q_kor_singlex_defconfig && -f stock/Makefile ]] || die "Thiếu cây stock."
[[ ! -e ksu && ! -L ksu ]] || die "Thư mục ksu đã có sẵn. Không ghi đè."
[[ ! -e stock/KernelSU && ! -e stock/drivers/kernelsu && ! -L stock/drivers/kernelsu ]] || die "Cần cây stock sạch."
if grep -qi kernelsu stock/drivers/{Kconfig,Makefile}; then die "Đã có KernelSU trong stock."; fi
[[ $(grep -cx endmenu stock/drivers/Kconfig) == 1 ]] || die "drivers/Kconfig khác dự kiến."
patch_file="$repo/$SUSFS_PATCH"
[[ -f $patch_file ]] || die "Thiếu bản vá SUSFS: $patch_file"
echo "$SUSFS_PATCH_SHA256  $patch_file" | sha256sum -c -
python3 "$here/patch_vendor_compat.py" "$root/stock" --mode stock
cp -a stock ksu
cd ksu
git clone --single-branch --branch "$RESUKISU_TAG" --filter=blob:none --no-checkout https://github.com/Baka-SU/BakaSU.git KernelSU
[[ $(git -C KernelSU rev-parse HEAD) == "$RESUKISU_COMMIT" ]] || die "Tag BakaSU đã đổi. Dừng."
git -C KernelSU sparse-checkout init --cone
git -C KernelSU sparse-checkout set kernel uapi
git -C KernelSU checkout -q --detach HEAD
[[ -s KernelSU/kernel/Kbuild && -s KernelSU/kernel/Kconfig && -s KernelSU/kernel/include/uapi/supercall.h ]]
ln -s ../KernelSU/kernel drivers/kernelsu
patch --batch --dry-run -p1 < "$patch_file"
patch --batch -p1 < "$patch_file"
python3 "$here/patch_vendor_compat.py" "$root/ksu" --mode ksu
git -C KernelSU log -1 --oneline
echo "Đã tạo cây ksu với BakaSU $RESUKISU_TAG + SUSFS $SUSFS_VERSION + path_umount. Cây stock được giữ riêng."
