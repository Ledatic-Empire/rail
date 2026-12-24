# Backends

One Rail compiler, three targets. All driven from the same `rail_native` binary.

| Backend | Verb | Output | Toolchain needed | Status (local-verified) |
|---|---|---|---|---|
| macOS ARM64 (Mach-O) | _(default)_ / `run` | `/tmp/rail_out`; a `run` builds in its own `/tmp` directory, removed after | none (Rail assembles, links and signs in process) | runs end-to-end |
| Linux ARM64 (ELF) | `linux` | `/tmp/rail_linux` | `aarch64-elf-as`, `aarch64-elf-ld` | needs cross-binutils |
| Linux x86_64 (ELF, source-only) | `x86` | `/tmp/rail_x86.s` | remote `gcc` (or Docker `linux/amd64`) | emits `.s`; executed only by CI (`numerics-x86`, the known-case corpus) |

---

## macOS ARM64 (Mach-O)

This is the primary target. No flags, no setup.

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

`rail_native` assembles, links and signs the binary in process: no `as`, `ld` or `codesign` runs. The runtime (allocator, GC, string ops, list ops) is ARM64 assembly emitted inline.

## Linux ARM64 (ELF)

```bash
./rail_native linux examples/hello.rail
```

If you have `aarch64-elf-as` and `aarch64-elf-ld` on `PATH` (look for `aarch64-elf-binutils` via Homebrew or your distro), this produces `/tmp/rail_linux`. `scp` it to a Pi Zero 2 W and run.

Without the cross-tools the build is refused and nothing is written:

```
Cross-compiling examples/hello.rail for Linux ARM64...
  as: /opt/homebrew/bin/aarch64-elf-as is not installed (aarch64-elf-binutils); nothing written
```

To install on macOS:

```bash
brew install aarch64-elf-binutils
```

**What differs from macOS** (measured 2026-11-19 on a Pi Zero 2 W; there is no libc, the
runtime's C calls are `tools/linux_libc.s`):

- `spawn_thread` is not built: the program prints
  `rail: spawn_thread is not supported on Linux ARM64` and exits 1. The mutex calls succeed.
- The heap is a fixed 1 GB reservation; `RAIL_ARENA_MB` does not resize it.
- `try`, errors, array bounds and the text of floats (`show_float`, `show_float_exact`,
  `show`) are the same as on macOS. Before 2026-11-19 an error inside `try` ended the program
  with status 1 and floats printed with six decimals.

**Conformance:** CI's `bounds-linux-arm64` job runs the bounds cases
(`tools/verify/linux_arm64_bounds.sh`) on an arm64 Linux runner. The rest is checked by hand:
`tools/test/linux_arm64_check.sh user@host` runs the programs in `tools/test/linux_arm64/` on macOS and on an aarch64 Linux host and
requires the same output and exit status (16,378 float strings among them).

## Linux x86_64 (source-only)

```bash
./rail_native x86 examples/hello.rail
```

```
Compiling examples/hello.rail → x86_64 (<n> chars)...
  Assembly: /tmp/rail_x86.s (<n> chars)
  No local x86_64 assembler. Install x86_64-elf-as / x86_64-elf-ld, or copy /tmp/rail_x86.s to a Linux x86_64 host and assemble there.
```

With `x86_64-elf-as` on `PATH` the assembly is also assembled locally (`as: OK`); a Mac has no x86_64 libc, so the link is reported as not done and the assembly stays the product.

Rail emits the GAS assembly directly; assemble on the target with `gcc -o prog /tmp/rail_x86.s`. The x86 runtime asm lives at `tools/x86_rt.s`.

**Conformance:** CI's `numerics-x86` job (Linux x86_64) builds and runs the known-case corpus, `python3 tools/fuzz/x86_known.py run` over `tools/fuzz/known/x86_cases.json`; that is the only place this backend executes. `rail_native x86` itself reports an undefined name and a failed assemble with exit 1 (2026-11-19). The Docker script that once reported 71/79 here was removed on 2026-11-19: it copied a stub file that had left the tree, so it could not run.

## Adding a backend

Look at `main`, at the end of `tools/compile.rail`: the `cmd` dispatch table. Each backend is roughly:

1. A new "emit" pass that walks the AST.
2. A driver function (`compile_x86`, `compile_linux`) that assembles and links: in process for macOS, through `shell` and binutils for the Linux targets.
3. A runtime or startup file under `tools/`.

The Cortex-M4 and RISC-V backends (about 600 lines together) were removed on 2026-10-19: no board or emulator here could test them. They are in tag `archive/tier1-precut-2026-10-19`.
