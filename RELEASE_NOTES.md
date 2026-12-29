[English](#english) | [Tiếng Việt](#tieng-viet) | [简体中文](#zh-cn)

<a name="english"></a>

## English

**SM-F926N only.** Release `kyd9-r1` targets the Korean Galaxy Z Fold3 5G on `F926NKSU7KYD9` (`U7`, Android 15, One UI 7). The kernel reports `5.4.274-qgki-30958977-abF926NKSU7KYD9`.

[GitHub Actions run 8](https://github.com/hangothanhh/sm-f926n-resukisu/actions/runs/52541248714) built BakaSU `v1.0.0` (version code `35341`) with SUSFS `v2.4.0` (all ten suboptions enabled), the `path_umount()` backport, `CONFIG_TMPFS_XATTR=y`, `CONFIG_TMPFS_POSIX_ACL=y`, and both `CONFIG_FASTUH_RKP` and `CONFIG_FASTUH_KDP` disabled. The `BOOT`-only archive preserves the stock compressed ramdisk bytes. It adds no ADB hooks or embedded keys and leaves `ro.adb.secure` unchanged.

**Device verification.** Tested and booted cleanly on an `SM-F926N` running `F926NKSU7KYD9` (Android 15 / One UI 7) together with the empty 4,096-byte disabled `vbmeta.img` (`AVB0` v1.0, `alg=0`, `flags=0x03`, SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`). Reading `/proc/config.gz` on the booted device confirmed `5.4.274-qgki-30958977-abF926NKSU7KYD9`, all ten `CONFIG_KSU_SUSFS_*` suboptions, `CONFIG_TMPFS_XATTR=y`, and RKP/KDP disabled. The published Samsung source tree omits the stock `CONFIG_SEC_AUTO_INPUT` option, so `audit_boot.py` reports that expected difference.

### Downloads and checksums

| File | SHA-256 | Purpose |
|---|---|---|
| `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` | `42ff6bed3907e3c23c590a60caaba10ee66d59a76c1377a82645c1a762ea1bad` | `boot.img` only (Odin **AP** slot) |
| `vbmeta_disabled_SM-F926N.tar` | `60ea94a764278c69cf6093216582ab8a80d551b443f02cf2937abdd5afb484f3` | Disabled 4,096-byte `vbmeta.img` (Odin **USERDATA** slot, first-time install only) |
| `Image` | `823e78b37861048c677dc1905ac7fa665d21f2c0718bd776ec7ec3e17b387870` | Raw arm64 kernel image for manual repacking (do not flash directly) |

Verify downloaded files in PowerShell before flashing:

```powershell
Get-FileHash .\AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -Algorithm SHA256
Get-FileHash .\vbmeta_disabled_SM-F926N.tar -Algorithm SHA256
```

Stop if any hash differs from the table above.

### Prerequisites

1. Confirm the phone is `SM-F926N` on `F926NKSU7KYD9` (`U7`) with an unlocked bootloader (OEM Unlock enabled).
2. Back up all personal data and keep a full copy of matching stock `F926NKSU7KYD9` firmware available for recovery.
3. On Windows, install the [Samsung USB driver](https://developer.samsung.com/android-usb-driver) and prepare Odin 3.14.x (or `samloader-rs` v3.0.0 as a CLI alternative).

### Case A: First-time install from stock `vbmeta`

Switching from stock `vbmeta` to the disabled `vbmeta` image normally triggers a Factory Data Reset prompt in stock recovery on first boot. Back up your data before proceeding.

1. Power off the phone. Hold both volume buttons while connecting the USB cable to the PC, then press Volume Up once to confirm entering Download Mode.
2. In Odin 3.14.x, load `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` into **AP** and `vbmeta_disabled_SM-F926N.tar` into **USERDATA**. Leave **BL**, **CP**, and **CSC** empty, and keep **Re-Partition** unchecked.
3. Click **Start** and keep the cable attached until Odin displays **PASS**.
4. If recovery prompts for a Factory Data Reset on first boot, accept it and wait roughly 70 to 90 seconds for Android 15 to finish booting.

Equivalent `samloader-rs` command (do not pass `-e`):

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -u vbmeta_disabled_SM-F926N.tar
```

### Case B: Updating when disabled `vbmeta` is already flashed

If your `SM-F926N` already runs the disabled `vbmeta.img` (`flags=0x03`), leave `vbmeta` untouched. This keeps your data intact.

1. Enter Download Mode (power off, hold both volume buttons while connecting USB, press Volume Up to confirm).
2. In Odin 3.14.x, load only `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` into **AP**. Leave **BL**, **CP**, **CSC**, and **USERDATA** empty, and keep **Re-Partition** unchecked.
3. Click **Start** and wait for **PASS**.

Equivalent `samloader-rs` command:

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar
```

### Repack the Actions image yourself

Skip this section when using the release TAR files. Download `Image` from the Actions Image artifact, and `Module.symvers` and `Image.sha256` from the matching diagnostics artifact. Place those three files plus your original `stock_boot.img` (SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`) at the root of a clean Linux checkout of `kyd9-r1`, and set `MAGISKBOOT_BIN` to a verified `magiskboot` binary.

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
set -euo pipefail
BUILD_ROOT=$(mktemp -d)
export BUILD_ROOT
OUT="$BUILD_ROOT/out-ksu"
mkdir -p "$OUT/arch/arm64/boot"
cp Image "$OUT/arch/arm64/boot/Image"
cp Module.symvers "$OUT/"
bash scripts/repack_odin.sh ksu "$PWD/stock_boot.img" "$BUILD_ROOT/verify"
cp "$BUILD_ROOT/verify/candidate.img" "$BUILD_ROOT/boot.img"
test "$(stat -c %s "$BUILD_ROOT/boot.img")" = 100663296
TAR="$BUILD_ROOT/AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar"
tar --format=ustar --owner=0 --group=0 --numeric-owner --mode=0644 --mtime=@0 \
  -cf "$TAR" -C "$BUILD_ROOT" boot.img
python3 scripts/check_release.py stock_boot.img "$TAR" Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
sha256sum Image "$TAR"
```

The repacked `boot.img` must be exactly 100,663,296 bytes and preserve the 1,580-byte v3 header, the 723,405-byte stock gzip ramdisk, and the `SEANDROIDENFORCE`, `SignerVer02`, and `AVBf` trailers. Preserved markers do not represent a valid Samsung signature.

### Post-flash verification

Install a compatible manager APK from BakaSU, KernelSU Official, or KOWSU. Enable USB debugging, authorize the PC, and run these commands (grant root access to Shell inside the manager before running `su -c id`):

```bash
adb shell uname -r
adb shell 'zcat /proc/config.gz | grep -E "CONFIG_(KSU|TMPFS_XATTR|TMPFS_POSIX_ACL|FASTUH_RKP|FASTUH_KDP)"'
adb shell su -c id
```

Confirm the release equals `5.4.274-qgki-30958977-abF926NKSU7KYD9`, all ten `CONFIG_KSU_SUSFS_*` options and `CONFIG_TMPFS_XATTR` are `y`, `CONFIG_FASTUH_RKP` and `CONFIG_FASTUH_KDP` are unset, and `su -c id` prints `uid=0`.

### Rollback and troubleshooting

To return to the stock kernel when only `boot` was changed, pack the original KYD9 `boot.img` into a TAR and flash it in Odin's **AP** slot. If the phone rejects the image or other partitions were modified, restore the complete matching `F926NKSU7KYD9` firmware. Never relock the bootloader while modified partitions (`boot` or disabled `vbmeta`) remain flashed.

If the device fails to boot, verify it is `SM-F926N` on binary `U7` (not `SM-F926B`, `SM-F926U`, or `SM-F9260`), confirm disabled `vbmeta` was flashed for first-time installs, and never mix `5.4-gki` modules from `vendor_boot` with `/vendor/lib/modules` qgki modules. If you saved `console-ramoops` or `dmesg-ramoops`, inspect it with:

```bash
python3 scripts/scan_bootlog.py console-ramoops-0 --image Image --json bootlog.json
```

Upstream: [Samsung Open Source](https://opensource.samsung.com) | [KernelSU](https://github.com/tiann/KernelSU) | [BakaSU v1.0.0](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) | [SUSFS v2.4.0](https://gitlab.com/simonpunk/susfs4ksu)

Contributors: [hangothanhh](https://github.com/hangothanhh) (maintainer, SUSFS `v2.4.0`, `path_umount()`, `vbmeta` packaging, device verification) | [OpenAI Codex](https://github.com/codex) (build checks, offline tooling, CI, documentation, release checks; excluding SUSFS and unmount).

---

<a name="tieng-viet"></a>

## Tiếng Việt

**Chỉ dùng cho SM-F926N.** Bản phát hành `kyd9-r1` dành cho Galaxy Z Fold3 5G Hàn Quốc chạy `F926NKSU7KYD9` (`U7`, Android 15, One UI 7). Phiên bản kernel báo về là `5.4.274-qgki-30958977-abF926NKSU7KYD9`.

[GitHub Actions lần 8](https://github.com/hangothanhh/sm-f926n-resukisu/actions/runs/52541248714) đã build BakaSU `v1.0.0` (mã `35341`) kèm SUSFS `v2.4.0` (đủ 10 tùy chọn con), backport `path_umount()`, `CONFIG_TMPFS_XATTR=y`, `CONFIG_TMPFS_POSIX_ACL=y`, và tắt `CONFIG_FASTUH_RKP`, `CONFIG_FASTUH_KDP`. Gói `BOOT`-only giữ nguyên từng byte ramdisk nén gốc, không thêm hook ADB headless, không nhúng khóa cá nhân và không sửa `ro.adb.secure`.

**Kết quả test trên máy thật.** Kernel đã boot sạch trên `SM-F926N` chạy `F926NKSU7KYD9` (Android 15 / One UI 7) cùng `vbmeta.img` rỗng 4.096 byte đã tắt AVB (`AVB0` v1.0, `alg=0`, `flags=0x03`, SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`). Đọc `/proc/config.gz` trên máy xác nhận `5.4.274-qgki-30958977-abF926NKSU7KYD9`, cả 10 tùy chọn con `CONFIG_KSU_SUSFS_*`, `CONFIG_TMPFS_XATTR=y`, và RKP/KDP đều tắt. Mã nguồn công khai của Samsung thiếu tùy chọn `CONFIG_SEC_AUTO_INPUT` của bản gốc nên `audit_boot.py` báo đúng khác biệt này.

### Tệp tải về và mã kiểm tra

| Tệp | SHA-256 | Mục đích |
|---|---|---|
| `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` | `42ff6bed3907e3c23c590a60caaba10ee66d59a76c1377a82645c1a762ea1bad` | Chỉ `boot.img` (ô **AP** trong Odin) |
| `vbmeta_disabled_SM-F926N.tar` | `60ea94a764278c69cf6093216582ab8a80d551b443f02cf2937abdd5afb484f3` | `vbmeta.img` 4.096 byte đã tắt AVB (ô **USERDATA** trong Odin, chỉ dùng lần đầu) |
| `Image` | `823e78b37861048c677dc1905ac7fa665d21f2c0718bd776ec7ec3e17b387870` | Ảnh kernel arm64 thô để tự đóng gói lại (không flash trực tiếp) |

Kiểm tra SHA-256 trong PowerShell trước khi flash:

```powershell
Get-FileHash .\AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -Algorithm SHA256
Get-FileHash .\vbmeta_disabled_SM-F926N.tar -Algorithm SHA256
```

Dừng lại nếu bất kỳ mã nào lệch với bảng trên.

### Điều kiện trước khi cài

1. Xác nhận máy là `SM-F926N` chạy đúng `F926NKSU7KYD9` (`U7`) và đã mở khóa bootloader (OEM Unlock bật).
2. Sao lưu toàn bộ dữ liệu cá nhân và chuẩn bị sẵn bộ firmware gốc `F926NKSU7KYD9` đầy đủ để khôi phục khi cần.
3. Trên Windows, cài [driver USB Samsung](https://developer.samsung.com/android-usb-driver) và chuẩn bị Odin 3.14.x (hoặc dùng `samloader-rs` v3.0.0 qua dòng lệnh).

### Trường hợp A: Cài lần đầu từ `vbmeta` gốc

Khi chuyển từ `vbmeta` gốc sang `vbmeta` đã tắt AVB lần đầu, recovery gốc thường yêu cầu khôi phục cài đặt gốc (Factory Data Reset) ở lần khởi động đầu. Hãy sao lưu dữ liệu trước khi làm.

1. Tắt nguồn điện thoại. Giữ đồng thời hai phím tăng và giảm âm lượng rồi cắm cáp USB vào máy tính; nhấn phím tăng âm lượng một lần để vào chế độ Download Mode.
2. Trong Odin 3.14.x, chọn `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` ở ô **AP** và `vbmeta_disabled_SM-F926N.tar` ở ô **USERDATA**. Để trống **BL**, **CP**, **CSC** và bỏ chọn **Re-Partition**.
3. Nhấn **Start** và giữ cáp kết nối tới khi Odin báo **PASS**.
4. Nếu recovery hiện màn hình yêu cầu Factory Data Reset ở lần boot đầu, chọn đồng ý và đợi khoảng 70 đến 90 giây để Android 15 khởi động xong.

Lệnh tương đương với `samloader-rs` (không thêm `-e`):

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -u vbmeta_disabled_SM-F926N.tar
```

### Trường hợp B: Cập nhật khi máy đã có `vbmeta` tắt AVB

Nếu `SM-F926N` của bạn đã flash `vbmeta.img` tắt AVB (`flags=0x03`) trước đó thì giữ nguyên `vbmeta`. Cách này không xóa dữ liệu.

1. Vào Download Mode (tắt nguồn, giữ hai phím âm lượng khi cắm cáp USB, nhấn tăng âm lượng xác nhận).
2. Trong Odin 3.14.x, chỉ chọn `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` ở ô **AP**. Để trống **BL**, **CP**, **CSC**, **USERDATA** và bỏ chọn **Re-Partition**.
3. Nhấn **Start** rồi đợi **PASS**.

Lệnh tương đương với `samloader-rs`:

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar
```

### Tự đóng gói lại từ Image của GitHub Actions

Bỏ qua mục này nếu dùng sẵn gói TAR ở trên. Tải `Image` từ artifact Image, cùng `Module.symvers` và `Image.sha256` từ artifact diagnostics của cùng lần chạy. Đặt ba tệp này và `stock_boot.img` gốc (SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`) vào gốc repo đã checkout đúng tag `kyd9-r1` trên Linux, rồi trỏ `MAGISKBOOT_BIN` tới tệp `magiskboot` đã kiểm chứng.

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
set -euo pipefail
BUILD_ROOT=$(mktemp -d)
export BUILD_ROOT
OUT="$BUILD_ROOT/out-ksu"
mkdir -p "$OUT/arch/arm64/boot"
cp Image "$OUT/arch/arm64/boot/Image"
cp Module.symvers "$OUT/"
bash scripts/repack_odin.sh ksu "$PWD/stock_boot.img" "$BUILD_ROOT/verify"
cp "$BUILD_ROOT/verify/candidate.img" "$BUILD_ROOT/boot.img"
test "$(stat -c %s "$BUILD_ROOT/boot.img")" = 100663296
TAR="$BUILD_ROOT/AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar"
tar --format=ustar --owner=0 --group=0 --numeric-owner --mode=0644 --mtime=@0 \
  -cf "$TAR" -C "$BUILD_ROOT" boot.img
python3 scripts/check_release.py stock_boot.img "$TAR" Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
sha256sum Image "$TAR"
```

Tệp `boot.img` đầu ra phải đúng 100.663.296 byte, giữ nguyên header v3 dài 1.580 byte, ramdisk gzip gốc dài 723.405 byte cùng các dấu `SEANDROIDENFORCE`, `SignerVer02` và `AVBf`. Giữ các dấu này không làm chữ ký Samsung trở nên hợp lệ.

### Kiểm tra sau khi khởi động

Cài một APK quản lý tương thích từ BakaSU, KernelSU Official hoặc KOWSU. Bật gỡ lỗi USB, xác nhận kết nối ADB trên máy tính rồi chạy ba lệnh dưới đây (cấp quyền root cho Shell trong ứng dụng quản lý trước khi chạy `su -c id`):

```bash
adb shell uname -r
adb shell 'zcat /proc/config.gz | grep -E "CONFIG_(KSU|TMPFS_XATTR|TMPFS_POSIX_ACL|FASTUH_RKP|FASTUH_KDP)"'
adb shell su -c id
```

Xác nhận phiên bản bằng `5.4.274-qgki-30958977-abF926NKSU7KYD9`, cả 10 tùy chọn `CONFIG_KSU_SUSFS_*` và `CONFIG_TMPFS_XATTR` đều là `y`, hai mục `CONFIG_FASTUH_RKP`, `CONFIG_FASTUH_KDP` tắt, và `su -c id` trả về `uid=0`.

### Khôi phục và xử lý lỗi thực tế

Nếu chỉ thay phân vùng `boot`, đóng gói `boot.img` gốc KYD9 thành TAR rồi flash qua ô **AP** của Odin để quay về kernel gốc. Nếu máy từ chối ảnh hoặc bạn đã sửa phân vùng khác, hãy nạp lại đầy đủ firmware gốc `F926NKSU7KYD9`. Tuyệt đối không khóa lại bootloader khi còn phân vùng đã chỉnh sửa (`boot` hoặc `vbmeta` tắt AVB).

Khi máy không lên, kiểm tra lại đúng mã `SM-F926N` và binary `U7` (không nhầm `SM-F926B`, `SM-F926U`, `SM-F9260`), kiểm tra đã flash `vbmeta_disabled_SM-F926N.tar` ở lần cài đầu chưa, và không trộn module `5.4-gki` của `vendor_boot` với module qgki trong `/vendor/lib/modules`. Nếu có sẵn `console-ramoops` hoặc `dmesg-ramoops`, đọc nhanh bằng lệnh:

```bash
python3 scripts/scan_bootlog.py console-ramoops-0 --image Image --json bootlog.json
```

Nguồn gốc: [Samsung Open Source](https://opensource.samsung.com) | [KernelSU](https://github.com/tiann/KernelSU) | [BakaSU v1.0.0](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) | [SUSFS v2.4.0](https://gitlab.com/simonpunk/susfs4ksu)

Đóng góp: [hangothanhh](https://github.com/hangothanhh) (bảo trì, tích hợp SUSFS `v2.4.0`, `path_umount()`, đóng gói `vbmeta`, test máy thật) | [OpenAI Codex](https://github.com/codex) (kiểm tra build, công cụ ngoại tuyến, CI, tài liệu, kiểm tra bản phát hành; không gồm SUSFS và unmount).

---

<a name="zh-cn"></a>

## 简体中文

**仅适用于 SM-F926N。** 发布版本 `kyd9-r1` 面向运行 `F926NKSU7KYD9`（`U7`、Android 15、One UI 7）的韩版 Galaxy Z Fold3 5G，内核版本串为 `5.4.274-qgki-30958977-abF926NKSU7KYD9`。

[GitHub Actions 第 8 次运行](https://github.com/hangothanhh/sm-f926n-resukisu/actions/runs/52541248714) 集成了 BakaSU `v1.0.0`（版本码 `35341`）、SUSFS `v2.4.0`（开启全部 10 个子选项）、`path_umount()` 回移、`CONFIG_TMPFS_XATTR=y` 与 `CONFIG_TMPFS_POSIX_ACL=y`，并关闭了 `CONFIG_FASTUH_RKP` 和 `CONFIG_FASTUH_KDP`。BOOT 单分区线刷包保留原厂压缩 ramdisk，不添加无头 ADB 钩子或内置密钥，也不修改 `ro.adb.secure`。

**真机验证结果。** 已在运行 `F926NKSU7KYD9`（Android 15 / One UI 7）的 `SM-F926N` 上配合 4,096 字节空禁用 AVB 的 `vbmeta.img`（`AVB0` v1.0、`alg=0`、`flags=0x03`，SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`）成功启动。真机 `/proc/config.gz` 确认内核版本为 `5.4.274-qgki-30958977-abF926NKSU7KYD9`，全部 10 个 `CONFIG_KSU_SUSFS_*` 子选项和 `CONFIG_TMPFS_XATTR=y` 已开启，RKP 与 KDP 已关闭。三星公开源码缺少原厂内核中的 `CONFIG_SEC_AUTO_INPUT`，因此 `audit_boot.py` 会如实报告该差异。

### 下载文件与校验值

| 文件 | SHA-256 | 用途 |
|---|---|---|
| `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar` | `42ff6bed3907e3c23c590a60caaba10ee66d59a76c1377a82645c1a762ea1bad` | 仅含 `boot.img`（Odin **AP** 栏） |
| `vbmeta_disabled_SM-F926N.tar` | `60ea94a764278c69cf6093216582ab8a80d551b443f02cf2937abdd5afb484f3` | 禁用 AVB 的 4,096 字节 `vbmeta.img`（Odin **USERDATA** 栏，仅首次刷入使用） |
| `Image` | `823e78b37861048c677dc1905ac7fa665d21f2c0718bd776ec7ec3e17b387870` | 供自行打包的 arm64 原始内核（请勿直接刷入） |

刷写前在 PowerShell 中核对 SHA-256：

```powershell
Get-FileHash .\AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -Algorithm SHA256
Get-FileHash .\vbmeta_disabled_SM-F926N.tar -Algorithm SHA256
```

如有任一校验值与上表不符，请立即停止。

### 刷入前准备

1. 确认设备为 `SM-F926N`，固件为 `F926NKSU7KYD9`（`U7`），并已解锁 Bootloader（已开启 OEM 解锁）。
2. 提前备份全部个人数据，并准备好同版本完整原厂 `F926NKSU7KYD9` 固件包用于救砖回退。
3. 在 Windows 上安装[三星 USB 驱动](https://developer.samsung.com/android-usb-driver)，并准备 Odin 3.14.x（也可使用命令行工具 `samloader-rs` v3.0.0）。

### 情况 A：从原厂 `vbmeta` 首次刷入

首次从原厂 `vbmeta` 切换到禁用 AVB 的 `vbmeta` 时，原厂 Recovery 通常会要求恢复出厂设置（清空数据）。请先备份好重要资料。

1. 手机关机，同时按住音量加减键并连接 USB 线到电脑，随后按一下音量加键进入挖煤模式 (Download Mode)。
2. 在 Odin 3.14.x 中，**AP** 栏选择 `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar`，**USERDATA** 栏选择 `vbmeta_disabled_SM-F926N.tar`。**BL**、**CP**、**CSC** 留空，保持 **Re-Partition** 未勾选。
3. 点击 **Start**，等待 Odin 显示 **PASS** 后再拔线。
4. 若首次开机进入 Recovery 并提示需要恢复出厂设置，确认执行并等待约 70 至 90 秒完成 Android 15 首次启动。

对应的 `samloader-rs` 命令（不要加 `-e`）：

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar -u vbmeta_disabled_SM-F926N.tar
```

### 情况 B：设备已刷入禁用 `vbmeta`，仅更新内核

若你的 `SM-F926N` 已经刷过禁用 AVB 的 `vbmeta.img`（`flags=0x03`），无需再刷 `vbmeta`，可直接保留数据更新内核。

1. 关机进入挖煤模式 (Download Mode)。
2. 在 Odin 3.14.x 中，仅在 **AP** 栏选择 `AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar`。**BL**、**CP**、**CSC**、**USERDATA** 全部留空，保持 **Re-Partition** 未勾选。
3. 点击 **Start**，等待 **PASS**。

对应的 `samloader-rs` 命令：

```bash
samloader flash -a AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar
```

### 使用 Actions 产物自行打包

使用本页现成 TAR 包时可跳过本节。从同一次 Actions 成功运行中分别取出 `Image`、`Module.symvers` 和 `Image.sha256`，与原厂 `stock_boot.img`（SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`）一起放到检出 `kyd9-r1` 标签的 Linux 仓库根目录，并将 `MAGISKBOOT_BIN` 设为已验证的 `magiskboot` 路径。

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
set -euo pipefail
BUILD_ROOT=$(mktemp -d)
export BUILD_ROOT
OUT="$BUILD_ROOT/out-ksu"
mkdir -p "$OUT/arch/arm64/boot"
cp Image "$OUT/arch/arm64/boot/Image"
cp Module.symvers "$OUT/"
bash scripts/repack_odin.sh ksu "$PWD/stock_boot.img" "$BUILD_ROOT/verify"
cp "$BUILD_ROOT/verify/candidate.img" "$BUILD_ROOT/boot.img"
test "$(stat -c %s "$BUILD_ROOT/boot.img")" = 100663296
TAR="$BUILD_ROOT/AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar"
tar --format=ustar --owner=0 --group=0 --numeric-owner --mode=0644 --mtime=@0 \
  -cf "$TAR" -C "$BUILD_ROOT" boot.img
python3 scripts/check_release.py stock_boot.img "$TAR" Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
sha256sum Image "$TAR"
```

生成的 `boot.img` 大小应为 100,663,296 字节，保留 1,580 字节 v3 镜像头、723,405 字节原厂 gzip ramdisk 以及 `SEANDROIDENFORCE`、`SignerVer02`、`AVBf` 标记。保留这些标记不代表厂商签名有效。

### 开机后验证

安装 BakaSU、KernelSU Official 或 KOWSU 中任一兼容管理器 APK。开启 USB 调试并授权电脑后运行以下命令（执行 `su -c id` 前请在管理器内给 Shell 授予 root 权限）：

```bash
adb shell uname -r
adb shell 'zcat /proc/config.gz | grep -E "CONFIG_(KSU|TMPFS_XATTR|TMPFS_POSIX_ACL|FASTUH_RKP|FASTUH_KDP)"'
adb shell su -c id
```

确认输出版本为 `5.4.274-qgki-30958977-abF926NKSU7KYD9`，全部 10 个 `CONFIG_KSU_SUSFS_*` 子选项与 `CONFIG_TMPFS_XATTR` 为 `y`，`CONFIG_FASTUH_RKP` 与 `CONFIG_FASTUH_KDP` 处于关闭状态，`su -c id` 返回 `uid=0`。

### 回退与故障排查

若仅修改过 `boot` 分区，将原厂 KYD9 `boot.img` 打包为 TAR 并通过 Odin **AP** 栏刷回即可。如果设备拒绝启动或还修改过其他分区，请线刷完整的原厂 `F926NKSU7KYD9` 固件恢复。当 `boot` 或禁用 `vbmeta` 仍处于修改状态时，切勿重新锁定 Bootloader。

如无法开机，请核对机型确为 `SM-F926N` 且版本为 `U7`（切勿混刷 `SM-F926B`、`SM-F926U`、`SM-F9260`），确认首次安装已刷入 `vbmeta_disabled_SM-F926N.tar`，并确保没有将 `vendor_boot` 中的 `5.4-gki` 模块与 `/vendor/lib/modules` 中的 qgki 模块混用。若有保存 `console-ramoops` 或 `dmesg-ramoops`，可运行以下命令分析：

```bash
python3 scripts/scan_bootlog.py console-ramoops-0 --image Image --json bootlog.json
```

上游项目：[Samsung Open Source](https://opensource.samsung.com) | [KernelSU](https://github.com/tiann/KernelSU) | [BakaSU v1.0.0](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) | [SUSFS v2.4.0](https://gitlab.com/simonpunk/susfs4ksu)

贡献者：[hangothanhh](https://github.com/hangothanhh)（维护者、SUSFS `v2.4.0`、`path_umount()`、`vbmeta` 打包、真机验证） | [OpenAI Codex](https://github.com/codex)（构建检查、离线工具、CI、文档、发布校验；不含 SUSFS 与卸载支持）。
