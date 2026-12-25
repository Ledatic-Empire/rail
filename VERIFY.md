# Check Rail yourself

Rail's claim is **"check me, don't trust me."** This page is the kit: every core
claim below is something *you* can verify on your own machine, with one command.
A pass is reproducible provenance, not a proof of correctness (see the last
section for exactly what each check does and does not establish).

**One command for all of it:**

```bash
tools/verify/check.sh          # full self-audit: the rebuild (about 20 s) and the full suite (several minutes)
tools/verify/check.sh --quick  # skips the rebuild, runs the 15-case quick suite
```

The rebuild is the heavy part: on an M4 Pro it takes about 20 seconds and about 10 GB of memory
at its peak.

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
you run is exactly what the source you read produces. Apple Silicon macOS; no environment
variable is needed.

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
./rail_native self && cmp rail_native /tmp/rail_self   # silent = identical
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
./rail_native run tools/verify/stdlib_alone.rail      # import each stdlib module alone; the last line is PASS
```

[`tools/verify/stdlib_alone.rail`](tools/verify/stdlib_alone.rail) compiles `import "stdlib/<m>.rail"`
with `main = 0` for every module. Since Rail #182 a name nothing defines is refused by the
compiler, so a module that leaned on names its importers happened to bring fails here by name;
18 of the 61 did until 2026-10-30, when each got the imports it uses. CI job `stdlib`.

## 3d. A second toolchain rebuilds the seed

```bash
bash tools/independence/ddc/ddc_gate.sh          # Python and clang build a compiler from the source; it must compile the source to the seed
python3 tools/independence/ddc/ddc_selftest.py   # the gate attacked: each attack must fail at its own check
```

Checks 1 and 3 are Rail checking Rail. This one is not.
[`tools/independence/ddc/`](tools/independence/ddc/README.md) is a second implementation of Rail,
a translator to C and a C runtime, written from the documents and never from the compiler. clang
builds it, the result compiles `tools/compile.rail`, and that compiler compiles it again. The
gate passes only when the last output is the committed seed, byte for byte (diverse
double-compiling). It needs `python3` and `clang`. CI runs it as the first step of job `test`.

## 3e. The machine code does what the source means

```bash
bash tools/independence/tv/gate.sh ./rail_native   # translation validation, with planted miscompiles that must be refused
```

[`tools/independence/arm64/`](tools/independence/arm64/README.md) is a model of the ARM64
instructions Rail emits, written from Arm's manual and held to clang, objdump and the CPU
(its gate's arguments are in its README).
[`tools/independence/tv/`](tools/independence/tv/README.md) runs each function's machine code
on that model and compares it with an independent reading of the function's source, by sampling
and by a symbolic proof. It covers functions over integers and booleans; its README says which
are proved, which are sampled only and which are out of reach. CI job `test`.

## 3f. A mistake is loud

```bash
printf 'half n = if n %% 2 == 0 then n / 2 else error "odd number"\nmain = let _ = print (show (half 7)) in 0\n' > /tmp/half.rail
./rail_native run /tmp/half.rail; echo "exit $?"
# rail: unhandled error: odd number
#   raised at /tmp/half.rail:1:40
# exit 1
```

An error nobody handles, a contract that does not hold ([`docs/CONTRACTS.md`](docs/CONTRACTS.md)),
recursion past the stack and an index past an array's end each stop the program with a message
and exit 1. `--trap-overflow` does the same for an integer that leaves 63 bits. An import cycle
and a name with two meanings are refused at compile time. The suite holds each of these; the
exceptions per back end are in [`docs/STATUS.md`](docs/STATUS.md), Known surprising behaviors.

## 4. Read the grammar

The language surface is a single EBNF file you can read end to end:

```bash
less grammar/rail.ebnf
```

## 5. The status numbers are recomputed live

```bash
./rail_native run tools/verify/gen_status.rail
facts() { grep -vE '^# Rail - verified status|^> Generated by|^\| Release \|' "$1"; }
diff <(git show HEAD:docs/STATUS.md | facts /dev/stdin) <(facts docs/STATUS.md) && echo "every fact matches"
```

[`docs/STATUS.md`](docs/STATUS.md) is a pure function of the source tree
(compiler LOC, stdlib count, seed hash/size, dependency boundary): no timestamp,
so after regeneration every line must match the committed copy except three. The
"Generated by" line is left out, and so are the title and the `| Release |` row, which
carry `git describe --tags`: the copy committed at a release tag was generated before
the tag existed, so it names the release before it. CI and `check.sh` section 4 leave
out the same three lines and fail on any other difference. `git restore docs/STATUS.md`
puts the committed copy back. Each row carries the command to
re-verify it. Regenerate and commit it whenever the compiler or the seed changes.

## 6. A release is attested against a public beacon

```bash
tools/attest/verify_selftest.sh        # positive control, a replacement artifact both verifiers must reject, and
                                       #   the Rail verifier refusing missing or malformed files with verify.sh's exits
tools/verify/check_selftest.sh         # the umbrella itself must fail on a crashed test run or an ok-then-crash verifier
git show v6.0.0:tools/compile.rail > /tmp/v600_compile.rail
./rail_native run tools/attest/verify.rail /tmp/v600_compile.rail \
    releases/v6.0.0/compile.rail.attestation.json tools/attest/keys/fleet0.pub.pem
# ok  artifact=compile.rail  pulse_id=9524640  pk_fp=cac5f21a70564aeb
```

Tagged releases are Ed25519-signed and anchored to a public entropy beacon; the
verifier is itself Rail (`tools/attest/verify.rail`), and `check.sh` runs it
against the newest `releases/v*/index.json`. The keys are in
[`tools/attest/keys/`](tools/attest/keys/README.md), with their fingerprints: the witness's
Ed25519 key `fleet0.pub.pem` and its ML-DSA-87 key `fleet0.mldsa.pub.pem`. The verifiers read
the committed copies first. The same Ed25519 key is served at
`https://ledatic.org/attest/fleet0.pub.pem`, so the copy in the tree can be compared with one the
site serves. A verifier passes only when it exits 0 AND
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
before the second signature existed. The witness's ML-DSA-87 public key is published
(`tools/attest/keys/fleet0.mldsa.pub.pem`); no release is signed with it yet.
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
- **Trusting trust:** a Rail compiler verifying a Rail compiler is not an
  *independent* check. Check 3d is the independent one: the seed is what its
  source means under a second implementation, so a hidden change would have to
  live in Python, clang or the C library as well. What that gate still trusts is
  listed in `tools/independence/ddc/README.md` (Trust). The defensible claim
  stays **check me**, never *proof of truth*.
