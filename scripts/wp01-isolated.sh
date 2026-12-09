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
# Explicit Bubblewrap backend. Namespace UID 0 maps only the invoking user.
# No sudo, host security changes or alternate unisolated execution.
set +e
env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 \
  /usr/bin/bwrap --unshare-user --uid 0 --gid 0 \
  --unshare-net --unshare-pid --die-with-parent --cap-drop ALL --disable-userns \
  --ro-bind / / --bind /tmp /tmp --dev-bind /dev /dev --proc /proc \
  --ro-bind "$protected" "$protected" \
  --tmpfs "$hist" --remount-ro "$hist" \
  --ro-bind "$HOME" "$HOME" --chdir "$PWD" \
  -- bash -euc '
    export ECC_WP01_PROTECTED_ROOT="$1" ECC_WP01_HIST="$2"
    export ECC_WP01_HOST_NETNS="$3" ECC_WP01_HOST_MNTNS="$4" ECC_WP01_HOST_PIDNS="$5"
    touch "$6/entered"
    exec "$7" scripts/wp01.mjs "$8" "$9" "${10}"
  ' bash "$protected" "$hist" "$hostnet" "$hostmnt" "$hostpid" "$marker" "$node" "$mode" "$sha" "$zed"
rc=$?
set -e
if [ ! -f "$marker/entered" ]; then
  echo 'Linux isolation setup unavailable. Generating blocked preflight report; no regression executed.' >&2
  env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 GIT_OPTIONAL_LOCKS=0 "$node" scripts/wp01.mjs "$mode" "$sha" "$zed"
  exit $?
fi
exit "$rc"
