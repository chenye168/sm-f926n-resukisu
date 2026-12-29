[English](README.md) | [Tiếng Việt](README.vi.md) | 简体中文

# 三星 Galaxy Z Fold3 5G 韩版 (SM-F926N, KYD9) 内核

本仓库用于为韩版 Galaxy Z Fold3 5G 编译集成 BakaSU 与 SUSFS 的内核，也可使用同一份三星源码编译原厂对照内核。仅含 BOOT 分区的线刷包、首次刷入所需的禁用 AVB `vbmeta` 线刷包、SHA-256 校验值及分步刷入教程见 [GitHub Releases](https://github.com/hangothanhh/sm-f926n-resukisu/releases)。

## 目标机型与固件

| 项目 | 要求值 |
|---|---|
| 机型 | Samsung Galaxy Z Fold3 5G（韩版），`SM-F926N`，`q2q` |
| SoC / CSC | Snapdragon 888 (`SM8350`) / `SKC` |
| 系统版本 | Android 15 / One UI 7 |
| AP / Bootloader 版本 | `F926NKSU7KYD9` / `U7` |
| 完整固件号 | `F926NKSU7KYD9/F926NOKR7KYD9/F926NKSU7KYCH/F926NKSU7KYD9` |
| 内核版本串 | `5.4.274-qgki-30958977-abF926NKSU7KYD9` |
| Defconfig | `vendor/q2q_kor_singlex_defconfig` |

请勿刷入 `SM-F926B`、`SM-F926U`、`SM-F9260` 或任何固件及 Bootloader 版本不符的设备。

## 相对 KYD9 原厂内核的改动

`ksu` 分支配置将 BakaSU（原名 ReSukiSU）固定在 `v1.0.0`、版本码 `35341`、提交 `5a0e8dd6cbfe62690d8060a3c3e98d35fe686eac`。开启 `CONFIG_KSU_MULTI_MANAGER_SUPPORT=y` 后，兼容 BakaSU、KernelSU Official 和 KOWSU 三种管理器应用。

SUSFS `v2.4.0` 采用 inline hook 并开启全部 10 个子选项（`SUS_PATH`、`SUS_MOUNT`、`SUS_KSTAT`、`SPOOF_UNAME`、`ENABLE_LOG`、`HIDE_KSU_SUSFS_SYMBOLS`、`SPOOF_CMDLINE_OR_BOOTCONFIG`、`OPEN_REDIRECT`、`SUS_MAP`、`PRIORITY_UID_FILTER`）。tracepoint 和 manual hook 保持关闭。补丁在 `fs/namespace.c` 与 `fs/internal.h` 中回移了真实的 `path_umount()`，针对 Linux 5.4 适配了 SELinux 与 fsnotify，并在 `fs/read_write.c` 中使用三参数 `ksu_handle_sys_read`。

`ksu` 构建开启了 `CONFIG_TMPFS_XATTR` 与 `CONFIG_TMPFS_POSIX_ACL`，并关闭 `CONFIG_FASTUH_RKP` 与 `CONFIG_FASTUH_KDP` 以兼容 SUSFS 和卸载操作。`stock` 与 `ksu` 均保留三星量产编译参数：SELinux enforcing、DEFEX、FIVE、PROCA、ThinLTO、严格 Clang CFI（含 shadow 检查）和模块版本校验。RELR 保持关闭。

仓库脚本不修改 ADB 和 `ro.adb.secure`，不含无头 ADB 钩子，也不内置任何私钥或公钥。重新打包时仅替换 `boot.img` 中的内核镜像，原厂压缩 ramdisk 逐字节保留。

## ABI 与真机验证

| 构建模式 | 导出符号数 | 排序后 `vmlinux` CRC 表的 SHA-256 |
|---|---:|---|
| `stock` | 13,746 | `69ef3b793459a036e0d0ee7ddcc27da51d1249a878e99aa46caa44e53d21f34b` |
| `ksu` | 13,746 | `abc0ae11777c051171f503de4b6cd9f500d449d6fe141aa1ade80659dc5a9b79` |

两个版本导出的 13,746 个符号完全相同。关闭 `FASTUH_RKP` 和 `FASTUH_KDP` 后，有 13,736 个 CRC 与原厂一致，10 个发生变化（7 个 `rt_mutex_*` 与 3 个 `ww_mutex_*`）。在 KYD9 原厂模块核对中，`/vendor/lib/modules` 下的 101 个 `.ko` 模块均未导入这 10 个符号，全部 5,342 处符号引用均匹配。请勿将 `vendor_boot` 中的 `5.4-gki` 模块与 qgki 模块混用。

该内核已在运行 `F926NKSU7KYD9`（Android 15 / One UI 7）的 `SM-F926N` 真机上配合 4,096 字节空禁用 AVB 的 `vbmeta.img`（`AVB0` v1.0、`alg=0`、`flags=0x03`，SHA-256 `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33`）正常开机。真机 `/proc/config.gz` 确认内核版本为 `5.4.274-qgki-30958977-abF926NKSU7KYD9`，`CONFIG_KSU_SUSFS=y` 及全部 10 个子选项、`CONFIG_TMPFS_XATTR=y` 已启用，`CONFIG_FASTUH_RKP` 与 `CONFIG_FASTUH_KDP` 均已关闭。

## 在 Linux 或 WSL2 上编译

请使用 x86-64 Linux，并在不含空格的 Linux 文件系统上创建新工作目录（避开 `/mnt/c`）。用普通用户在仓库根目录执行以下命令，仅安装依赖时需要 `sudo`。

```bash
sudo apt-get update
sudo apt-get install -y bc bison build-essential cpio curl flex git kmod \
  libelf-dev libssl-dev lz4 patch perl python3 python-is-python3 rsync unzip xz-utils

export BUILD_ROOT="$HOME/q2q-kyd9"
export JOBS=4
python3 -m unittest discover -s tests -v
bash scripts/prepare.sh
```

创建独立的 `ksu` 源码树并编译集成 BakaSU 与 SUSFS 的内核。`test` 阶段会先试编译关键目标文件，并校验钩子、`path_umount()` 和 `susfs_init()`。

```bash
bash scripts/integrate.sh
bash scripts/build.sh ksu test
bash scripts/build.sh ksu build
```

如需编译原厂对照版，执行完 `prepare.sh` 后直接运行下方命令，`stock` 源码树保持不变。

```bash
bash scripts/build.sh stock build
```

`scripts/build.sh` 的第一个参数为 `stock` 或 `ksu`，第二个参数为阶段（`config`、`test` 或 `build`）。`build` 阶段会在 `$BUILD_ROOT/out-<mode>` 输出 `arch/arm64/boot/Image` 和 `Module.symvers`。Kbuild 使用 `android11-qpr3-release` 的 Clang 11.0.2 `r383902b1`、AOSP GCC 4.9 binutils（`aarch64-linux-android-`）、`LLVM=1` 和 `LD=ld.lld`。

## GitHub Actions

打开 [SM-F926N KYD9 kernel](https://github.com/hangothanhh/sm-f926n-resukisu/actions/workflows/build-resukisu.yml) 并点击 **Run workflow**。`enable_ksu` 默认为 `true`，取消勾选则编译 `stock` 对照版。无需配置仓库密钥。

全部检查通过后下载 `KYD9-<mode>-Image-<run>`。同次运行的 `KYD9-<mode>-diagnostics-<run>` 包含编译日志和 `Module.symvers`。请勿将原始 `Image` 直接放入 Odin 的 AP 栏。

## 离线检查

准备 96 MiB 的原厂 KYD9 `boot.img`（SHA-256 `29d90b9b6a679e4f7deabb20266cef13f4fa43dfc700ab611aecf8f9aebb2d55`），并将下方示例路径替换为实际路径。模块校验需要已解包的 `/vendor/lib/modules` 目录和完整本地构建目录。

```bash
BOOT=/path/to/stock/boot.img
OUT="$BUILD_ROOT/out-ksu"
IMAGE="$OUT/arch/arm64/boot/Image"
python3 scripts/audit_boot.py --stock "$BOOT" --candidate "$IMAGE" --mode ksu
python3 scripts/compare_q2q_crc.py "$BOOT" "$OUT/Module.symvers" --mode ksu --all
python3 scripts/check_headers.py "$BOOT" "$IMAGE" --mode ksu
python3 scripts/check_modules.py "$IMAGE" /path/to/vendor/lib/modules --built-dir "$OUT"
```

未传 `--mode` 时，只要 CRC 与原厂不同，`compare_q2q_crc.py` 就会返回非零退出码。传入 `--mode ksu` 后，脚本按上方固定的 SHA-256 核对两张表。`check_headers.py` 还会校验新增的两个 SUSFS 头文件。

将 `MAGISKBOOT_BIN` 设为已验证的 `magiskboot` 路径，并指定尚不存在的输出目录，即可重新打包并校验 `boot.img`。

```bash
export MAGISKBOOT_BIN=/path/to/verified/magiskboot
bash scripts/repack_odin.sh ksu "$BOOT" "$BUILD_ROOT/verify-ksu"
```

在 Windows 上可对重新打包的 `boot.img` 或仅含 BOOT 分区的 TAR 包执行只读对比，不会操作 USB 设备。

```powershell
.\scripts\flash_windows.ps1 -DryRun -Mode ksu -StockPath .\stock_boot.img -TarPath .\candidate.img
```

分析已保存的 `console-ramoops` 或 `dmesg-ramoops` 日志时，指定一个新的 JSON 文件路径。

```bash
python3 scripts/scan_bootlog.py /path/to/console-ramoops-0 --image "$IMAGE" --json bootlog.json
```

核对仅含 BOOT 分区的发布包（对比指定 Actions 运行的 `Image` 校验值）及可选的禁用 AVB `vbmeta` TAR 包：

```bash
python3 scripts/check_release.py stock_boot.img AP_SM-F926N_KYD9_BakaSU_SUSFS_BOOT-only.tar Image Image.sha256 --mode ksu --vbmeta vbmeta_disabled_SM-F926N.tar
```

## 源码与鸣谢

| 文件 | SHA-256 |
|---|---|
| `SM-F926N_KOR_15_Opensource.zip`（[Samsung Open Source](https://opensource.samsung.com)） | `f59374dae170b52ee886a4f8d54ecafa1dc6e306c0cc6ec8886cbddf7b776013` |
| `patches/q2q-kyd9-susfs-v2.4.0.patch`（34 个文件） | `8316a8c96f9f3ed8aff0c2ac0b64d6ee356d9c17d3cc0201aba3594a01fd025e` |
| `vbmeta.img`（4,096 字节，`AVB0` v1.0，`alg=0`，`flags=0x03`） | `8f70c5b73592e5797c4fedf0d847550151d18f40810222dcec0a8e3209a6be33` |

上游项目：[Samsung Open Source](https://opensource.samsung.com)（[SM-F926N 固件更新记录](https://doc.samsungmobile.com/SM-F926N/019559210813/kor.html)）、[KernelSU (`tiann/KernelSU`)](https://github.com/tiann/KernelSU)、[BakaSU (`Baka-SU/BakaSU`)](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) 与 [SUSFS (`simonpunk/susfs4ksu`)](https://gitlab.com/simonpunk/susfs4ksu)。

[OpenAI Codex](https://github.com/codex) 参与了构建检查、离线工具、CI 工作流、文档和发布工具开发（不包含 SUSFS 集成与卸载支持）。详见[贡献记录](CONTRIBUTORS.md)。

## 许可证

本仓库的脚本、离线检查工具、测试和文档采用 GPL-3.0-or-later 许可（见 [`LICENSE`](LICENSE)）。内核补丁及编译生成的 Linux 内核镜像遵循 Linux 5.4 的 GPL-2.0-only 许可。各上游项目保留各自许可证。
