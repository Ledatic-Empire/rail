#!/usr/bin/env bash
# verify_reproducible.sh: reproducible-build check for Rail ("check me, don't trust me").
#
# Rebuilds the committed compiler seed (rail_native) from THIS checkout's source using
# Rail's own pure-Rail toolchain (its own AArch64 assembler, Mach-O linker, and ad-hoc
# signer, with NO external as/ld/codesign), then confirms the rebuilt binary is byte-for-
# byte identical to the committed rail_native. A match proves the shipped binary is exactly
# what the shipped source produces, on your machine. No need to trust the maintainer.
#
# Usage:  ./verify_reproducible.sh
# Exit:   0 = reproducible, 1 = MISMATCH, 2 = environment/build error.
#
# Requirements:
#   - Apple Silicon macOS: the committed seed is an arm64 Mach-O and must run to rebuild.
#   - RAM headroom for the compile (about 10 GB at its peak on an M4 Pro). No setting is needed; a RAIL_ARENA_MB in the environment is
#     passed on, and the seed is the same bytes at any arena. Since Tier 3 step 6 there is no
#     other link path.
set -euo pipefail

cd "$(dirname "$0")"

sha() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | awk '{print $1}'
  else sha256sum "$1" | awk '{print $1}'; fi
}

[ -x ./rail_native ] || { echo "verify: no executable ./rail_native in this checkout"; exit 2; }
if [ "$(uname -sm)" != "Darwin arm64" ]; then
  echo "verify: the committed seed is an arm64 macOS Mach-O: run this on Apple Silicon macOS"; exit 2
fi

echo "verify: rebuilding the committed seed from source via the pure-Rail toolchain"
echo "verify:   (in-process assembler, linker and signer): about 20 seconds on an M4 Pro"
./rail_native self >/tmp/verify_reproducible.log 2>&1 \
  || { echo "verify: self-compile failed:"; tail -6 /tmp/verify_reproducible.log; exit 2; }

REBUILT=$(sha /tmp/rail_self)
COMMITTED=$(sha rail_native)
echo "verify: rebuilt   $REBUILT"
echo "verify: committed $COMMITTED"
if [ "$REBUILT" = "$COMMITTED" ]; then
  echo "verify: OK, REPRODUCIBLE. The committed rail_native is byte-identical to what its source rebuilds."
  exit 0
else
  echo "verify: FAIL, MISMATCH. The committed binary is NOT reproducible from this source."
  exit 1
fi
