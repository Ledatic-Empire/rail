# A function name belongs to its file (module-local function names, first slice)

Branch `usability/f-module-names`, eight commits on top of #217 (Traps become compiler messages)
and master: two stages (`08a5e1f`, `23c52e2`), then a round of fixes after each of four reviews
(`d50f820`; `c1635df` with the follow-up `d4f754d`; `17e6811` with the follow-up `9510412`;
`23bb6d2`). It builds approach 1a of
`docs/NAMESPACES_DESIGN.md` for function names. Open it against master once #217 is merged.

## What changes for a program

A file is a module for the functions it defines. A program may define a function with the same
name as one in a file it imports, and each file's calls reach its own.

```rail
-- lib.rail
helper x = x + 1
pub x = helper x

-- main.rail
import "lib.rail"
helper x = x * 100
main =
  let _ = print (cat [show (pub 5), " ", show (helper 5)])
  0
```

| compiler | what `main.rail` does |
|---|---|
| master before this series (`07ed2b1`) | prints `500 500` with a warning: the program's `helper` replaced the library's inside the library |
| #217 | refused: `'helper' is defined twice, differently` |
| this branch | prints `6 500` |

A use that two imports could both mean is an error at the use, naming both files, where the
later import used to win silently (it printed `7`):

```
amb.rail:4:24: error: 'helper' could be the one in lib.rail or the one in lib2.rail: this file's imports bring in both and it defines neither; define your own 'helper' here, or import only one of them
```

Inside one file a name is still defined once. A name with one definition is seen everywhere, as
before. Where code the compiler generates refers to a name by its spelling (a `#grad` target,
a function that walks an authenticated type, the ten helper names those generators call), two
definitions are refused by name, and only in a program for which that code is generated.

## What does not change

A program in which no name has two different definitions compiles to the same bytes as before:
the resolver's fast path is one walk with no shell call, and it leaves such a program as it
found it.

## How it is built

One resolver, `mod_resolve`, runs before every other pass at every entry point. Only the
definitions of a name that two files define differently are renamed, to `<name>.mod<K>`; a `.`
is in no name a program can write, and every message prints the name as the program spells it
(`demangle`). The details are in `docs/NAMESPACES_DESIGN.md` section 8 and the comment above
`mod_resolve`; the tour (`docs/COMPILER_TOUR.md`) walks the section.

## Not in this slice

- Types and constructors are still one flat space.
- No `export` list: everything a file defines is visible to its importers, and a name with one
  definition is visible everywhere.
- `import ... as M` and the `_` name rule are untouched, and both have a silent wrong answer
  that is older than this branch (the language reference now shows the two programs). Whether
  they are rebuilt on the resolver or removed is an open decision.
- A linked `.s` file that names the label of a Rail function two files define dies at load, as
  any undefined label in a linked file does today.
- `rail types`, `infer` and `parse-check` print none of the resolver's errors.
- One file with a constructor, a function and a foreign declaration all of one name gets three
  errors where two were said before; a function two imports define, named like a constructor,
  gets one error or two depending on where the type line sits.
- The position of a use that cannot be resolved is the start of the innermost expression that
  carries a position, as for type errors. With the name on both sides of a `|>`, the place said
  is the one on the right (a known defect: the parser builds `x |> f` as `f x`).

## Proof, as run

The gate on `23bb6d2` (self, suite, self, compare; no arena variable):

```
HEAD 23bb6d2 branch usability/f-module-names dirty=0
seed  ad121d47d19328dafb37fe236da6c754c98f930c20701f2453ed00f407a3342f 1569160 bytes
$ ./rail_native --out-prefix gen1 self     exit 0, 16 s
gen1  ad121d47d19328dafb37fe236da6c754c98f930c20701f2453ed00f407a3342f
$ ./rail_native test | tail -1             exit 0, 163 s
  501/501 tests passed
  FAIL lines: 0
$ gen1 --out-prefix gen2 self              exit 0, 16 s
gen2  ad121d47d19328dafb37fe236da6c754c98f930c20701f2453ed00f407a3342f
$ cmp gen1 gen2                            exit 0
$ cmp gen2 rail_native                     exit 0
GATE: PASS (fixed point, committed seed reproduced, suite green)
```

No program without a clash changed. The compiler from before the behaviour change (stage 1,
`08a5e1f`) against this one, output for output (the binary, the ARM64 assembly, the x86-64
assembly, and the text of `types`, `parse-check` and `infer`):

```
corpus: 225 program(s), modes: bin asm x86 types parse-check infer, 553 s
comparisons: 1350; same: 1350 (1304 built by both, 46 refused by both with the same text); DIFF: 0
corpus: 31 program(s), modes: bin asm, 14 s          (the cron and beacon programs)
comparisons: 62; same: 62 (54 built by both, 8 refused by both with the same text); DIFF: 0
```

The comparison can fail: a program that imports the TLS stack and defines its own `hex_digit`
is refused by stage 1 and built by this compiler, and the runner reports it (`DIFF: 2`, exit 1).

A file that defines a name twice is refused as before. 109 programs with duplicate definitions
(one file, one file under two spellings, files that share lines, each alone and beside an
unrelated clash), the same two compilers, the same six modes:

```
comparisons: 654; same: 638 (330 built by both, 308 refused by both with the same text); DIFF: 16
```

The 16 are four programs, all of one kind: two imported files with the same text, each with
its own duplicate. Stage 1 said one file's error; this compiler says each file's.

The fourth reviewer's generated programs (two functions and two foreign declarations of one
name, in one to three files and wrapper files, every import order, repeated imports, diamonds,
a second spelling), against an oracle written from the rules and against the stage 1
compiler's refusal of each file alone:

```
on the reviewed commit 9510412 (control):  400 with repeated imports: 14 mismatches;  400 with wrapper files: 21 mismatches
on this commit:  4428 programs, 0 mismatches;  5176 files with a duplicate of their own, each refused as stage 1 refuses it alone
```

Programs with clashes, against an oracle that computes what each file's calls should reach
(the first review's two generated families, run again on this seed):

```
cases 400 mismatches 0                  (import graphs)
cases 460 accepted 222 mismatches 0     (one text in several files)
cases 40 mismatches 14                  (the same oracle against the stage 1 compiler: it can fail)
```

The local CI sweep on `23bb6d2`, every step of the workflow plus the collector stress:

```
semantic_seed42    exit 0   PASS 164/164 comparisons, 0 failures
known_cases        exit 0   ok: 48 cases, 0 unexpected
tour_check         exit 0   PASS
status_facts       exit 0   STATUS.md: every fact matches the tree
examples_check     exit 0   PASS examples_check: 18 examples compile, run and print their expected output
stdlib_alone       exit 0   PASS stdlib_alone: 65 modules compile when imported alone
gc_stress          exit 0   expected-skip 8  ok 363  slow 3
CI SWEEP: PASS
```

## Review

Four reviews by fresh reviewers, each followed by a round of fixes. Every fix came after a test
that failed without it, run through the real suite.

| review | on | what it found | fixed in |
|---|---|---|---|
| 1 (two reviewers) | `23c52e2` | No wrong answer in 860 generated import graphs against an oracle. 14 mutants of the resolver, 13 of which the suite let through, two with a silent wrong answer. | `d50f820` |
| 2 | `d50f820` | Twelve findings, one a wrong refusal the first round had added. Sixteen mutants, five of which changed what a program prints or is told and passed the suite. | `c1635df`, `d4f754d` |
| 3 | `d4f754d` | No crash, wrong answer or wrong refusal. Three message defects. Eight mutants, seven of which changed a message or a count and passed the suite. | `17e6811`, `9510412` |
| 4 (the third round's diff only) | `9510412` | No crash, wrong answer or wrong acceptance in 4,428 generated programs. One message defect (a file read twice had its duplicate said twice), two gaps in the tests. | `23bb6d2` |

Each round's mutants were planted in the source, the compiler rebuilt, the real suite run, and
the source restored and compared byte for byte; the tables are in the CHANGELOG entry.

No fifth review was run. The fourth round changes the import merge, which every program passes
through: a second reading of a file is now dropped whole. What stands behind that change is
the corpus comparison above (no program without a clash changed), the reviewer's oracle run
again, the suite and the CI sweep, not another reviewer.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UMeQhVwG9UwuDNrhchvJpV
