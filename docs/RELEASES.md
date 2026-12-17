# Releases: the operational runbook

Every Rail release is signed against a live entropy beacon by the
fleet0 witness. This page is the recipe: read it before cutting a
release, and especially before cutting one from a fresh worktree.

## What a release looks like

For a tag `vX.Y.Z`:

```
releases/vX.Y.Z/
  rail_native                          ← the ARM64 substrate binary
  rail_native.attestation.json         ← Ed25519 sig + pulse_id + sha
  tools/compile.rail → compile.rail    ← the source
  compile.rail.attestation.json
  index.json                           ← pins git commit + per-artifact pulse_id
```

Five files. They're all published to `https://ledatic.org/releases/vX.Y.Z/<file>`
via Cloudflare KV.

## Cutting a release

Assumes you're on the tag commit (or the working tree matches it byte-for-byte
for both `rail_native` and `tools/compile.rail`). Set `SIGNER_IP` to your
fleet0 witness's address first (a private fleet host, not committed here):

```bash
export SIGNER_IP=<your-fleet0-witness-ip>

# 1. Pi witness must be live
curl -sf --max-time 5 "http://$SIGNER_IP:9102/health"
# → {"ok": true, "name": "fleet0"}

# 2. Attest + emit index
bash tools/attest/attest_release.sh vX.Y.Z

# 3. Verify locally before shipping anything
bash tools/attest/verify.sh releases/vX.Y.Z/rail_native        releases/vX.Y.Z/rail_native.attestation.json
bash tools/attest/verify.sh releases/vX.Y.Z/compile.rail       releases/vX.Y.Z/compile.rail.attestation.json
# → ok  artifact=<n>  pulse_id=<N>  pk_fp=cac5f21a70564aeb  (×2)

# 4. Publish to ledatic.org
bash tools/attest/publish.sh releases/vX.Y.Z
# → 5 ok, 0 fail

# 5. Commit + push (see gotcha #1)
git add releases/vX.Y.Z
git add -f releases/vX.Y.Z/rail_native.attestation.json    # see gotcha #1
git commit -m "attest: vX.Y.Z release artifacts + attestations"
git push origin master
```

## Gotchas earned over multiple releases

### #1: `.gitignore` swallows `rail_native.attestation.json`

`.gitignore` has `rail_native.*` (intended to ignore backup binaries like
`rail_native.bak`). The glob also matches `rail_native.attestation.json`.

**Symptom:** `git add releases/vX.Y.Z` silently drops the rail_native
attestation. Existing tracked attestations are grandfathered, so prior
releases look fine, but the new release ships without its rail_native
attestation file in-tree.

**Workaround:** explicit `git add -f releases/vX.Y.Z/rail_native.attestation.json`
on every release.

**Fixed:** `.gitignore` carries `!releases/**/rail_native.attestation.json`
(checked 2026-10-19: a plain `git add releases/vX.Y.Z` stages it). The `-f` above
stays harmless.

### #2: `~/.ledatic/witness/signer_url` format

The file contains a full URL (`http://$SIGNER_IP:9102/sign`).
`attest.rail` expects a bare IP (`hc_connect_tcp` can't parse a URL as
IPv4 dotted-quad) and silently fails when the file holds a URL.

**Workaround:** `SIGNER_IP=<your-fleet0-witness-ip> bash tools/attest/attest_release.sh vX.Y.Z`.

**Resolved (checked 2026-10-29, cutting v5.6.0):** the file holds a bare IP now;
the `SIGNER_IP=` prefix above stays harmless.

### #3: `runtime/llm.o` is git-ignored

`.gitignore` excludes `runtime/`. The compile.rail linker step needs
`runtime/llm.o` (the LLM trampoline object); it must exist on disk for
ld to succeed.

**Symptom:** fresh worktree off master gives `ld: file cannot be open()ed,
errno=2 path=runtime/llm.o`.

**Stale since the in-process linker (v5.2.0):** the v5.5.0 attest ran with no
`runtime/llm.o` present and linked fine. The as/ld fallback path that still wanted it (chosen by
an arena under 5000 MB or `/tmp/.rail_force_as_ld`) went with Tier 3 step 6 (2026-10-21): every
compile links in process and nothing reads `runtime/llm.o`.

### #4: Plasma beacon owns `/tmp/rail_out`

`com.ledatic.mhd` LaunchAgent runs the plasma beacon, which compiles to
`/tmp/rail_out` and execs it. Long-running. Any subsequent compile that
also writes to `/tmp/rail_out` works (macOS unlinks + creates), but you
**cannot** `./rail_native run /tmp/rail_out` against the beacon binary:
that re-execs the daemon. Use explicit output paths when smoke-testing.

### #5: `./rail_native run` captures stdout

The `run` subcommand captures child stdout in memory and only flushes at
the end. For tests that should stream output, compile separately and
exec the binary directly:
```bash
./rail_native my_test.rail   # compiles to /tmp/rail_out
/tmp/rail_out                 # streams normally
```

### #6: Annotated tags vs commit hashes

`git rev-parse vX.Y.Z` returns the **tag object** hash (annotated tag),
not the commit. Use `git rev-parse vX.Y.Z^{commit}` to dereference.
`attest_release.sh` uses `git describe --tags HEAD` which gives the
tag name, fine for the directory; but if you build `index.json` by
hand make sure `git.commit` is the commit hash, not the tag object.

## Backfilling missed releases

If a tag was pushed without going through this flow:

```bash
TAG=vX.Y.Z
mkdir -p releases/$TAG
git show "$TAG":rail_native        > releases/$TAG/rail_native
chmod +x releases/$TAG/rail_native
git show "$TAG":tools/compile.rail > releases/$TAG/compile.rail
SIGNER_IP=<your-fleet0-witness-ip> ./rail_native run tools/attest/attest.rail \
  releases/$TAG/rail_native      releases/$TAG/rail_native.attestation.json
SIGNER_IP=<your-fleet0-witness-ip> ./rail_native run tools/attest/attest.rail \
  releases/$TAG/compile.rail     releases/$TAG/compile.rail.attestation.json
COMMIT=$(git rev-parse "$TAG^{commit}")
SHORT=$(git rev-parse --short "$TAG^{commit}")
./rail_native run tools/attest/release_index.rail "$TAG" "$COMMIT" "$SHORT" \
  rail_native releases/$TAG/rail_native.attestation.json \
  tools/compile.rail releases/$TAG/compile.rail.attestation.json \
  > releases/$TAG/index.json
```

The pulse_id will be from "now"; the backfilled attestation proves
*the bytes existed before pulse N*, which for the original release is
trivially true.

Backfilled in May 2026: v4.0.0 (pulse 987510), v4.0.1 (pulse 987510),
v4.1.0 (pulse 987511).

### #7: `publish.sh` says ok, the binaries 404 (2026-10-19)

The site Worker's attestation route stores every PUT under the KV key
`attest/<kind>/<ident>/<file>`, but its GET reads release *binaries* from
`releases/<ident>/<file>` (JSON reads use the `attest/` key and match). So
`publish.sh` reports `6 ok, 0 fail` and `index.json` serves, while
`rail_native` and `compile.rail` answer 404. `compile.rail` had never served
for any release; `v5.4.0/rail_native` served only because it was written to
the bare key by hand.

**Workaround** (two KV writes, no Worker deploy; the daily quota is 1,000):
```bash
. ~/.ledatic/cf_ids.env; T=$(cat ~/.fleet/cf_token)
for f in rail_native compile.rail; do
  curl -s -o /dev/null -w "$f %{http_code}\n" -X PUT -H "Authorization: Bearer $T" \
    --data-binary @releases/vX.Y.Z/$f \
    "https://api.cloudflare.com/client/v4/accounts/$CF_ACCOUNT/storage/kv/namespaces/$CF_KV_NS/values/releases%2FvX.Y.Z%2F$f"
done
curl -sO https://ledatic.org/releases/vX.Y.Z/rail_native   # then verify.sh against the attestation
```

**v5.6.0 (2026-10-29) went through this workaround:** `publish.sh` reported 6 ok, 0 fail,
the two bare-key writes answered 200, and every served file came back byte-identical to
the local copy and verified against its attestation (`verify.sh` ok for `rail_native`,
`compile.rail` and `index.json`).

**Real fix (TODO, in `ledatic-site/worker/worker.js`):** make the binary GET
read `attest/releases/<ident>/<file>` first and fall back to the bare key for
the hand-written releases. The site is edited by its own sessions; land it
there with `tests/worker_catchall_test.mjs` extended to cover the PUT-then-GET
round trip.

## Known gaps in the record (measured 2026-11-23, signed as errata)

The record is honest only if its holes are written down. The holes are measured by
`tools/attest/measure_errata.sh` and written, dated and witness-signed, in
`releases/errata/` (`2026-11-23.json` and its `.attestation.json`, pulse 10604250);
`tools/verify/check_errata.sh` fails when the tree stops measuring what the newest errata says.
None of these is repaired: repairing a past record means signing it today or rewriting it, and
the decision taken on 2026-11-23 was errata, history untouched.

- **48 of 51 `releases/*/index.json` have no attestation of their own.** Only v5.4.0, v5.5.0
  and v5.6.0 carry `index.json.attestation.json`. The errata holds each unsigned index's
  sha256 as it stood, so a later edit is visible.
- **47 of 51 indexes name a commit on no branch of the public repository.** The history was
  rewritten in 2026-10 (the sanitize pass before the move to `Ledatic-Empire/rail`); the indexes
  kept the pre-rewrite names. For 44 of them the same-named tag's `tools/compile.rail` is
  byte-equal to the attested one, so the bytes are vouched for and only the name is stale.
  v5.2.0 and v5.3.0 (`e88217a9f`, `28ad78be1`) are reachable from no branch anywhere.
- **v3.6.0's index and its tag disagree in content.** The index names `30f424a`, whose
  `compile.rail` is the attested `1fd2f36b...`; the tag points at `305dc3c`, whose hashes to
  `5ea97e01...`. The one release where the split is in the bytes, not the name.
- **`builds/f86f082/result.json` does not match its attestation.** The sidecar signs
  `3c621110...`; the file hashes to `b9c5cd84...`. It was edited after signing by `8e17294`.

The 2026-11-19 reading said 49 indexes were reachable; it counted a private remote. The
public number is 4.
