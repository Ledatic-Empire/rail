# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Output Discipline

- Keep responses concise to avoid hitting the 500 output token limit; chunk long outputs across multiple turns.
- Avoid verbose explanations and large code dumps in chat: prefer bullet points and structured reports.
- When delivering reports/handoffs, or pasting prompt content/artifacts, write to a file rather than dumping inline.

## Environment

Sessions run on the Mac Mini (the Studio was sold 2026-10-13). Parallel session prompts labeled for other lanes should be declined unless explicitly retargeted.

## Project Conventions

- This is a Rail-on-Rail project: write tooling and helpers in pure Rail, not Python or other languages, unless explicitly asked.

## Verification Discipline

Before declaring a hypothesis confirmed, run the falsification test (e.g., for fp16/precision claims, compare bit-identical loss across runs; for parse-pass criteria, include adversarial garbage-continuation cases). Read runtime/asm before guessing at allocator or memory-pressure causes.

## Hypothesis Discipline

- Before spending >30 min on a perf/regression hypothesis, write it down and define the falsification test.
- Read the actual runtime artifact (asm, logs, sentinel files) before theorizing about exotic causes.
- When a benchmark or measurement looks like a breakthrough, suspect a measurement bug first.

## Session Resumption

- At session start, check for a handoff doc (HANDOFF.md, NEXT_SESSION.md, or recent commit messages) before exploring.
- Verify branch state with `git log --oneline -10` and `git status` before claiming what's merged: don't trust stale memory.

## Rail Compiler

Self-hosting programming language. Compiler written in Rail, compiles itself to ARM64, x86_64, and Linux ARM64.

- **Compiler source**: `tools/compile.rail` (its line count is in `docs/STATUS.md`, which CI regenerates and compares; no count is written here, where two had gone stale by 2026-11-18; walked in file order by `docs/COMPILER_TOUR.md`, gated by `tools/verify/tour_check.rail`), `tools/types.rail` (type inference, ~1,400) and `tools/ast.rail` (the typed syntax tree)
- **Seed binary**: `rail_native` (ARM64; bytes and hash in `docs/STATUS.md`): checked into repo, self-compile produces byte-identical output (fixed point); regenerate `docs/STATUS.md` in the same commit as any seed change
- **Native floats**: unboxed IEEE 754 doubles in ARM64 d-registers wherever the compiler has proved float; boxed (tag 6) only when stored into a tuple, list or ADT field or passed generically, and read back through `_rail_fval` (docs/NUMERICS.md, 2026-09-11). Float arrays, foreign float calls (`sin`/`cos`/`tanh`/`sqrt`), auto int→float promotion.
- **REPL**: `./rail_native run tools/repl.rail`: interactive, persistent definitions
- **Error messages**: `file:line:col: error: message`: parse errors halt cleanly instead of segfaulting.
- **Runtime**: Zero C dependencies. ARM64 assembly in `runtime/arm64/*.s` (the GC included); `tools/gen_runtime.rail` regenerates `tools/runtime_arm64.rail`, which the compiler imports and embeds (and `tools/decimal64_src.rail`, the text of `tools/decimal64.rail` the compiler compiles into any program that calls `parse_float`). Edit the `.s`, regenerate, bootstrap twice (`runtime/arm64/README.md`).
- **GC**: Conservative mark-sweep garbage collector in ARM64 assembly. Scans stack frames, marks reachable tagged objects (at block starts only, from a map of the block headers walked on from one collection to the next, the walk lowered to the mark by `arena_reset`, and a walk that does not end at the heap pointer stops the program, since 2026-12-11; a block that is not an object begins with a word that is not a tag), sweeps into free list. Triggered when the arena's bump allocation fails; `RAIL_GC_STRESS=N` forces one every Nth allocation.
- **Allocator**: bump arena inside a 64 GB address reservation that grows in place (`RAIL_ARENA_MB` is where the first collection happens, default 1 GB) + GC free list; no malloc spill on macOS. 256MB thread stack. `arena_mark`/`arena_reset` still work.
- **Effect handlers**: `try body handler`: setjmp/longjmp non-local error recovery. Deep unwinding, nested handlers.
- **Type checker**: a gate since 2026-12-05 (`type_gate` in `tools/compile.rail`, `hm_type_errors` in `tools/types.rail`, rules in `docs/TYPES.md`). A clash between two concrete types is a compile error at `file:line:col`, on ARM64, Linux and x86-64 alike. Dynamic typing is spelled `dyn x`; an int is accepted where a float is expected; declared types are parametric (`| Some v` is `Opt a`; a field that holds its own type names it, `| Node Tree v Tree`); a foreign call refuses a list, tuple, closure or constructed value. `./rail_native types file.rail` prints every function's type and the same errors.
- **Package manager**: `import math` (bare imports), `rail get github.com/...`, `rail pkg` reads `rail.toml`. **The pin** (2026-12-11, t430 to t444): `./rail_native pin main.rail` writes this compiler's sha256 (`[toolchain]`, what `./rail_native version` prints, the file the kernel runs and not argv[0]) and the sha256 of every file the program reads through `import` and `link` lines, transitively (`[checksums]`), into `./rail.toml`; from then on every compile in that directory (compile, `run`, `asm`, `linux`, `deploy`, `self`) refuses another compiler or a file that changed or has no entry, and writes nothing; `x86`, which reads the imports and no `link` file, refuses another compiler or an imported file that changed or has no entry; `test` and `quick` refuse another compiler, and refuse outright under `[checksums]`. A table header is read as TOML spells it (spaces, quotes, a comment after it). Run `pin` again to move it on purpose. It records what is there (trust on first pin), names one platform's compiler, does not cover the cross targets' files beside the compiler, `#generate` output or run-time inputs, and reads only the current directory's rail.toml; `get` and `pkg` still verify nothing when they fetch.
- **Tests**: `./rail_native test`: 482/482 on `usability/f-module-names` (2026-12-13, t491 to t499: a file is a module for its function names: the program's own definition first, above or below the import, two imports each with a helper of one name (called, passed as a value, in a lambda), a use two imports could mean or one that imports neither refused at its line and column, one text that means two functions, one file under two spellings, an import's own `main` and a function named like another file's foreign one, a local that shadows such a name in every binding form, the names generated code depends on refused, every message in the source spelling; t270, t470, t471 and t473 changed with them; 2026-12-11, t460 to t490: traps become compiler messages, each refusal with a control that must stay quiet: a `split` literal delimiter that is not one byte, more arguments than ARM64 carries, a call to a local named like a builtin, a constructor or a declared foreign function, a name or type defined twice with different bodies, a label defined twice (one linked file under two spellings is one file), `to_int` on a string naming `parse_int`, a parse error inside an import's body at its own line, `poll_nodes` reading its node list; after the move onto the pin, the collector and the compiler's own names, a call through an expression and a lambda in its head past 15 refused again, a duplicate label of a function the compiler makes up not said to be the program's, one file linked under two spellings pinned under each, the error cases' outputs in the suite's own directory; t270 and t305 changed with them; 2026-12-11, t447 to t459: `fmt` writes the canonical form, names what it changed and changes nothing the second time, the file before and after compile to the same bytes, `--check` writes nothing, a change of meaning is refused and the file left untouched, a missing file or an option it does not read is refused; a tab is one column, a CRLF source is its LF twin, one blank line before a `(` line means what three do; deleting blank lines renames no binder onto a parameter (its N read by the parser), a symbolic link's target is formatted and the link kept, a second hard link (with a way that keeps the links), a NUL byte, a file this user cannot write (an ACL that forbids it included) and one beside which mktemp makes no file (with its message) are refused with the file untouched, the owner, group, mode, ACL and extended attributes are kept, and a file whose group a copy cannot have is refused; t445 and t446: no name the compiler makes up (each has a `.`) is met by a program's own: the match binder, markers, lambda labels, the map-fusion parameter, the `#grad` and `auth` helpers, the undefined-name marker, and a file named like the value an import found nowhere had (`_NOT_FOUND`) imports; t444 and cases added to t419, t431 and t435: `linux` refuses an import found nowhere and a parse error as a compile does, a path given to `--out-prefix` that begins with `--out-prefix` is refused, `pin` keeps a comment that comes before the next table, a link file with no entry is said to be linked; t439 to t443: `pin` refuses a rail.toml it cannot read, `self`, `test` and `quick` go through the pin, a table header in any TOML spelling is read and a comment opens none, the identity is the running binary and not argv[0], `self` refuses an import found nowhere, a parse error and an undefined name and writes nothing; t430 to t438: `version` is the binary's sha256, `pin` writes rail.toml and a pinned compile refuses another compiler and a changed, unpinned or relinked file, `pkg` takes nothing from the pin's sections; t423 to t429: a word pointing inside a live object, from a list, a frame or the stale tail of a reused block, no longer marks it, the record of block starts is kept true after `arena_reset`, a walk of the headers that stops short of the heap pointer is fatal, and a fiber's stack bumped after `arena_reset` is not swept; t417 to t422: a compiler reached through a symbolic link finds its stdlib beside the target and follows the link only after a miss, `--out-prefix=P` and a word after a one-file command's source are refused, `self` stops cleanly on a refused source, `run` of a program with no main is refused; t402 to t416: an unknown option, a misplaced or empty `--out-prefix` and a source that cannot be read are refused with the fix named, an import found nowhere is one error (an `as M` after it included) and `rail types` says it, the compiler started through PATH finds its stdlib and runtime files beside itself and a missing x86 runtime is an error, `self` started elsewhere compiles the tree beside the compiler whole, `run --out-prefix P` runs any P (one that starts with `-` included), and `test` outside the repository root says so; t205, the 2000 MB refusal of a bare `self`, is gone; t386 to t401: a `run` without `--out-prefix` is private to the invocation and leaves nothing even when rail_native is killed, every command honors `--out-prefix`, a failed write fails the build and a directory is not an output, a refused program leaves nothing in `/tmp`, the suite's files and those of every file it reaches are its own; 2026-12-06, t370 to t382: parametric declared types, a foreign call refusing what C cannot take, handles as `ptr`, JSON as a declared type; 2026-12-05, t340 to t369: the type gate, one refused program per rule with its line and column pinned, the promotions and `dyn` it accepts, the x86 driver, an import's own file, three float arguments converted whole; with the gate switched off 29 of them fail; before that 323 on 2026-11-24, t336 to t339: `<=.` and `>=.`, the dotted-op type, fabs refused, an import's own file named in a decl-level error, and t281 from the lowbit branch: the vector forms, `docs/handoff/2026-11-24.md`; 2026-11-19, t306 to t335: the worklist's stragglers, `docs/handoff/2026-11-19.md`; 2026-11-18, t283 to t305: the worklist's fixes, one test per repro, `docs/handoff/2026-11-18.md`; before that, 2026-11-04, t277: a one-operand branch keeps its label when a comment follows, and an undefined local label is refused; t276: the scalar forms a bf16 scale and the blk8 rounding need, each held to clang; t273: write_file names the path on stderr and returns 1 when its fopen fails; t272: a call to a name nothing defines is refused by name at link instead of dying at load; t271: a frame past 4,095 bytes is entered in legal steps and the assembler refuses an immediate it cannot hold; t270: a program that redefines an imported name is warned; t269: a missing quoted import is refused and a quoted import resolves beside the compiler; t267: a user-declared foreign float fn's raw result, t268: the binary32 builtins; before them 250 after Tier 3 step 9, a test per sentence of docs/NUMERICS.md). Two suites at once share no file (t397), so a short count is a failure, not a collision.
- **Output paths** (2026-12-11): a path the caller did not name is private to the invocation (each intermediate, and the binary of a `run` without `--out-prefix`, in one `mktemp -d` directory under `/tmp`, removed when the invocation ends); a path the caller named is written whole or not at all, and a failed write fails the build (an assembly text is written in place to a device, or to a file whose directory takes no new file, as before). Every command honors `--out-prefix P`, given before the command (anywhere else it is refused since 2026-12-11). Without it each product keeps its name, still shared by every caller that passes none: `/tmp/rail_out` (compile), `/tmp/rail_self` and `.s` (`self`), `/tmp/rail_x86.s` (`x86`), `/tmp/rail_linux` (`linux`), `/tmp/rail_out.s` (`asm`). The private binary of a `run` is gone when the run returns, crash or not: to debug a crash, run with `--out-prefix P`, which keeps it.
- **Performance**: Tail-recursive loops match C -O2 (5 instructions/iteration). Self-loop optimization, untagged register params, bottom-test with `subs`.
- **Targets**: macOS ARM64 (native), Linux ARM64 (Pi Zero), Linux x86_64 (cross-compile)

### Key Commands

```bash
./rail_native test                    # run the suite (482/482)
./rail_native self                    # self-compile: the compiler compiles tools/compile.rail and
                                      #   links it in process (tools/v5/link_lib.rail: assembler,
                                      #   Mach-O linker, ad-hoc signer). One link path since Tier 3
                                      #   step 6 (2026-10-21): every compile goes this way; no as,
                                      #   ld or codesign runs on macOS. No arena setting is needed
                                      #   (the refusal below 2000 MB went 2026-12-11) and the seed
                                      #   is the same bytes at any RAIL_ARENA_MB.
                                      #   Output /tmp/rail_self (--out-prefix P: P and P.s);
                                      #   cmp it with rail_native.
./rail_native run file.rail           # compile + execute in a private /tmp directory
./rail_native file.rail               # compile only → /tmp/rail_out
./rail_native --help                  # every command; an unknown option is refused with this text
./rail_native x86 file.rail           # compile to x86_64 Linux → /tmp/rail_x86.s
./rail_native linux file.rail         # cross-compile to Linux ARM64 → /tmp/rail_linux
python3 tools/fuzz/gc_stress.py      # every suite test and tree program under RAIL_GC_STRESS
                                      #   (collect every Nth allocation, poison what is freed)
./rail_native get <package>           # install package (stdlib name or github.com/user/pkg)
./rail_native pkg                     # install dependencies from rail.toml
./rail_native version                 # the sha256 of this compiler's binary
./rail_native pin file.rail           # pin this compiler and every file it reads in ./rail.toml
./rail_native fmt [--check] f.rail ... # the canonical form, checked token for token (Layout and formatting, docs/language-reference.md)
```

### Runtime Safety

- `head []` returns 0 (not segfault). `head` on non-list returns 0.
- `tail []` returns `[]`. `tail` on non-list returns `[]`.
- Type errors on head/tail are graceful at run time, and the type gate refuses them at compile time wherever the types are known (`head "abc"`, arithmetic on a string that arrives through a variable, calling a parameter that is passed an int; t340 to t362, 2026-12-05). What reaches run time unchecked is what the program marks `dyn`, what a channel or a fiber hands back, and whether a foreign call's numbers, strings and pointers are the ones the C function wants.

### Known Compiler Limitations

- **`split` reads only the first byte of its delimiter**, so `split "abc" s` split at `a` only and `split "" s` never split. A string literal delimiter that is not exactly one byte is a compile error at its line and column since 2026-12-11 (t460, t461; the type gate, `hm_call_traps`), naming `str_split` (for a longer one) or `chars` (for the empty one); `"\n"`, `"\t"`, `"\\"` and `"\""` are one byte. A delimiter computed at run time is not judged and still splits at its first byte.
- **Polymorphic show**: `show` works on ints, floats, strings, lists (including nested), nil, tuples `(1, 2)` and constructed values `Some (Pair 1 2)`, and prints `true`/`false` where the compiler knows the value is a bool. Closures are not supported.
- **Exhaustive match**: Non-exhaustive `match` is a compile-time error (not warning). Runtime trap on fallthrough.
- **`read_line` zero-arg**: Use `read_line 0` (pass dummy arg): zero-arg dispatch has a codegen quirk in the V-handler.
- **Float representation comes from the types** (`tools/types.rail`, `docs/TYPES.md`): a parameter or result whose type is float travels as raw bits; one that untyped data (`dyn`) can reach stays generic. `show(user_func(1.0))` still won't pick the float printer; use `show_float` explicitly.
- **Float self-loop TCO**: Deferred: `body_has_float` guard prevents int-TCO corruption but float-specific d8-d15 TCO not yet implemented.
- **A nested `match` closes by layout** (2026-11-18, t290): an arm that starts left of the inner match's arms belongs to the enclosing match. Until then the inner match took every following arm, and the two-level case reported a false "non-exhaustive match"; the flattening workaround is no longer needed.
- **`&&` and `||` short-circuit** (2026-11-18, t293). Until then both sides always ran; a nested `if` written for the old rule means the same thing.
- **A top-level definition named like a builtin is a compile error** (2026-11-18, t292; `builtin_redefined`). It used to compile and never run: every call reached the builtin. `cat xs = join "" xs` is the one exemption. A new builtin goes in `builtin_call_names` as well as the `cg_bi` dispatch; t287 fails when the two lists differ. So is a call to a local (a parameter, a `let`, a lambda parameter, a pattern variable) named like one, like a constructor or like a declared foreign function, the program's or an import's (2026-12-11, t467, t479; the type gate): the code generator answers a call by those names before it looks at the locals, so `twice length x = length (length x)` gave 0 for `twice inc 5`, and with `foreign abs x` declared `twice abs x = abs (abs x)` gave 5. A local named like a top-level function answers its own calls. Using a local named like a builtin or a foreign function as a value is fine; rename it to call it.
- **Arrays are bounds-checked on ARM64** (2026-11-18, t299 to t301): `arr_get`/`arr_set` outside the array and `arr_new` with a negative length print a message and exit 1. Float arrays and the x86_64 backend are unchecked.
- **`error "msg"` outside `try` returns a value and the program continues** (t90 pins it); only inside `try` does it leave the body. Integers are 63-bit and wrap silently. Non-tail recursion deep enough to exhaust the stack dies with `Bus error: 10` and no Rail message.
- **A run right after a crashed run of the same path was `Killed: 9` (exit 137)** until 2026-11-19: the linker wrote the new binary into the old file and macOS judged it by the cached signature. `stdlib/macho.rail` now writes a new file and renames it (10 of 10 crash-then-run rounds clean; the new file's name is made by mktemp beside the path since 2026-12-11). A `Killed: 9` today is something else: investigate it.
- **A file is a module for its function names** (2026-12-13, t270, t470 to t474, t483 to t485, t491 to t499; `mod_resolve`, `dup_defs`, `docs/NAMESPACES_DESIGN.md`): a program may define a function an import also defines, and two imports may each keep one of a name. A use means its own file's definition, else the one its imports (direct or through theirs) bring if exactly one does; a use two imports could mean, or one in a file that imports neither of two definitions, is a compile error at its line and column naming both files. A name with one definition is seen from every file, as before. Only the definitions of a name two files define differently are renamed, `<name>.mod<K>`, so a program without such a name compiles to the same bytes as before; messages print the source spelling (`demangle`, `tools/v5/demangle.rail`). Still one space, and an error that names both places when two declarations differ: a name defined twice in one file, constructors and types (or a constructor written twice in one type), a builtin's name. A foreign function keeps its C name, the compiled file's `main` is the entry (an import's `main` is its own), and a `#grad` target or a name generated code calls by spelling (`sha256_hex`, `unauth`, `auth_make`, the `float_arr_*` and `float_mat_*` helpers `#grad` uses) needs one definition. Until 2026-12-11 the later definition replaced the other everywhere, the stdlib's own callers included (a program's `hex_digit` broke `sha256`); from then until 2026-12-13 it was refused. Two identical declarations are one definition (a diamond import, the `cat` idiom).
- **More arguments than ARM64 carries is a compile error** (2026-12-11, t463 to t466, t487; `wide_errors`): a function with more than 18 parameters, and a lambda or a call through a closure with more than 15. Arguments travel in x0 up with no stack spill: the 19th rode in x18, the platform register, which macOS clears at a context switch, the 20th on in the caller's own x19 and up (a 20-parameter function called from a loop that should print 504500 hung it), and a 16-parameter lambda linked a call to `_RAIL_ERROR_closure_takes_at_most_15_arguments` and died at load in dyld (x15 holds the closure). The message names the function's file and line. Bundle the rest into a tuple or a list. The x86-64 back end has its own convention and is not judged.
- **The in-process assembler refuses a label defined twice** (2026-12-11, t475, t478, t481, t488; `asm_insert`, `lk_link_file`): the lookup took the newest, so a linked `.s` that reused a runtime label (`.Lsh_done`, issue #200) took the runtime's branches and died with a bus error. Give a linked file's labels a prefix of their own. One file linked under two spellings (`link "k.s"`, `link "./k.s"`) is one file (its device and inode) and is carried once. A function the program defines that the runtime or the `parse_float` module also defines (`str_unwrap`, a `d64_` name) is refused here, one line per function, saying to rename it; a function the compiler makes up (its name has a `.`) is said to be the compiler's, so a linked file defines it too, and a function two modules define (`<name>.mod<K>`) is said to be the program's `<name>`.
- **The flat free list is scanned next-fit** (runtime/arm64/gc_1.s, 2026-10-29). Until that day it was first-fit from the head, and the sweep prepends, so every request the youngest small blocks could not serve walked them all: a program that imports the TLS stack (26 files, 269 KB of source) took minutes at the default 1 GB arena (examples/life_beacon.rail ran 11 minutes of CPU without finishing) and 1.5 s at `RAIL_ARENA_MB=1500`. With the rover it compiles at the default: re-measured 2026-12-11 on the start-map seed (a 24 GB Mac, other work running), a two-line program importing it in 4.8 s (3.6 s of CPU, peak 5.1 GB resident), and the self-compile in 10.9 s (peak 7.5 GB). A large program that is slow to compile is now a finding, not a known cost.
- **A quoted import (`import "stdlib/x.rail"`) is read from the current directory, then from beside the compiler; a file found nowhere is a compile error** (`resolve_quoted_import`, t269, 2026-10-29). Until that day it was read from the current directory only and a missing one was a WARNING per name, so the program died at load (`dyld: Symbol not found`); `tools/verify/numerics_vs_c/run_ci.sh` was bitten. A bare import (`import json`) found nowhere is a compile error too since 2026-12-11 (t406; it printed a line and compiled without it), and "beside the compiler" is where PATH found it when argv[0] names no directory (`compiler_dir`, t407; it read as the current directory), beside a symbolic link's target (t417).
- **A stdlib module imports what it uses, and CI checks each one alone** (`tools/verify/stdlib_alone.rail`, 2026-10-30). A name with one definition is seen from every file, so a module could lean on names its importers happened to bring; 18 of 61 did, and a program importing one alone died at load until #182 made the compiler refuse an undefined name. When you add a module or a call into another module, import that module: the gate fails by name otherwise.
- **Mixed float+int arithmetic (v2.1.2)**: `0.0 + int_expr` now promotes correctly even when the int operand's type can't be statically inferred. The O-handler emits a runtime `tst x, #1` path that picks scvtf or fmov based on the tag bit. Regression test: `t106 mixed_float_int_op`.

### Modifying the Compiler

Read `docs/COMPILER_TOUR.md` to find your way (eighteen banners, one section each, in file order; a renamed symbol or a moved section fails `tools/verify/tour_check.rail` until the tour catches up) and `docs/COMPILER_BOOTSTRAP.md` before editing `tools/compile.rail`: bootstrap cycles, the diagnostic pattern, the data-section and ASCII-only traps. Always: `./rail_native self`, then `./rail_native test` (every test must pass), then self again and `cmp` for the fixed point.

## Substrate beyond compile.rail (shipped 2026-05-11)

Foundation tools that landed 2026-05-11 and are still here (the lint, trace and package tools left for `rail-lab` on 2026-09-22). **Use them. Don't redo them.**

| Tool | Path | When |
|---|---|---|
| Test runner | `./rail_native run tools/test/rail_test.rail <dir>` | New tests. Convention: exit 0 AND last-line `PASS`. Exit-code-honest (relies on the 2026-05-02 fix) |
| Diff fuzzer | `./rail_native run tools/fuzz/diff_fuzz.rail --seed=42 --n=20` | Before any compile.rail change. Catches silent miscompilation via two-path differential eval. Int-only grammar today |
| Stdlib docs | `./rail_native run tools/docs/gen_stdlib_ref.rail` | After any stdlib edit, regen `docs/site/stdlib.md` |

Public docs: **https://ledatic.org/rail/docs/**: md→html build + deploy recipe in memory entry `docs_deploy_rail.md`.

### Recent emit-class gotchas surfaced by foundations work

- **Phantom builtins**: a name the type checker knows (`hm_bi` in `tools/types.rail`) but `cg_bi` to `cg_bi3` do not emit links to nothing and fails at link as an undefined identifier (loud since Tier 3 step 6). `trim` is the classic: define it locally (`trim s = head (split "\n" s)`) or extend the emit.
- **`to_int` takes a float**: `to_int "42"` is a type error (since 2026-12-05), and the message names `parse_int`, the builtin that reads an int from a string (2026-12-11, t476). Through `dyn` it still returns 0 silently.
- **3-movk codegen** (FIXED 2026-05-12, `feat/c-3-movk-literals`): `emit_load_int_reg` (CODEGEN SUPPORT section) emits movz + up to 3 movk chunks (bits 0-15, 16-31, 32-47, 48-63), with zero chunks at >=#32 skipped. Both positive (`movz`+`movk`) and negative (`movn`+`movk` with inverted bits) paths handle the full 64-bit range. Regression tests: t132 (3-movk), t133 (4-movk), t134 (4-movk negative). Note: `k16/k32/k48` constants computed via `shl 1 N` so `opt` constant-folding doesn't bake them as 64-bit literals the seed can't emit.

## Related repos

Rail is the compiler + stdlib. A few things that used to live here moved out on 2026-04-20:

- **Training infrastructure** → [`Ledatic-Empire/rail-training`](https://github.com/Ledatic-Empire/rail-training) (private). Flywheel orchestrator, dataset pipeline, model cards, small corpora. Weights kept on disk, not in git. Depends on `rail_native` + stdlib from this repo.
- **Website source** → [`Ledatic-Empire/ledatic-site`](https://github.com/Ledatic-Empire/ledatic-site) (public). Hand-rolled HTML/CSS/JS/GLSL for ledatic.org, plus the Cloudflare Worker. The Rail-written generators (`daily_deploy`, `gen_site`, `gen_feed`, `gen_llms`, `cf_deploy`) live there too since 2026-10-21, under `railgen/`, run with cwd `~/projects/rail-https`.
- **UAV / AIGP** → [`Ledatic-Empire/zemog`](https://github.com/Ledatic-Empire/zemog) (private). Nested at `tools/uav/` in the working tree (gitignored).

## What left, and where it went

`tools/train`, `tools/railml`, `tools/bench`, `tools/infer`, the lint, trace and package tools: the private
`rail-lab` (2026-09-22, 2026-10-20). The entropy beacon: `Ledatic-Empire/rail-plasma` (2026-10-20). Metal,
`gpu_map`, the stdlib ML stack (`tensor`, `transformer`, `optim`, `checkpoint`, `infer_kv`, the `jit_*` modules),
`jit/`, the wasm backend with `rail safe`, `tools/{bitexact,tls,auth,audit,deploy}`: cut 2026-10-21 in Tier 3
step 5, tag `archive/tier3-step5-precut-2026-10-21` (`docs/rail-tier3-record-plan.md`). The site generators are
`ledatic-site/railgen/`. `tools/fleet` stays (owner, 2026-11-27): the root daemon `tb_autojoin` still runs from it and is being adjusted.

## Cross-compile (Linux ARM64 for Pi Zero / similar)

```bash
./rail_native linux tools/compile.rail && scp /tmp/rail_linux <host>:~/rail_native
```

Runtime libs live at `tools/linux_libc.s` and `tools/linux_data.s`.
