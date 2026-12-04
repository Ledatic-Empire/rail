#!/usr/bin/env bash
# verify.sh — verify an attestation
#
# Re-derives sha256(input), reconstructs the canonical message
# ("attest|v1|<digest>|<pulse_id>|<value_hex>|<witnessed_at>"), and
# verifies the Ed25519 signature against the fleet0 pubkey.
#
# Optional pubkey path; defaults to ~/.ledatic/witness/fleet0.pub.pem
# which the script will create on first run by fetching the DER pubkey
# from the Pi over SSH (one-time bootstrap).
#
# Usage: verify.sh <input_path> <attestation_path> [pubkey_pem]

set -euo pipefail

[ "$#" -ge 2 ] || { echo "usage: $0 <input_path> <attestation_path> [pubkey_pem] [pq_pubkey_pem]" >&2; exit 2; }

input=$1
att=$2
pub=${3:-$HOME/.ledatic/witness/fleet0.pub.pem}
pq_pub=${4:-$HOME/.ledatic/witness/fleet0.mldsa.pub.pem}

[ -f "$input" ] || { echo "no input: $input" >&2; exit 3; }
[ -f "$att" ]   || { echo "no attestation: $att" >&2; exit 3; }

if [ ! -f "$pub" ]; then
  mkdir -p "$(dirname "$pub")"
  PUBKEY_URL=${PUBKEY_URL:-https://ledatic.org/attest/fleet0.pub.pem}
  if ! curl -sf --max-time 10 "$PUBKEY_URL" -o "$pub"; then
    echo "could not fetch pubkey from $PUBKEY_URL" >&2
    exit 4
  fi
fi

# Sanity: pubkey fingerprint must match the attestation's pk_fp.
expected_fp=$(python3 -c "import json;print(json.load(open('$att'))['witness']['pk_fp'])")
got_fp=$(openssl pkey -in "$pub" -pubin -outform DER 2>/dev/null | shasum -a 256 | cut -c1-16)
[ "$expected_fp" = "$got_fp" ] || { echo "pk_fp mismatch: expected $expected_fp, got $got_fp" >&2; exit 4; }

# Re-derive digest and check.  Accept either the standard
# `artifact: {sha256, name}` schema OR the frame-attestation
# `frame: {sha256, url}` schema (used by /entropy/frame/* sidecars).
have_digest=$(shasum -a 256 "$input" | awk '{print $1}')
want_digest=$(python3 -c "
import json,sys
a = json.load(open('$att'))
print((a.get('artifact') or a.get('frame') or {}).get('sha256',''))
")
signed_digest=$(python3 -c "import json;print(json.load(open('$att'))['witness'].get('digest_sha256',''))")
[ -n "$want_digest" ] || { echo "no sha256 in attestation" >&2; exit 5; }
[ -n "$signed_digest" ] || { echo "no witness.digest_sha256 in attestation" >&2; exit 5; }
# Bind the file to the SIGNATURE, not just to the unsigned sidecar field.
# The signature covers witness.digest_sha256; artifact.sha256 is plain text
# anyone can edit. Until 2026-09-06 only the unsigned field was compared, so a
# replacement artifact plus an edited sidecar reused a real signature and
# printed ok (found by an outside first-pass review). All three must agree.
[ "$have_digest" = "$signed_digest" ] || { echo "digest mismatch: file=$have_digest signed=$signed_digest" >&2; exit 5; }
[ "$want_digest" = "$signed_digest" ] || { echo "sidecar digest $want_digest does not match signed digest $signed_digest" >&2; exit 5; }

# Reconstruct canonical message and verify Ed25519 sig.
python3 - "$att" > /tmp/attest_msg.bin <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))
w = a["witness"]
ver = 2 if w.get("version") == 2 else 1
msg = f'attest|v{ver}|{w["digest_sha256"]}|{w["pulse_id"]}|{w["value_hex"]}|{w["witnessed_at"]}'
sys.stdout.buffer.write(msg.encode())
PY

python3 -c "import json,base64,sys;a=json.load(open('$att'));sys.stdout.buffer.write(base64.b64decode(a['witness']['sig']))" > /tmp/attest_sig.bin

# A version 2 witness carries a second, post-quantum signature (ML-DSA, context
# "ledatic.attest") over the same message, and both must verify. That needs an
# openssl with ML-DSA (3.5 or later); without one a version 2 attestation is
# refused here, never passed on Ed25519 alone. tools/attest/verify.rail checks
# both with no openssl at all.
ver=$(python3 -c "import json;print(2 if json.load(open('$att'))['witness'].get('version')==2 else 1)")
if [ "$ver" = 1 ] && [ "${RAIL_ATTEST_REQUIRE_PQ:-0}" = 1 ]; then
  echo "BAD version 1 witness: no post-quantum signature (RAIL_ATTEST_REQUIRE_PQ=1)" >&2
  rm -f /tmp/attest_msg.bin /tmp/attest_sig.bin
  exit 7
fi
pq_ok=1
pq_note=""
if [ "$ver" = 2 ]; then
  pq_ok=0
  [ -f "$pq_pub" ] || { echo "no post-quantum pubkey: $pq_pub" >&2; rm -f /tmp/attest_msg.bin /tmp/attest_sig.bin; exit 4; }
  pq_tmp=$(mktemp)
  python3 -c "import json,base64,sys;a=json.load(open('$att'));sys.stdout.buffer.write(base64.b64decode(a['witness'].get('pq_sig','')))" > "$pq_tmp"
  for o in "${OPENSSL_PQ:-openssl}" /opt/homebrew/bin/openssl; do
    command -v "$o" >/dev/null 2>&1 || continue
    if "$o" pkeyutl -verify -pubin -inkey "$pq_pub" -in /tmp/attest_msg.bin -sigfile "$pq_tmp" -pkeyopt context-string:ledatic.attest >/dev/null 2>&1; then pq_ok=1; break; fi
  done
  rm -f "$pq_tmp"
  pq_alg=$(python3 -c "import json;print(json.load(open('$att'))['witness'].get('pq_alg','?'))")
  pq_note="  pq=$pq_alg"
fi
if openssl pkeyutl -verify -pubin -inkey "$pub" -rawin -in /tmp/attest_msg.bin -sigfile /tmp/attest_sig.bin >/dev/null 2>&1 && [ "$pq_ok" = 1 ]; then
  name=$(python3 -c "
import json
a = json.load(open('$att'))
art = a.get('artifact') or a.get('frame') or {}
print(art.get('name') or art.get('url','?'))
")
  pulse=$(python3 -c "import json;print(json.load(open('$att'))['witness']['pulse_id'])")
  echo "ok  artifact=$name  pulse_id=$pulse  pk_fp=$got_fp$pq_note"
  rm -f /tmp/attest_msg.bin /tmp/attest_sig.bin
  exit 0
else
  echo "BAD signature" >&2
  rm -f /tmp/attest_msg.bin /tmp/attest_sig.bin
  exit 6
fi
