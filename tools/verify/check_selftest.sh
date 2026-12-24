#!/usr/bin/env bash
# tools/verify/check_selftest.sh: the umbrella script's own negative controls.
#
# Builds a throwaway fixture repo around a COPY of tools/verify/check.sh with a
# stub rail_native, and asserts the umbrella says NO when:
#   A. the test process exits 139 without printing anything (found 2026-09-06:
#      the old script inferred success from the absence of the word FAIL);
#   B. the release verifier prints `ok` and then exits 139 (found 2026-09-07:
#      the verdict line was read through a pipe and the exit status lost).
#   D, E. a known-answer test prints PASS then dies, or exits 0 without PASS;
#   G. a regenerated docs/STATUS.md differs from the committed copy in a fact line.
# Positive control C: a stub that behaves (N/N + exit 0, ok + exit 0) passes
# sections 2 and 5, so the NOs above are not just a broken fixture. F: a status
# file whose title and Release row name another release still passes section 4
# (they carry `git describe`, which differs at a tag and in a clone with no tags).
# H: with no RAIL_WITNESS_PUB and no key in the home directory, section 5 finds
# the key committed in tools/attest/keys/; without that file it says NO.
#
# Usage: tools/verify/check_selftest.sh        exit 0 iff every outcome holds
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 2
fx=$(mktemp -d /tmp/check_selftest_XXXXXX); trap 'rm -rf "$fx"' EXIT

# Fixture: enough tree for sections 3, 4, 5, 6 to run, with 6, 7 and 7b stubbed to
# pass so the verdict under test is isolated to the stubbed rail_native.
mkdir -p "$fx/tools/verify" "$fx/tools/attest/keys" "$fx/grammar" "$fx/docs" "$fx/releases/v0.0.1"
cp tools/verify/check.sh "$fx/tools/verify/check.sh"
: > "$fx/grammar/rail.ebnf"; : > "$fx/docs/STATUS.md"; : > "$fx/tools/attest/verify.rail"; : > "$fx/tools/verify/gen_status.rail"
printf '#!/bin/bash\nexit 0\n' > "$fx/tools/attest/verify_selftest.sh"
printf '#!/bin/bash\nexit 0\n' > "$fx/tools/verify/check_selftest.sh"
printf '#!/bin/bash\necho "check_errata: ok, stub"\nexit 0\n' > "$fx/tools/verify/check_errata.sh"
mkdir -p "$fx/tools/fuzz"; printf 'import sys; print("ok: stub"); sys.exit(0)\n' > "$fx/tools/fuzz/known_cases.py"
chmod +x "$fx/tools/attest/verify_selftest.sh" "$fx/tools/verify/check_selftest.sh" "$fx/tools/verify/check_errata.sh"
: > "$fx/releases/v0.0.1/compile.rail.attestation.json"
printf 'stub pubkey\n' > "$fx/pub.pem"; printf 'stub committed pubkey\n' > "$fx/tools/attest/keys/fleet0.pub.pem"
git -C "$fx" init -q && git -C "$fx" -c user.name=fx -c user.email=fx@fx add -A \
  && git -C "$fx" -c user.name=fx -c user.email=fx@fx commit -q -m fixture
commit=$(git -C "$fx" rev-parse HEAD)
printf '{"tag":"v0.0.1","git":{"commit":"%s"}}\n' "$commit" > "$fx/releases/v0.0.1/index.json"
git -C "$fx" -c user.name=fx -c user.email=fx@fx add -A && git -C "$fx" -c user.name=fx -c user.email=fx@fx commit -q -m index

# stub <test_exit> <test_output> <verifier_exit> <verifier_output> [kat_exit] [kat_last_line] [status_text]
# The verifier stub says BAD when the pubkey it is handed is not a file; the gen_status
# stub writes status_text (printf %b, empty by default, as committed) to docs/STATUS.md.
stub() {
  cat > "$fx/rail_native" <<STUB
#!/bin/bash
case "\$1" in
  quick|test) printf '%s\n' '$2'; exit $1;;
  --out-prefix) shift 2; [ "\$1" = run ] && case "\$2" in *verify.rail) [ -f "\$5" ] || { echo "BAD no pubkey at \$5"; exit 4; }; printf '%s\n' '$4'; exit $3;; *gen_status.rail) printf '%b' '${7:-}' > docs/STATUS.md; exit 0;; *_kat.rail) printf '%s\n' '${6:-PASS}'; exit ${5:-0};; esac; exit 0;;
esac
exit 0
STUB
  chmod +x "$fx/rail_native"
}
run() { (cd "$fx" && RAIL_WITNESS_PUB="$fx/pub.pem" bash tools/verify/check.sh --quick 2>&1); }
run_nopub() { (cd "$fx" && unset RAIL_WITNESS_PUB && HOME="$fx/nohome" bash tools/verify/check.sh --quick 2>&1); }
fail=0
expect() {  # <label> <want: 0|nonzero> <got>
  if { [ "$2" = 0 ] && [ "$3" = 0 ]; } || { [ "$2" = nonzero ] && [ "$3" != 0 ]; }; then printf '  ok  %s (exit %s)\n' "$1" "$3"
  else printf '  NO  %s (exit %s, wanted %s)\n' "$1" "$3" "$2"; fail=1; fi
}

stub 0 "15/15 quick tests passed" 0 "ok  artifact=compile.rail  pulse_id=1  pk_fp=stub"
out=$(run); rc=$?; expect "C. well-behaved stub passes the umbrella" 0 $rc
[ $rc = 0 ] || printf '%s\n' "$out" | sed 's/^/     /'

stub 139 "" 0 "ok  artifact=compile.rail  pulse_id=1  pk_fp=stub"
out=$(run); rc=$?; expect "A. test process exit 139, no output: umbrella fails" nonzero $rc
printf '%s\n' "$out" | grep -q 'quick suite: exit 139' || { echo "  NO  A. section 2 did not name exit 139"; fail=1; }

stub 0 "15/15 quick tests passed" 139 "ok  artifact=compile.rail  pulse_id=1  pk_fp=stub"
out=$(run); rc=$?; expect "B. verifier prints ok then exits 139: umbrella fails" nonzero $rc
printf '%s\n' "$out" | grep -q "compile.rail: exit 139" || { echo "  NO  B. section 5 did not name exit 139"; fail=1; }

stub 0 "15/15 quick tests passed" 0 "ok  artifact=compile.rail  pulse_id=1  pk_fp=stub" 139 PASS
out=$(run); rc=$?; expect "D. a known-answer test prints PASS then exits 139: umbrella fails" nonzero $rc
printf '%s\n' "$out" | grep -q "keccak_kat (exit 139)" || { echo "  NO  D. section 9 did not name exit 139"; fail=1; }

stub 0 "15/15 quick tests passed" 0 "ok  artifact=compile.rail  pulse_id=1  pk_fp=stub" 0 FAIL
out=$(run); rc=$?; expect "E. a known-answer test exits 0 without PASS: umbrella fails" nonzero $rc

good="ok  artifact=compile.rail  pulse_id=1  pk_fp=stub"
stub 0 "15/15 quick tests passed" 0 "$good" 0 PASS '# Rail - verified status (v9.9.9)\n| Release | v9.9.9 | x |\n'
out=$(run); rc=$?; expect "F. a status file whose title and Release row name another release passes" 0 $rc
[ $rc = 0 ] || printf '%s\n' "$out" | sed 's/^/     /'

stub 0 "15/15 quick tests passed" 0 "$good" 0 PASS '| Seed binary | 1 bytes | x |\n'
out=$(run); rc=$?; expect "G. a status fact that drifted: umbrella fails" nonzero $rc
printf '%s\n' "$out" | grep -q "STATUS.md fact has drifted" || { echo "  NO  G. section 4 did not say the fact drifted"; fail=1; }

stub 0 "15/15 quick tests passed" 0 "$good"
out=$(run_nopub); rc=$?; expect "H. no RAIL_WITNESS_PUB and no home key: the committed key is used" 0 $rc
[ $rc = 0 ] || printf '%s\n' "$out" | sed 's/^/     /'
mv "$fx/tools/attest/keys/fleet0.pub.pem" "$fx/keys.away"
out=$(run_nopub); rc=$?; expect "H. no key anywhere: umbrella fails" nonzero $rc
printf '%s\n' "$out" | grep -q "no witness pubkey" || { echo "  NO  H. section 5 did not say the key is missing"; fail=1; }
mv "$fx/keys.away" "$fx/tools/attest/keys/fleet0.pub.pem"
exit $fail
