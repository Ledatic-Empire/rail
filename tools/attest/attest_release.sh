#!/usr/bin/env bash
# attest_release.sh: sign a Rail release against the entropy beacon.
#
# A release is the compiler binary and the compiler source at a tagged commit.
# Each gets its own attestation (sha256, beacon pulse_id, the witness's Ed25519
# signature); they are collected into releases/<tag>/ beside an index.json that
# names them and pins the commit, and the index is signed last. Six files result:
#
#   rail_native, compile.rail                 the bytes (gitignored, published)
#   rail_native.attestation.json              committed and published
#   compile.rail.attestation.json             committed and published
#   index.json, index.json.attestation.json   committed and published
#
# The script refuses to run unless <tag> exists, points at HEAD, and the working
# tree's rail_native and tools/compile.rail are the tag's bytes, so what is signed
# is what the tag names. It verifies the three attestations before it finishes.
#
# Needs the witness signer and its sign token: SIGNER_IP and SIGN_TOKEN_PATH, or
# the defaults named in tools/attest/attest.rail.
#
# Anyone can then verify the release with the committed key:
#   $ tools/attest/verify.sh releases/<tag>/compile.rail releases/<tag>/compile.rail.attestation.json
#
# Usage: attest_release.sh <tag>

set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

[ "$#" -eq 1 ] || { echo "usage: $0 <tag>   (the tag must exist and point at HEAD)" >&2; exit 2; }
tag=$1
case "$tag" in
  *[!A-Za-z0-9._-]*|"") echo "bad tag name: $tag" >&2; exit 2 ;;
esac

bin=rail_native
src=tools/compile.rail

[ -x "$bin" ] || { echo "no $bin in repo root" >&2; exit 3; }
[ -f "$src" ] || { echo "no $src" >&2; exit 3; }

tag_commit=$(git rev-parse -q --verify "refs/tags/$tag^{commit}") \
  || { echo "no tag $tag in this clone (fetch the tags, or create it on the release commit)" >&2; exit 3; }
commit=$(git rev-parse HEAD)
short=$(git rev-parse --short HEAD)
[ "$tag_commit" = "$commit" ] \
  || { echo "HEAD is $short, but $tag points at $(git rev-parse --short "$tag_commit"): check out the tag first" >&2; exit 3; }
git diff --quiet "$tag_commit" -- "$bin" "$src" \
  || { echo "the working tree's $bin or $src differs from $tag: restore them before signing" >&2; exit 3; }

dest="releases/$tag"
if [ -d "$dest" ] && [ -n "$(ls -A "$dest")" ]; then
  echo "$dest already holds files: a release is signed once. Remove a partial run's files by hand to retry." >&2
  exit 3
fi
mkdir -p "$dest"

bin_att="$dest/$(basename "$bin").attestation.json"
src_att="$dest/$(basename "$src").attestation.json"
idx="$dest/index.json"
idx_att="$idx.attestation.json"

echo "attest_release: tag=$tag commit=$short"
# Build attest.rail and release_index.rail once each, into a private directory
# (never the shared /tmp/rail_out), then run the binaries directly so their
# stdout is not captured by `run`.
work=$(mktemp -d -t attest_release.XXXXXX)
trap 'rm -rf "$work"' EXIT
./rail_native --out-prefix "$work/attest" tools/attest/attest.rail >/dev/null
./rail_native --out-prefix "$work/release_index" tools/attest/release_index.rail >/dev/null

"$work/attest" "$bin" "$bin_att"
"$work/attest" "$src" "$src_att"
[ -s "$bin_att" ] && [ -s "$src_att" ] || { echo "an attestation was not written" >&2; exit 4; }

# Stage the bytes beside their attestations so publish.sh ships both:
# an attestation without its artifact cannot be verified.
cp "$bin" "$dest/$(basename "$bin")"
cp "$src" "$dest/$(basename "$src")"

"$work/release_index" "$tag" "$commit" "$short" "$bin" "$bin_att" "$src" "$src_att" > "$idx"
[ -s "$idx" ] || { echo "index.json was not written" >&2; exit 4; }

# The index is signed last, after it names the two attestations.
"$work/attest" "$idx" "$idx_att"
[ -s "$idx_att" ] || { echo "the index attestation was not written" >&2; exit 4; }

# Check what was written before anything is published.
# A file passes only when verify.sh exits 0 AND says ok.
for f in rail_native compile.rail index.json; do
  out=$(bash tools/attest/verify.sh "$dest/$f" "$dest/$f.attestation.json") \
    || { echo "verify.sh refused $dest/$f" >&2; exit 5; }
  case "$out" in ok*) echo "$out" ;; *) echo "verify.sh did not say ok for $dest/$f: $out" >&2; exit 5 ;; esac
done

echo "release attested: $dest/"
ls -la "$dest"
