# KYD9 authoritative Module.symvers

`Module.symvers` in this directory is the unmodified copy from the upstream
GitHub Actions diagnostics artifact for **run 8** of
`hangothanhh/sm-f926n-resukisu`.

Provenance verified on 2026-12-30 (Asia/Shanghai):

| Item | Value |
| --- | --- |
| Repository | `hangothanhh/sm-f926n-resukisu` |
| Workflow / run | `.github/workflows/build-resukisu.yml`, run `52541248714` (run number 8) |
| Run head | `c9c734fd27a1c75ad84708ae5c30476722942982` |
| Diagnostics artifact | `KYD9-ksu-diagnostics-8`, artifact id `18155078703` |
| Diagnostics ZIP SHA-256 | `84fe3508e4bc7eb1bc58e117cdf99647317e7478e291489987fe107a6d68c785` |
| `Module.symvers` SHA-256 | `19b86c519bf96dd1e16c3bc66dd54e7fb4a69457809ad4be8839f1066fd14293` |
| `Module.symvers` entries | 14697 (13746 vmlinux exports per `build.log`) |
| Release | `kyd9-r1` (release target `944353b82dd6b9b0c64b56f3fad606d98d1fc534`) |
| Release kernel Image SHA-256 | `823e78b37861048c677dc1905ac7fa665d21f2c0718bd776ec7ec3e17b387870` |
| Diagnostics `Image.sha256` | `823e78b37861048c677dc1905ac7fa665d21f2c0718bd776ec7ec3e17b387870` |
| Kernel release | `5.4.274-qgki-30958977-abF926NKSU7KYD9` |

The release asset `Image` was downloaded again and independently hashed to
`823e78b3...b387870`, matching the Image recorded by the diagnostics artifact
from the same CI run.  The diagnostics ZIP was downloaded again from the
upstream artifact API; its `Module.symvers` is byte-identical to this file
(the upstream `build.log` records that all 13746 vmlinux-export CRCs match
the Image).

This file is therefore the authoritative kernel symbol-version map for the
upstream `kyd9-r1` Image, not a value extracted from our own rebuild.  A
module built with this map is tied to that exact kernel build; it is not a
claim of compatibility with any other firmware or custom rebuild.
