#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
mode=${1:-}
step=${2:-config}
case "$mode" in stock|ksu) ;; *) die "bash build.sh stock|ksu [config|test|build]" ;; esac
case "$step" in config|test|build) ;; *) die "Tham số thứ hai phải là config, test hoặc build." ;; esac
[[ $root != *[[:space:]]* && $root != /mnt/[a-z]/* ]] || die "Chép vào thư mục Linux không chứa dấu cách."
src="$root/$mode"
out="$root/out-$mode"
cfg="$KERNEL_CONFIG"
release="$KERNEL_RELEASE"
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || die "JOBS phải là số nguyên dương."
export ARCH=arm64 PROJECT_NAME=q2q LC_ALL=C
# These Samsung Makefile switches are independent of .config. Use the
# production policy on both the control and the integrated build.
export TARGET_BUILD_VARIANT=user SEC_BUILD_OPTION_PRODUCT_SHIP=true
export SEC_BUILD_OPTION_VTS=false SEC_BUILD_OPTION_SELINUX_ENFORCE=true
printf '%s\n' "Samsung profile: user, product ship, SELinux enforcing"
export PATH="$root/clang/bin:$root/gcc/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONUTF8=1
# Keep the Windows account and machine name out of the kernel banner.
export KBUILD_BUILD_USER="${KBUILD_BUILD_USER:-q2q}"
if [[ $mode == ksu ]]; then
    export KBUILD_BUILD_HOST="${KBUILD_BUILD_HOST:-kyd9-ksu}"
else
    export KBUILD_BUILD_HOST="${KBUILD_BUILD_HOST:-kyd9}"
fi
if [[ -n ${SOURCE_DATE_EPOCH:-} ]]; then
    [[ $SOURCE_DATE_EPOCH =~ ^[0-9]+$ ]] || die "Invalid SOURCE_DATE_EPOCH."
    KBUILD_BUILD_TIMESTAMP=$(date -u -d "@$SOURCE_DATE_EPOCH" '+%a %b %e %T UTC %Y')
    export KBUILD_BUILD_TIMESTAMP KBUILD_BUILD_VERSION="${KBUILD_BUILD_VERSION:-1}"
fi
unset LOCALVERSION KCONFIG_CONFIG KBUILD_OUTPUT LLVM_IAS
[[ -x $root/clang/bin/clang && -x $root/gcc/bin/aarch64-linux-android-as ]] || die "Thiếu toolchain."
cd "$src"
python3 "$here/patch_vendor_compat.py" "$src" --mode "$mode"
[[ -f arch/arm64/configs/$cfg && -x tools/dtc && -x scripts/config ]] || die "Kiểm tra thư mục nguồn và quyền thực thi."
grep -qx 'VERSION = 5' Makefile && grep -qx 'PATCHLEVEL = 4' Makefile && grep -qx 'SUBLEVEL = 274' Makefile || die "Sai phiên bản kernel."
if [[ $mode == stock ]]; then
    [[ ! -e drivers/kernelsu && ! -L drivers/kernelsu ]] || die "Cây stock đã có KSU."
else
    [[ -f drivers/kernelsu/Kbuild && -d KernelSU/.git ]] || die "Chưa tích hợp BakaSU."
    [[ $(git -C KernelSU rev-parse HEAD) == "$RESUKISU_COMMIT" ]] || die "Sai commit BakaSU."
    [[ $(realpath -e drivers/kernelsu) == "$src/KernelSU/kernel" ]] || die "Sai liên kết tới driver."
    local_changes=$(git -C KernelSU status --porcelain --untracked-files=all -- kernel uapi)
    [[ -z $local_changes ]] || die "Cây BakaSU đã thay đổi so với commit đã ghim."
fi
suffix=${release#5.4.274-qgki}
if [[ -e .scmversion ]]; then
    [[ $(cat .scmversion) == "$suffix" ]] || die "Nguồn đã có .scmversion khác. Xem lại mã nguồn."
else
    printf '%s' "$suffix" > .scmversion
fi
mkdir -p "$out"
args=(O="$out" ARCH=arm64 LLVM=1 CC=clang REAL_CC=clang LD=ld.lld
      CROSS_COMPILE="$root/gcc/bin/aarch64-linux-android-" CLANG_TRIPLE=aarch64-linux-gnu-
      DTC_EXT="$src/tools/dtc" CONFIG_BUILD_ARM64_DT_OVERLAY=y)
km() { make -j"$jobs" "${args[@]}" "$@"; }
clang --version
km "$cfg"
bash "$here/configure_defconfig.sh" "$mode"
km olddefconfig
python3 "$here/patch_vendor_compat.py" "$src" --mode "$mode" --config "$out/.config"
km prepare
actual=$(cat "$out/include/config/kernel.release")
printf 'kernel.release = %s\n' "$actual"
[[ $actual == "$release" ]] || die "Chuỗi phiên bản khác KYD9."
[[ $step != config ]] || exit 0
if [[ $mode == ksu ]]; then
    km headers_install INSTALL_HDR_PATH="$out/usr"
    [[ -s $out/usr/include/linux/unistd.h ]] || die "Thiếu UAPI headers."
    export KCFLAGS="${KCFLAGS:-} -I$out/security/selinux"
    km init/version.o security/selinux/avc.o
    [[ -s $out/security/selinux/flask.h ]] || die "Thiếu flask.h."
    [[ -s $out/include/generated/compile.h ]] || die "Thiếu compile.h."
fi
if [[ $step == test || $mode == ksu ]]; then
    if [[ $mode == ksu ]]; then
        km fs/exec.o fs/open.o fs/stat.o fs/read_write.o fs/namespace.o fs/susfs.o drivers/input/input.o kernel/reboot.o kernel/sys.o
        km drivers/kernelsu/
        lib="$out/drivers/kernelsu/built-in.a"
        llvm-ar t "$lib" | wc -l
        llvm-nm -u "$out"/fs/{exec,open,stat,read_write}.o "$out"/drivers/input/input.o "$out"/kernel/{reboot,sys}.o |
            awk '$NF ~ /^ksu_handle_/ {print $NF}' | sort -u > "$out/hooks-required.txt"
        llvm-nm --defined-only "$lib" |
            awk 'NF >= 2 && $(NF-1) == "T" && $NF ~ /^ksu_handle_/ {print $NF}' | sort -u > "$out/hooks-defined.txt"
        # The eight call sites also reference two sucompat helpers.
        diff -u "$repo/patches/q2q-kyd9-symbols.txt" "$out/hooks-required.txt" ||
            die "Các tham chiếu khác danh sách đã kiểm tra cho KYD9."
        missing=$(comm -23 "$out/hooks-required.txt" "$out/hooks-defined.txt")
        [[ -z $missing ]] || die "Thiếu định nghĩa: $missing"
        llvm-nm --defined-only "$out/fs/namespace.o" | awk 'NF >= 2 && $(NF-1) == "T" && $NF == "path_umount" {found=1} END {exit !found}' || die "Thiếu path_umount trong fs/namespace.o."
        llvm-nm --defined-only "$out/fs/susfs.o" | awk 'NF >= 2 && $(NF-1) == "T" && $NF == "susfs_init" {found=1} END {exit !found}' || die "Thiếu susfs_init trong fs/susfs.o."
        cat "$out/hooks-required.txt"
    else
        km fs/exec.o fs/open.o fs/stat.o kernel/reboot.o
    fi
fi
if [[ $step == test ]]; then
    printf '%s\n' "Đã thử biên dịch từng phần. Chưa liên kết Image."
    exit 0
fi
km Image modules
image="$out/arch/arm64/boot/Image"
[[ -s $image && -s $out/Module.symvers ]] || die "Thiếu Image hoặc Module.symvers."
"$src/scripts/extract-ikconfig" "$image" > "$out/embedded.config"
cmp "$out/.config" "$out/embedded.config"
python3 "$here/patch_vendor_compat.py" "$src" --mode "$mode" --config "$out/embedded.config" --built-dir "$out"
python3 "$here/check_image.py" --mode "$mode" "$image" "$out/Module.symvers" "$release"
sha256sum "$image"
printf '%s\n' "Đã kiểm tra Image và ABI. Cần kiểm tra riêng boot.img và các module vendor."
