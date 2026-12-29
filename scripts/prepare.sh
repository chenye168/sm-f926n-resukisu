#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
mkdir -p "$root"
cd "$root"
[[ $EUID != 0 ]] || die "Hãy chạy trong tài khoản Linux thường, không dùng sudo cho script."
[[ $(uname -sm) == "Linux x86_64" ]] || die "Bộ công cụ dùng Linux x86_64."
[[ $PWD != /mnt/[a-z]/* && $PWD != *[[:space:]]* ]] || die "Giải nén bộ script vào hệ thống tệp Linux, đường dẫn không dấu cách."
for cmd in unzip curl tar gcc make bison flex bc git rsync python3 sha256sum; do
    command -v "$cmd" >/dev/null || die "Thiếu $cmd"
done
for p in stock ksu clang gcc; do
    [[ ! -e $p && ! -L $p ]] || die "Đã có $p. Dùng thư mục làm việc mới để tránh ghi đè."
done
mkdir -p downloads
fetch() {
    if [[ ! -s $2 ]]; then
        curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 "$1" -o "$2.part"
        mv -- "$2.part" "$2"
    fi
}
input=downloads/SM-F926N_KOR_15_Opensource.zip
fetch "$KERNEL_SOURCE_URL" "$input"
echo "$KERNEL_SOURCE_SHA256  $input" | sha256sum -c -
fetch "$CLANG_URL" downloads/clang.tgz
fetch "$BINUTILS_URL" downloads/gcc.tgz
mkdir stock clang gcc
tar --no-same-owner -xzf downloads/clang.tgz -C clang
tar --no-same-owner -xzf downloads/gcc.tgz -C gcc
sha256sum -c - <<'DIGEST'
209aea7acb097e7cb7664b5afa3f7aa4d55905c4fd183b3043494a4630802f60  clang/bin/clang
9565b7fc362bdf87032d44eea1087f25dcdd3a6655b39caa6f934640791f15d8  gcc/bin/aarch64-linux-android-as
DIGEST
unzip -p "$input" Kernel.tar.gz | tar --no-same-owner -xz -C stock
[[ -s stock/arch/arm64/configs/vendor/q2q_kor_singlex_defconfig ]] || die "Không tìm thấy defconfig Hàn."
sha256sum "$input" stock/arch/arm64/configs/vendor/q2q_kor_singlex_defconfig
clang/bin/clang --version
python3 "$here/patch_vendor_compat.py" stock
