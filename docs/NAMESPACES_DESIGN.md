# Names that belong to their module: a design, decided for approach 1a

Status: **design only**. Nothing in this document is implemented. It states the problem as
measured on master `07ed2b1` (2026-12-11), two approaches, what each breaks, a migration that
keeps the suite green at every step, and what each costs in the self-hosting compiler.

Decided 2026-12-12 by the owner: **approach 1a** (section 4), module-local names with everything
exported when a file has no `export` line, built after the interim guard of section 3. The guard
is on branch `usability/b-diagnostics`. Nothing of approach 1a is implemented yet; it is a branch
of its own, after the guard merges.

How the numbers were made: every count below was measured on that commit with the seed in the
tree (`rail_native`, sha256 `b6ce8298...ddd82`), by compiling probe programs with a private
`--out-prefix` and by walking the import closure of each file. Counts of reference sites come
from a token scan with a local-binder filter and are upper bounds, not syntax-tree counts.

## 1. What happens today

A top-level name is a bare string in one flat space. After parsing, nothing records which
file a name came from. Five small programs show what that costs. Each compiles, links and
exits 0 unless noted.

| Program | Result |
|---|---|
| `import "stdlib/sha256.rail"`, then its own `hex_digit c = 7`, prints `sha256_hex "abc"` | a WARNING, then a wrong digest (`a74bc638...` where `ba7816bf...` is right) |
| the same with `hex_digit` defined above the import line | the WARNING, the right digest, and the program's own call `hex_digit 48` prints 0: the library's definition replaced the program's |
| two imports that each define `helper` with different bodies | no warning; both libraries call the same `helper` (prints 50 and 50 where 6 and 50 is right) |
| two imports that each define a constructor `Box` | no warning, no type error; prints 12 and 0 |
| a program that defines `strlen s = 42` | links, then dies with a segmentation fault: the runtime's own `bl _strlen` reaches the program's function |

### Root cause

No module identity survives parsing, and the passes that follow disagree about duplicates.

- **Splice.** `pprog_at` (`tools/compile.rail`) parses each import and merges its declarations
  ahead of the rest of the program (`import_merge`). The merge drops a later declaration only
  when its name and whole body are identical (`decl_key`); a different body under the same
  name is kept.
- **Bare strings.** A declaration is `DFn str [str] Node` (`tools/ast.rail`). An imported
  function body carries its file in an `NSrc` wrapper, used for error positions and stripped
  before code generation. Types, constructors and foreign declarations carry no source.
- **Three passes, three winners.** The arity check takes the first definition of a name
  (`get_arities`, `afind`). The type gate takes the last (`hm_index` conses, `efind` returns
  the newest). The in-process assembler takes the last label and never refuses a duplicate
  (`asm_insert`, `asm_scan_bucket` in `tools/v5/asm.rail`).
- **A guard that was lost.** Until the toolchain stopped calling the system assembler
  (2026-10-21), a duplicate label was an assembler error. The comment on `import_merge` still
  says "a real conflict still fails". It no longer does: the system `as`, given the assembly
  of the first program above, refuses it with `symbol '_hex_digit' is already defined`.
- **One label space.** A function's symbol is `_` plus its name, the same space as the
  runtime's labels (180 of them, 36 without a `rail_` prefix) and the C library imports.
- **The one diagnostic.** `warn_shadowed` (t270) reads the main file's source lines, warns
  without failing, and runs only for the file driver and `x86`. It does not see two imports
  colliding, constructors, or runtime names, and it does not run for `linux`, the suite or
  the self-compile.

### What already exists, and is broken

- `import "lib.rail" as M` renames the library's declarations to `M_name` but not the
  references inside their bodies, so any library whose functions call each other fails to
  link. The example in `docs/language-reference.md` (`import "stdlib/math.rail" as M`) is
  refused with four undefined identifiers.
- A top-level name that starts with `_` is dropped from an import, even when the library's own
  functions call it.
- Neither form is used by any program measured (0 of 1,605 files); the suite exercises them on
  leaf libraries only (t60, t72).
- `module` and `export` are reserved keywords with no meaning. A `.` directly after an
  identifier is a lexer error. All three are free to take a meaning.

### Size

| Measure | Count |
|---|---|
| stdlib modules | 65 |
| top-level functions in stdlib | 1,510 (plus 6 types, 12 constructors, 49 distinct foreign names) |
| names defined by two stdlib modules | 0 (the `stdlib_alone` gate enforces it) |
| stdlib functions that carry their module's prefix | 1,077 of 1,510 (71%); `list` 9%, `bytes` 18%, `string` 22% |
| stdlib modules that use a name from another module | 45 of 65: 197 names, 1,338 reference sites |
| module-to-provider pairs reached only through another import | 29 of 124 (9 modules, the TLS stack mostly) |
| the compiler's import closure | 16 files (3 generated), 1,832 names, 2,189 cross-file reference sites |
| names `tools/types.rail` uses that only its importer `tools/compile.rail` defines | 11 |
| program files measured, in and out of tree | 1,605; 406 have imports |
| of those, files that redefine a name of a stdlib module they import | 4: two are the exempt `cat` idiom, two are real (`tools/lsp_server.rail` overrides `json_escape` and so changes `json_encode`; one out-of-tree program overrides `take` and `any`) |
| files that define at least one name some stdlib module also defines | 356 (`nth` 139, `cat` 89, `insert` 57, `drop` 40, `take` 39) |
| builtin names (a reserved global list that grows) | 86, plus 13 float builtins; adding `parse_int` on 2026-11-19 made 39 out-of-tree programs that defined it stop compiling |

## 2. Constraints any design must meet

1. **Bootstrap.** The seed must parse every construct the compiler's 16-file closure uses. Six
   of those files are stdlib modules (`codesign`, `codebuf`, `macho`, `sha256`, `bytes`,
   `file`). New syntax therefore lands in two steps: the compiler learns it while no closure
   file uses it and the seed is rebuilt to its fixed point; only then may a closure file use
   it, which is a second rebuild (`docs/COMPILER_BOOTSTRAP.md`).
2. **Declaration order fixes the seed's bytes.** A new import edge inside the closure moves
   the seed even when nothing else changes.
3. **`tools/types.rail` leans upward** on 11 names of its importer. Per-module visibility
   cannot land before those move down, and an import the other way would be a cycle.
4. **An import cycle hangs the compiler** today (measured: no output after 8 s). Cycle
   detection exists only in the `stdlib_alone` gate.
5. **A diamond import must define its library once** (t237).
6. **Constructor names are printed by `show`** from the constructor tables: they keep their
   source spelling in the binary.
7. **Foreign names are C symbols and `_main` is the entry**: both stay unmangled.
8. **Builtins answer before any user function** in code generation. Either they stay a global
   reserved list, or a module's own definition must be made to win inside that module.
9. **Suite tests tied to today's behaviour**: t47, t60, t71, t72 (imports and `as`), t237
   (diamond), t269 (resolution), t270 (the shadow warning's text), t287 and t292 (builtin
   names), t339 and t366 (an import error names its file).
10. **Function names do not reach the binary.** Renaming a function in a small program leaves
    the Mach-O byte-identical (the symbol table holds `_main` and the imports only). A change
    that only renames should therefore leave the seed's bytes alone. This was measured on a
    small program, not on the compiler.

## 3. The interim guard: one definition per name, enforced

This is the cheap step, and it is part of the diagnostics work, not of this design. It keeps
the flat space and makes every collision a compile error that names both definitions and the
fix, in place of a silent pick:

- a declaration-level check over the merged declarations (program against import, import
  against import, twice in one file), which replaces the text scan of `warn_shadowed`;
- a constructor defined twice;
- a duplicate label refused in `asm_insert`, which restores what the system assembler did and
  also catches a program name that equals a runtime or C library name, and a label collision
  in a linked `.s` file.

It makes all five programs of section 1 fail loudly. It does not make them work: a user must
still rename `hex_digit`, and every new builtin or stdlib name can still break a program that
already used the name. Measured cost to existing programs: `tools/lsp_server.rail` and one
out-of-tree program must rename; one other file in 377 compiled had a duplicate label (the
same `lsp_server`).

**How the guard and the two approaches relate.** The guard enforces the invariant the flat
space silently assumed. Approach 1 then removes the need for most of its errors (a module's
own `hex_digit` becomes legal and local), and approach 2 makes them impossible by spelling.
The guard is still the rule that remains afterwards: one definition per name *inside a
module*, and an error where an unqualified name could mean two imports. Its
declaration-level pass, which already knows each declaration's file, is the first half of
either resolver. A program accepted under the guard stays accepted, with the same meaning,
under both approaches: every surviving program has unique names, so giving names an owner
changes nothing for it.

## 4. Approach 1: module-local names, with `export` to narrow

**Semantics.** Each file is a module, identified by its resolved path. Inside module M a name
resolves first to M's own definition, then to a name exported by a module M imports. A file
with no `export` line exports everything it defines (today's behaviour). `export a b c`
narrows it. Two imports that export one name are an error at the use that could mean either,
with both files named. Call sites keep their spelling: `hex_to_bytes s`, not
`bytes.hex_to_bytes s`.

A sub-decision: whether the default with no `export` line stays "everything" (1a, breaks
nothing) or flips to "nothing" (1b, private by default, which needs an export line in all 65
stdlib modules and in every library file of every program before the flip).

**Implementation.** One pass between parsing and everything else gives each top-level name a
unique internal string (its module and its name, joined by a separator no source name can
contain) and rewrites each reference to the internal string of the definition it resolves to.
The type gate, the arity check, code generation and the assembler stay string-keyed and
unchanged: they simply never see two equal strings again. `_main` and foreign names are left
alone; constructors keep their source spelling in the tables `show` prints; messages demangle.
User functions get a label prefix the runtime never uses, which also ends the `strlen`
collision. `import ... as M` and the `_` rule are rebuilt on the resolver (references
rewritten), or deleted.

**What it breaks.**
- A program that redefines a library's function *in order to change the library's behaviour*
  (the `json_escape` override). Under module-local names the library keeps its own. Such a
  program must pass the behaviour in, or copy the function it wants changed.
- `tools/types.rail`'s 11 upward uses, until they move.
- With "direct imports only" visibility: the 29 transitive-only pairs. Keeping transitive
  visibility at first breaks none; tightening it later is a separate, mechanical step (add
  the missing import lines, as was done for the 18 modules in 2026-10).
- The REPL, if it relies on a later definition replacing an earlier one in the same text
  (not measured).
- `stdlib_alone`'s duplicate-name rule, which becomes a rule about exported names.

**Migration, suite green at every step.**
1. The interim guard (section 3) lands. Every program that still compiles has unique names.
2. Move the 11 helpers `tools/types.rail` takes from its importer down into `tools/ast.rail`
   or a small utility module. A refactor: the seed moves once (declaration order), behaviour
   does not. Gate: the suite, the fixed point, and `rail asm` equality over every tracked
   program before and after.
3. Record the source module on every declaration (functions have `NSrc`; add it for types,
   constructors and foreign declarations). No behaviour change. Same gate.
4. Turn on the resolver with the rule "own definition first, then imports' exports, all
   exported". For every program that compiled after step 1 this is the identity, because
   names are unique. New tests: the five programs of section 1 now print the right answers,
   and an ambiguous use is an error naming both files. t270 changes from an error back to a
   passing program. Gate as above, plus: the seed is expected to be byte-identical across
   this step if constraint 10 holds for the compiler; if it is not, that is a finding to
   explain before going on.
5. Teach the parser `export` while no file in the compiler's closure uses it. Rebuild the
   seed to its fixed point.
6. Add `export` lines to stdlib modules, a module at a time, each one gated by `stdlib_alone`
   and the suite. Closure modules last, with their own rebuild.
7. Rebuild or delete `import ... as` and the `_` rule; correct `docs/language-reference.md`,
   `docs/stdlib.md`, `docs/builtins.md`, `grammar/rail.ebnf` and the tree-sitter grammar.

No step rewrites a call site in any program.

**Cost in the compiler.** A resolver and rename pass in `tools/compile.rail` (two entry
points: the file driver and `compile_program`); module identity on three more declaration
kinds in `tools/ast.rail`; demangling in about five message families (the type gate's
"in <fn>", arity, did-you-mean, link refusal, the collision errors); `export` in the
declaration parser; the moves out of `tools/types.rail`; cycle detection in the import
walk (needed anyway); updates to `tools/docs/gen_stdlib_ref.rail`, `tools/lsp_server.rail`
(go-to-definition across imports), `tools/verify/stdlib_alone.rail`, `docs/COMPILER_TOUR.md`
and its gate. Two seed rebuilds for syntax (steps 5 and 6), one for the refactor (step 2).
Synthesized declarations (the `auth` digest functions, the injected `parse_float` library)
need an owning module and a rule for the bare global names they call today.

## 5. Approach 2: qualified names

**Semantics.** An import binds a qualifier: the file's stem by default, `as Q` to choose
another. A name from another module is written `Q.name`. An unqualified name means the
module's own definitions (and builtins) only. Exports come from an `export` list or from a
naming rule. The lexer reads identifier, `.`, identifier as one qualified reference; that
spelling is a lexer error today, so no existing program changes meaning.

**What it gives that approach 1 does not.** Every reference says where it comes from, to the
reader and to the tools, and an ambiguous use cannot be written.

**What it breaks.** Every unqualified cross-module reference: about 1,338 sites inside
stdlib, 2,189 inside the compiler's closure, and up to 6,954 sites in 284 importing program
files, plus 198 code fences in the docs and 66 suite programs with imports. Also the two
editor grammars and the LSP.

**Migration, suite green at every step.** Approach 2 needs everything approach 1 builds (the
resolver is the same) and then:
1. Steps 1 to 4 of approach 1.
2. Teach the lexer and parser `Q.name` while no closure file uses it; both spellings are
   accepted and mean the same definition. Rebuild the seed.
3. Write the rewriter, in Rail, on the compiler's own resolver: it qualifies every
   cross-module reference in a file and changes nothing else. Its proof is the one the
   formatter uses: the token stream differs only at the rewritten references, and `rail asm`
   output is byte-identical before and after for every file.
4. Rewrite stdlib a module at a time, then the tools, then the compiler's closure (a rebuild
   per batch of closure files), then the suite's embedded programs and the docs.
5. Only then make an unqualified cross-module reference an error, behind a release note, with
   the rewriter as the named fix.

Between steps 2 and 5 the language is approach 1 with an optional prefix, and the work can
stop at any point without leaving the tree inconsistent.

**Cost in the compiler.** All of approach 1, plus: the lexer and the application parser
(`.` beside the dotted float operators and float literals), a qualifier table per module,
the rewriter, the grammars, `.` completion in the LSP, the docs generator, and about three
more seed rebuilds. The larger cost is outside the compiler: every Rail program in existence
is rewritten once.

## 6. Side by side

| | Guard only (section 3) | Approach 1 | Approach 2 |
|---|---|---|---|
| The five programs of section 1 | refused, with both definitions named | print the right answers | cannot be written ambiguously |
| A user may name a helper `hex_digit` | no | yes | yes |
| A new stdlib or builtin name can break a program | yes | stdlib: no; builtin: yes unless own definitions are made to win | same as approach 1 |
| A reference says where it comes from | no | no | yes |
| Existing call sites rewritten | 0 | 0 | about 10,000, by a tool |
| Programs that must change | 2 measured | the override pattern only (1 in tree) | all that import |
| New syntax | none | `export` (keyword already reserved) | `export`, `Q.name` |
| Seed rebuilds | 1 | about 3 | about 6 |
| Reversible midway | yes | yes, at every step | yes until step 5 |

## 7. What is settled, and what is not

- **Settled (2026-12-12): approach 1, after the guard, with 1a**, export everything by default.
  Approach 1 is the smaller change and can be stopped at any step; approach 2 is approach 1 plus
  a spelling rule and a rewrite of every program, and can still follow 1. If it ever does, the
  names the compiler makes up must move off the '.' first: since `usability/d-fmt` they are
  spelled with one (`f.grad_elt`, `.m3`) precisely because no program can write it, and `Q.name`
  would make '.' writable.
- **Builtins.** Whether a module's own definition should beat a builtin of the same name
  inside that module. Today a builtin name is refused at top level (t292) and the list grows.
- **Direct-import-only visibility**, and when.
- **Package names** for anything installed by `rail get`: two repositories with one name
  collide in the package directory, and a bare import cannot say `user/repo`. A module design
  decides how a dependency is named in source.

Not measured, and needed before step 4 of either approach: whether a rename-only pass leaves
the compiler's own seed byte-identical; how the REPL behaves when a name is defined twice;
what the Linux and x86-64 paths do with a duplicate label (their system assemblers should
refuse it); duplicate labels in out-of-tree corpora that were only scanned, not compiled.
