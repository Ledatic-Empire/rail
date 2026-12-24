# Module names, LOUD: every documented case, and one rule for all of them

Research step, 2026-12-18. Nothing in the compiler changes here. The owner's decision of
2026-12-18: any name collision or ambiguity is a compile-time error, never a guess. Before a fix,
every documented case is recorded so that one rule can be designed to answer them all.

Open decisions this answers (the session notes of 2026-12-13, items 8 to 10, and of the
module-names pull request, "Not in this slice"; the session notes of 2026-12-17, item 1;
`docs/NAMESPACES_DESIGN.md` sections 7 and 8):

- (a) a module's definition against a builtin of the same name
- (b) visibility through a direct import only, or transitive
- (c) `import ... as M` and the `_` rule, which have a silent wrong answer behind them

## Sources searched

- the session notes of 2026-12-13 (two, one of them the module-names pull request's), 2026-12-14 and 2026-12-17 (not in this repository)
- `docs/NAMESPACES_DESIGN.md` (sections 1, 7, 8), `docs/language-reference.md` (Import System)
- the suite: t60, t72 (`as`), t237 (diamond), t270, t292 (builtin at top level), t467 (local
  called like a builtin), t475 and t481 (labels), t491 to t518 (module names, in
  `tools/compile.rail` from the comment `t491 to t499`)
- GitHub: `gh issue list --repo Ledatic-Empire/rail --state all` filtered on module, import,
  name, builtin, namespace, shadow, clash, prefix: one hit, #197 (closed; a parse error inside an
  import, not a name case). No issue was ever filed for any case below.

## The catalogue

Every case is a directory under `tests/modnames_loud/` (`main.rail`, the files it imports, and
`expect`). Each was run on this branch's seed (origin/master `cd15efd`, the seed of `d7842d8`
plus #195) with `./rail_native run main.rail` from the case's directory, a 10 s alarm, stdin
`/dev/null`. "Today" is the last line or two of the actual output; the full runner is below.

Kinds: **silent wrong** (builds and gives a wrong answer or dies), **silent guess** (builds
by a rule the program never states, where LOUD refuses), **loud** (refused today), **ok**
(accepted today and under the rule), **wrong refusal** (refused, but the rule accepts it).

| # | case | source | today (actual) | kind | LOUD rule wants |
|---|---|---|---|---|---|
| c01 | `import "lib.rail" as M`; lib `helper x = x + 1`, `pub x = helper x`; program `helper x = x * 100`; prints `M_pub 5` | session notes 12-13 "Found and not fixed" | `500`, rc 0 | silent wrong | `6` (lib resolves in its own scope) |
| c02 | same lib `as M`, no program `helper` | NAMESPACES 1, language-reference `as` example | `error: 'helper' is not defined; did you mean 'M_helper'?`, rc 1 | wrong refusal | `6` |
| c03 | lib `_p x = 5`, `pub x = _p x`; program `_p x = 7`; prints `pub 1` | session notes 12-13 | `7`, rc 0 | silent wrong | `5` (`_p` is the lib's own, never exported) |
| c04 | same lib, no program `_p` | session notes 12-13 | `error: '_p' is not defined`, rc 1 | wrong refusal | `5` |
| c05 | `import "lib.rail" as M`, program calls bare `pub 5` | constructed | `error: 'pub' is not defined; did you mean 'pow'?`, rc 1 | loud | refuse (better message: imported as `M_pub`) |
| c06 | `import ... as M` and the program defines `M_pub` itself | constructed | `500` (program's), rc 0 | silent guess | refuse, naming both |
| c07 | program `range a b = a + b` | t292 | `error: 'range' is a builtin; ...`, rc 1 | loud | refuse |
| c08 | an imported library defines `range` | constructed | `main.rail: error: 'range' is a builtin`, rc 1 (names the program, not `lib.rail`: a message defect) | loud | refuse, naming `lib.rail` |
| c09 | program `cat xs = "own"` | CLAUDE.md, `cat` exemption | `error: 'cat' is a builtin`, rc 1 (only the exact `join "" xs` text is exempt) | loud | refuse (decide the exemption: below) |
| c10 | parameter `length` called in its body | t467 | `in twice: \`length\` is a local here, but a call ... reaches the builtin`, rc 1 | loud | refuse |
| c11 | parameter `helper` called where a top-level `helper` exists | constructed (t497 shape, one file) | `2` (the local), rc 0 | silent guess | refuse |
| c12 | main imports a, a imports b; main calls b's `deep` | t506, NAMESPACES 8 "directly or through" | `42`, rc 0 | silent guess | refuse: `deep` is in b.rail, which main does not import |
| c13 | lib uses `helper`, which only its importer defines (upward) | NAMESPACES 2 constraint 3, 8 | `6`, rc 0 | silent guess | refuse in lib.rail |
| c14 | main imports a and b; a uses b's `fb` without importing b (sibling) | stdlib_alone history (18 of 61 modules, 2026-10-29) | `11`, rc 0 | silent guess | refuse in a.rail |
| c15 | program defines `helper`, imports lib that defines and uses `helper`; prints `pub 5` and `helper 5` | t491, PR #219 notes | `6 500`, rc 0 | silent guess | refuse: the program sees two `helper` |
| c16 | two imports define `helper`, program uses it | t493 | `error: 'helper' could be the one in a.rail or the one in b.rail`, rc 1 | loud | refuse |
| c17 | two imports define `helper`, each uses its own, program does not | t492 | `6 7`, rc 0 | ok | `6 7` |
| c18 | main imports a (which imports c, defining `helper`) and b (defining `helper`); main uses `helper` | constructed from t506 | `error: 'helper' could be the one in c.rail or the one in b.rail`, rc 1 | wrong refusal | `7` (only b is a direct import) |
| c19 | program `getenv x = 0` (a C name the runtime calls) | session notes 12-13, NAMESPACES 8 | links, `Segmentation fault: 11`, rc 139 | silent wrong | refuse (later: a label prefix makes it legal) |
| c20 | program and its import each define `str_unwrap` (a runtime label) | NAMESPACES 8 "escapes the runtime-label refusal" | `6 500`, rc 0 | silent guess | refuse, as c21 |
| c21 | program `strlen s = 42` | NAMESPACES 1, t481 | `asm: '_strlen' is defined twice ...`, `link: refused`, rc 1 | loud | refuse |
| c22 | two imports each define constructor `Box` | NAMESPACES 1, guard | `error: 'Box' is defined twice, differently`, rc 1 | loud | refuse while types stay flat |
| c23 | lib declares `foreign abs x -> int`; program defines `abs x = 99` | t496 | `5 99`, rc 0 | silent guess | refuse: the program sees two `abs` |
| c24 | an import defines its own `main` | t496 | `2`, rc 0 | ok | `2` (an import's `main` is never exported) |
| c25 | diamond: a and b both import c | t237 | `2 2`, rc 0 | ok | `2 2` (one file, one definition) |
| c26 | `f` defined twice in one file | guard | `main.rail:2: error: 'f' is defined twice, differently`, rc 1 | loud | refuse |
| c27 | program imports `stdlib/sha256.rail` and defines `hex_digit` | NAMESPACES 1, t491a | right digest, rc 0 | ok (corrected 2026-12-18: `hex_digit` is `stdlib/bytes.rail`'s, a deeper import) | the digest: under direct-only visibility the program's `hex_digit` is its own |
| c28 | import cycle (main imports a, a imports main) | NAMESPACES 2 constraint 4 | no output, killed by the 10 s alarm | hang | refuse, naming the cycle |
| c29 | two imports each define type `T` | guard | `error: 'T' is defined twice, differently`, rc 1 | loud | refuse while types stay flat |
| c30 | `let helper = \x -> x * 100` where an import defines `helper` | t497 | `500`, rc 0 | silent guess | refuse |

Counts: **30 cases**, 21 documented and 9 constructed (c05, c06, c08, c11, c18, and the
one-file shapes of c20, c23, c27, c30 were written from the docs' rules, never as programs).
Today: **3 silent wrong answers** (c01 prints 500 for 6, c03 prints 7 for 5, c19 builds and
segfaults), **10 silent guesses** (c06, c11, c12, c13, c14, c15, c20, c23, c27, c30), 1 hang
(c28), 3 wrong refusals (c02, c04, c18), 10 loud, 3 ok. Under the rule, 17 cases change and 13
hold already.

The runner, as run on this branch:

```
$ ./rail_native run tests/modnames_loud/run.rail
... one HOLDS or XFAIL line per case ...
13 of 30 cases hold the loud rule; 17 expected-fail
```

The expected-fail set is c01 to c04, c06, c11 to c15, c18 to c20, c23, c27, c28, c30. c21 is
loud today (refused at link) and holds.

## The rule

**Name resolution is one function, `resolve(F, n)`: for a name `n` written in file `F` it
returns exactly one definition, or the build stops with an error naming every candidate's file
and line.** The candidates are drawn from F's scope, and nothing else:

1. the binders in lexical scope at the use (parameters, `let`, lambda parameters, match arms);
2. F's own top-level definitions, including its `_` names and its `foreign` declarations;
3. the builtins (one reserved set, the runtime's and C library's labels included until user
   functions get a label prefix);
4. the exports of each file F imports **directly**: every top-level name except `_` names and
   `main`; under `import "x.rail" as M` each export `e` enters F's scope as `M_e` only.

A definition is (file identity, name): one file reached twice is one definition (c25, t495);
two files are two definitions even when their text is equal.

Two checks, both calls of the same function:

- **at every definition** (eager): a top-level name F defines must not already be in F's scope
  from 3 or 4, and a local binder must not shadow any name in F's scope. A definition that could
  never be the unique answer is refused where it is written (c06, c07, c08, c09, c10, c11, c15,
  c19, c20, c21, c23, c26, c27, c30).
- **at every use** (lazy): zero candidates is "not defined" (with "it is in X.rail, which this
  file does not import" when some file defines it: c05, c12, c13, c14); two or more is the
  ambiguity error (c16). An ambiguity nobody writes is not an error (c17).

What the rule removes: the "own definition first" priority, the "one text in two files is one
definition" merge, transitive reach, and the rename-on-clash path's job of choosing; it keeps
the machinery (`mod_resolve`, `<name>.mod<K>`, `demangle`), which now only renames definitions
that never meet in one scope. Each file is resolved in its own scope, so a library's calls can
never reach its importer's names (c01, c03, c13).

Import cycles are refused before resolution, naming the files on the cycle (c28). Types and
constructors stay flat and loud (c22, c29) until their own slice, which applies the same
function.

### (a) Builtins

A builtin is a candidate in every file's scope, so a top-level definition or a local binder of
a builtin's name is refused (today's t292 and t467, extended from "called" to "bound"). The
`cat` exemption (`cat xs = join "" xs`, 89 files define a `cat` per NAMESPACES 1) is the one
place a guess is allowed today; LOUD removes it, and the message names the fix (delete the
definition: the builtin is the same function). Cost: every new builtin still breaks programs
that used its name, now loudly at the definition. The alternative, own definitions beating
builtins, is a priority rule, which is a guess; it is rejected.

### (b) Transitive or direct

Recommended: **direct imports only.** For a model writing Rail:

- Direct: the names a file may use are exactly its own, the builtins, and what its own import
  lines bring. A model sees the whole scope by reading one file's header, and when it uses a
  name it did not import the error names the file to import (an edit the model can make
  mechanically). A change deep in the import graph cannot change what a file means.
- Transitive: a model's program works by accident when some import happens to import the
  provider, and breaks, far away, when that import drops it (the 18 stdlib modules of
  2026-10-29 were this). It also makes the ambiguity set depend on files the model never read
  (c18 refused today for a `helper` two levels down). Upward use (c13) is the extreme: a
  library that compiles only inside one importer.

Cost (NAMESPACES 1, 8): 29 stdlib module-to-provider pairs reached only through another import
(add the import lines), and 13 upward names in `tools/types.rail`, 8 of which cannot move down;
they must move with `types_src` into a module both files import, or be passed in. That is the
seed-moving refactor of section 4 step 2, and it comes first.

### (c) `import ... as M` and `_`

Rebuild both on the resolver (rule item 4); do not delete. Under direct visibility and "a name
you can see cannot be defined again", `as M` is the only way a file can use two libraries that
export one name, so it is needed. `_` becomes file-private, never exported: c03 and c04 print 5,
and a program's own `_p` is its own. 0 of 1,605 measured files use `as` and the suite has two
(t60, t72); both keep passing.

## What changes in the suite

Expected to change when the rule lands (each needs its expectation rewritten, test first):
t491 (own definition beside an import's: becomes a refusal), t494 (one text in two files: two
definitions), t496's second half (a function named like an import's foreign: refusal), t497
(locals shadowing an imported name: refusal), t506 (transitive reach: refusal), t270, and any
case whose program defines `cat`. t492, t493, t495, t498 to t505, t507 to t518 are unaffected in
outcome; their messages may move from the use to the definition.

## Implementation plan (not started)

Test first throughout: each step turns its expected-fail cases into suite tests that fail on the
step's parent, through `./rail_native test`, then the fix, the gate (self, suite, self, `cmp`),
and the corpus comparison of #219 (no program without a clash changes).

1. **Cycle refusal** in the import walk (`pprog_at`, `tools/compile.rail`). c28. Small.
2. **Scope per file** in `mod_resolve`: record each file's direct imports and its `as` prefix
   (the import merge already knows them). No behaviour change; gate only. Medium.
3. **`_` and `as M` on the resolver**: drop the prefixing rename of `as` in the import merge
   and the `_` filter; the scope builder adds `M_e` and skips `_` names. c01 to c06. Medium.
4. **The definition check**: own top-level and local binders against builtins and direct
   imports' exports; the runtime-label list joins the builtin set (c19, c20). c06 to c11, c15,
   c19, c20, c23, c27, c30. Rewrites t491, t494, t496, t497, t270. Medium; the `cat` corpus
   count is measured before, and the fix-it named in the message.
5. **Direct-only visibility**: first move the 13 upward names of `tools/types.rail` (one seed
   rebuild, behaviour unchanged, `rail asm` equal over the tree), add the 29 missing stdlib
   import lines (`stdlib_alone` gate), then switch the use check to direct scope. c12, c13, c14,
   c18; rewrites t506. Largest: one to two sessions, two seed rebuilds.
6. Messages: the definition-site errors name the importing file, never `main.rail` for a
   library (c08); `rail types` and `infer` print the resolver's errors; docs
   (`language-reference.md` Import System, `NAMESPACES_DESIGN.md` 7 and 8, CLAUDE.md).

Expected effort: steps 1 to 4 about one session with reviews; step 5 one to two more. Each step
is its own PR.

## Owner decisions still open

- The `cat` exemption: remove (recommended) or keep as the one written exception.
- A local binder that shadows a visible top-level name (c11, c30): refused (the rule) or refused
  only when called (today's builtin rule). The rule's version needs a corpus count first: how
  many programs bind a parameter named like an imported function.
- The label prefix for user functions, which would make c19 to c21 legal instead of refused.
