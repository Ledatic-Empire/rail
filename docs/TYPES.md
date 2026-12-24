# Types in Rail

Rail's code generator decides how to represent every value: a tagged int, a heap pointer,
or a raw double in a register. Until 2026-09-22 it decided by **guessing**, with more than
a thousand lines of call-site heuristics in `tools/compile.rail` (`argf_scan`, `hofpos`,
the `rmap` fixpoint). Many entries in `tools/fuzz/known/` are places where a guess was wrong
and the program printed a wrong answer without an error.

Those passes are gone. `tools/types.rail` infers types (Hindley-Milner with a `dyn` escape
hatch, no annotations needed), and codegen reads its representation decisions from them.

Since 2026-12-05 the same inference is a **gate**: a program whose types clash does not
compile. The next section says what is refused, what is accepted and how a program says
that a value is dynamically typed.

## The type gate

Every compile (`./rail_native file.rail`, `run`, `asm`, `linux`, `x86`, the suite and the
self-compile) runs one round of inference over the program as written, imports included,
and stops at the first set of clashes:

```
prog.rail:2:8: error: in main: argument 1 of `f "a"` is str but int is expected
1 type error(s)
```

The position is the start of the expression the clash is in, in the file that holds it (an
error inside an imported module names that module). `./rail_native types file.rail` prints
every function's type and the same errors, and exits 1 when there are any.

**Refused** (each is a test, t340 to t362 in the suite, with its line and column pinned):

| the program | the message |
|---|---|
| a value of one type where a function, builtin or constructor field takes another (`to_int "42"` also says `parse_int reads an int from a string`, t476) | `argument 1 of ... is str but int is expected` |
| `+ - * / %` or an ordering on values that are not numbers (or strings, for `+` and the orderings) | `mixes str and int`, `does arithmetic on bool`, `orders [int]` |
| a parameter used as a number, whichever number, passed something else | `is str where a number is expected` |
| a float where the callee's own type says int (`inc x = x + 1`, `inc 2.5`; `str_sub s 1.5 2`) | `is float but int is expected` |
| `==` between two types that cannot be equal | `compares str with int (never equal)` |
| a condition, a guard or a side of `&&` / `||` that is not a bool | `condition ... is str, not a bool` |
| an `if` or `match` whose branches have different types | `else-branch ... is int where str is expected` |
| a list literal or an array whose values have different types | `list element ...`, `stored value ...` |
| an array index or length that is not an int, a non-array read as one | `index of ... is str, not an int` |
| a call of something that is not a function, a closure given the wrong number of arguments | `calls a value of type int, not a function` |
| a tuple pattern or a constructor pattern against another type | `is int, destructured as a 2-tuple` |
| `arr_set` or `float_arr_set` whose target is a function with no parameters (t383: the name is evaluated again at every use, so the write is lost) | `writes into a new value: ... make it once (let a = g) and pass it` |
| `split` with a string literal delimiter that is not one byte (t460, t461: the runtime reads only its first byte, so `split "::" s` split at `:` and `split "" s` never split; `"\n"` is one byte, a computed delimiter is not judged) | `` split uses only the first byte of its delimiter; write `str_split "::" s` ``, `an empty delimiter never splits` |
| a call to a local (parameter, `let`, lambda parameter, pattern variable) named like a builtin, a constructor or a declared foreign function (t467, t479: the code generator answers a call by those names before any local, while this checker types it as the local; a local named like a top-level function answers its own calls; a local named like a builtin or a foreign function used as a value is accepted) | `` `length` is a local here, but a call by that name reaches the builtin `length` ... rename the local `` (or `the constructor`, `the declared foreign function`) |

**Accepted**, because the language defines it:

- **Numbers promote.** An int is accepted where a float is expected: as an argument, a
  constructor field, a branch of a merge, an operand. Where a function leaves a parameter
  open (`add x y = x + y`) an int and a float may meet, as they may in `x + y` itself. The
  other direction is an error: a float where the callee's own type says int.
- **0 is null.** Any value may be compared with a literal `0` (`if arr_get a i == 0`), and
  `arr_new n 0` says nothing about the element type. A stored `0` is an int.
- **Strings concatenate with `+` and have an order** (`"abc" < "abd"`).
- **An int is accepted as a condition** (`if n then ..`).

**`dyn x` is how a program says a value is dynamically typed.** It is `x`, it compiles to
nothing, and the checker reads it as `dyn`: accepted anywhere, and whatever is read out of
it is `dyn` too. Nothing becomes `dyn` in silence any more; before the gate a list like
`["num", 5]` and an array used as a record were quietly `[dyn]` and `arr dyn`.

```rail
let rec = arr_new 3 (dyn 0)        -- an array used as a record: its slots hold different types
let v = ["num", dyn 5, "5"]        -- a tagged value: one element marked makes the list [dyn]
let n = arr_get (dyn store) 2      -- a record that arrives as a parameter
```

`dyn` is for code that is dynamic on purpose. The standard library uses none: a function
that returns several values returns a tuple (`stdlib/tuple.rail` has `tN_K` for one field
of an N-tuple), a JSON value is the declared type `Json`, and state that is written in place
is a tuple of single-typed arrays behind accessors (the HTTPS session, the chunked-body
state).

**Declared types are parametric** (2026-12-06). A placeholder name among a type's fields is a
parameter of the type, so `type Opt = | Some v | None` declares `Opt a`: `Some 3` is
`Opt int`, a match on it binds `v` at `int`, and `unwrap : (Opt a, a) -> a`. What goes into a
constructor is checked where it comes out (`unb (B "a") - 1` is refused). A field that
holds its own type names it (`| Node Tree v Tree`); left as a placeholder it would make a
type that contains itself, which is refused with that advice. A field type nothing declares
(`| Node Tre int`) is refused. Section "Typed constructor fields" has the rest.

**The boundaries, and what is checked at each.** A `foreign` function's parameters have no
Rail types, so its arguments are only held to what C can take: a list, a tuple, a closure or
a constructed value is refused. A channel, a fiber, a mutex and a counted block are `ptr`
handles and are checked as such; what travels through a channel or comes back from a fiber
(`recv`, `fiber_await`, `join_thread`) is `dyn`, because one channel carries any value.
A field declared `dyn` (`| Box dyn`) is dynamic because it says so.

**What it found the day it was switched on** (2026-12-05, every tracked `.rail` file):
the LSP server (since removed from the tree) named a parameter `json_str` and then called it (a string, called);
`tools/test/ftell_read_smoke.rail` read the string `read_file_bytes` returns as an array
and had died by signal since 2026-11-18; three drivers handed the assembler a list where it
takes its label table; and 60 places in the stdlib built a record in an array of mixed types.
Those are tuples now, and four records that are written in place (the Ed25519 point, the
ServerHello scan, the chunked-body state, the HTTPS session) are single-typed arrays; the
conversion found that the LSP server spliced a parsed JSON value into text where its
encoding belonged.

```
./rail_native types program.rail
```

prints a type for every top-level function, every place the program cannot have one, and a
line saying how many parameters and results codegen gives a static representation:

```
--- examples/quicksort.rail ---
  showNum : a -> str
  filterLeq : ([a], a) -> [a]
  filterGt : ([a], a) -> [a]
  qsort : [a] -> [a]
  main : () -> int
functions: 5, fully static: 5, type errors: 0, heterogeneous literals: 0
codegen: settled after 2 rounds; 3 of 6 parameters and 5 of 5 results have a static representation
```

## The type language

`int float str bool dyn`, lists `[t]`, tuples `(t1, t2)`, n-ary functions `(t1, t2) -> r`
(Rail has no partial application, so a function's arity is part of its type), named ADTs,
arrays `arr t`, float arrays `farr`, foreign pointers `ptr`.

Top-level functions are generalized per strongly connected group of the call graph, callees
first, so helpers are polymorphic:

```
rev_acc : ([a], [a]) -> [a]
compose : (a -> b, c -> a) -> c -> b
efind   : (a, [(a, int)]) -> int
tokenize : str -> [(str, str)]
```

## Where `dyn` comes from, and why it wins merges

Rail is dynamically typed at run time, and a lot of real Rail code relies on it. `dyn` is how
the checker says "this is only known at run time":

- **A merge is a join; passing an argument only needs consistency.** When two possible values
  meet (the branches of an `if` or `match`, the elements of a list literal, the values written
  into an array), the result is the least precise of the two, so a string on one side and
  `dyn` on the other is `dyn`. When an argument is passed, `dyn` is simply accepted. Using
  consistency for merges would let the first concrete type win and claim a type the value
  does not have.
- **A list or array whose elements differ is `[dyn]` / `arr dyn`** for codegen, and a type
  error for the gate unless an element is marked `dyn` (an int beside a float is only
  counted, in the report's "heterogeneous literals").
- **A foreign argument is `dyn`**, except that a foreign function returning `float` takes
  floats, because codegen converts every argument of such a call to a double. A constructor
  field is `dyn` only when it is declared `dyn`; a placeholder name is a parameter of the
  type and a type name is that type (next section).
- **An array's element type is a variable that a store can widen.** A read returns that
  variable itself, not a copy of what it holds, so a value read before a store of another
  kind follows the array to `dyn`. An array handed to a function is checked both ways (the
  callee may store into it), and one that reaches `dyn` can be written with anything, so its
  element type becomes `dyn`. `arr_new n 0` says nothing about the element type (`0` is Rail's
  null).
- **An int promotes into a float context.** `0.0 +. n` with `n` an int is legal Rail, so a float
  operand never forces the variable next to it to be float (`half x = x /. 2.0` is
  `a -> float`). An int literal does pin a variable to int (`n <= 1`), which keeps counters
  precise (`fact : int -> int`). A float operand makes any arithmetic a float whatever the other
  side holds (the runtime reads a string as 0.0); an int beside `dyn` may be a float, so it is
  `dyn`.

## Typed constructor fields

A field may name its type: `int`, `float`, `str`, `bool`, `dyn`, a type the program declares,
`[t]` for a list of `t`, `(arr t)` for an array of `t`, or `(t1, t2)` for a tuple. Any other
lowercase name is a parameter of the type being declared, the same parameter wherever the
name repeats (`| Pair a a` holds two values of one type; `| MapNode key value Map Map` is
`Map key value`). A type has at most 32 parameters; a use of another declared type inside a
field says nothing about that type's parameters, so they are `dyn` there.

```rail
type Expr = | Num int | Add Expr Expr | Neg Expr | Many [Expr] | Name str
eval e = match e
  | Num n -> n
  | Add a b -> eval a + eval b
  ...
```

infers `eval : Expr -> int`: a match binds each field at its declared type. Every construction
is a flow into the fields' types, checked like an argument; one that passes another type is a
type error and the program is refused (since 2026-12-05; until then the field fell back to
`dyn` and the program ran). A
constructor named as a value (`map Some xs`), or given fewer arguments than it has fields,
builds through a closure the checks cannot see: the arguments it is given are checked, the
value it builds has `dyn` parameters, and for codegen its fields are forced to `dyn`.

## How codegen uses the types

Each parameter gets a **kind**: float (it arrives as raw float bits), int, a heap value, or
anything. A parameter whose type is concrete takes that type's kind. A polymorphic one
(`square x = x * x : a -> a`) takes the join of what its direct call sites pass, where an
argument whose type is the calling function's own polymorphic parameter contributes that
parameter's kind: one compiled body serves every call. A result is raw float bits when its
type is float, or when it is a parameter's variable and that parameter's kind is float.

A claim codegen acts on must hold for every value that can reach it, because the garbage
collector skips a slot it believes holds an int and a raw-float parameter reads its bits as a
double. So inference runs in **rounds**. After each round every flow of a value into a typed
slot is checked: arguments into parameters, a function's body into its result, and, inside a
function type, the other way round (whoever holds a closure calls it with its own values).
Where `dyn`, or a clashing type, reaches a slot that claims a type, the slot's owner is forced
to `dyn` and the program is inferred again:

| what reaches the slot | what is forced |
|---|---|
| a user fn's parameter | that parameter |
| a lambda's parameter | that lambda's parameters |
| a builtin or closure call whose result depends on its arguments | that call's result |
| a function's result, from its body | that result |
| a user fn named as a value (it is called with generic arguments) | all its parameters |
| an array made by `arr_new`, from a callee that stores into it | that array |
| a constructor's declared field | that field |

Rounds stop when one forces nothing new. When they do not settle (a cap of 60), every
parameter is generic and no result is raw: the generic representation is always correct.
Type errors are handled by the same check, since a clash is a bad flow.

## What changed when codegen moved to the types (2026-09-22)

- **The self-compile takes about 5 s instead of 20.** The call-site passes cost 16.6 s of it;
  inference with its rounds takes 1.6 s on the compiler's own source (11 rounds).
- **`float_arr_map` with a named function works.** Naming a float-returning function was read as
  naming a float constant, so the closure pointer was boxed as a double before the call (a bus
  error, t219). Float constants now carry their own marker.
- **Results the types prove float leave as raw bits** even when the body's code does not produce
  them raw (`head` of a `[float]`); the MHD kernel's `mk_pressure`, which its flux functions
  call per cell, is one.
- **Where `dyn` reaches a parameter, it stays generic.** The call-site passes called `lr * wd`
  an int (arithmetic on two unknowns defaulted to int) and `x - 1` on a value out of an
  untyped list an int; the types say `dyn`, which is what those values are.
- **The compiled output is unchanged in behaviour.** 104 runnable programs in the tree (every
  file whose code and imports stay inside the process) print the same with both compilers;
  the suite, the known-miscompile corpus and the semantic fuzzer's CI seed pass; four wider
  fuzzer seeds failed the same cases with both compilers (a lambda applied straight to a float,
  and `%` on floats), fixed right after, and now pass 464 of 464 each. 148 of the 474 files that
  compile produce byte-identical assembly.

## What the types find (2026-09-22, every tracked `.rail` file)

- **301 of 487 files type-check with no errors.** Across all files, 87.7% of function signatures
  (53,524 of 61,058, counting imported modules once per importer) are fully static. (The
  stage-0 figure, 89%, was also counted across all files.)
- **Codegen gives a static representation to 47% of parameters and 86% of results** across
  the tree. 209 files settle in one round; the most any file needs is 18.
- **The compiler itself** (`tools/compile.rail`, 1,349 functions): 1,227 signatures are fully
  static, and it has 1,720 type errors (stage 0 traced 91% of its 1,685 to one idiom). The AST is lists like
  `["O", op, left, right]` that mix a string tag with sub-trees, so a function that reads
  `head node == "O"` and later passes an element on as a node cannot have a type. That code is
  dynamically typed as written; typing it means giving the AST an ADT. Codegen settles after
  11 rounds with 1,161 of 3,106 parameters static.
- The other recurring idiom is **an array used as a record** (slot 0 an array, slot 2 an
  int), read at different types in one function.

## What comes next

1. **Type the compiler: done (2026-09-23).** `rail types tools/compile.rail` reports zero
   errors, down from 1,739. The syntax tree is a set of data types (`tools/ast.rail`) that the
   parser builds and every pass reads: the type checker, the code generators (ARM64, x86;
   wasm and `rail safe` until 2026-10-21), the checks, the optimizer and the auth synthesis. The linker's, assembler's and SHA-256's records are tuples and a `ShaSt` type.
   Codegen gives 3,204 of the compiler's 3,524 parameters (91%) and 1,499 of its 1,563 results
   a static representation; when phase C began it was 1,161 of 3,106 parameters (37%). Typing
   it found the defects fixed in #94 and #98 (CHANGELOG, Fixed).
2. **Check: done (2026-12-05).** Type errors are compile errors (the type gate, above). Code
   that relies on a dynamic idiom says so with `dyn`. Variables carry a class where an
   operator needs a number without saying which (`x * x`), so `sq "ab"` is refused though
   `sq : a -> a`. Declared types are parametric since 2026-12-06 (`Some v` is `Opt a`), so
   what a constructor holds is checked. Still open: a program cannot write a type for a
   function or for a foreign parameter, and a channel has no element type.
3. **What types make possible.** Structural `==` on lists, tuples and ADTs (today it compares
   tag bytes), constructors as function values (today a crash), partial application, `show`
   on anything, float parameters through closures, and error messages that name types.
