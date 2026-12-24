#!/usr/bin/env bash
# verify.sh: verify an attestation
#
# Re-derives sha256(input), reconstructs the canonical message
# ("attest|v<version>|<digest>|<pulse_id>|<value_hex>|<witnessed_at>"), and
# verifies the witness signatures against pinned public keys.
#
# A witness block carries an Ed25519 signature. It may also carry an ML-DSA
# signature (FIPS 204, context "ledatic.attest") over the same message, in
# pq_alg / pq_sig / pq_pk_fp; when either field is present both signatures
# must verify. The ML-DSA level comes from the pinned key file, never from the
# attestation; the block's pq_alg must agree with it. That check needs an
# openssl with ML-DSA (3.5 or later); without one such a block is refused here,
# never passed on Ed25519 alone. tools/attest/verify.rail checks both with no
# openssl at all. The fields are an addition, so a block with them removed
# passes as Ed25519 alone unless RAIL_ATTEST_REQUIRE_PQ=1 (then exit 7).
#
# The pubkeys default to the copies committed beside this script, in
# tools/attest/keys/ (fleet0.pub.pem, Ed25519, and fleet0.mldsa.pub.pem, ML-DSA-87;
# fingerprints in keys/README.md). Where those files are absent the Ed25519 key is
# ~/.ledatic/witness/fleet0.pub.pem, fetched from ledatic.org on first run, and the
# ML-DSA key ~/.ledatic/witness/fleet0.mldsa.pub.pem, which is never fetched.
#
# Exits: 2 usage, 3 no file, 4 no key or wrong key, 5 digest, 6 bad signature
# or malformed witness, 7 no post-quantum signature where one is required.
#
# Usage: verify.sh <input_path> <attestation_path> [pubkey_pem] [pq_pubkey_pem]

set -euo pipefail

[ "$#" -ge 2 ] || { echo "usage: $0 <input_path> <attestation_path> [pubkey_pem] [pq_pubkey_pem]" >&2; exit 2; }

input=$1
att=$2
keys=$(cd "$(dirname "$0")" && pwd)/keys
default_key() {  # <file name>: the committed copy if present, else the home directory's
  if [ -f "$keys/$1" ]; then printf '%s\n' "$keys/$1"; else printf '%s\n' "$HOME/.ledatic/witness/$1"; fi
}
pub=${3:-$(default_key fleet0.pub.pem)}
pq_pub=${4:-$(default_key fleet0.mldsa.pub.pem)}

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

# One strict read of the attestation. Every field the checks below use lands
# in its own file under a private directory, so nothing from the attestation is
# ever spliced into shell or python source. Refused here: duplicate keys, a
# version that is not the integer 1, a pulse_id or witnessed_at that is
# not an integer, a signature that is not base64 of 64 bytes.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
set +e
python3 - "$att" "$work" <<'PY'
import base64, binascii, json, sys
att, work = sys.argv[1], sys.argv[2]
def bad(code, why):
    print(why, file=sys.stderr); sys.exit(code)
def pairs(items):
    keys = [k for k, _ in items]
    if len(keys) != len(set(keys)): raise ValueError("duplicate key")
    return dict(items)
try:
    a = json.load(open(att), object_pairs_hook=pairs)
except ValueError as e:
    bad(5 if "duplicate" not in str(e) else 6, "BAD attestation is not strict JSON: %s" % e)
w = a.get("witness") if isinstance(a, dict) else None
if not isinstance(w, dict): bad(5, "no witness.digest_sha256 in attestation")
def text(v): return v if isinstance(v, str) else ""
def whole(v): return type(v) is int
art = a.get("artifact") or a.get("frame") or {}
if not isinstance(art, dict): art = {}
signed = text(w.get("digest_sha256"))
want = text(art.get("sha256"))
if not want: bad(5, "no sha256 in attestation")
if not signed: bad(5, "no witness.digest_sha256 in attestation")
ver = w.get("version", 1)
if not whole(ver) or ver != 1: bad(6, "BAD witness.version is not 1")
if not whole(w.get("pulse_id")) or not whole(w.get("witnessed_at")):
    bad(6, "BAD witness.pulse_id and witness.witnessed_at must be integers")
def sig(v):
    try: return base64.b64decode(text(v), validate=True)
    except (binascii.Error, ValueError): return b""
ed = sig(w.get("sig"))
if len(ed) != 64: bad(6, "BAD signature")
msg = "attest|v%d|%s|%d|%s|%d" % (ver, signed, w["pulse_id"], text(w.get("value_hex")), w["witnessed_at"])
def put(name, data):
    with open("%s/%s" % (work, name), "wb") as f: f.write(data if isinstance(data, bytes) else str(data).encode())
put("msg", msg); put("sig", ed); put("pq_sig", sig(w.get("pq_sig")))
put("pq", 1 if ("pq_sig" in w or "pq_alg" in w) else 0); put("pk_fp", text(w.get("pk_fp"))); put("pq_alg", text(w.get("pq_alg")))
put("want", want); put("signed", signed); put("pulse", w["pulse_id"])
put("name", (text(art.get("name")) or text(art.get("url")) or "?").replace("\n", " "))
PY
rc=$?
set -e
[ "$rc" = 0 ] || exit "$rc"
field() { cat "$work/$1"; }

# Sanity: pubkey fingerprint must match the attestation's pk_fp.
expected_fp=$(field pk_fp)
got_fp=$(openssl pkey -in "$pub" -pubin -outform DER 2>/dev/null | shasum -a 256 | cut -c1-16)
[ "$expected_fp" = "$got_fp" ] || { echo "pk_fp mismatch: expected $expected_fp, got $got_fp" >&2; exit 4; }

# Re-derive the digest. Accept either the standard `artifact: {sha256, name}`
# schema OR the frame-attestation `frame: {sha256, url}` schema (used by
# /entropy/frame/* sidecars).
have_digest=$(shasum -a 256 "$input" | awk '{print $1}')
want_digest=$(field want)
signed_digest=$(field signed)
# Bind the file to the SIGNATURE, not just to the unsigned sidecar field.
# The signature covers witness.digest_sha256; artifact.sha256 is plain text
# anyone can edit. Until 2026-09-06 only the unsigned field was compared, so a
# replacement artifact plus an edited sidecar reused a real signature and
# printed ok (found by an outside first-pass review). All three must agree.
[ "$have_digest" = "$signed_digest" ] || { echo "digest mismatch: file=$have_digest signed=$signed_digest" >&2; exit 5; }
[ "$want_digest" = "$signed_digest" ] || { echo "sidecar digest $want_digest does not match signed digest $signed_digest" >&2; exit 5; }

has_pq=$(field pq)
if [ "$has_pq" = 0 ] && [ "${RAIL_ATTEST_REQUIRE_PQ:-0}" = 1 ]; then
  echo "BAD no post-quantum signature (RAIL_ATTEST_REQUIRE_PQ=1)" >&2
  exit 7
fi

ed_ok=0
openssl pkeyutl -verify -pubin -inkey "$pub" -rawin -in "$work/msg" -sigfile "$work/sig" >/dev/null 2>&1 && ed_ok=1
[ "$ed_ok" = 1 ] || { echo "BAD signature" >&2; exit 6; }

pq_note=""
if [ "$has_pq" = 1 ]; then
  [ -f "$pq_pub" ] || { echo "no post-quantum pubkey: $pq_pub" >&2; exit 4; }
  # The level is the pinned key's: an ML-DSA SubjectPublicKeyInfo is 22 header
  # bytes plus the key, so its length names it.
  pq_key=$(python3 - "$pq_pub" <<'PY'
import base64, hashlib, sys
body = "".join(l.strip() for l in open(sys.argv[1], errors="replace") if "-----" not in l)
try: der = base64.b64decode(body, validate=True)
except Exception: der = b""
print({1334: 44, 1974: 65, 2614: 87}.get(len(der), 0), hashlib.sha256(der).hexdigest()[:16])
PY
)
  pq_level=${pq_key%% *}
  [ "$pq_level" != 0 ] || { echo "no ML-DSA key in pubkey: $pq_pub" >&2; exit 4; }
  [ "$(field pq_alg)" = "ML-DSA-$pq_level" ] || { echo "BAD pq_alg is not the pinned key's ML-DSA-$pq_level" >&2; exit 6; }
  pq_ok=0
  for o in "${OPENSSL_PQ:-openssl}" /opt/homebrew/bin/openssl; do
    command -v "$o" >/dev/null 2>&1 || continue
    if "$o" pkeyutl -verify -pubin -inkey "$pq_pub" -in "$work/msg" -sigfile "$work/pq_sig" -pkeyopt context-string:ledatic.attest >/dev/null 2>&1; then pq_ok=1; break; fi
  done
  [ "$pq_ok" = 1 ] || { echo "BAD post-quantum signature" >&2; exit 6; }
  pq_note="  pq=ML-DSA-$pq_level  pq_pk_fp=${pq_key##* }"
fi
echo "ok  artifact=$(field name)  pulse_id=$(field pulse)  pk_fp=$got_fp$pq_note"
exit 0
