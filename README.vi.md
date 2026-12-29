[English](README.md) | Tiếng Việt | [简体中文](README.zh-CN.md)

# Kernel Galaxy Z Fold3 5G bản Hàn Quốc (SM-F926N, KYD9)

Repo này build kernel cho Galaxy Z Fold3 5G Hàn Quốc tích hợp BakaSU và SUSFS, hoặc build bản `stock` đối chiếu từ cùng bộ mã nguồn Samsung. Tải gói `BOOT`-only, gói `vbmeta` đã tắt AVB cho lần cài đầu tiên, mã SHA-256 và hướng dẫn flash từng bước tại [GitHub Releases](https://github.com/hangothanhh/sm-f926n-resukisu/releases).

## Thiết bị và firmware hỗ trợ

| Thông số | Giá trị yêu cầu |
|---|---|
| Thiết bị | Samsung Galaxy Z Fold3 5G bản Hàn Quốc, `SM-F926N`, `q2q` |
| SoC / CSC | Snapdragon 888 (`SM8350`) / `SKC` |
| Hệ điều hành | Android 15 / One UI 7 |
| AP / phiên bản bootloader | `F926NKSU7KYD9` / `U7` |
| Firmware | `F926NKSU7KYD9/F926NOKR7KYD9/F926NKSU7KYCH/F926NKSU7KYD9` |
| Phiên bản kernel | `5.4.274-qgki-30958977-abF926NKSU7KYD9` |
| Defconfig | `vendor/q2q_kor_singlex_defconfig` |

Không flash bản này lên `SM-F926B`, `SM-F926U`, `SM-F9260` hoặc bất kỳ máy nào chạy firmware hay binary bootloader khác bảng trên.

## Thay đổi so với kernel gốc KYD9

Bản `ksu` ghim BakaSU (tên cũ ReSukiSU) ở `v1.0.0`, mã `35341`, commit `5a0e8dd6cbfe62690d8060a3c3e98d35fe686eac`. Nhờ `CONFIG_KSU_MULTI_MANAGER_SUPPORT=y`, kernel nhận cả ứng dụng quản lý BakaSU, KernelSU Official và KOWSU.

SUSFS `v2.4.0` chạy qua inline hook và bật đủ 10 tùy chọn con (`SUS_PATH`, `SUS_MOUNT`, `SUS_KSTAT`, `SPOOF_UNAME`, `ENABLE_LOG`, `HIDE_KSU_SUSFS_SYMBOLS`, `SPOOF_CMDLINE_OR_BOOTCONFIG`, `OPEN_REDIRECT`, `SUS_MAP`, `PRIORITY_UID_FILTER`). Tracepoint hook và manual hook đều tắt. Bản vá backport `path_umount()` cho Linux 5.4 trong `fs/namespace.c` và `fs/internal.h`, chỉnh SELinux và fsnotify cho đúng nhân 5.4, và gọi `ksu_handle_sys_read` dạng ba đối số trong `fs/read_write.c`.

Bản `ksu` bật `CONFIG_TMPFS_XATTR` và `CONFIG_TMPFS_POSIX_ACL`, đồng thời tắt `CONFIG_FASTUH_RKP` và `CONFIG_FASTUH_KDP` để tương thích SUSFS và thao tác unmount. Cả bản `stock` lẫn `ksu` đều giữ cờ biên dịch thương mại của Samsung: SELinux enforcing, DEFEX, FIVE, PROCA, ThinLTO, Clang CFI nghiêm ngặt có shadow check và kiểm tra phiên bản module. RELR vẫn tắt.

Các script trong repo giữ nguyên ADB và `ro.adb.secure`, không thêm hook ADB headless và không nhúng khóa cá nhân. Khi đóng gói lại, script chỉ thay kernel bên trong `boot.img` và giữ nguyên từng byte ramdisk nén gốc.

## ABI và xác minh trên máy thật

| Bản build | Số symbol xuất ra | SHA-256 của bảng CRC `vmlinux` đã sắp xếp |
|---|---:|---|
| `stock` | 13.746 | `69ef3b793459a036e0d0ee7ddcc27da51d1249a878e99aa46caa44e53d21f34b` |
| `ksu` | 13.746 | `abc0ae11777c051171f503de4b6cd9f500d449d6fe141aa1ade80659dc5a9b79` |

Hai bản xuất cùng 13.746 symbol. Khi tắt `FASTUH_RKP` và `FASTUH_KDP`, 13.736 CRC giữ nguyên so với bản gốc và 10 CRC thay đổi (7 symbol `rt_mutex_*`, 3 symbol `ww_mutex_*`). Khi đối chiếu bộ module KYD9 gốc, không tệp nào trong 101 module `.ko` ở `/vendor/lib/modules` dùng 10 symbol đó và cả 5.342 tham chiếu đều khớp CRC. Không trộn module `5.4-gki` trong `vendor_boot` với bộ qgki.

Kernel đã được test khởi động thực tế trên `SM-F926N` chạy `F926NKSU7KYD9` (Android 15 / One UI 7) cùng `vbmeta.img` rỗng 4.096 byte đã tắt AVB (`AVB0` v1.0, `alg=0`, `flags=0x03`, SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`). Đọc `/proc/config.gz` trên máy đang chạy xác nhận phiên bản `5.4.274-qgki-30958977-abF926NKSU7KYD9`, `CONFIG_KSU_SUSFS=y` với đủ 10 tùy chọn con, `CONFIG_TMPFS_XATTR=y`, và hai mục `CONFIG_FASTUH_RKP`, `CONFIG_FASTUH_KDP` đều tắt.

## Build trên Linux hoặc WSL2

Dùng Linux x86-64 với thư mục làm việc mới trên hệ thống tệp Linux không có dấu cách (tránh `/mnt/c`). Chạy bằng tài khoản thường từ gốc repo; chỉ lệnh cài gói cần `sudo`.

```bash
sudo apt-get update
sudo apt-get install -y bc bison build-essential cpio curl flex git kmod \
  libelf-dev libssl-dev lz4 patch perl python3 python-is-python3 rsync unzip xz-utils

export BUILD_ROOT="$HOME/q2q-kyd9"
export JOBS=4
python3 -m unittest discover -s tests -v
bash scripts/prepare.sh
```

Tạo cây mã nguồn `ksu` riêng và build BakaSU kèm SUSFS. Bước `test` biên dịch trước các tệp liên quan rồi kiểm tra hook, `path_umount()` và `susfs_init()` trước khi liên kết toàn bộ ảnh kernel.

```bash
bash scripts/integrate.sh
bash scripts/build.sh ksu test
bash scripts/build.sh ksu build
```

Để build bản đối chiếu từ cây `stock` nguyên gốc, chạy lệnh sau ngay sau `prepare.sh`.

```bash
bash scripts/build.sh stock build
```

`scripts/build.sh` nhận `stock` hoặc `ksu` cùng giai đoạn (`config`, `test` hoặc `build`). Giai đoạn `build` xuất `arch/arm64/boot/Image` và `Module.symvers` trong `$BUILD_ROOT/out-<mode>`. Kbuild dùng Clang 11.0.2 `r383902b1` (`android11-qpr3-release`), AOSP GCC 4.9 binutils (`aarch64-linux-android-`), `LLVM=1` và `LD=ld.lld`.

## GitHub Actions

Mở [SM-F926N KYD9 kernel](https://github.com/hangothanhh/sm-f926n-resukisu/actions/workflows/build-resukisu.yml) rồi chọn **Run workflow**. Tùy chọn `enable_ksu` mặc định bật (`true`); bỏ chọn để build bản đối chiếu `stock`. Workflow không cần secret.

Sau khi toàn bộ bước kiểm tra đạt, tải artifact `KYD9-<mode>-Image-<run>`. Artifact `KYD9-<mode>-diagnostics-<run>` đi kèm chứa log build và `Module.symvers`. Không nạp trực tiếp tệp `Image` thô vào ô AP của Odin.

## Kiểm tra ngoại tuyến

Chuẩn bị `boot.img` gốc KYD9 dung lượng 96 MiB (SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`). Thay các đường dẫn mẫu bằng đường dẫn thực tế. Lệnh kiểm tra module cần thư mục `/vendor/lib/modules` và thư mục build cục bộ đã chạy xong.

```bash
BOOT=/path/to/stock/boot.img
OUT="$BUILD_ROOT/out-ksu"
IMAGE="$OUT/arch/arm64/boot/Image"
python3 scripts/audit_boot.py --stock "$BOOT" --candidate "$IMAGE" --mode ksu
python3 scripts/compare_q2q_crc.py "$BOOT" "$OUT/Module.symvers" --mode ksu --all
python3 scripts/check_headers.py "$BOOT" "$IMAGE" --mode ksu
python3 scripts/check_modules.py "$IMAGE" /path/to/vendor/lib/modules --built-dir "$OUT"
```

Khi không truyền `--mode`, `compare_q2q_crc.py` trả mã lỗi nếu có CRC khác bản gốc. Khi có `--mode ksu`, công cụ đối chiếu cả hai bảng với mã SHA-256 ghim ở trên. `check_headers.py` cũng kiểm tra hai tệp header SUSFS được thêm mới.

Để đóng gói lại và audit `boot.img`, gán `MAGISKBOOT_BIN` tới tệp thực thi `magiskboot` đã kiểm chứng và truyền một thư mục đầu ra chưa tồn tại.

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
bash scripts/repack_odin.sh ksu "$BOOT" "$BUILD_ROOT/verify-ksu"
```

Trên Windows, so sánh `boot.img` hoặc gói TAR `BOOT`-only với ảnh gốc mà không đụng tới thiết bị USB.

```powershell
.\scripts\flash_windows.ps1 -DryRun -Mode ksu -StockPath .\stock_boot.img -TarPath .\candidate.img
```

Để đọc log `console-ramoops` hoặc `dmesg-ramoops`, ghi kết quả ra một tệp JSON mới.

```bash
python3 scripts/scan_bootlog.py /path/to/console-ramoops-0 --image "$IMAGE" --json bootlog.json
```

Để xác minh cả gói TAR `BOOT`-only khớp với `Image` của GitHub Actions lẫn gói TAR `vbmeta` đã tắt AVB, chạy `check_release.py`.

```bash
python3 scripts/check_release.py stock_boot.img AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
```

## Nguồn và ghi nhận tác giả

| Đầu vào | SHA-256 |
|---|---|
| `SM-F926N_KOR_15_Opensource.zip` ([Samsung Open Source](https://opensource.samsung.com)) | `f59374dae170b52ee886a4f8d54ecafa1dc6e306c0cc6ec8886cbddf7b776013` |
| `patches/q2q-kyd9-susfs-v2.4.0.patch` (34 tệp) | `8316a8c96f9f3ed8aff0c2ac0b64d6ee356d9c17d3cc0201aba3594a01fd025e` |
| `vbmeta.img` (4.096 byte, `AVB0` v1.0, `alg=0`, `flags=0x03`) | `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33` |

Dự án gốc: [Samsung Open Source](https://opensource.samsung.com) ([lịch sử firmware SM-F926N](https://doc.samsungmobile.com/SM-F926N/019559210813/kor.html)), [KernelSU (`tiann/KernelSU`)](https://github.com/tiann/KernelSU), [BakaSU (`Baka-SU/BakaSU`)](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) và [SUSFS (`simonpunk/susfs4ksu`)](https://gitlab.com/simonpunk/susfs4ksu).

[OpenAI Codex](https://github.com/codex) đóng góp vào bộ kiểm tra build, công cụ ngoại tuyến, workflow CI, tài liệu và công cụ phát hành (không gồm tích hợp SUSFS và hỗ trợ unmount). Xem [danh sách đóng góp](CONTRIBUTORS.md).

## Giấy phép

Các script, công cụ kiểm tra ngoại tuyến, bài test và tài liệu trong repo này dùng giấy phép GPL-3.0-or-later ([`LICENSE`](LICENSE)). Bản vá kernel và ảnh nhị phân Linux kernel tuân theo GPL-2.0-only tương ứng với mã nguồn Linux 5.4. Các dự án gốc giữ nguyên giấy phép riêng.
