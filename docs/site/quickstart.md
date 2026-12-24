# Quickstart: from `git clone` to a verified release

Eight numbered steps. Each one is a real command with its real captured output (paths, sizes and addresses that change from build to build are shown as `<...>`). If any step does not behave like this on your machine, that's a bug.

This guide assumes Apple Silicon macOS (the primary target). For other hosts, see [backends.md](backends.md).

---

## 1. Clone

```bash
git clone https://github.com/Ledatic-Empire/rail
cd rail
```

You should now have a `rail_native` binary at the repo root: an ARM64 Mach-O checked into the repo (its size and sha256 are in [docs/STATUS.md](https://github.com/Ledatic-Empire/rail/blob/master/docs/STATUS.md)). That's the seed compiler. There is no `./configure`, no `make`, no `cargo build`.

```bash
file rail_native
```

```
rail_native: Mach-O 64-bit executable arm64
```

## 2. Run hello, world

```bash
./rail_native run examples/hello.rail
```

```
Compiling examples/hello.rail (<n> chars)...
wrote /tmp/rail_hello_<random>/hello (<size> bytes); imports=<n> rebases=<n> main@<address>
  link: OK
hello, rail
3628800
42
```

`run` compiles into a directory of its own under `/tmp` (named for the program), executes the binary there and removes the directory when the program exits. The `wrote` line and the `link: OK` line are the compiler's own assembler, linker and signer writing the binary; the three lines below are the program output (`"hello, rail"`, `factorial 10`, `double 21`).

## 3. Inspect the program

```bash
cat examples/hello.rail
```

```rail
-- hello.rail — first Rail program (compiles natively)

double x = x * 2
factorial n = if n <= 1 then 1 else n * factorial (n - 1)

main =
  let _ = print "hello, rail"
  let _ = print (factorial 10)
  let _ = print (double 21)
  0
```

Ten lines including the comment. Functions are `name args = body`. `main` is the entry point; its return value is the process exit code.

## 4. Run the test suite

```bash
./rail_native test
```

```
... (long test log) ...
597/597 tests passed
```

The test suite covers parser, codegen, type inference, the runtime allocator, and the standard library. Every test should pass. Two suites at once share no file, so a short count is a failure: read the `FAIL` lines.

## 5. Self-compile

```bash
./rail_native self
```

The compiler compiles itself to `/tmp/rail_self` (`--out-prefix P` before `self` writes P instead). No setting is needed. After an edit to the compiler the first cycle may differ: the seed's shipped runtime asm doesn't always match what its own source emits. Install gen1 and re-run to confirm convergence at gen2:

```bash
cp /tmp/rail_self ./rail_native
./rail_native self
cmp rail_native /tmp/rail_self && echo "byte-identical"
```

```
byte-identical
```

This is the fixed-point property: the compiler's output is its own input. The bootstrap is a 2-cycle limit cycle: gen2 == gen3 == gen4 byte-identically. If `cmp` still differs after 3 cycles, codegen is non-deterministic and wants investigation. See `docs/archive/notes/bootstrap_convergence_audit_2026-05-13.md`.

## 6. Compile a real example

```bash
./rail_native run examples/quicksort.rail
```

```
Compiling examples/quicksort.rail (1089 chars)...
wrote /tmp/rail_quicksort_<random>/quicksort (<size> bytes); imports=<n> rebases=<n> main@<address>
  link: OK
Input:
3 6 1 8 2 9 4 7 5
Sorted:
1 2 3 4 5 6 7 8 9

Larger list:
2 5 11 17 28 33 42 50 64 79 88 93
```

The source is 36 lines including comments. Cross-reference with [examples/quicksort.md](examples/quicksort.md) for the explanation.

## 7. Regenerate the stdlib reference

```bash
./rail_native run tools/docs/gen_stdlib_ref.rail
```

```
files processed: <n>
wrote: docs/site/stdlib.md (<size> bytes)
```

`<n>` is the number of `stdlib/*.rail` modules (the count is in [docs/STATUS.md](https://github.com/Ledatic-Empire/rail/blob/master/docs/STATUS.md)). The reference at [stdlib.md](stdlib.md) is auto-generated from the actual stdlib source. The walker is a short Rail program that reads each `stdlib/*.rail`, extracts top-level function signatures with their leading comments, and emits markdown. Read it: `tools/docs/gen_stdlib_ref.rail`.

## 8. Verify a signed release

Rail's tagged releases are signed against the Ledatic entropy beacon. Check one with the site's verifier. It needs OpenSSL 3; stock macOS LibreSSL exits 1 without a message.

```bash
curl -sfO https://ledatic.org/attest/verify.sh
curl -sfO https://ledatic.org/releases/v5.4.0/rail_native
curl -sfO https://ledatic.org/releases/v5.4.0/rail_native.attestation.json
bash verify.sh rail_native rail_native.attestation.json
```

```
ok  artifact=rail_native  pulse_id=7309035  pk_fp=cac5f21a70564aeb
```

The downloaded binary is the one committed at the tag: `git show v5.4.0:rail_native | shasum -a 256` gives the same digest.

---

You now have a working Rail toolchain on local hardware. Next steps:

- Skim [examples/](examples/): 14 runnable programs with explanations.
- Skim [stdlib.md](stdlib.md), generated from the source of every stdlib module.
- Read [backends.md](backends.md) if you want to target Linux ARM64 or x86_64.
