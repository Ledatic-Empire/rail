<h1 align="center">Rail</h1>

<p align="center">
  <em>A small functional language built to be checked, not trusted.</em>
</p>

<p align="center">
  <a href="#check-the-claims"><img src="https://img.shields.io/badge/tests-601%2F601-brightgreen" alt="tests 601/601"></a>
  <a href="#1-anyone-can-rebuild-it"><img src="https://img.shields.io/badge/self--compile-byte--identical-blue" alt="byte-identical self-compile"></a>
  <a href="#2-a-second-toolchain-agrees"><img src="https://img.shields.io/badge/second%20toolchain-same%20bytes-blue" alt="a second toolchain builds the same bytes"></a>
  <a href="#releases"><img src="https://img.shields.io/badge/release-v6.0.0-ff5500" alt="release v6.0.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-BSL%201.1-green" alt="BSL 1.1"></a>
</p>

**In plain terms.** Rail is a small functional programming language (strict, type-inferred, in
the family of ML and OCaml) built so that its claims can be checked instead of trusted. Its
compiler is written in Rail and rebuilds itself to the exact same file. A second implementation,
in Python and C, builds that same file too. On its main platform a program that goes wrong stops
with a message instead of carrying on with a bad answer. Each of those statements has a command below, and the
same commands run on GitHub's machines on every change.

It exists for work that someone else must be able to re-run and get the same bytes: signed
records, reproducible numbers, a compiler whose verdict anyone can re-run. Rail is a research language, not a
product. It runs this project's own site generators and its release signatures, and no outside
users are known. It runs on Apple Silicon Macs; Linux is a cross-compile target
([Honest limits](#honest-limits)).

<p align="center">
  <b><a href="#try-it">Try it</a></b> ·
  <b><a href="#what-rail-claims">What Rail claims</a></b> ·
  <b><a href="#check-the-claims">Check the claims</a></b> ·
  <b><a href="#the-language">The language</a></b> ·
  <b><a href="#honest-limits">Honest limits</a></b> ·
  <b><a href="CHANGELOG.md">Changelog</a></b>
</p>

---

## Try it

The compiler is one prebuilt binary committed in the repository (`rail_native`, called the seed
on this page). It needs no assembler, linker, C compiler or package manager. Claims 1 and 2 are
how you check that binary instead of trusting it.

```bash
git clone https://github.com/Ledatic-Empire/rail
cd rail
./rail_native run examples/hello.rail                  # prints: hello, rail (then 3628800 and 42)
./rail_native self && cmp rail_native /tmp/rail_self   # prints nothing: the rebuilt compiler is the same file
```

The last line is the whole idea in one command. `self` compiles the compiler's source
(`tools/compile.rail`) with the compiler you just cloned, and `cmp` compares the result with it
byte for byte. The compiler is one large program, and compiling it takes about 20 seconds and
10 GB of memory on a recent Mac. An ordinary program is another matter: `examples/hello.rail`
compiles in about a tenth of a second.

A Rail program looks like this:

```rail
type Expr = | Num x | Add Expr Expr | Mul Expr Expr

eval e = match e
  | Num x   -> x
  | Add a b -> eval a + eval b
  | Mul a b -> eval a * eval b

main = let _ = print (show (eval (Add (Num 3) (Mul (Num 4) (Num 5))))) in 0
-- 23
```

## What Rail claims

Five claims. Each one says what to run and what the result does not show.

### 1. Anyone can rebuild it

The compiler compiles itself, and the output is the committed binary. Compile once more with the
result and the output is identical again (the fixed point).

```
./rail_native self                 # the compiler's source becomes an ARM64 program
cmp rail_native /tmp/rail_self     # and it is the committed one
```

Rail assembles, links and signs every program in process, so there is no `as`, `ld`, `codesign`
or C compiler between the source and the binary. `otool -L rail_native` lists `libSystem` (the
kernel interface) and nothing else. Every CI run repeats the rebuild on a machine this project
does not own.

What it does not show: that the binary does what its source says. A compiler that rebuilds itself
could carry behaviour its source lacks and copy it forward every time. The first Rail compiler
was written in Rust and deleted once Rail compiled itself, and every seed since was built by the
one before it. That is why claim 2 exists.

### 2. A second toolchain agrees

A compiler checking itself is not an independent check. So the tree carries independent
checkers in Python and C. They were written from the language's documents without reading the
compiler's code; the compiler's source is only ever their input.

| Independent checker | What it checks | Run it |
|---|---|---|
| A Rail-to-C translator and C runtime | Python and clang build a compiler from the source; that compiler compiles the source; the result is the committed seed, byte for byte (diverse double-compiling) | `bash tools/independence/ddc/ddc_gate.sh` |
| An ARM64 model from Arm's manual | Every instruction word Rail emits means what clang, objdump and the CPU say it means | `tools/independence/arm64/gate.sh` |
| Translation validation | Function by function, the machine code does what the source means, by sampling and by a symbolic proof; planted miscompiles must be refused | `bash tools/independence/tv/gate.sh ./rail_native` |
| An interpreter outside Rail | Generated programs give the same answers natively and interpreted | `python3 tools/fuzz/semantic.py --seed 42 --cases 20` |
| A second writer of the binary format | A Python writer made from the format's document produces the same bytes as Rail's linker | `bash tools/independence/seed_format_gate.sh` |

The first row answers the oldest objection to a self-hosting compiler ("trusting trust"): a
hidden change in the seed would have to live in Python, clang or the C library as well. It also
means the seed can be rebuilt without running it: Python and clang get there from the source
alone.
Run over the suite, translation validation found one real miscompile, in a loop; the fix and
its tests are in the suite.

What it does not show: the checkers are this project's own work, so they are independent in
language and code, not in authorship. Translation validation covers functions over integers and
booleans, not the whole language, and the translator leaves some features out. They need
`python3` and `clang`. Each tool's README lists what
it covers ([`tools/independence/`](tools/independence/README.md),
[`docs/INDEPENDENCE.md`](docs/INDEPENDENCE.md)).

### 3. A mistake stops the program

A wrong answer that looks like a right one is the failure Rail is built against. These are real
programs and their real output. Each one exits with status 1, and most name the place.

```
$ cat half.rail
half n = if n % 2 == 0 then n / 2 else error "odd number"
main = let _ = print (show (half 7)) in 0

$ ./rail_native run half.rail
rail: unhandled error: odd number
  raised at half.rail:1:40
```

| The mistake | What you see |
|---|---|
| A type error (`1 + "two"`) | `ty.rail:2:24: error: in main: ... mixes int and str` (refused at compile time) |
| A broken promise (`safe_div a b requires b != 0 = a / b`) | `contract.rail:1: contract violated: requires b != 0 in safe_div` |
| Recursion too deep | `rail: stack overflow in count (recursion too deep)` |
| Reading past the end of an array | `rail: array index out of bounds` |
| Integer overflow, with `--trap-overflow` | `rail: integer overflow in main: the result of + does not fit in a 63-bit int` |
| Two files that import each other | `import cycle: a.rail imports b.rail imports a.rail` (refused at compile time) |
| A name two imports both define | `'helper' could be the one in l1.rail or the one in l2.rail` (refused at compile time) |

`requires` and `ensures` let a function state what it needs and what it promises; they are
checked while the program runs ([`docs/CONTRACTS.md`](docs/CONTRACTS.md)).

What it does not show: integers wrap silently unless you pass `--trap-overflow`, the bounds
message names no line, and contracts are checked at run time, not proved. The Linux x86-64 back end lacks the stack check and keeps
errors as values.

### 4. Its arithmetic is written down and tested

[`docs/NUMERICS.md`](docs/NUMERICS.md) says, sentence by sentence, what a Rail program's numbers
are, and each sentence names the test that holds it: 63-bit integers, division that truncates,
IEEE doubles whose `+. -. *. /.` and `fsqrt` are single machine instructions, sums evaluated in
the order written, and decimal literals converted by integer arithmetic so every platform gets
the same bits.

```rail
import "stdlib/float_hex.rail"
main =
  let _ = print (show_float_hex (0.1 +. 0.2))    -- 3fd3333333333334, on every platform
  let _ = print (show_float_hex (round32 0.1))   -- 3fb99999a0000000, the nearest 32-bit float
  0
```

CI computes the same seven results in C and in Rail, on an Apple chip and on an x86-64 Linux
machine, and compares all 64 bits of each
([`tools/verify/numerics_vs_c`](tools/verify/numerics_vs_c/)). The 32-bit builtins (`round32`,
`fma32`, `f32_bits`) let a Rail program compute exactly what single-precision code on a GPU
computes.

What it does not show: `sin`, `exp` and `log` come from the host's math library and are marked
not claimed.

### 5. A record made today can be checked later

- `./rail_native pin main.rail` records the compiler's sha256 and the sha256 of every file the
  program reads. From then on a compile in that directory refuses another compiler or a changed
  file.
- `./rail_native toolchain add|list|verify` keeps each pinned compiler by its hash, so the
  compiler a record names can still be found.
- Tagged releases are signed (Ed25519) and tied to a public entropy beacon, a feed of fresh
  random values published every few seconds, which dates the signature. The verifier is a Rail
  program. [`VERIFY.md`](VERIFY.md) section 6 walks one by hand.

What it does not show: a signature proves who made a record and that it has not changed. It says
nothing about whether the result in it is any good (see
[the most expensive thing we've learned](#the-most-expensive-thing-weve-learned)).

## Check the claims

Every row but the last runs in
[the CI workflow](.github/workflows/ci.yml) on GitHub's own macOS and Linux runners.
[`VERIFY.md`](VERIFY.md) is the same list for a stranger with one afternoon.

| Claim | Command | CI job |
|---|---|---|
| The committed seed is what its source builds, and the build is a fixed point | `./rail_native self && cmp rail_native /tmp/rail_self` | `test` |
| Python and clang rebuild the seed byte for byte | `bash tools/independence/ddc/ddc_gate.sh` | `test` |
| That gate fails when it is attacked | `python3 tools/independence/ddc/ddc_selftest.py` | `examples` |
| Rail's instruction words mean what the Arm manual says | `tools/independence/arm64/gate.sh` (arguments in its README) | `test` |
| Each function's code does what its source means | `bash tools/independence/tv/gate.sh ./rail_native` | `test` |
| The suite passes and the runner reports its own count | `./rail_native test` (601/601 tests passed, exit 0 only then) | `test` |
| The documents cite what exists and quote the suite's count | `./rail_native run tools/verify/tour_check.rail` | `test` |
| The status page's numbers are the tree's | `./rail_native run tools/verify/gen_status.rail && git diff docs/STATUS.md` | `test` |
| Rail's doubles are C's doubles, bit for bit, on arm64 and x86-64 | `bash tools/verify/numerics_vs_c/run_ci.sh arm64` | `numerics`, `numerics-x86` |
| Bounds checks hold on a Linux ARM64 machine | `bash tools/verify/linux_arm64_bounds.sh run /tmp/linux_bounds` (needs a Linux ARM64 machine) | `bounds-linux-arm64` |
| The collector survives stress | `python3 tools/fuzz/gc_stress.py` | `gc-stress` |
| An interpreter written outside Rail agrees with the native binary | `python3 tools/fuzz/semantic.py --seed 42 --cases 20` | `examples` |
| Known miscompiles stay fixed, open ones stay listed | `python3 tools/fuzz/known_cases.py` | `examples` |
| The runtime's source and the compiler's copy of it agree | `./rail_native run tools/gen_runtime.rail check` | `test` |
| The binary format is derivable from its document | `bash tools/independence/seed_format_gate.sh` | `test` |
| Every example compiles, runs and prints what it says | `./rail_native run tools/verify/examples_check.rail` | `examples` |
| Every stdlib module compiles when imported alone | `./rail_native run tools/verify/stdlib_alone.rail` | `stdlib` |
| A release is signed against a public entropy beacon | [`VERIFY.md`](VERIFY.md) section 6 | by hand |

The compiler's size, the seed's hash and the module counts are in
[`docs/STATUS.md`](docs/STATUS.md), which is generated from the tree and compared in CI.

## The language

Rail is a strict functional language with Hindley-Milner type inference: polymorphic functions,
pattern matching, algebraic data types, closures, pipes, tuples, lists and arrays. It is not
pure: `print` and `write_file` are ordinary calls. A self call in tail position is a loop. Type
errors are compile errors.

```rail
gt3 x = x > 3

clamp x lo hi
  requires lo <= hi
  ensures result >= lo && result <= hi
  = if x < lo then lo else if x > hi then hi else x

main =
  let _ = print (show (fold (\a b -> a + b) 0 (range 101)))  -- 5050
  let _ = print (show (length (filter gt3 [1,2,3,4,5,6])))   -- 3
  let _ = print (show (clamp 12 0 10))                       -- 10
  let _ = write_file "/tmp/out.txt" "hello"
  let _ = print (read_file "/tmp/out.txt")                   -- hello
  0
```

```bash
./rail_native <file.rail>          # compile to /tmp/rail_out
./rail_native run <file.rail>      # compile and run
./rail_native test                 # the suite; the last line is 601/601 tests passed
./rail_native types <file.rail>    # every function's type, and the type errors
./rail_native fmt <files>          # the canonical form
./rail_native linux <file.rail>    # cross-compile to a Linux ARM64 program
./rail_native x86 <file.rail>      # cross-compile to Linux x86-64 assembly
./rail_native run tools/repl.rail  # a REPL
./rail_native --help               # every command
```

- **Each file is a module.** A name means one definition or the build stops and names every
  candidate. A name starting with `_` is private to its file, and `import "lib.rail" as M`
  qualifies an import.
- **Errors are values only when you ask.** `try` catches an `error`; one nobody catches stops the
  program.
- **Threads, fibers and channels** on macOS. C functions through `foreign`, assembly files
  through `link`.
- **Integers are 63 bits** because one bit tags a value as a number for the collector.

[`docs/getting-started.md`](docs/getting-started.md) walks the first program.
[`docs/language-reference.md`](docs/language-reference.md), [`docs/builtins.md`](docs/builtins.md)
and [`docs/stdlib.md`](docs/stdlib.md) are the surface, [`grammar/rail.ebnf`](grammar/rail.ebnf)
is the grammar in one file, and [`examples/`](examples/) has eighteen programs, each with its
expected output committed beside it and checked in CI.

## What is built on it

**HTTPS in Rail.** The standard library has a TLS 1.3 client written in Rail: x25519 key
exchange, ECDSA and RSA certificate checks against the macOS trust store, ChaCha20-Poly1305
records. No OpenSSL and no curl. The suite holds SHA-256, HMAC-SHA-256, HKDF, ChaCha20,
Poly1305 and their AEAD, X25519, Ed25519, ECDSA P-256 and the RFC 8448 TLS 1.3 handshake trace to
RFC and NIST test vectors; the RSA, P-384 and P-521 code has no test in the suite
([`SECURITY.md`](SECURITY.md) lists each primitive). It is not constant-time.
[`examples/life_beacon.rail`](examples/life_beacon.rail) shows the stack in one page: it fetches
a value over TLS 1.3 by the `_unsafe_noverify` path, which does not check the server's
certificate chain, parses JSON, and folds a Game of Life into a SHA-256 chain that replays to
the same hash.

**Bit-exact training across GPU vendors.** With the 32-bit builtins of claim 4, a Rail program
computed the first training step of a 138-million-parameter model to the same bytes as Apple and
NVIDIA GPUs, and signed a ledger both vendors' runs reproduce. That work lives in a private lab
repository and cannot be checked from this one. It is context, not one of the five claims.

**The compiler as a judge.** Because the compiler's verdict is reproducible, it can score
generated programs without anyone trusting the scorer. The model-training work that used it
lives in the private lab repository and is not one of the five claims.

## How it works

| Part | Written in | Detail |
|---|---|---|
| **Lexer and parser** | Rail | Recursive descent to a typed syntax tree |
| **Type checker** | Rail | Hindley-Milner inference (`tools/types.rail`); types decide how a value is stored |
| **Code generator** | Rail | Walks the tree and emits ARM64 machine code, or x86-64 assembly text for the Linux cross target |
| **Assembler, linker, signer** | Rail | `tools/v5/`: an AArch64 encoder, Mach-O and ELF writers, an ad-hoc code signature; the format is documented in [`docs/SEED_FORMAT.md`](docs/SEED_FORMAT.md) |
| **Runtime and collector** | ARM64 assembly | `runtime/arm64/*.s`: a growing arena with a free list, and a conservative mark-sweep collector. `RAIL_GC_STRESS=N` collects every Nth allocation |
| **Values** | | Integers `(v << 1) \| 1`; heap objects by pointer; floats raw in registers, boxed when stored in a list, tuple or data type |

No part of the compiler or the runtime is written in C. A compiled program still calls the
system library (`libSystem`) for the kernel and for `sin`, `exp` and `log`. The non-Rail files
that remain at the edges are listed one by one in [`SHIMS.md`](SHIMS.md). [`docs/COMPILER_TOUR.md`](docs/COMPILER_TOUR.md)
walks the compiler section by section in file order, and a CI check fails if it names a symbol
that no longer exists. [`STRUCTURE.md`](STRUCTURE.md) says what every directory is for.

## Honest limits

Things Rail does not do, so you do not meet them as surprises:

- **One platform is first class.** Apple Silicon macOS. Linux ARM64 is cross-compiled, has no
  threads and a fixed 1 GB heap. Linux x86-64 is measured, not supported: the suite does not run
  on it, only the numerics probe and the known-case corpus do.
- **Checked, not proved.** Rail has type inference and no soundness proof. Contracts are checked
  at run time. Translation validation covers part of the language. Compiling proves a program is
  accepted by the binary you ran, nothing more.
- **The collector is conservative:** it treats anything on the stack that looks like a pointer as
  one.
- **The self-compile is heavy:** about 10 GB of memory at its peak. Ordinary programs do not
  come near it.
- **TLS is narrow.** One cipher suite (`TLS_CHACHA20_POLY1305_SHA256`), one key-exchange group
  (`x25519`), no session resumption, no client certificates. Modern servers work; old ones may
  not. A connection costs seconds, which suits one-off calls and not a proxy.
- **No constant-time or side-channel guarantees** anywhere in the crypto. This is not OpenSSL.
- **Modules are young.** There is no `export` list, and types and constructors still share one
  space across a program ([`docs/language-reference.md`](docs/language-reference.md), Import
  System).
- **Nobody standardises it,** and no outside users are known.

### The most expensive thing we've learned

In July 2026 a self-improvement loop ran for about a week: a local model proposed changes, a
deterministic executor applied them, every generation was scored on a held-out reward and signed
into a tamper-evident chain. It reported a clean climb across about eleven signed generations.
Every step was reproducible and cryptographically attested.

It was noise. Re-scoring the identical lineage on a held-out sample five times wider flattened
the entire curve: the "improved" frontier scored exactly what the base it started from scored,
672/1920 against 672/1920.

The apparatus was sound and the conclusion was worthless, because the held-out reward was itself
a tiny sample. A deterministic optimizer maximizing a small reward will fit that sample: reward
hacking one layer beneath the defense built against reward hacking.

**The lesson, which governs this repo: attestation of a computation is not validation of its
metric.** A signed chain proves the numbers were produced the way we said. Whether the numbers
mean anything is a separate question, and the signature is silent on it. Any reported gain here
is re-measured on a disjoint, much wider sample before it is believed, especially a gain that
flatters us.

It stays in the README rather than a postmortem folder because a project whose premise is "check
me, don't trust me" has no business hiding the time it fooled itself.

## Releases

**v6.0.0 (2026-12-24): a type gate, loud failures, one meaning per name, and a second toolchain
that agrees.** v6 refuses what v5.6.0 let through, which is why it is a major version: the
[changelog](CHANGELOG.md) lists every breaking change with what to do about it. It carries the
independent checkers of claim 2, the loud failures and contracts of claim 3, the toolchain store
of claim 5, and modules in which a name means one thing.

| Version | Date | Headline |
|---|---|---|
| **v6.0.0** | 2026-12-24 | A type gate; loud failures; one meaning per name; a second toolchain that agrees |
| **v5.6.0** | 2026-10-29 | The numerics contract; the runtime as source files; every claim checked in CI |
| **v5.5.0** | 2026-10-19 | The compiler type-checks; the collector under stress |
| **v5.4.0** | 2026-09-22 | Hardening: seven miscompiles fixed with minimal programs; the known-miscompile corpus runs as a suite; the beacon replays from one integer |
| **v5.3.0** | 2026-07-08 | The first independent checker; self-compile 61 s to 19 s; `VERIFY.md` and `docs/STATUS.md` |
| **v5.2.0** | 2026-06-19 | Rail stands alone: assembles, links and code-signs its own Mach-O; bit-reproducible self-compile |
| **v5.1.0** | 2026-05-15 | Rail emitted its own GPU kernels (removed 2026-10-21) |
| **v5.0.0** | 2026-05-14 | Self-hosted toolchain: aarch64 Linux ELF with no `as` or `ld` |
| **v4.0.0** | 2026-05-13 | A JIT, two back ends in agreement, records signed by more than one witness |
| **v3.0.0** | 2026-04-18 | Rail speaks TLS: pure-Rail HTTPS, chain validation to the macOS trust store |
| **v2.0.0** | 2026-04-06 | Native floats, effect handlers, the collector in assembly |
| **v1.0** | 2026-03-17 | Self-hosting. Rust deleted. |

Full notes for every version: [CHANGELOG.md](CHANGELOG.md). Tagged releases are Ed25519-signed
against a public entropy beacon ([`docs/RELEASES.md`](docs/RELEASES.md), [`VERIFY.md`](VERIFY.md)).

### What moved out

This repository is the language: the compiler, the standard library, the suite, the checkers and
the back ends. The machine-learning experiments live in a private lab repository. The entropy
beacon is the public [`rail-plasma`](https://github.com/Ledatic-Empire/rail-plasma). The GPU
code generator and the WebAssembly and microcontroller back ends were removed in October 2026;
their trees are tagged, and the changelog records each move.

## License

[Business Source License 1.1](LICENSE). You may use Rail in production, including commercially;
the one carve-out is offering it to third parties on a hosted or embedded basis that competes
with the Licensor's products. It converts to MIT on 2030-03-14.

BSL rather than a permissive license from day one for a narrow reason: Rail is one person's
research surface, and the only outcome worth guarding against is someone reselling it as a hosted
service before it has established itself. Everything else, including commercial use inside your
own product, is already granted. The MIT conversion date is fixed and unconditional.

## Notes

> GitHub's language bar shows this repo as Haskell because `.gitattributes` maps `.rail` to
> Haskell until `github-linguist` knows Rail. This is a Rail codebase.
