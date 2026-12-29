# Contributors

[hangothanhh](https://github.com/hangothanhh) maintains the SM-F926N KYD9 project and completed the SUSFS `v2.4.0` integration ([`patches/q2q-kyd9-susfs-v2.4.0.patch`](patches/q2q-kyd9-susfs-v2.4.0.patch)), the Linux 5.4 `path_umount()` backport and unmount support, `CONFIG_TMPFS_XATTR` enablement, disabled `vbmeta` packaging, and real-device boot verification on `SM-F926N` (`F926NKSU7KYD9`).

[OpenAI Codex](https://github.com/codex) contributed to the areas listed below. It did not author the SUSFS integration or unmount support.

| Work | Repository files |
|---|---|
| KYD9 build profile and ABI guards | [`config.env`](config.env), [`patches/q2q-kyd9-symbols.txt`](patches/q2q-kyd9-symbols.txt), [`scripts/build.sh`](scripts/build.sh), [`scripts/patch_vendor_compat.py`](scripts/patch_vendor_compat.py) |
| Offline checks and regression tests | [`scripts/audit_boot.py`](scripts/audit_boot.py), [`scripts/compare_q2q_crc.py`](scripts/compare_q2q_crc.py), [`scripts/check_headers.py`](scripts/check_headers.py), [`scripts/check_modules.py`](scripts/check_modules.py), [`scripts/scan_bootlog.py`](scripts/scan_bootlog.py), [`tests/`](tests/) |
| GitHub Actions workflow | [`.github/workflows/build-resukisu.yml`](.github/workflows/build-resukisu.yml) |
| Documentation and release tooling | [`README.md`](README.md), [`README.vi.md`](README.vi.md), [`README.zh-CN.md`](README.zh-CN.md), [`RELEASE_NOTES.md`](RELEASE_NOTES.md), [`scripts/check_release.py`](scripts/check_release.py), [`tests/test_release.py`](tests/test_release.py) |

## Upstream authors

- [Samsung Open Source](https://opensource.samsung.com) publishes the Android 15 kernel source for `SM-F926N` ([firmware history](https://doc.samsungmobile.com/SM-F926N/019559210813/kor.html)).
- [KernelSU (`tiann/KernelSU`)](https://github.com/tiann/KernelSU) and [BakaSU (`Baka-SU/BakaSU`)](https://github.com/Baka-SU/BakaSU/releases/tag/v1.0.0) provide the KernelSU foundation and the pinned BakaSU `v1.0.0` driver (formerly ReSukiSU).
- [SUSFS (`simonpunk/susfs4ksu`)](https://gitlab.com/simonpunk/susfs4ksu) provides SUSFS `v2.4.0`.

## License

Scripts, verification tools, tests, and documentation in this repository are licensed under GPL-3.0-or-later (see [`LICENSE`](LICENSE)). Kernel patches and compiled Linux kernel images follow GPL-2.0-only, matching the Linux 5.4 kernel source they modify. Upstream projects retain their respective licenses.
