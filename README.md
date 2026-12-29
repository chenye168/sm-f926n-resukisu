English | [Tiếng Việt](README.vi.md) | [简体中文](README.zh-CN.md)

# Galaxy Z Fold3 5G kernel for SM-F926N, KYD9

Build the Korean Galaxy Z Fold3 5G kernel with BakaSU and SUSFS, or build a stock control image from the same Samsung kernel source. Download the `BOOT`-only archive, the disabled `vbmeta` archive for first-time installs, SHA-256 checksums, and step-by-step flashing instructions from [GitHub Releases](https://github.com/hangothanhh/sm-f926n-resukisu/releases).

## Target firmware

| Field | Required value |
|---|---|
| Device | Samsung Galaxy Z Fold3 5G (Korea), `SM-F926N`, `q2q` |
| SoC / CSC | Snapdragon 888 (`SM8350`) / `SKC` |
| System | Android 15 / One UI 7 |
| AP / binary | `F926NKSU7KYD9` / `U7` |
| Firmware | `F926NKSU7KYD9/F926NOKR7KYD9/F926NKSU7KYCH/F926NKSU7KYD9` |
| Kernel release | `5.4.274-qgki-30958977-abF926NKSU7KYD9` |
| Defconfig | `vendor/q2q_kor_singlex_defconfig` |

Do not flash this build on `SM-F926B`, `SM-F926U`, `SM-F9260`, or any other firmware or bootloader binary.

## Changes from stock KYD9

The `ksu` build pins BakaSU (formerly ReSukiSU) to `v1.0.0`, version code `35341`, commit `5a0e8dd6cbfe62690d8060a3c3e98d35fe686eac`. With `CONFIG_KSU_MULTI_MANAGER_SUPPORT=y`, it accepts the BakaSU, KernelSU Official, and KOWSU manager apps.

SUSFS `v2.4.0` runs through inline hooks with all ten suboptions enabled (`SUS_PATH`, `SUS_MOUNT`, `SUS_KSTAT`, `SPOOF_UNAME`, `ENABLE_LOG`, `HIDE_KSU_SUSFS_SYMBOLS`, `SPOOF_CMDLINE_OR_BOOTCONFIG`, `OPEN_REDIRECT`, `SUS_MAP`, and `PRIORITY_UID_FILTER`). The tracepoint and manual hooks stay off. The patch backports `path_umount()` in `fs/namespace.c` and `fs/internal.h`, adapts SELinux and fsnotify to Linux 5.4, and uses the three-argument `ksu_handle_sys_read` hook in `fs/read_write.c`.

The `ksu` build enables `CONFIG_TMPFS_XATTR` and `CONFIG_TMPFS_POSIX_ACL`, and disables `CONFIG_FASTUH_RKP` and `CONFIG_FASTUH_KDP` for SUSFS and unmount compatibility. Both `stock` and `ksu` use Samsung production flags with SELinux enforcing, DEFEX, FIVE, PROCA, ThinLTO, strict Clang CFI with shadow checks, and module versioning. RELR stays off.

The repository scripts do not modify ADB or `ro.adb.secure`, add no headless ADB hooks, and embed no keys. Repacking replaces only the kernel image inside `boot.img` and preserves the original compressed ramdisk bytes.

## ABI and device verification

| Build | Exports | SHA-256 of the sorted `vmlinux` CRC table |
|---|---:|---|
| `stock` | 13,746 | `69ef3b793459a036e0d0ee7ddcc27da51d1249a878e99aa46caa44e53d21f34b` |
| `ksu` | 13,746 | `abc0ae11777c051171f503de4b6cd9f500d449d6fe141aa1ade80659dc5a9b79` |

Both profiles export the exact same 13,746 symbols. With `FASTUH_RKP` and `FASTUH_KDP` disabled, 13,736 CRCs match stock and 10 differ (seven `rt_mutex_*` and three `ww_mutex_*`). In the KYD9 vendor check, none of the 101 `.ko` modules under `/vendor/lib/modules` imported those 10 symbols, and all 5,342 symbol references matched. Keep the `5.4-gki` modules inside `vendor_boot` separate from the qgki set.

The kernel was boot-tested on an `SM-F926N` running `F926NKSU7KYD9` (Android 15 / One UI 7) alongside the empty 4,096-byte disabled `vbmeta.img` (`AVB0` v1.0, `alg=0`, `flags=0x03`, SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`). Reading `/proc/config.gz` on the booted device confirmed `5.4.274-qgki-30958977-abF926NKSU7KYD9`, `CONFIG_KSU_SUSFS=y` with all ten suboptions, `CONFIG_TMPFS_XATTR=y`, and both `CONFIG_FASTUH_RKP` and `CONFIG_FASTUH_KDP` unset.

## Build on Linux or WSL2

Use x86-64 Linux and a fresh workspace on a Linux filesystem without spaces (avoid `/mnt/c`). Run these commands from the repository root as a regular user; only package installation requires `sudo`.

```bash
sudo apt-get update
sudo apt-get install -y bc bison build-essential cpio curl flex git kmod \
  libelf-dev libssl-dev lz4 patch perl python3 python-is-python3 rsync unzip xz-utils

export BUILD_ROOT="$HOME/q2q-kyd9"
export JOBS=4
python3 -m unittest discover -s tests -v
bash scripts/prepare.sh
```

Create the separate `ksu` tree and build BakaSU with SUSFS. The `test` stage compiles selected object files and verifies the hooks, `path_umount()`, and `susfs_init()` before the full link.

```bash
bash scripts/integrate.sh
bash scripts/build.sh ksu test
bash scripts/build.sh ksu build
```

For the stock control build, run this after `prepare.sh`. It leaves the `stock` tree untouched.

```bash
bash scripts/build.sh stock build
```

`scripts/build.sh` takes `stock` or `ksu` and a stage (`config`, `test`, or `build`). The `build` stage writes `arch/arm64/boot/Image` and `Module.symvers` under `$BUILD_ROOT/out-<mode>`. Kbuild uses Clang 11.0.2 `r383902b1` from `android11-qpr3-release`, AOSP GCC 4.9 binutils (`aarch64-linux-android-`), `LLVM=1`, and `LD=ld.lld`.

## GitHub Actions

Open [SM-F926N KYD9 kernel](https://github.com/hangothanhh/sm-f926n-resukisu/actions/workflows/build-resukisu.yml) and click **Run workflow**. `enable_ksu` defaults to `true`; uncheck it to build the stock control. No repository secrets are required.

After the build and verification gates pass, download `KYD9-<mode>-Image-<run>`. The matching `KYD9-<mode>-diagnostics-<run>` artifact contains the build log and `Module.symvers`. Do not select the raw `Image` file directly in Odin's AP slot.

## Offline checks

Use your original 96 MiB KYD9 `boot.img` (SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`). Replace the example paths below. The module check expects the extracted `/vendor/lib/modules` directory and a completed local build directory.

```bash
BOOT=/path/to/stock/boot.img
OUT="$BUILD_ROOT/out-ksu"
IMAGE="$OUT/arch/arm64/boot/Image"
python3 scripts/audit_boot.py --stock "$BOOT" --candidate "$IMAGE" --mode ksu
python3 scripts/compare_q2q_crc.py "$BOOT" "$OUT/Module.symvers" --mode ksu --all
python3 scripts/check_headers.py "$BOOT" "$IMAGE" --mode ksu
python3 scripts/check_modules.py "$IMAGE" /path/to/vendor/lib/modules --built-dir "$OUT"
```

Without `--mode`, `compare_q2q_crc.py` returns a nonzero exit code whenever any CRC differs from stock. With `--mode ksu`, it validates both tables against the pinned SHA-256 values above. `check_headers.py` also compares the two added SUSFS headers.

To repack and audit a candidate `boot.img`, point `MAGISKBOOT_BIN` to a verified `magiskboot` executable and pass a new output directory.

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
bash scripts/repack_odin.sh ksu "$BOOT" "$BUILD_ROOT/verify-ksu"
```

On Windows, compare a repacked `boot.img` or `BOOT`-only TAR against stock without touching USB devices.

```powershell
.\scripts\flash_windows.ps1 -DryRun -Mode ksu -StockPath .\stock_boot.img -TarPath .\candidate.img
```

To inspect a saved `console-ramoops` or `dmesg-ramoops` log, write the report to a new JSON path.

```bash
python3 scripts/scan_bootlog.py /path/to/console-ramoops-0 --image "$IMAGE" --json bootlog.json
```

To verify both the `BOOT`-only release TAR against a specific Actions `Image` checksum and the optional disabled `vbmeta` TAR, run `check_release.py`.

```bash
python3 scripts/check_release.py stock_boot.img AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
```

## Sources and credits

| Input | SHA-256 |
|---|---|
| `SM-F926N_KOR_15_Opensource.zip` ([Samsung Open Source](https://opensource.samsung.com)) | `f59374dae170b52ee886a4f8d54ecafa1dc6e306c0cc6ec8886cbddf7b776013` |
| `patches/q2q-kyd9-susfs-v2.4.0.patch` (34 files) | `8316a8c96f9f3ed8aff0c2ac0b64d6ee356d9c17d3cc0201aba3594a01fd025e` |
| `vbmeta.img` (4,096 bytes, `AVB0` v1.0, `alg=0`, `flags=0x03`) | `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33` |

Upstream projects: [Samsung Open Source](https://opensource.samsung.com) ([SM-F926N firmware history](https://doc.samsungmobile.com/SM-F926N/019559210813/kor.html)), [KernelSU (`tiann/KernelSU`)](https://github.com/tiann/KernelSU), [BakaSU (`Baka-SU/BakaSU`)](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0), and [SUSFS (`simonpunk/susfs4ksu`)](https://gitlab.com/simonpunk/susfs4ksu).

[OpenAI Codex](https://github.com/codex) contributed to the build checks, offline tools, CI workflow, documentation, and release tooling, excluding SUSFS integration and unmount support. See [Contributors](CONTRIBUTORS.md).

## License

Repository scripts, offline verification tools, tests, and documentation are licensed under GPL-3.0-or-later ([`LICENSE`](LICENSE)). Kernel patches and compiled Linux kernel images follow GPL-2.0-only, matching Linux 5.4. Upstream projects retain their own licenses.
