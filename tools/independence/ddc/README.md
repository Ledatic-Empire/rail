# Diverse double-compiling of the seed (Phase 3c)

`docs/INDEPENDENCE.md` names the gap that self-hosting leaves open: a Rail compiler checking a
Rail compiler is not independent, so a seed could reproduce itself byte for byte while carrying
behaviour its source does not have. David A. Wheeler's diverse double-compiling (DDC) closes it
for one binary. Compile the compiler's source with a second, independent compiler; compile the
source again with the result; if that equals the seed, the seed is what its source says, unless
both compilers carry the same trojan.

Here the second compiler is **Python plus clang**:

| File | What it is |
|---|---|
| `railparse.py` | a lexer and parser for Rail, written from `docs/language-reference.md` and `grammar/rail.ebnf` |
| `rail2c.py` | a translator from Rail to C: module-local names, closures, tail self-calls as loops, the constructor and builtin wrappers |
| `rt.h`, `rt.c` | the C runtime: tagged 63-bit ints, strings, lists, tuples, constructed values, closures, floats, arrays, `try`/`error`, the builtins, and a conservative mark-sweep collector of its own |
| `railc.sh` | translate one program and build it with clang |
| `corpus.py` | run every `run_test` of the suite whose three arguments are literals, and the probe programs with a committed expected output (`PROBES`: the numerics contract), through the translator and judge each as the suite does; `--seed FILE` also runs the probes with FILE; exit 0 only when the cases that disagree are exactly those `corpus.known` lists, and a probe must always agree |
| `corpus.known` | the cases the translator is known not to agree on, each with its reason (`#grad`, the authenticated types, `import ... as`, value differences) |
| `bin/ddc_tool` | `xxd -r -p`, `mktemp`, `chmod`, `mv`, `rm`, `wc -c` and `tr -d` in Python, each a link in `bin/` to this one file; only the forms the compiler uses, anything else refused; each call logged (`DDC_BIN_LOG`), the decode with its size and sha256 |
| `verdict.py` | the gate's judgement of stage 2, in Python: the binary is the bytes `bin/xxd` decoded, no system program was named by path, and it equals the seed |
| `ddc_gate.sh` | the DDC itself: the corpus, stage 1, stage 2, the verdict, then (the seed now shown to be its source) the probes through the seed and optionally stage 3 |
| `ddc_selftest.py` | the gate's negative controls: each check of the files above attacked on small trees made in seconds, each attack required to fail at its own check (CI runs it) |

None of it was written from `tools/compile.rail`'s parser, code generator or runtime
(`runtime/arm64/*.s`): the sources are the documents above, `docs/builtins.md`,
`docs/NUMERICS.md`, and black-box runs of `rail_native` on small programs (what `show` prints,
how `split` treats an empty field, where `shl` wraps). `tools/compile.rail` is only ever the
*input*. This is the deliberate non-Rail corner `tools/independence/README.md` describes:
independence needs another language.

## Run it

```bash
bash tools/independence/ddc/ddc_gate.sh            # corpus, stage 1, stage 2, verdict against rail_native
bash tools/independence/ddc/ddc_gate.sh --stage3   # and the stage 2 binary compiles itself again
python3 tools/independence/ddc/corpus.py --jobs 4  # the corpus alone, held to corpus.known
python3 tools/independence/ddc/ddc_selftest.py     # the gate's own negative controls (about 20 s)
tools/independence/ddc/railc.sh prog.rail prog     # any one program
```

Stage 2 peaks at about 517 MB resident (`/usr/bin/time -l`, 2026-12-18; 4.6 GB allocated in
all, at most 73 MB live after any collection). `DDC_GC_MB` sets how many megabytes are allocated
before a collection (`gc_min` in `rt.c`), `DDC_GC_VERBOSE=1` prints each collection. A translated
program runs on a stack of its own (8 GB of address space, `DDC_STACK_MB` sets another size) with a
megabyte below it that faults, so a recursion past the stack ends the program instead of writing
on. Measurements as run are in `docs/research/ddc-progress.md`.

## What the translation covers, and what it does not

Covered: everything `tools/compile.rail` and the files it imports use, the language reference's expression forms, layout rules 1 to 3,
match with guards, literal, constructor, tuple and variable patterns, the module rule for
function names (own file, then the unique definition the imports reach, then the unique one in
the program), contracts (`requires` and `ensures` in a function's head, `docs/CONTRACTS.md`: the
parser writes the checks out itself, with its own walk of the tail positions, and a failed
check is `bi_contract_fail` in `rt.c`; since 2026-12-20, when the contract tests joined the
suite), `args` answering before a top-level definition of that name, and `show` printing
`true`/`false` for a value the program shows is a bool.

Not covered, each refused at translation: a hex literal (the lexer reads `0x10` as `0` and then a name;
`tools/compile.rail` writes none), `import ... as` (`import ... as is not supported`),
`#grad`, `#rgrad` and `#generate` (a parse error at the `#`), the authenticated-type code generators
(the generated names, `unauth` and the rest, are not defined), a bare `import name` of a package not
in `stdlib/` (`import not found`). `corpus.known` lists each such suite case as `TRANSLATE`. A `link` file goes to clang's assembler with each of its labels made global. Threads, fibers and channels are sequential stand-ins (a fiber runs when it is awaited
or when a `recv` finds its channel empty; a thread runs to its end when spawned). Known
differences on values the type gate would refuse or that `dyn` hides: `char_from_int 0` (Rail's
length is 1, this runtime's 0), `show` of an array or a closure, arithmetic on a string through
`dyn`.

The loud error is not implemented here (2026-12-20): the compiler stops a program at an `error`
outside every `try` and names the place, and keeps the error a value only where the program
inspects it (`err_capture` in `tools/compile.rail`). This runtime keeps the earlier meaning: the
`error` returns a value, the program goes on, and one nobody inspected makes the exit code 1 at
the end, with no place. The two agree on every program that inspects the errors it binds, which
is every suite case but one (`in_process_compile_names_the_place`, listed in `corpus.known`), and
`tools/compile.rail` itself raises no error outside a `try`, so stage 2 does not depend on it.
Next step: the capture rules (`ec_params`, `ec_inspects`, `ec_forwards`) as a pass in
`rail2c.py`, `error` given its place, and the suite's `driver_loud` programs as the comparison.

## Trust

What stage 2 equal to the seed proves: the seed's bytes are what `tools/compile.rail` (with the
files it imports, and the runtime text in `tools/runtime_arm64.rail`) means under a second
implementation of Rail's semantics that shares no code with the first. A traced stage 2
(`DDC_TRACE_SHELL=1`, 47 calls on 2026-12-18) runs these commands through `/bin/sh`:

| Command | What the self-compile uses it for |
|---|---|
| `xxd -r -p` | turns the hex text of the finished binary into its bytes (`stdlib/macho.rail`, `macho_write_file_via`) |
| `mktemp`, `mktemp -d` | names the scratch directory, the hex text and the output's temporary |
| `chmod "$(umask -S)"` | gives the output its mode |
| `mv -f` | renames the temporary over the output path: it decides which file ends up there |
| `rm -f`, `rm -rf` | removes the hex text and the scratch directory |
| `wc -c`, `tr -d` | sizes each source file it reads, to find a NUL byte that cut `read_file` short |
| `test -f`, `[`, `echo`, `umask` | finds each imported file (`sh` builtins) |

The seed's own builds run the same commands from the system, so a trojaned system command that
altered the seed when it was built, and alters stage 2 the same way, would make the two agree.
That holds for `mv` as much as for `xxd`: a `mv` that renames a trojan over the output decides the
output's bytes without writing them (plant H in `docs/research/ddc-progress.md`). So stage 2 runs
with `PATH` holding only `bin/` and a link to `python3`: every command in the table that is not an
`sh` builtin is `bin/ddc_tool`, and the one system program that takes part is `/usr/bin/env`, which
`bin/ddc_tool`'s first line names to find that `python3`. Three checks hold the run to it
(`verdict.py`): `bin/xxd` logged a decode with the stage 2 binary's size and sha256 (so nothing after
the decode replaced the bytes), no traced command names a program by a system path (`/bin/`,
`/usr/`, `/opt/`, `/sbin/`, `/System/`, `/Library/`), and the comparison with the seed is made in
Python rather than by `cmp`. The second check reads the text of each command: a program named
through a variable, by a relative path or under another root (`/tmp/x`) is not seen by it. The
commands come from the source, which is the trusted input, so it guards an honest change to the
compiler and is no defence against a trojan (`docs/research/ddc-progress.md`, next step 6).

The seed runs only after the verdict. The gate's first steps (the corpus, stage 1, stage 2, the
verdict) run Python, clang and what they built from the source, never the seed: a seed that ran
first could rewrite `verdict.py`, `rt.c` or the gate itself before they judge it (the third
review's plant N: a 408-byte script that did so and then ran `rail_native` was passed). Once stage 2
equals it, the seed is what its source compiles to, and the gate runs it: the probes, and with
`--stage3` the self-compile. That order is the gate's; the programs it builds from the source are
not held to it. A suite case that ran `./rail_native` through `shell` would run the seed in the
corpus step (none does: of the 293 literal cases three call `shell`, for `echo`, `rm` and
`/bin/ps`, measured 2026-12-19), and so would a compiler that ran it during `self` (stage 2's 47
traced commands do not name it). The source is read before it is trusted; nothing in the gate
checks this for it (`docs/research/ddc-progress.md`, next step 6).

What remains trusted: `python3` and `clang` as `PATH` finds them when the gate starts (clang with
the linker and the SDK it uses), `/usr/bin/env` (it starts each `bin/` command), libc (for
`popen`, `snprintf`, `strtod`), `/bin/sh` and its builtins (each `shell` call is a `popen`), the
kernel, and **what ran before the gate**: the gate cannot see whether the seed, or anything it
built, already ran on this machine and rewrote the checkout, `python3` or `clang`. CI holds this by
running the gate as the first step of the test job, in a fresh checkout on a fresh runner
(`ddc_selftest.py` fails if the step moves). A local run trusts that nothing the seed built has
tampered with the machine; on a machine where `rail_native` has run, use a fresh clone at least,
and know that the result is only as good as the machine. A trojan would have to sit in one of
these and recognise this translation of the compiler to hide itself. (`readlink`, `dirname` and `stat` run only when the compiler is reached through a
symbolic link or links a `.s` file; neither happens here, and under the gate's `PATH` they would
not be found.)

## What the gate does not cover

The comparison holds the translator to the seed only on the path the self-compile takes. A defect
in the translator or `rt.c` that compile.rail never reaches leaves stage 2 equal to the seed (a
`%` that floors negative operands does: compile.rail divides no negative number). The gate's first
step narrows that: `corpus.py` runs the suite's literal programs and the numerics
contract (`tools/verify/numerics_probe.rail` against its committed `.expected`, which pins `/` and
`%` on negative operands, wrapping, literals and float bits) through the translator, and, after the
verdict, the contract through the seed too. The cases that disagree must be exactly those in `corpus.known`: a
new disagreement (a `str_replace` that replaces only the first occurrence, a `&&` that evaluates
its right side) fails the gate, and so does a listed case that now agrees, until its line is
removed. Beyond the corpus, `railc.sh` on an arbitrary program is a second opinion, not a
guarantee: compare with `rail_native` before trusting it.
