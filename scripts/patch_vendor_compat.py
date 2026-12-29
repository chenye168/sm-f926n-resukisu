#!/usr/bin/env python3
"""Read-only KYD9 source and effective-config guard. Never patch the module loader."""
import argparse
import hashlib
from pathlib import Path
import sys

PROFILE = "arch/arm64/configs/vendor/q2q_kor_singlex_defconfig"
EXPECTED = {
    PROFILE: "92fcd7429b5d121300f110199d09d531e141529dfe58005f1e726a82fe593edd",
    "kernel/module.c": "69914542e4ac5d8e506fde872f4667c6f4ba9a1350d39e7fea8441b759c371a1",
    "init/Kconfig": "28c1877fae09df95a3f0900841d7adb3766e626389599d0768841427cec276f4",
    "arch/arm64/Kconfig": "3fb6cf7ee3492f45a0f568c8343b36a618a080874d9155606494926c953d74b3",
    "scripts/setlocalversion": "37251df11bd177c0c61921d95ea699579148d47e92f712bae0b44d4ce32d4600",
    "security/samsung/defex_lsm/Makefile": "57961c5927b2363e6aeca007731ab779a1e8e07ceab3b58235d1b3c076b89900",
    "security/selinux/Makefile": "c666fc0599ec173d352b05aa17ad54b0885680e3ddf2f7f905fef1576c319725",
}
INTEGRATION = {
    "stock": {
        "drivers/Kconfig": "92ec9a55d77e88c0b40efd8a2cba403737772c58db352d259f1a0e72fa96363b",
        "drivers/Makefile": "1dd4cd8e4cfb658d374c44e4dcfde9b5854c312959a677bb2c48761c1af65a43",
        "fs/read_write.c": "7a4732a6ac16cd218dc6d97d1e9a87ee4ef2371bd52983433c7213ef2197f73a",
        "fs/namespace.c": "73032909700de9fdf1ab7af4e88d8c15231de83a1ce5b096683895cffb3c0674",
        "fs/exec.c": "8b353ddf6ae124d0f8d1a2554a59fb13d69eeed3ae47f556907f949764b6b7a7",
        "fs/open.c": "802c5e8dfe2ffb97b83730b2fda98546afd774aea5abf78c45d2d42e921ee306",
        "fs/stat.c": "745c655b58f099d6c3e7cdbe72520d167577a55336f80d654efa99b3f417fcff",
        "kernel/reboot.c": "b74204a8331fdde83005532d7b8286053e7355924bb889f02c15857d3b6248f8",
    },
    "ksu": {
        "drivers/Kconfig": "068f47447280fd0cb4274385f0d82faf6f9b21d59495b1f1b9e8db27fda6f482",
        "drivers/Makefile": "1bf294095bcc12408576c52878322bc5901bae90315c7a64918faa32ee0a4f74",
        "fs/read_write.c": "883db113c6ec0541522e77ea203ef4b428d61eb88bfd9bdfbbae135c5f149c53",
        "fs/namespace.c": "c8596659ff6f19645e4b803b0ef297ed91c4187c0db7c7aaf6ada63615483e6d",
        "fs/exec.c": "12f8d1af79767269640145d8247a4cbe749e14848b5879388a73a8d330644994",
        "fs/open.c": "a452b85c61cf22bb38129403111a26c600abf18cea860d71bf3cdf1e8582566e",
        "fs/stat.c": "145c33f71ad07c879e0a688597d35b6fda63957232d5a33a5ef58cce78f3931f",
        "kernel/reboot.c": "0c68f343d96ffc1724831da0ee8e6170ed09058576a6ff13ac793fb85d6d0f23",
        "fs/susfs.c": "230be6fbb552773f064a4688e7e9db7575bf852a3e5dc371f1c6e0f6dfc97824",
        "include/linux/susfs.h": "763a502a37c3ffa3807ba2cab46af31807b8bd87cccb86d12e552d0532a96573",
        "include/linux/susfs_def.h": "ff5b6dde0935b26092861d27e0880603d64ebfefca182ee569394a6d2bc0c6a2",
    },
}
STOCK_ABSENT = (
    "fs/susfs.c",
    "include/linux/susfs.h",
    "include/linux/susfs_def.h",
)
KSU_REQUIRED_Y = (
    "CONFIG_KSU",
    "CONFIG_KSU_MULTI_MANAGER_SUPPORT",
    "CONFIG_KSU_SUSFS",
    "CONFIG_TMPFS_XATTR",
    "CONFIG_TMPFS_POSIX_ACL",
    "CONFIG_KSU_SUSFS_SUS_PATH",
    "CONFIG_KSU_SUSFS_SUS_MOUNT",
    "CONFIG_KSU_SUSFS_SUS_KSTAT",
    "CONFIG_KSU_SUSFS_SPOOF_UNAME",
    "CONFIG_KSU_SUSFS_ENABLE_LOG",
    "CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS",
    "CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG",
    "CONFIG_KSU_SUSFS_OPEN_REDIRECT",
    "CONFIG_KSU_SUSFS_SUS_MAP",
    "CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER",
)
KSU_REQUIRED_DISABLED = (
    "CONFIG_FASTUH_RKP",
    "CONFIG_FASTUH_KDP",
    "CONFIG_KSU_TRACEPOINT_HOOK",
    "CONFIG_KSU_MANUAL_HOOK",
)


def active(path):
    return dict(line.strip().split("=", 1) for line in path.read_text().splitlines()
                if line.startswith("CONFIG_") and "=" in line)


def check_product(out):
    """Check flags that Samsung consumes in Makefiles outside the Kconfig tree."""
    def flags(relative):
        with (out / relative).open(encoding="utf-8") as f:
            return f.readline().split()

    defex = flags("security/samsung/defex_lsm/core/.defex_common.o.cmd")
    if "-DDEFEX_DSMS_ENABLE" not in defex or "-DDEFEX_DEBUG_ENABLE" in defex:
        yield "DEFEX was not compiled with Samsung's product profile"
    selinux = flags("security/selinux/.hooks.o.cmd")
    if "-DCONFIG_ALWAYS_ENFORCE=true" not in selinux:
        yield "The Samsung SELinux enforcing flag is absent"
    with (out / "System.map").open(encoding="utf-8") as symbols:
        if any(line.split()[-1].split(".")[0] == "defex_create_debug"
               for line in symbols if line.strip()):
            yield "DEFEX debug function is still linked"


def check_config(reference, actual, mode):
    # SEC_AUTO_INPUT occurs in the vendor defconfig but has no Kconfig definition
    # in this source release. TOOLS_SUPPORT_RELR describes the toolchain only.
    allowed = {"CONFIG_SEC_AUTO_INPUT", "CONFIG_TOOLS_SUPPORT_RELR"}
    if mode == "ksu":
        for key in KSU_REQUIRED_Y:
            allowed.add(key)
            if actual.get(key) != "y":
                yield f"Missing {key}=y"
        for key in KSU_REQUIRED_DISABLED:
            allowed.add(key)
            if key in actual:
                yield f"Unexpected {key}={actual[key]!r} in ksu SUSFS mode"
        allowed.add("CONFIG_KSU_FULL_NAME_FORMAT")
    for key in sorted((reference.keys() | actual.keys()) - allowed):
        if reference.get(key) != actual.get(key):
            yield f"{key} expected {reference.get(key)!r}, found {actual.get(key)!r}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--config", type=Path)
    p.add_argument("--built-dir", type=Path, help="Check the actual DEFEX/SELinux flags and linked symbol map")
    p.add_argument("--mode", choices=["stock", "ksu"], default="stock")
    a = p.parse_args()
    for name, digest in {**EXPECTED, **INTEGRATION[a.mode]}.items():
        src = a.source / name
        if not src.is_file() or src.is_symlink() or hashlib.sha256(src.read_bytes()).hexdigest() != digest:
            sys.exit(f"Unexpected source: {name}. Start from the pinned archive in a fresh workspace.")
    if a.mode == "stock":
        for name in STOCK_ABSENT:
            if (a.source / name).exists() or (a.source / name).is_symlink():
                sys.exit(f"Unexpected SUSFS file in stock tree: {name}")
    print(f"Verified {a.mode} source files, vendor defconfig, module loader, Kconfig probes and version script.")
    if a.built_dir:
        try:
            errors = list(check_product(a.built_dir))
        except OSError as exc:
            sys.exit(f"Missing product evidence: {exc}")
        if errors:
            sys.exit("\n".join(errors))
        print("Samsung product profile confirmed in DEFEX, SELinux and System.map.")
    if not a.config:
        return
    actual = active(a.config)
    errors = list(check_config(active(a.source / PROFILE), actual, a.mode))
    if errors:
        sys.exit("\n".join(errors))
    if "CONFIG_SEC_AUTO_INPUT" not in actual:
        print("Note: SEC_AUTO_INPUT is absent from this public Kconfig tree.")
    print(f"Effective {a.mode} config checked against {PROFILE}.")


if __name__ == "__main__":
    main()
