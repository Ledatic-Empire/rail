#!/usr/bin/env bash
# tools/attest/verify_selftest.sh: prove the verifiers bind the file to the signature.
#
# Positive control: a committed self-host attestation verifies with both the
# shell verifier and the Rail verifier.
# Negative control: a replacement artifact whose sidecar carries the
# replacement's hash in the UNSIGNED artifact.sha256 field, with the signed
# witness block copied verbatim. Both verifiers must reject it.
#
# This exists because on 2026-09-06 the shell verifier accepted exactly that
# fixture (it compared the file to the unsigned field and the signature to the
# signed field, and never compared those two to each other).
#
# Refusals: the Rail verifier must refuse a missing, empty or malformed
# attestation, a missing input and a missing or broken pubkey with a BAD line
# and verify.sh's exit for the same fault (3 no file, 4 no key, 5 no witness
# digest). On 2026-10-05 a missing attestation segfaulted it (exit 139): a
# nonzero exit, but a crash, not a verdict; a missing input said "digest
# mismatch" and a missing pubkey "BAD signature".
#
# Usage: tools/attest/verify_selftest.sh [pubkey_pem]      exit 0 iff every outcome holds
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 2
# The witness key: $1, else the committed tools/attest/keys/fleet0.pub.pem, else the
# home directory's copy (fetched below when missing).
pub=${1:-}
[ -n "$pub" ] || { [ -f tools/attest/keys/fleet0.pub.pem ] && pub=tools/attest/keys/fleet0.pub.pem; } || pub=$HOME/.ledatic/witness/fleet0.pub.pem
ctl_in=selfhost/30f424a/result.json
ctl_att=$ctl_in.attestation.json
[ -f "$ctl_in" ] && [ -f "$ctl_att" ] || { echo "selftest: control fixture missing ($ctl_in)"; exit 2; }
if [ ! -f "$pub" ]; then
  mkdir -p "$(dirname "$pub")"
  curl -sf --max-time 10 "${PUBKEY_URL:-https://ledatic.org/attest/fleet0.pub.pem}" -o "$pub" \
    || { echo "selftest: no pubkey at $pub and could not fetch one"; exit 2; }
fi

tmp=$(mktemp -d /tmp/attest_selftest_XXXXXX)
trap 'rm -rf "$tmp"' EXIT
printf 'not the attested artifact\n' > "$tmp/replacement.json"
rep_sha=$(shasum -a 256 "$tmp/replacement.json" | awk '{print $1}')
python3 - "$ctl_att" "$tmp/tampered.attestation.json" "$rep_sha" <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))
a["artifact"]["sha256"] = sys.argv[3]          # unsigned field only; witness untouched
json.dump(a, open(sys.argv[2], "w"), indent=2)
PY

rail_verify() {  # <input> <attestation> <want: ok|BAD> [pubkey] -> 0 iff the verdict line AND the exit status agree with want
  ./rail_native --out-prefix "$tmp/rv" run tools/attest/verify.rail "$1" "$2" "${4:-$pub}" > "$tmp/rv.log" 2>&1; rc=$?
  v=$(grep -E '^(ok|BAD)' "$tmp/rv.log" | tail -1)
  case "$3" in
    ok)  [ "$rc" = 0 ] && [ "${v#ok}" != "$v" ];;
    BAD) [ "$rc" != 0 ] && [ "${v#BAD}" != "$v" ];;
  esac
}

fail=0
expect() {  # <label> <want: 0|nonzero> <got>
  if { [ "$2" = 0 ] && [ "$3" = 0 ]; } || { [ "$2" = nonzero ] && [ "$3" != 0 ]; }; then
    printf '  ok  %s (exit %s)\n' "$1" "$3"
  else printf '  NO  %s (exit %s, wanted %s)\n' "$1" "$3" "$2"; fail=1; fi
}

tools/attest/verify.sh "$ctl_in" "$ctl_att" "$pub" >/dev/null 2>&1; expect "shell verifier accepts the control" 0 $?
rail_verify "$ctl_in" "$ctl_att" ok; expect "Rail verifier accepts the control (ok + exit 0)" 0 $?
tools/attest/verify.sh "$tmp/replacement.json" "$tmp/tampered.attestation.json" "$pub" >/dev/null 2>&1; expect "shell verifier rejects a replacement artifact" nonzero $?
rail_verify "$tmp/replacement.json" "$tmp/tampered.attestation.json" BAD; expect "Rail verifier rejects a replacement artifact (BAD + nonzero exit)" 0 $?

rail_refuses() {  # <label> <want exit> <input> <attestation> [pubkey]: a BAD line and exactly that exit
  rail_verify "$3" "$4" BAD "${5:-}" && [ "$rc" = "$2" ]
  expect "Rail verifier refuses $1 (BAD + exit $2, got $rc)" 0 $?
}
: > "$tmp/empty.json"
printf '{}\n' > "$tmp/obj.json"
printf 'not json\n' > "$tmp/garbage.json"
printf '{"witness": 7}\n' > "$tmp/witness_num.json"
rail_refuses "a missing attestation" 3 "$ctl_in" "$tmp/none.attestation.json"
rail_refuses "an empty attestation" 3 "$ctl_in" "$tmp/empty.json"
rail_refuses "an attestation with no witness" 5 "$ctl_in" "$tmp/obj.json"
rail_refuses "an attestation that is not JSON" 5 "$ctl_in" "$tmp/garbage.json"
rail_refuses "a witness that is not an object" 5 "$ctl_in" "$tmp/witness_num.json"
rail_refuses "a missing input" 3 "$tmp/none.json" "$ctl_att"
rail_refuses "a missing pubkey" 4 "$ctl_in" "$ctl_att" "$tmp/none.pem"
rail_refuses "a pubkey that is not a key" 4 "$ctl_in" "$ctl_att" "$tmp/garbage.json"
# ── Ed25519 plus ML-DSA: both required wherever the second is named ─────────
# Built here end to end with throwaway keys: the witness-side script
# (sign_attestation_pq.sh) and the Rail signer (pq_sign.rail) sign a fresh
# artifact, then the verifiers judge it and its broken variants. A block that
# names a post-quantum signature and carries only one good signature must
# fail. A block with the post-quantum fields removed is an Ed25519 block: it
# passes by default and is refused when the second signature is required.
ossl=${OPENSSL:-openssl}
v2=$tmp/v2; mkdir -p "$v2"
./rail_native --out-prefix "$v2/pq_sign" run tools/attest/pq_sign.rail </dev/null >/dev/null 2>&1   # builds it; the bare run prints usage
"$ossl" genpkey -algorithm ed25519 -out "$v2/witness.sk" 2>/dev/null
"$ossl" pkey -in "$v2/witness.sk" -pubout -out "$v2/ed.pub.pem" 2>/dev/null
python3 -c "import secrets;print(secrets.token_hex(32))" > "$v2/witness.mldsa.seed"
python3 -c "import secrets;print(secrets.token_hex(32))" > "$v2/other.seed"
printf 'a version 2 artifact\n' > "$v2/art.txt"
v2_sha=$(shasum -a 256 "$v2/art.txt" | awk '{print $1}')
WITNESS_DIR=$v2 WITNESS_NAME=selftest OPENSSL=$ossl tools/attest/sign_attestation_pq.sh "$v2_sha" 1 00ff > "$v2/witness.json" 2>"$v2/sign.err"
expect "the witness script signs with both keys" 0 $?
"$v2/pq_sign" pub 87 "$v2/witness.mldsa.seed" </dev/null > "$v2/pq.pub.pem"
"$v2/pq_sign" pub 87 "$v2/other.seed" </dev/null > "$v2/other.pub.pem"
"$v2/pq_sign" pub 65 "$v2/other.seed" </dev/null > "$v2/level65.pub.pem"
python3 - "$v2" "$v2_sha" <<'PY'
import json, sys
d, sha = sys.argv[1], sys.argv[2]
w = json.load(open(d + "/witness.json"))
def put(name, wit):
    json.dump({"kind": "ledatic.attestation", "version": 1, "artifact": {"name": "art.txt", "sha256": sha}, "witness": wit}, open(f"{d}/{name}.json", "w"), indent=2)
def flip(s):                                   # one base64 character changed, mid-signature
    i = len(s) // 2
    return s[:i] + ("A" if s[i] != "A" else "B") + s[i + 1:]
put("good", w)
put("pq_flip", {**w, "pq_sig": flip(w["pq_sig"])})
put("ed_flip", {**w, "sig": flip(w["sig"])})
put("alg_lie", {**w, "pq_alg": "ML-DSA-65"})
put("no_pq_sig", {k: v for k, v in w.items() if k != "pq_sig"})
put("stripped", {k: v for k, v in w.items() if not k.startswith("pq_")})
put("no_pq_alg", {k: v for k, v in w.items() if k != "pq_alg"})
put("ed_empty", {**w, "sig": ""})
put("ed_short", {**w, "sig": w["sig"][:40]})
put("ver_float", {**w, "version": 1.5})
put("ver_str", {**w, "version": "1"})
put("ver_two", {**w, "version": 2})
put("pulse_str", {**w, "pulse_id": str(w["pulse_id"])})
put("at_str", {**w, "witnessed_at": str(w["witnessed_at"])})
put("pulse_float", {**w, "pulse_id": float(w["pulse_id"])})
# the same key twice: parsers disagree on which wins, so both verifiers refuse
good = open(d + "/good.json").read()
open(d + "/dup_version.json", "w").write(good.replace('"version": 1,', '"version": 1, "version": 1,', 2).replace('"version": 1, "version": 1,', '"version": 1,', 1))
assert good != open(d + "/dup_version.json").read()
i = good.index('"witness"')
open(d + "/dup_witness.json", "w").write(good[:i] + '"witness": {"version": 1}, ' + good[i:])
PY
rail_verify2() {  # <attestation> <want: ok|BAD> <want exit> <ed pubkey> <pq pubkey>
  ./rail_native --out-prefix "$tmp/rv" run tools/attest/verify.rail "$v2/art.txt" "$1" "$4" "$5" > "$tmp/rv.log" 2>&1; rc=$?
  v=$(grep -E '^(ok|BAD)' "$tmp/rv.log" | tail -1)
  [ "$rc" = "$3" ] && case "$2" in ok) [ "${v#ok}" != "$v" ];; BAD) [ "${v#BAD}" != "$v" ];; esac
}
v2_case() {  # <label> <attestation name> <want> <want exit> [pq pubkey]
  rail_verify2 "$v2/$2.json" "$3" "$4" "$v2/ed.pub.pem" "${5:-$v2/pq.pub.pem}"
  expect "Rail verifier $1 ($3 + exit $4, got $rc)" 0 $?
}
v2_case "accepts a block with both signatures" good ok 0
RAIL_ATTEST_REQUIRE_PQ=1 v2_case "accepts it when post-quantum is required" good ok 0
v2_case "rejects a changed ML-DSA signature" pq_flip BAD 6
v2_case "rejects a changed Ed25519 signature beside a good ML-DSA one" ed_flip BAD 6
v2_case "rejects a pq_alg that is not the pinned key's" alg_lie BAD 6
v2_case "rejects a block that names ML-DSA and carries no such signature" no_pq_sig BAD 6
v2_case "reads a block with the post-quantum fields removed as Ed25519 alone" stripped ok 0
RAIL_ATTEST_REQUIRE_PQ=1 v2_case "refuses that block when post-quantum is required" stripped BAD 7
v2_case "rejects an ML-DSA signature with no pq_alg" no_pq_alg BAD 6
v2_case "refuses an empty Ed25519 signature" ed_empty BAD 6
v2_case "refuses a short Ed25519 signature" ed_short BAD 6
v2_case "refuses version 1.5" ver_float BAD 6
v2_case "refuses version \"1\"" ver_str BAD 6
v2_case "refuses version 2" ver_two BAD 6
v2_case "refuses a pulse_id that is a string" pulse_str BAD 6
v2_case "refuses a witnessed_at that is a string" at_str BAD 6
v2_case "refuses a pulse_id written 1.0" pulse_float BAD 6
v2_case "refuses a witness with version twice" dup_version BAD 6
v2_case "refuses an attestation with witness twice" dup_witness BAD 6
v2_case "rejects another ML-DSA key" good BAD 6 "$v2/other.pub.pem"
v2_case "rejects a key of another level" good BAD 6 "$v2/level65.pub.pem"
v2_case "refuses a missing post-quantum pubkey" good BAD 4 "$v2/none.pem"
v2_case "refuses a post-quantum pubkey that is not an ML-DSA key" good BAD 4 "$v2/ed.pub.pem"
RAIL_ATTEST_REQUIRE_PQ=1 rail_verify "$ctl_in" "$ctl_att" BAD && [ "$rc" = 7 ]
expect "Rail verifier refuses an Ed25519-only attestation when post-quantum is required (BAD + exit 7, got $rc)" 0 $?

# The shell verifier needs an openssl with ML-DSA to check the second signature. With one
# it must agree with the Rail verifier; without one it must refuse, never pass on Ed25519 alone.
sh_pq=0
for o in "${OPENSSL_PQ:-openssl}" /opt/homebrew/bin/openssl; do
  "$o" list -signature-algorithms 2>/dev/null | grep -qi 'ml-dsa' && sh_pq=1
done
sh_case() {  # <label> <attestation name> <want exit> [pq pubkey]: exactly that exit, and ok or not on stdout
  out=$(tools/attest/verify.sh "$v2/art.txt" "$v2/$2.json" "$v2/ed.pub.pem" "${4:-$v2/pq.pub.pem}" 2>/dev/null); got=$?
  case "$out" in ok*) said=ok ;; *) said=no ;; esac
  if [ "$3" = 0 ]; then [ "$got" = 0 ] && [ "$said" = ok ]; else [ "$got" = "$3" ] && [ "$said" = no ]; fi
  expect "shell verifier $1 (exit $3, got $got)" 0 $?
}
if [ "$sh_pq" = 1 ]; then
  sh_case "accepts a block with both signatures (openssl checks the Rail signature)" good 0
  sh_case "rejects a changed ML-DSA signature" pq_flip 6
  sh_case "rejects a block that names ML-DSA and carries no such signature" no_pq_sig 6
  sh_case "rejects another ML-DSA key" good 6 "$v2/other.pub.pem"
else
  # No openssl here can check ML-DSA: every block naming it is refused, the good one included.
  sh_case "refuses a post-quantum block without an ML-DSA openssl" good 6
fi
# These are judged before any ML-DSA check, so they hold on every openssl.
sh_case "rejects a changed Ed25519 signature beside a good ML-DSA one" ed_flip 6
sh_case "rejects a pq_alg that is not the pinned key's" alg_lie 6
sh_case "rejects an ML-DSA signature with no pq_alg" no_pq_alg 6
sh_case "reads a block with the post-quantum fields removed as Ed25519 alone" stripped 0
RAIL_ATTEST_REQUIRE_PQ=1 sh_case "refuses that block when post-quantum is required" stripped 7
sh_case "refuses an empty Ed25519 signature" ed_empty 6
sh_case "refuses a short Ed25519 signature" ed_short 6
sh_case "refuses version 1.5" ver_float 6
sh_case "refuses version \"1\"" ver_str 6
sh_case "refuses version 2" ver_two 6
sh_case "refuses a pulse_id that is a string" pulse_str 6
sh_case "refuses a witnessed_at that is a string" at_str 6
sh_case "refuses a pulse_id written 1.0" pulse_float 6
sh_case "refuses a witness with version twice" dup_version 6
sh_case "refuses an attestation with witness twice" dup_witness 6
sh_case "rejects a key of another level" good 6 "$v2/level65.pub.pem"
sh_case "refuses a missing post-quantum pubkey" good 4 "$v2/none.pem"
sh_case "refuses a post-quantum pubkey that is not an ML-DSA key" good 4 "$v2/ed.pub.pem"

# The witness script refuses input that would print a block no verifier reads.
sign_refuses() {  # <label> <digest> <pulse_id> [name]
  out=$(WITNESS_DIR=$v2 WITNESS_NAME=${4:-selftest} OPENSSL=$ossl tools/attest/sign_attestation_pq.sh "$2" "$3" 00ff 2>/dev/null); got=$?
  [ "$got" = 4 ] && [ -z "$out" ]
  expect "witness script refuses $1 (exit 4 and no output, got $got)" 0 $?
}
sign_refuses "a pulse id with a leading zero" "$v2_sha" 007
sign_refuses "a digest that is not 64 hex characters" abc 1
sign_refuses "a witness name carrying a quote" "$v2_sha" 1 'a","version":1,"x":"'

RAIL_ATTEST_REQUIRE_PQ=1 tools/attest/verify.sh "$ctl_in" "$ctl_att" "$pub" >/dev/null 2>&1; expect "shell verifier refuses an Ed25519-only attestation when post-quantum is required" nonzero $?

exit $fail
