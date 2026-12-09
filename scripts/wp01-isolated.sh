#!/usr/bin/env bash
# Owner-invoked WP01 source regression only. No sudo, live inference, or runtime upgrade.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mode=qualify
if [ "${1:-}" = test ]; then mode=test; shift; fi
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
case "$zed" in "$protected"/*) ;; *) echo 'Zed checkout outside protected root' >&2; exit 2;; esac
case "$PWD" in "$protected"/*|"$HOME"/*) echo 'Use the detached temporary worktree outside protected root and HOME' >&2; exit 2;; esac
marker=$(mktemp -d /tmp/ecc-wp01-namespace.XXXXXX)
trap 'rm -f -- "$marker/entered"; rmdir -- "$marker"' EXIT
# An isolated namespace maps only the invoking user's UID to namespace root.
# The host's real UID and privileges remain unchanged. No root/sudo fallback.
set +e
env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 \
  unshare --user --map-root-user --mount --net --pid --fork --kill-child --mount-proc \
  bash -euc '
    mount --make-rprivate /
    mount --bind "$1" "$1"
    mount -o remount,bind,ro "$1"
    mount -t tmpfs -o ro,mode=0700,size=1m tmpfs "$2"
    mount --bind "$HOME" "$HOME"
    mount -o remount,bind,ro "$HOME"
    ip link set lo up
    export ECC_WP01_PROTECTED_ROOT="$1" ECC_WP01_HIST="$2"
    export ECC_WP01_HOST_NETNS="$3" ECC_WP01_HOST_MNTNS="$4" ECC_WP01_HOST_PIDNS="$5"
    touch "$6/entered"
    exec "$7" scripts/wp01.mjs "${10}" "$8" "$9"
  ' bash "$protected" "$hist" "$hostnet" "$hostmnt" "$hostpid" "$marker" "$node" "$sha" "$zed" "$mode"
rc=$?
set -e
if [ ! -f "$marker/entered" ]; then
  echo 'Linux isolation setup unavailable. Generating blocked preflight report; no regression executed.' >&2
  env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 "$node" scripts/wp01.mjs "$mode" "$sha" "$zed"
  exit $?
fi
exit "$rc"
