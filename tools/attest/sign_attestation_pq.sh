#!/usr/bin/env bash
# tools/attest/sign_attestation_pq.sh: witness-side signer, Ed25519 plus ML-DSA.
#
# Signs the one canonical message, "attest|v1|<digest>|<pulse_id>|<value_hex>|<witnessed_at>",
# twice: with the witness Ed25519 key (openssl) and with the witness ML-DSA key
# (tools/attest/pq_sign.rail built for this machine; context "ledatic.attest").
# The block it prints is sign_attestation.sh's block with three fields added
# (pq_alg, pq_sig, pq_pk_fp), so a verifier that knows only Ed25519 reads it as
# before, and one that knows both requires both. The cost of adding instead of
# replacing: the three fields can be removed and what is left still passes as
# Ed25519 alone, until the verifier is told to require the second signature
# (RAIL_ATTEST_REQUIRE_PQ=1).
#
# Usage: sign_attestation_pq.sh <digest_hex> <pulse_id> <value_hex>
# Emits one JSON object on stdout, or nothing and a nonzero exit: a block with
# only one of the two signatures is never printed. The only file written is a
# private temp file holding the message, removed on exit.
#
# Files (all under WITNESS_DIR, default ~/.ledatic/witness):
#   witness.sk            Ed25519 private key (PEM), as for version 1
#   witness.mldsa.seed    ML-DSA private seed, 64 hex characters, mode 600
#   pq_sign               the Rail signer binary
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: $0 <digest_hex> <pulse_id> <value_hex>" >&2
  exit 2
fi
digest_hex=$1
pulse_id=$2
value_hex=$3

WITNESS_DIR=${WITNESS_DIR:-$HOME/.ledatic/witness}
SK=${SK:-$WITNESS_DIR/witness.sk}
PQ_SEED=${PQ_SEED:-$WITNESS_DIR/witness.mldsa.seed}
PQ_SIGN=${PQ_SIGN:-$WITNESS_DIR/pq_sign}
PQ_LEVEL=${PQ_LEVEL:-87}
OPENSSL=${OPENSSL:-openssl}
WITNESS_NAME=${WITNESS_NAME:-$(hostname)}

[ -f "$SK" ] || { echo "missing witness key: $SK" >&2; exit 3; }
[ -f "$PQ_SEED" ] || { echo "missing ML-DSA seed: $PQ_SEED" >&2; exit 3; }
[ -x "$PQ_SIGN" ] || { echo "missing signer binary: $PQ_SIGN" >&2; exit 3; }

# Everything that reaches the JSON is checked first, so the block always parses
# and always says what was signed: a 64-character SHA-256, a pulse id that is a
# JSON integer (no leading zero), hex, and a witness name with no quote in it.
case "$digest_hex" in *[!0-9a-fA-F]*|"") echo "bad digest_hex" >&2; exit 4 ;; esac
[ "${#digest_hex}" -eq 64 ] || { echo "bad digest_hex" >&2; exit 4; }
case "$pulse_id" in *[!0-9]*|""|0?*) echo "bad pulse_id" >&2; exit 4 ;; esac
case "$value_hex" in *[!0-9a-fA-F]*|"") echo "bad value_hex" >&2; exit 4 ;; esac
case "$WITNESS_NAME" in *[!A-Za-z0-9._-]*|"") echo "bad WITNESS_NAME" >&2; exit 4 ;; esac
case "$PQ_LEVEL" in 44|65|87) ;; *) echo "bad PQ_LEVEL" >&2; exit 4 ;; esac

witnessed_at=$(date -u +%s)
msg="attest|v1|${digest_hex}|${pulse_id}|${value_hex}|${witnessed_at}"

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf '%s' "$msg" > "$tmp"

sig=$("$OPENSSL" pkeyutl -sign -inkey "$SK" -rawin -in "$tmp" 2>/dev/null | base64 | tr -d '\n')
pk_fp=$("$OPENSSL" pkey -in "$SK" -pubout -outform DER 2>/dev/null | shasum -a 256 | cut -c1-16)
pq_sig=$("$PQ_SIGN" sign "$PQ_LEVEL" "$PQ_SEED" "$msg" < /dev/null | tail -1)
pq_fp=$("$PQ_SIGN" fp "$PQ_LEVEL" "$PQ_SEED" < /dev/null | tail -1)

# base64 only, and long enough to be a signature: never print a half-signed block
case "$sig" in *[!A-Za-z0-9+/=]*|"") echo "Ed25519 signing failed" >&2; exit 5 ;; esac
case "$pq_sig" in *[!A-Za-z0-9+/=]*|"") echo "ML-DSA signing failed" >&2; exit 5 ;; esac
[ "${#sig}" -eq 88 ] || { echo "Ed25519 signing failed" >&2; exit 5; }
[ "${#pq_sig}" -ge 3000 ] || { echo "ML-DSA signing failed" >&2; exit 5; }
case "$pq_fp" in *[!0-9a-f]*|"") echo "ML-DSA fingerprint failed" >&2; exit 5 ;; esac

printf '{"kind":"attestation","version":1,"digest_sha256":"%s","pulse_id":%s,"value_hex":"%s","witnessed_at":%s,"sig":"%s","pk_fp":"%s","pq_alg":"ML-DSA-%s","pq_sig":"%s","pq_pk_fp":"%s","witness":"%s"}\n' \
  "$digest_hex" "$pulse_id" "$value_hex" "$witnessed_at" "$sig" "$pk_fp" "$PQ_LEVEL" "$pq_sig" "$pq_fp" "$WITNESS_NAME"
