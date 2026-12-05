# Check Rail yourself

Rail's claim is **"check me, don't trust me."** This page is the kit: every core
claim below is something *you* can verify on your own machine, with one command.
A pass is reproducible provenance, not a proof of correctness (see the last
section for exactly what each check does and does not establish).

**One command for all of it:**

```bash
tools/verify/check.sh          # full self-audit: the rebuild (about 6 s) and the full suite (about 80 s)
tools/verify/check.sh --quick  # skips the rebuild, runs the 15-case quick suite
```

Or run any single check below on its own. CI runs the same checks on GitHub's own runners on
every push ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)); the README's
[Check the claims](README.md#check-the-claims) table maps each claim to its job.

---

## 1. The shipped binary is what the shipped source produces

```bash
./verify_reproducible.sh       # exit 0 = reproducible, 1 = mismatch, 2 = env error
```

Rebuilds the committed seed (`rail_native`) from *this checkout's* source using
Rail's own pure-Rail toolchain (its AArch64 assembler, Mach-O linker and ad-hoc
signer, with **no external `as`, `ld` or `codesign`**), then confirms the rebuilt
binary is byte-for-byte identical to the committed one. A match proves the binary
you run is exactly what the source you read produces. Apple Silicon macOS; the seed
is the same at any `RAIL_ARENA_MB` from 2000 up (6000 is the default, CI uses 3000).

## 2. The tests pass, and the runner reports its own count

```bash
./rail_native test; echo "exit $?"      # full suite, self-reports N/N and exits 0 iff N == N
./rail_native quick                    # the 15-case core subset, a few seconds
```

The runner prints its own pass count and its exit status carries the verdict.
The expected total is an explicit gate inside `tools/compile.rail` (grep
`tests passed`); growing the suite moves the gate in the same diff, so a
silently-skipped test still fails the run. Every test runs on any Apple Silicon
Mac: since 2026-10-21 nothing in the suite needs a GPU.

## 3. The self-compile reaches a byte-identical fixed point

```bash
RAIL_ARENA_MB=6000 ./rail_native self && cmp rail_native /tmp/rail_self   # silent = identical
```

The compiler's own source is its regression suite. CI does this twice: the seed from source,
then the result compiling the source again (the fixed point).

## 3b. Rail's doubles are C's doubles, bit for bit

```bash
bash tools/verify/numerics_vs_c/run_ci.sh arm64      # C through clang, Rail through rail_native, one gate
```

[`tools/verify/numerics_vs_c/`](tools/verify/numerics_vs_c/): the same seven computations in
IEEE doubles, written once in C and once in Rail from the same integer-made inputs, every
result printed as its 64 bits and compared with the committed reference. [`docs/NUMERICS.md`](docs/NUMERICS.md)
is the contract behind it, a suite test per sentence. CI runs the probe on its macOS and its
x86-64 Linux runner, seven tests each, all passing since 2026-10-29.

## 3c. Every stdlib module stands on its own imports

```bash
./rail_native run tools/verify/stdlib_alone.rail      # import each of the 64 modules alone; the last line is PASS
```

[`tools/verify/stdlib_alone.rail`](tools/verify/stdlib_alone.rail) compiles `import "stdlib/<m>.rail"`
with `main = 0` for every module. Since Rail #182 a name nothing defines is refused by the
compiler, so a module that leaned on names its importers happened to bring fails here by name;
18 of the 61 did until 2026-10-30, when each got the imports it uses. CI job `stdlib`.

## 4. Read the grammar

The language surface is a single EBNF file you can read end to end:

```bash
less grammar/rail.ebnf
```

## 5. The status numbers are recomputed live

```bash
./rail_native run tools/verify/gen_status.rail && git diff --exit-code docs/STATUS.md
```

[`docs/STATUS.md`](docs/STATUS.md) is a pure function of the source tree
(compiler LOC, stdlib count, seed hash/size, dependency boundary): no timestamp,
so a clean `git diff` after regeneration means the committed copy is current,
and `check.sh` section 4 fails when it is not. Each row carries the command to
re-verify it. Regenerate and commit it whenever the compiler or the seed changes.

## 6. A release is attested against a public beacon

```bash
tools/attest/verify_selftest.sh        # positive control, a replacement artifact both verifiers must reject, and
                                       #   the Rail verifier refusing missing or malformed files with verify.sh's exits
tools/verify/check_selftest.sh         # the umbrella itself must fail on a crashed test run or an ok-then-crash verifier
git show 28ad78be16259b7c9af48bbf3e2a06810aa6491e:tools/compile.rail > /tmp/v530_compile.rail
./rail_native run tools/attest/verify.rail /tmp/v530_compile.rail releases/v5.3.0/compile.rail.attestation.json
```

Tagged releases are Ed25519-signed and anchored to a public entropy beacon; the
verifier is itself Rail (`tools/attest/verify.rail`), and `check.sh` runs it
against the newest `releases/v*/index.json`. The witness public key is fetched
from `https://ledatic.org/attest/fleet0.pub.pem` on first use; that fetch trusts
the site's TLS, nothing more. A verifier passes only when it exits 0 AND
prints `ok`, and the file's digest equals the digest inside the signed witness; the unsigned `artifact.sha256`
field in the sidecar must agree with both (until 2026-09-06 the shell verifier
compared only the unsigned field, see `verify_selftest.sh`).

**Post-quantum witness (not yet in use).** A witness block may carry a second signature over the
same message: ML-DSA (FIPS 204), made by a Rail program (`tools/attest/pq_sign.rail`,
`stdlib/mldsa.rail`), in three added fields (`pq_alg`, `pq_sig`, `pq_pk_fp`). A verifier that
knows only Ed25519 reads such a block as before. These verifiers require both signatures
whenever either field is present. Because the fields are an addition, removing them leaves a block
that passes as Ed25519 alone; `RAIL_ATTEST_REQUIRE_PQ=1` makes both verifiers refuse any block
without the second signature. Every release to date is Ed25519 only, which a signature-forging
quantum computer would break, and under that switch they are refused: they are records from
before the second signature existed. No ML-DSA witness key is published yet.
`verify_selftest.sh` builds a doubly signed attestation with throwaway keys and holds both
verifiers to it; the ML-DSA code itself is held to NIST and OpenSSL answers by
`tools/verify/mldsa_kat.rail` and `tools/verify/mldsa_sign_kat.rail`.

---

## What these checks prove, and what they don't

- **They prove provenance:** the binary matches the source, the tests the runner
  ran, the numbers the tree actually contains, the signatures the witnesses made.
- **They do *not* prove correctness.** A program (or the compiler) can compile,
  reproduce, and be signed, and still be wrong. Compilation means *accepted by
  the binary you run*, not *correct*.
- **Platform boundary:** "no C" means no C in the source-owned compiler and
  runtime, and no external assembler, linker, or signer anywhere: since
  2026-10-21 every `./rail_native file.rail` build takes the same in-process
  path as the seed. The macOS seed still links `libSystem` (the kernel interface).
- **One honest gap:** a Rail compiler verifying a Rail compiler is not an
  *independent* check: it does not defeat a trusting-trust attack. Closing that
  (diverse double-compilation or a non-Rail reference checker) is open work, not
  yet claimed. The defensible claim is **check me**, never *proof of truth*.
