#!/usr/bin/env bash
# Source only from the build scripts.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(dirname "$here")
source "$repo/config.env"
root=$(realpath -m "${BUILD_ROOT:-$repo/kernel_workspace}")
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ $root != / && $root != /mnt/[a-z]/* && $root != *[[:space:]]* ]] || die 'Use a dedicated path on a Linux filesystem without spaces.'
export PYTHONUTF8=1
export GIT_CEILING_DIRECTORIES="$root"
