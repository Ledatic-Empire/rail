# Getting Started with Rail

Rail is a self-hosting programming language that compiles to native ARM64 binaries. The compiler
is written in Rail itself and produces byte-identical output when compiling itself: a fixed
point. The measured size of the compiler and of the seed binary are rows of
[`STATUS.md`](STATUS.md), regenerated from the tree and compared in CI.

## Requirements

- Apple Silicon Mac (ARM64 macOS)

That is the whole list. Rail assembles, links and code-signs its own binaries in process: no
`as`, no `ld`, no `codesign`, no Xcode toolchain, no package manager, no runtime, no C.

## Install

```bash
git clone https://github.com/Ledatic-Empire/rail
cd rail
```

That is it. The seed binary `rail_native` is checked into the repo.

## Hello World

Create a file called `hello.rail`:

```rail
main =
  let _ = print "hello, world"
  0
```

Compile and run it:

```bash
./rail_native run hello.rail
```

Output:

```
hello, world
```

## How Compilation Works

Rail has two modes:

```bash
./rail_native hello.rail          # compile only -> /tmp/rail_out
./rail_native run hello.rail      # compile + execute
```

When you run `./rail_native hello.rail`, the compiler:

1. Reads `hello.rail` and tokenizes it
2. Parses tokens into a typed syntax tree
3. Infers types (Hindley-Milner; the types decide how values are represented) and checks that
   every `match` is exhaustive and every call passes the arguments its function declares
4. Generates ARM64 assembly
5. Assembles, links and ad-hoc code-signs it into a Mach-O binary, in process, in pure Rail
6. Writes the binary to `/tmp/rail_out` (or to the path given by `--out-prefix`)

With `run`, it then executes the binary. A `run` without `--out-prefix` builds in a directory of
its own under `/tmp` and removes it when the program exits, so runs at once never meet; two plain
compiles at once still share `/tmp/rail_out`, so give each its own `--out-prefix`.

A quoted import such as `import "stdlib/float_hex.rail"` is read from the current directory,
then from beside the compiler, so it works from any directory. A bare import such as
`import float_hex` looks for `float_hex.rail` in the current directory, then in `stdlib/` beside
the compiler and in the current directory, then in `~/.rail/packages/float_hex/`. An import
found nowhere is a compile error that says where it looked:

```
m.rail:1:22: error: cannot open import "nowhere.rail" (looked in the current directory and beside the compiler)
```

## A Slightly Bigger Program

```rail
double x = x * 2
factorial n = if n <= 1 then 1 else n * factorial (n - 1)

main =
  let _ = print "hello, rail"
  let _ = print (factorial 10)
  let _ = print (double 21)
  0
```

Output:

```
hello, rail
3628800
42
```

Key things to note:

- Functions are defined **before** `main`
- `main` must exist and must return an integer (the exit code)
- Side effects use `let _ = ...` to discard the result
- `print` outputs a value followed by a newline
- `show` converts a value to a string (not needed when printing ints directly)

## Running the Test Suite

```bash
./rail_native test
```

The suite runs inside the compiler binary and covers integers, strings, lists, tuples, ADTs,
closures, FFI, concurrency, the numerics contract and the crypto. The last line is
`N/N tests passed` and the exit status is 0 only when every case passed; the count is measured
by that line, never quoted here (`tests/README.md` explains how it is judged). It takes several
minutes on an M4 Pro.

## Self-Compilation

Rail compiles itself. To verify:

```bash
./rail_native self
cmp rail_native /tmp/rail_self          # silent: the committed seed is what its source builds
```

This compiles `tools/compile.rail` (the compiler source) into `/tmp/rail_self`, byte-identical
to `rail_native` itself. No setting is needed. `RAIL_ARENA_MB` (every compiled program reads
it, the compiler included) sets where the first collection happens, 1 GB by default; the arena
grows past it, so it is only a trade of memory for time, and the output is the same bytes at any
value. On an M4 Pro the self-compile takes about 20 s and about 10 GB of memory at its peak.

## Rebuilding from Source

If you modify the compiler (`tools/compile.rail`):

```bash
# Step 1: compile with the old binary
./rail_native self

# Step 2: install the new binary
cp /tmp/rail_self ./rail_native

# Step 3: compile with the new binary
./rail_native self

# Step 4: verify the fixed point (silent when identical)
cmp rail_native /tmp/rail_self

# Step 5: if not identical, repeat steps 2 to 4 until stable (two cycles land it)

# Step 6: run the tests
./rail_native test    # every case: N/N tests passed, exit 0

# Step 7: regenerate the status matrix, which names the seed's bytes and hash
./rail_native run tools/verify/gen_status.rail
```

`docs/COMPILER_TOUR.md` walks the compiler in file order; `docs/COMPILER_BOOTSTRAP.md` has the
cycle rules and the traps.

## Other Commands

```bash
./rail_native quick               # the 15-case smoke subset
./rail_native types hello.rail    # the type checker's report
./rail_native asm hello.rail      # the assembly, written out
./rail_native x86 hello.rail      # cross-compile to Linux x86_64 assembly (/tmp/rail_x86.s)
./rail_native linux hello.rail    # cross-compile to a Linux ARM64 ELF (/tmp/rail_linux)
./rail_native run tools/repl.rail # a REPL with persistent definitions
./rail_native get json            # install a stdlib package into ~/.rail/packages
./rail_native packages            # list installed packages
./rail_native version             # the sha256 of this compiler's binary
./rail_native pin main.rail       # pin this compiler and every file main.rail reads in ./rail.toml
```

`pin` writes two sections into `./rail.toml`: `[toolchain]`, the sha256 `version` prints, and
`[checksums]`, the sha256 of every file the program reads through an `import` or a `link` line,
transitively, keyed by the name as the source spells it; the rest of the file is kept. From then
on every compile in that directory refuses another compiler, or a file whose bytes changed or
that has no entry, before writing anything (`x86` reads no `link` file, so it checks the imports);
`self` is such a compile, and `test` and `quick`
refuse another compiler and refuse outright under `[checksums]` (the suite's programs import
files it does not list). Run `pin` again to move the pin on purpose. It
records what is there when it runs (the signed release records say which seed hash to trust),
one `[toolchain]` line names one platform's compiler, and it does not cover the x86 and Linux
runtime files beside the compiler or what a program reads at run time. Only
the current directory's `rail.toml` is read, and `get` and `pkg` still verify nothing when they
fetch: what they fetched is checked when a pinned project compiles it.

## Project Structure

```
rail/
  rail_native           # seed binary (ARM64; bytes and hash in docs/STATUS.md)
  tools/
    compile.rail        # the compiler (one file; line count in docs/STATUS.md)
    types.rail          # type inference
    ast.rail            # the typed syntax tree
    v5/                 # the assembler, the Mach-O and ELF linkers, the signer
    verify/             # the check-me kit: status matrix, tour gate, examples gate, numerics vs C
  runtime/arm64/        # the runtime and the collector, as assembly
  stdlib/               # the standard library (module count in docs/STATUS.md)
  examples/             # example programs, each with its expected output in examples/expected/
  docs/                 # documentation (you are here)
```

## Next Steps

- [Language Reference](language-reference.md): complete syntax guide
- [Builtins](builtins.md): every built-in function
- [Standard Library](stdlib.md): the stdlib modules
- [Examples](examples.md): annotated example programs
- [Numerics](NUMERICS.md): what a Rail program's numbers are, sentence by sentence, each with its test
- [Check Rail yourself](../VERIFY.md): every claim as a command
