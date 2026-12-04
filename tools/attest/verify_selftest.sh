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
pub=${1:-$HOME/.ledatic/witness/fleet0.pub.pem}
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
  RAIL_ARENA_MB="${RAIL_ARENA_MB:-2000}" ./rail_native --out-prefix "$tmp/rv" run tools/attest/verify.rail "$1" "$2" "${4:-$pub}" > "$tmp/rv.log" 2>&1; rc=$?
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
# ── Version 2: Ed25519 plus ML-DSA, both required ───────────────────────────
# Built here end to end with throwaway keys: the witness-side script
# (sign_attestation_v2.sh) and the Rail signer (pq_sign.rail) sign a fresh
# artifact, then the verifiers judge it and its broken variants. A version 2
# block cut down to version 1, or carrying only one good signature, must fail.
ossl=${OPENSSL:-openssl}
v2=$tmp/v2; mkdir -p "$v2"
./rail_native --out-prefix "$v2/pq_sign" run tools/attest/pq_sign.rail </dev/null >/dev/null 2>&1   # builds it; the bare run prints usage
"$ossl" genpkey -algorithm ed25519 -out "$v2/witness.sk" 2>/dev/null
"$ossl" pkey -in "$v2/witness.sk" -pubout -out "$v2/ed.pub.pem" 2>/dev/null
python3 -c "import secrets;print(secrets.token_hex(32))" > "$v2/witness.mldsa.seed"
python3 -c "import secrets;print(secrets.token_hex(32))" > "$v2/other.seed"
printf 'a version 2 artifact\n' > "$v2/art.txt"
v2_sha=$(shasum -a 256 "$v2/art.txt" | awk '{print $1}')
WITNESS_DIR=$v2 WITNESS_NAME=selftest OPENSSL=$ossl tools/attest/sign_attestation_v2.sh "$v2_sha" 1 00ff > "$v2/witness.json" 2>"$v2/sign.err"
expect "the version 2 witness script signs with both keys" 0 $?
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
put("stripped", {**{k: v for k, v in w.items() if not k.startswith("pq_")}, "version": 1})
PY
rail_verify2() {  # <attestation> <want: ok|BAD> <want exit> <ed pubkey> <pq pubkey>
  RAIL_ARENA_MB="${RAIL_ARENA_MB:-2000}" ./rail_native --out-prefix "$tmp/rv" run tools/attest/verify.rail "$v2/art.txt" "$1" "$4" "$5" > "$tmp/rv.log" 2>&1; rc=$?
  v=$(grep -E '^(ok|BAD)' "$tmp/rv.log" | tail -1)
  [ "$rc" = "$3" ] && case "$2" in ok) [ "${v#ok}" != "$v" ];; BAD) [ "${v#BAD}" != "$v" ];; esac
}
v2_case() {  # <label> <attestation name> <want> <want exit> [pq pubkey]
  rail_verify2 "$v2/$2.json" "$3" "$4" "$v2/ed.pub.pem" "${5:-$v2/pq.pub.pem}"
  expect "Rail verifier $1 ($3 + exit $4, got $rc)" 0 $?
}
v2_case "accepts a version 2 attestation" good ok 0
RAIL_ATTEST_REQUIRE_PQ=1 v2_case "accepts it when post-quantum is required" good ok 0
v2_case "rejects a changed ML-DSA signature" pq_flip BAD 6
v2_case "rejects a changed Ed25519 signature beside a good ML-DSA one" ed_flip BAD 6
v2_case "rejects a pq_alg that is not the pinned key's" alg_lie BAD 6
v2_case "rejects a version 2 block with no ML-DSA signature" no_pq_sig BAD 6
v2_case "rejects a version 2 block cut down to version 1" stripped BAD 6
v2_case "rejects another ML-DSA key" good BAD 6 "$v2/other.pub.pem"
v2_case "rejects a key of another level" good BAD 6 "$v2/level65.pub.pem"
v2_case "refuses a missing post-quantum pubkey" good BAD 4 "$v2/none.pem"
v2_case "refuses a post-quantum pubkey that is not an ML-DSA key" good BAD 4 "$v2/ed.pub.pem"
RAIL_ATTEST_REQUIRE_PQ=1 rail_verify "$ctl_in" "$ctl_att" BAD && [ "$rc" = 7 ]
expect "Rail verifier refuses version 1 when post-quantum is required (BAD + exit 7, got $rc)" 0 $?

# The shell verifier needs an openssl with ML-DSA for version 2. With one it must
# agree with the Rail verifier; without one it must refuse, never pass on Ed25519 alone.
sh_pq=0
for o in "${OPENSSL_PQ:-openssl}" /opt/homebrew/bin/openssl; do
  "$o" list -signature-algorithms 2>/dev/null | grep -qi 'ml-dsa' && sh_pq=1
done
tools/attest/verify.sh "$v2/art.txt" "$v2/good.json" "$v2/ed.pub.pem" "$v2/pq.pub.pem" >/dev/null 2>&1; got=$?
if [ "$sh_pq" = 1 ]; then expect "shell verifier accepts version 2 (openssl checks the Rail signature)" 0 $got
else expect "shell verifier refuses version 2 without an ML-DSA openssl" nonzero $got; fi
tools/attest/verify.sh "$v2/art.txt" "$v2/pq_flip.json" "$v2/ed.pub.pem" "$v2/pq.pub.pem" >/dev/null 2>&1; expect "shell verifier rejects a changed ML-DSA signature" nonzero $?
tools/attest/verify.sh "$v2/art.txt" "$v2/stripped.json" "$v2/ed.pub.pem" "$v2/pq.pub.pem" >/dev/null 2>&1; expect "shell verifier rejects a version 2 block cut down to version 1" nonzero $?
RAIL_ATTEST_REQUIRE_PQ=1 tools/attest/verify.sh "$ctl_in" "$ctl_att" "$pub" >/dev/null 2>&1; expect "shell verifier refuses version 1 when post-quantum is required" nonzero $?

exit $fail
