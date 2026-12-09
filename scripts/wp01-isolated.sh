#!/usr/bin/env bash
# Owner-invoked WP01 source regression only. No sudo, live inference, or runtime upgrade.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mode=qualify
case "${1:-}" in test|test-wp03) mode=$1; shift;; esac
test "$#" -eq 3 || { echo 'Usage: npm run qualify:isolated -- <ECC SHA> <Zed checkout> <historical checkout>' >&2; exit 2; }
sha=$1
zed=$(realpath -e "$2")
hist=$(realpath -e "$3")
protected=$(dirname "$(dirname "$hist")")
node=$(command -v node)
hostnet=$(readlink /proc/self/ns/net)
hostmnt=$(readlink /proc/self/ns/mnt)
hostpid=$(readlink /proc/self/ns/pid)
common=$(git rev-parse --path-format=absolute --git-common-dir)
case "$common" in "$protected"/*) ;; *) echo 'ECC Git directory outside protected root' >&2; exit 2;; esac
if [ "$mode" != test-wp03 ]; then
  case "$zed" in "$protected"/*) ;; *) echo 'Zed checkout outside protected root' >&2; exit 2;; esac
fi
base="$(realpath -e "$HOME")/.local/share/ecc-wp01-native"
private_dir() {
  test -d "$1" && test ! -L "$1" && test "$(realpath -e "$1")" = "$1" &&
    test "$(stat -c '%u:%a' "$1")" = "$(id -u):700"
}
test "$(id -u)" -ne 0
private_dir "$base" || { echo 'Private persistent storage root required' >&2; exit 2; }
if [ "$mode" = test-wp03 ]; then
  test "$(dirname "$(dirname "$zed")")" = "$base" && test "$(basename "$zed")" = source && private_dir "$(dirname "$zed")" || { echo 'Expected private detached Zed worktree' >&2; exit 2; }
  case "$(basename "$(dirname "$zed")")" in ecc-wp01-zed.*) ;; *) echo 'Unexpected Zed worktree directory' >&2; exit 2;; esac
  test -z "$(git -C "$zed" branch --show-current)"
  zcommon=$(git -C "$zed" rev-parse --path-format=absolute --git-common-dir)
  case "$zcommon" in "$protected"/*) ;; *) echo 'Zed Git directory outside protected root' >&2; exit 2;; esac
fi
case "$(findmnt -n -o FSTYPE --target "$base")" in ext4|xfs|btrfs|f2fs|zfs) ;; *) echo 'Persistent storage required' >&2; exit 2;; esac
case "$PWD" in "$protected"/*) echo 'Use detached qualification worktree outside protected root' >&2; exit 2;; esac
test "$(dirname "$(dirname "$PWD")")" = "$base" && test "$(basename "$PWD")" = source &&
  private_dir "$(dirname "$PWD")" || { echo 'Use private detached source worktree under persistent storage root' >&2; exit 2; }
case "$(basename "$(dirname "$PWD")")" in ecc-wp01-source-worktree.*) ;; *) echo 'Unexpected source worktree directory' >&2; exit 2;; esac
run_tmp=$(mktemp -d "$base/ecc-wp01-source-run.XXXXXX")
marker="$run_tmp/.entered"
trap 'rm -f -- "$marker"' EXIT
printf 'Private source evidence: %s\n' "$run_tmp"
# Explicit Bubblewrap backend. Namespace UID 0 maps only the invoking user.
# No sudo, host security changes or alternate unisolated execution.
set +e
env -i PATH="$PATH" HOME="$HOME" TMPDIR=/tmp LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 \
  /usr/bin/bwrap --unshare-user --uid 0 --gid 0 \
  --unshare-net --unshare-pid --die-with-parent --cap-drop ALL --disable-userns \
  --ro-bind / / --bind "$run_tmp" /tmp --dev-bind /dev /dev --proc /proc \
  --ro-bind "$protected" "$protected" \
  --tmpfs "$hist" --remount-ro "$hist" \
  --ro-bind "$HOME" "$HOME" --chdir "$PWD" \
  -- bash -euc '
    export ECC_WP01_PROTECTED_ROOT="$1" ECC_WP01_HIST="$2"
    export ECC_WP01_HOST_NETNS="$3" ECC_WP01_HOST_MNTNS="$4" ECC_WP01_HOST_PIDNS="$5"
    touch /tmp/.entered
    exec "$7" scripts/wp01.mjs "$8" "$9" "${10}"
  ' bash "$protected" "$hist" "$hostnet" "$hostmnt" "$hostpid" "$marker" "$node" "$mode" "$sha" "$zed" |
  while IFS= read -r line; do
    case "$line" in
      'Sanitized report: /tmp/'*) printf 'Sanitized report: %s/%s\n' "$run_tmp" "${line#Sanitized report: /tmp/}" ;;
      *) printf '%s\n' "$line" ;;
    esac
  done
rc=$?
set -e
if [ ! -f "$marker" ]; then
  echo 'Linux isolation setup unavailable. Generating blocked preflight report; no regression executed.' >&2
  env -i PATH="$PATH" HOME="$HOME" TMPDIR="$run_tmp" LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 "$node" scripts/wp01.mjs "$mode" "$sha" "$zed"
  exit $?
fi
exit "$rc"
