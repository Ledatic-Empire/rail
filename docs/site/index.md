# Rail

Rail is a self-hosted ARM64 language with three backends (macOS ARM64, Linux ARM64, Linux x86_64) and a verifiable provenance layer. The compiler is written in Rail (`tools/compile.rail`; its line count, the seed's size and hash and the stdlib's module count are in [docs/STATUS.md](https://github.com/Ledatic-Empire/rail/blob/master/docs/STATUS.md), recomputed from the tree) and compiles itself byte-identically at gen2; the runtime is ARM64 assembly source files under `runtime/arm64/`. The compiler binary links only libSystem. Programs it builds may link system libraries such as SQLite when they use them; `SHIMS.md` lists every file in the build and runtime that is not Rail.

## Quickstart

```bash
git clone https://github.com/Ledatic-Empire/rail
cd rail
./rail_native run examples/hello.rail
```

Expected output:

```
Compiling examples/hello.rail (<n> chars)...
wrote /tmp/rail_hello_<random>/hello (<size> bytes); imports=<n> rebases=<n> main@<address>
  link: OK
hello, rail
3628800
42
```

The seed binary (`rail_native`, ARM64; its size is in docs/STATUS.md) is checked into the repo and self-compiles to a byte-identical fixed point at gen2 (the first cycle may differ; gen2 == gen3 always). No build step before "hello, world".

For Apple Silicon you're done. Other targets need cross-toolchains; see [backends.md](backends.md).

## What's here

- **[quickstart.md](quickstart.md)**: eight steps from `git clone` to a verified release. Real commands, real outputs.
- **[stdlib.md](stdlib.md)**: auto-generated reference for every top-level function in `stdlib/*.rail`. Regenerate with `./rail_native run tools/docs/gen_stdlib_ref.rail`.
- **[backends.md](backends.md)**: one-page-per-backend with the literal command line you'd type.
- **[examples/](examples/)**: 14 runnable programs with source, command, and real captured output. Start with [hello](examples/hello.md), [pattern_matching](examples/pattern_matching.md), [calculator](examples/calculator.md).

## Language at a glance

```rail
-- Comments start with --
add a b = a + b
factorial n = if n <= 1 then 1 else n * factorial (n - 1)

type Option = | Some x | None
unwrap opt d = match opt
  | Some x -> x
  | None -> d

main =
  let _ = print (show (factorial 10))      -- 3628800
  let _ = print (show (unwrap (Some 42) 0)) -- 42
  0
```

Functions are `name args = body`. `main` is the entry point and returns an int. ADTs use `type T = | Ctor args | ...`. Pattern matching uses `match` (no `with`). Tail calls are compiled to loops with no stack growth.

## Three backends, one compiler

```bash
./rail_native run file.rail        # macOS ARM64 (native execute)
./rail_native linux file.rail      # Linux ARM64 (cross)
./rail_native x86 file.rail        # Linux x86_64 (cross, emits .s)
```

The same source compiles to all of them. See [backends.md](backends.md) for toolchain requirements.

## Why it exists

The aim is in the project's [README](https://github.com/Ledatic-Empire/rail/blob/master/README.md): a language built to be checked, not trusted. The HTTPS client, the compiler itself, the documentation generator you're reading: all are compiled by the same binary you cloned. If it compiles, it runs.

The closer-term motivation for *this* documentation: open-source LLMs are bad at Rail because there's no Rail corpus to read. These pages, together with the auto-generated stdlib reference, are the substrate fix.
