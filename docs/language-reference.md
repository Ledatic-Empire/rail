# Rail Language Reference

Complete syntax and semantics reference for Rail. The current release is the `Release` row of [STATUS.md](STATUS.md), which is measured, not typed; the grammar as the parser reads it is `grammar/rail.ebnf`, and `COMPILER_TOUR.md` walks the compiler that implements this document.

## Program Structure

A Rail program consists of:

1. Zero or more `import` declarations
2. Zero or more `type` declarations
3. Zero or more `foreign` declarations
4. Zero or more function definitions
5. A `main` function that returns an integer

```rail
import "stdlib/math.rail"

type Option = | Some x | None

foreign strlen s

double x = x * 2

main =
  let _ = print (show (double 21))
  0
```

## Names the compiler makes up

The names the compiler makes up for itself (the binder of a match on an expression, its
markers, lambda labels, the helpers `#grad` and `auth` types add, the `f.contract` that holds
the body of a function with an `ensures` clause) each have a `.`, which no
identifier has, so no name a program writes can meet one (t445, t446). The names you call stay
identifiers: `f__grad`, `f__rgrad`, `f__prove`, `f__verify`, `proj_of_T`, `digest_T`.

## Comments

Line comments start with `--`:

```rail
-- This is a comment
main = 42  -- inline comment
```

There are no block comments.

## Layout and formatting

Layout means something in three places, and nowhere else:

1. Whether a newline separates two tokens: inside `(...)` and `[...]` a newline is ignored;
   outside them a function application stops at one (a newline may come before `then`, `else`,
   an arm or a let's body).
2. A line that opens with `(` or `[` continues the line before it when it starts to the right of
   that logical line's first token; a blank or comment line between them ends the continuation.
3. A line that opens with `|` belongs to the innermost open `match` whose arms are not to its
   right: an arm left of a nested match's arms closes that match.

A tab is one column, as a space is. A carriage return outside a string is ignored, so CRLF and
LF sources mean the same; so do one blank line and several. The suite pins these three facts
(t451 to t453) and the match rule (t290).

`rail_native fmt <file.rail> ...` puts each file in the canonical form and prints the name of
each one it changed. `rail_native fmt --check <file.rail> ...` writes nothing, prints the name
of each file that is not canonical and exits 1 if there is one. No option changes the form. The
canonical form changes only whitespace: lines end in LF with no space, tab or CR before it, a tab
outside a string or comment becomes one space, a run of blank lines becomes one, no blank line
opens the file, and the file ends in one newline. The bytes of a string literal never change,
and a comment changes only at the end of its line. A file with no line that is not blank becomes
empty; a carriage return that does not end a line is kept. Before it writes a file, `fmt`
compares the compiler's own tokens for the old and the new text and refuses on any difference.
It does not choose indentation, spacing within a line or line breaks. CI runs `fmt --check` over
every tracked `.rail` file.

A file is written whole or not at all: the new text goes into a temporary beside it, made by
`mktemp` (`name.rail.XXXXXX`) as a copy of the file, so it has the file's owner, group, mode, ACL
and extended attributes (`stat` must agree on the first three before the text goes in), and is
renamed over it. A `fmt` that is killed can leave that temporary behind. Through a symbolic link,
the file the link names is formatted and the link stays a link. `fmt` names and leaves untouched
a file it cannot read, one with a NUL byte (the compiler reads a source only up to one; `--check`
refuses it too), one with a second hard link (a new file would part the names: format a copy
elsewhere and `cp` it over the file, which every link sees), one this user cannot write (its
mode, an ACL or a flag; for example `chmod u+w`), one beside which `mktemp` makes no file (its
message is shown) and one whose owner or group no copy this user makes can have (format a copy
elsewhere and `cp` it over the file), and exits 1; the other files are still done.

## Values and Types

Types are inferred, never written, and checked: a program whose types clash is refused at
compile time with `file:line:col: error: ...` (the type gate, `docs/TYPES.md`). An int is
accepted where a float is expected. A value whose type is only known at run time is marked
`dyn x` (a list that mixes types, an array used as a record). Declared types are parametric
(`| Some v` declares `Option a`). A foreign function's arguments are held to what C can take.

### Integers

63-bit signed integers (-4611686018427387904 to 4611686018427387903). Internally stored as tagged
values in a 64-bit word (shifted left by 1, low bit set), which is where the 64th bit goes.
Overflow wraps silently: `4611686018427387903 + 1` is `-4611686018427387904`, and a literal
outside the range wraps the same way.

```rail
42
-7
0
100000
```

Negative literals use the `-` prefix: `-42`. In expressions where this is ambiguous, use parentheses: `10 + (-3)`.

### Floats

64-bit floating point (IEEE 754 double). Stored as heap-allocated tagged objects (tag 6).

```rail
3.14
2.0
0.5
```

Float arithmetic uses the same operators as integers. The compiler dispatches to float operations when it detects float operands.

### Booleans

```rail
true
false
```

Booleans are represented as tagged integers: `true` is 3, `false` is 1. `show` prints `true` or
`false` where the compiler knows the value is a bool (a literal, a comparison, `&&`/`||`/`not`, a
function or name whose type is `bool`); a bool inside a list, tuple or constructed value, or one
reaching `show` through a polymorphic parameter, prints as 1 or 0.

### Strings

Null-terminated C strings (pointers into the data segment or heap).

```rail
"hello, world"
"line one\nline two"
"tab\there"
"quote: \""
"backslash: \\"
"braces: \{and\}"
```

Escape sequences: `\n` (newline), `\t` (tab), `\\` (backslash), `\"` (double quote), `\{` and `\}` (literal braces).

String length is measured by `length`, which counts characters.

### Null

```rail
null
```

Represented as 0. Primarily used in FFI contexts.

### Lists

Cons-cell linked lists. `[]` is the empty list (nil).

```rail
[1, 2, 3]
["a", "b", "c"]
[]
```

Lists are homogeneous by convention but not enforced. Internally, each cons cell is a heap object with tag 1 containing a head and tail pointer. Nil has tag 2.

### Tuples

Fixed-size heterogeneous containers. Heap-allocated with tag 3.

```rail
(10, 20)
("hello", 42, true)
(1, 2, 3)
```

Tuple destructuring:

```rail
let (a, b) = (10, 32)
let (x, y, z) = (1, 2, 3)
```

### Algebraic Data Types (ADTs)

User-defined sum types with constructors. Heap-allocated with tag 5.

```rail
type Option = | Some x | None
type Either = | Left a | Right b
type Tree = | Leaf | Node val Tree Tree
type Color = | Red | Green | Blue
```

Constructors are capitalized (a lowercase name in a pattern is a variable). Each constructor
can take zero or more fields.

A constructor with fields is also a function: it can be passed as a value, and given fewer
arguments than it has fields it is a function of the rest.

```rail
type Pair = | Pair a b

wrapped = map Some [1, 2, 3]         -- [Some 1, Some 2, Some 3]
tens = map (Pair 10) [1, 2]          -- [Pair 10 1, Pair 10 2]
```

A field may declare its type: `int`, `float`, `str`, `bool`, `dyn`, the name of a type the
program declares, `[t]` for a list of `t`, and in parentheses `(arr t)` for an array of `t` or
`(t1, t2)` for a tuple. A field written as any other lowercase name (`x`, `val` above) is a
parameter of the type: `Some 3` is an `Option` of int, and what a match takes out of it is an
int. A field that holds the type itself names it (`Node val Tree Tree`).

```rail
type Expr = | Num int | Add Expr Expr | Neg Expr | Seq [Expr] | Var str
```

A match binds a declared field at its type (`| Num n -> ...` makes `n` an int), so
`rail types` infers `eval : Expr -> int` for an evaluator over `Expr` (see `docs/TYPES.md`).
A construction that passes another type (`Num "x"`) is a type error and the program is refused
(since 2026-12-05).

## Functions

Functions are defined at the top level, before `main`. Parameters follow the function name, separated by spaces:

```rail
double x = x * 2
add a b = a + b
greet name = cat ["Hello, ", name, "!"]
```

Functions with no parameters:

```rail
answer = 42
```

A name with no parameters is still a function: its body runs again at every use. `table =
arr_new 4 0` makes a new array each time `table` is read, so storage meant to be shared is made
once inside a function (`let t = table`) and passed. The compiler refuses `arr_set table 0 7`,
whose write nothing could read.

Recursive functions work naturally:

```rail
factorial n = if n <= 1 then 1 else n * factorial (n - 1)

fib n =
  if n <= 1 then n
  else fib (n - 1) + fib (n - 2)
```

### Contracts: `requires` and `ensures`

A function may state what it needs from its caller and what it promises back, between its
parameters and its `=`:

```rail
safe_div a b requires b != 0 = a / b

clamp x lo hi
  requires lo <= hi
  ensures result >= lo && result <= hi
  = if x < lo then lo else if x > hi then hi else x
```

Each clause is a bool expression over the parameters (and, in an `ensures` clause, `result`,
the value the function returns). Both are checked at run time: every `requires` clause when the
function is entered, every `ensures` clause before it returns. A clause that does not hold stops
the program with `file:line: contract violated: requires b != 0 in safe_div` on stderr and exit
code 1. A self tail call stays a loop: `requires` is checked again on each turn, `ensures` once,
when the loop returns to its caller. The type gate refuses a clause that is not a bool (an int
included), and the parser a function with an `ensures` clause and a parameter named `result`. A program
without a clause compiles to the same assembly as before contracts existed. `requires` and
`ensures` are reserved in a definition's head (not as parameter names); anywhere else they are
ordinary names. The full rules, and what is not checked: [CONTRACTS.md](CONTRACTS.md).

### Tail-Call Optimization

The compiler performs tail-call optimization for self-recursive calls in tail position. This means recursive loops run in constant stack space:

```rail
-- This will NOT stack overflow, even with n = 1000000
loop n = if n == 0 then 42 else loop (n - 1)

-- Accumulator-style recursion is also optimized
sum_acc n acc =
  if n == 0 then acc
  else sum_acc (n - 1) (acc + n)
```

### The `main` Function

`main` is the entry point. It must return an integer (used as the process exit code):

```rail
main =
  let _ = print "hello"
  0
```

If `main` returns a non-zero value, the process exits with that code.

## Let Bindings

`let` binds a value to a name. The binding is followed by the body expression on the next line (indented):

```rail
main =
  let x = 42
  let y = x + 1
  let _ = print (show y)
  0
```

There is no `in` keyword -- the body is simply the next expression after the binding.

Use `let _ = expr` to execute an expression for its side effects and discard the result.

### Tuple Destructuring in Let

```rail
main =
  let (a, b) = (10, 32)
  a + b
```

## Operators

### Arithmetic

| Operator | Description |
|----------|-------------|
| `+` | Addition (integers and strings) |
| `-` | Subtraction |
| `*` | Multiplication |
| `/` | Integer division |
| `%` | Modulo |

The `+` operator on strings performs concatenation (same as `append`).

### Comparison

| Operator | Description |
|----------|-------------|
| `==` | Equal |
| `!=` | Not equal |
| `<` | Less than |
| `>` | Greater than |
| `<=` | Less than or equal |
| `>=` | Greater than or equal |

Comparison works on integers, floats, and strings (string comparison is byte-wise).

`==` and `!=` also compare structure: two lists, tuples or constructed values are equal when
they have the same shape and equal parts (`[1, 2] == [1, 2]`, `Some 1 != Some 2`,
`(1, "a") == (1, "a")`). A function or an array is equal only to itself.

### Logical

| Operator | Description |
|----------|-------------|
| `&&` | Logical AND |
| `\|\|` | Logical OR |
| `not` | Logical NOT (builtin function) |

`&&` and `||` short-circuit (since 2026-11-18): the right operand is evaluated only when the
left one does not settle the answer, so a guard can sit on the left:

```rail
x > 0 && y / x > 2        -- y / x is not evaluated when x is 0
xs != [] && head xs == 1
```

Until that day both sides always ran; code written for the old rule (a nested `if` in place of
`&&`) still means the same thing.

### Pipe Operator

The pipe operator `|>` passes the left-hand value as the last argument to the right-hand function:

```rail
-- x |> f  is equivalent to  f x
[1, 2, 3] |> reverse |> head |> show
```

Pipes chain left to right, enabling a fluent data-flow style.

## Control Flow

### If-Then-Else

```rail
if condition then true_branch else false_branch
```

Both branches are required. `if`/`then`/`else` is an expression that returns a value:

```rail
let result = if x > 0 then "positive" else "non-positive"
```

Multi-line form:

```rail
classify n =
  if n > 0 then "positive"
  else if n < 0 then "negative"
  else "zero"
```

### Pattern Matching

`match` destructures a value against patterns. There is **no** `with` keyword:

```rail
type Option = | Some x | None

getOr opt default = match opt
  | Some x -> x
  | None -> default
```

Each arm starts with `|`, followed by a pattern, `->`, and the body expression.

#### Constructor Patterns

Match against ADT constructors:

```rail
type Tree = | Leaf | Node val Tree Tree

depth tree = match tree
  | Leaf -> 0
  | Node val left right -> 1 + max (depth left) (depth right)
```

A constructor pattern must name a declared constructor and bind at most its fields. A
misspelled constructor (`| Nde v l r ->`) is a compile error, as is binding more fields than the
constructor has.

#### Integer Patterns

```rail
describe n = match n
  | 0 -> "zero"
  | 1 -> "one"
  | _ -> "other"
```

#### Boolean Patterns

```rail
flag b = match b
  | true -> "on"
  | false -> "off"
```

#### String Patterns

```rail
greet lang = match lang
  | "en" -> "Hello"
  | "es" -> "Hola"
  | _ -> "Hi"
```

#### Wildcard and Variable Patterns

`_` matches anything:

```rail
type Color = | Red | Green | Blue

is_red c = match c
  | Red -> true
  | _ -> false
```

A lowercase name matches anything too, and binds the value to that name for the arm's guard and
body. Constructors are capitalized, so a lowercase name is always a variable:

```rail
clamp n = match n
  | 0 -> 0
  | big if big > 100 -> 100
  | other -> other
```

The scrutinee is evaluated once, however many arms bind it.

#### Guards

Match arms can have `if` guards:

```rail
classify n = match n
  | 0 -> "zero"
  | _ if n > 0 -> "positive"
  | _ -> "negative"
```

When a guard is false, matching continues with the next arm; when no arm is left, the program
stops with the no-match trap (exit 1). Guards are compiled by the native ARM64 backend; the x86
backend refuses a program with a guard rather than ignore it.

#### Exhaustiveness Checking

A non-exhaustive match against an ADT is a compile error:

```rail
type Option = | Some x | None

-- error: non-exhaustive match -- missing: None
get opt = match opt
  | Some x -> x
```

## Lambdas and Closures

Anonymous functions use `\param -> body` syntax:

```rail
\x -> x + 1
\name -> cat ["Hello, ", name]
```

### Nested Lambdas

Nested lambdas are supported and are flattened into multi-parameter closures:

```rail
\a -> \b -> a + b
\x -> \y -> \z -> x + y + z
```

Direct application is beta-reduced at compile time:

```rail
(\a -> \b -> a + b) 3 4    -- evaluates to 7
```

Because of the flattening there is no partial application: `\x -> \y -> x + y` is one
two-parameter closure, and calling it with one argument does not return a function. A call to
a name bound by `let` to a lambda is checked against the lambda's parameter count at compile
time, like a call to a named function (`let g = \a -> \b -> a * b` then `g 6` is refused). A
closure that arrives as a parameter is not checked. To return a function from a lambda, bind
it first, and bind the result before calling it (`(adder 5) 10` parses as `adder 5 10`):

```rail
let adder = \x ->
  let g = \y -> x + y
  g
let add5 = adder 5
add5 10    -- 15
```

### Closures

Lambdas capture variables from their enclosing scope, any number of them, and take any
number of parameters up to 15:

```rail
main =
  let offset = 100
  let f = \x -> x + offset
  f 42    -- returns 142
```

A closure is `[4, code, ncap, cap0, cap1, ...]`. The caller passes it in `x15` and branches
through `x16`; the lambda copies its captures out of `x15` into its frame on entry. Until
2026-09-22 the caller loaded the captures into the argument registers instead, which capped
params plus captures at five (two captures inside `map`, one in `filter` and `fold`, none in a
`try` body) and silently read garbage past the cap (`tools/fuzz/known/closure_captures.rail`).

## Import System

Import another Rail file's public definitions:

```rail
import "stdlib/json.rail"
import "stdlib/math.rail"
```

The imported file is tokenized, parsed, and its declarations are spliced into the current compilation. Functions whose names start with `_` are private to their file (below).

Each file is a module, and a function belongs to the file that defines it (since 2026-12-13):

- A file defines a function name once. Two different definitions in one file are a compile
  error that names both lines; the same definition written twice is one.
- A name used in a file means that file's own definition, if it has one. If it has none, the
  name means the definition in the files it imports, directly or through their imports, when
  exactly one of them defines it. When two of them do, the use is a compile error that names
  both files: define your own, or import only one of them. When the file imports none of the
  files that define it and two files elsewhere in the program do, the use is an error too:
  define your own, or import the one you mean. Such an error is said once per function, at the
  expression the use sits in: its line and column are where the innermost expression that
  carries a position starts (as for a type error), so `map helper [1, 2]` is reported at `map`,
  `1 + helper x` at the `1`, and a use on a continuation line at the line its expression starts.
  It is the first such use in the function, but for a pipe: with the name on both sides of a
  `|>`, the place said is the one on the right (a known defect).
- A name defined once in the whole program is seen from every file, as before, the files that
  do not import the one defining it included.
- A file may not define a name that a file it imports directly also defines, differently
  (since 2026-12-18): the name would mean two things there. The error is at the file's own
  definition and names the import's; rename one, or import the file `as M`. A name only a
  deeper import defines is the file's own to define.

So a program that imports `stdlib/sha256.rail` may define `hex_digit` while `stdlib/bytes.rail`, which `sha256` imports, defines its own: the program's
calls reach the program's, and the library's callers (`hex_to_bytes`, and through it
`sha256_hex`) reach the library's. Two libraries may each keep a helper of one name. One file
imported under two spellings (`lib.rail`, `./lib.rail`) is one module.

What stays one space for the whole program: types and constructors (a constructor two files
define differently is a compile error that names both), builtin names (refused as top-level
names), foreign functions (a C symbol keeps its name; a function another file defines under the
same name is that file's own) and the `main` of the file you compile (an imported file's `main`
is that file's own). Some names need one definition where code the compiler generates refers to
them by their spelling, and only where that code is generated; two definitions there are a
compile error that names both files. A function marked `#grad` (its derivative is named after
it). In a program that has an authenticated type and defines `sha256_hex` (the programs for
which provers and verifiers are made): a function one of whose definitions has the traversal
shape, a body that is `match unauth <parameter>` (its prover and verifier are named after it,
`<name>__prove` and `<name>__verify`), and `sha256_hex`, `unauth` and `auth_make`. In a program
with a `#grad` mark: the `float_arr_map`, `float_arr_map2`, `float_arr_sum`, `float_dot`,
`float_mat_vec`, `float_mat_vec_t` and `float_outer` that `#grad` uses. In any other program
these are names like any other: a program may define its own `sha256_hex` beside
`stdlib/sha256.rail`'s, or its own `float_dot` beside `stdlib/float_arr.rail`'s, and each file's
calls reach its own. There is no `export` list yet: everything a file defines is visible to the
files that import it.

### Private names and qualified imports

A function whose name starts with `_` belongs to its file alone (since 2026-12-18). The file's
own calls reach it; a file that imports it cannot name it (`'_p' is not defined`), and a `_p`
of the importer's own is another function. With `up.rail`

```rail
_p x = 5
pub x = _p x
```

this program prints `5 7`:

```rail
import "up.rail"
_p x = 7
main =
  let _ = print (cat [show (pub 1), " ", show (_p 1)])
  0
```

`import "file.rail" as M` gives each function of the file the name `M_<name>` in the importing
program, and the file's own calls of them are renamed with them, so they reach the file's own
functions whatever the importer defines. The bare name is not brought in: after
`import "ql.rail" as M`, `pub 5` is `'pub' is not defined` and `M_pub 5` is the library's.

```rail
import "stdlib/math.rail" as M

main =
  let _ = print (show (M_abs_int (-5)))
  0
```

Until 2026-12-18 both broke the module rule with no message: a library's calls inside its own
bodies kept the bare name under `as M` and reached the importer's function of that name, and a
`_` function was dropped from its own file, so its calls reached the importer's `_` function or
nothing.

### Link Pragma

`link "path.s"` carries a file of ARM64 assembly into the program (since 2026-11-04). The file
is found like a quoted import (the current directory, then beside the compiler), assembled by
Rail's own assembler together with the program, and its labels are called through `foreign`:

```rail
link "tools/test/link_add3.s"
foreign add3 a b c

main = print (show (add3 1 2 3))
```

```
; tools/test/link_add3.s   (comments are `;` or `//`)
.text
.p2align 2
_add3:
    add x0, x0, x1
    add x0, x0, x2
    ret
```

The file may use any instruction the assembler encodes (`tools/v5/arm64.rail`), including the
Advanced SIMD forms; a line it cannot encode is refused at link, naming the line. Arguments
arrive untagged as the FFI passes them (ints as machine integers, strings as pointers to their
bytes); the result is retagged by the declared return kind. A file no directory has is a compile
error naming the path. A string starting with `-` (`link "-lsqlite3"`) is still parsed and not
acted upon, and the x86-64 backend ignores every link declaration.

A linked file must not name the label of a Rail function (`b _helper`). A function two files
define is given an internal spelling (`helper.mod1`), so there may be no `_helper`, and a label
the file uses that nothing defines is not refused at link: the program links and dies at load
(`dyld: Symbol not found: _helper`), with or without module names.

## Foreign Function Interface (FFI)

Declare C functions for use from Rail:

```rail
foreign abs n
foreign strlen s
foreign getenv name -> str
foreign sqrt x -> float
foreign pow x y -> float
```

Syntax: `foreign <name> <params...> [-> <return_type>]`

Return types:
- Default (no `->` clause): returns a tagged integer
- `-> str` or `-> ptr`: returns a raw pointer (no tagging)
- `-> float`: returns a float (boxed into a Rail float object)

Integer arguments are automatically untagged before the C call. Float arguments are unboxed from their heap objects.

The foreign function must be available in the linked libraries (libSystem by default, which includes libc and libm).

## Concurrency

### Spawn

`spawn` creates a new fiber that runs a function concurrently:

```rail
work x = x * 2

main =
  let f = spawn (\x -> work 21)
  fiber_await f    -- returns 42
```

### Channels

Channels provide communication between fibers:

```rail
main =
  let ch = channel 0
  let _ = send ch 10
  let _ = send ch 20
  let a = recv ch
  let b = recv ch
  a + b    -- returns 30
```

- `channel 0` creates a new channel
- `send ch val` sends a value to the channel
- `recv ch` receives the next value from the channel

### Fibers

Low-level fiber primitives:

- `fiber_init` -- initialize the fiber system
- `fiber_yield` -- yield the current fiber
- `fiber_await f` -- wait for fiber `f` to complete and return its result

## Memory Management

### Garbage Collector

Rail uses a conservative mark-sweep garbage collector (`runtime/gc.c`). The GC:

1. Scans ARM64 stack frames via the x29 frame chain
2. Identifies heap pointers (aligned, within heap bounds)
3. Traces tagged objects (Cons, Tuple, Closure, ADT, Float)
4. Sweeps unmarked objects into a free list

The GC is triggered automatically when the 512MB bump allocator runs out of space. Programs can allocate well beyond 512MB total because the GC reclaims dead objects.

### Arena Mark/Reset

For manual memory management in performance-critical loops:

```rail
main =
  let mark = arena_mark 0     -- snapshot the heap pointer
  let _ = cons 1 [2, 3]       -- allocate some data
  let _ = arena_reset mark     -- reset heap to snapshot
  42
```

`arena_mark` returns the current heap pointer position. `arena_reset` resets the heap pointer back to that position and clears the free list. This is useful for long-running loops where you want to avoid GC pressure.

**Warning**: Any data allocated after the mark is invalidated by `arena_reset`. Do not use references to data allocated between mark and reset.

## The `llm` Builtin

Rail has a native LLM builtin that calls a local inference server:

```rail
main =
  let response = llm 8080 "You are helpful." "What is 2+2?"
  let _ = print response
  0
```

Signature: `llm port system_prompt user_prompt` returns a string.

The builtin (`runtime/llm.c`) sends an HTTP POST to `localhost:<port>/v1/chat/completions` with the system and user messages, parses the JSON response, and returns the content string. It supports both standard responses and thinking-mode responses (with `<think>` tags).

## Compile-Time Code Generation

The `#generate` directive invokes a local LLM at compile time:

```rail
#generate "factorial function"

main =
  let _ = print (show (fact 10))
  0
```

The compiler calls the LLM to generate Rail code for the description, then splices the generated declarations into the program.

## Tagged Pointer Representation

Understanding the internal representation helps when debugging:

| Value Type | Representation |
|-----------|---------------|
| Integer | `(value << 1) \| 1` (bit 0 = 1) |
| Heap object | Raw pointer (bit 0 = 0, 8-byte aligned) |
| true | 3 (integer 1, tagged) |
| false | 1 (integer 0, tagged) |
| null | 0 |

Heap objects have an 8-byte size header, followed by a tag word:

| Tag | Object Type |
|-----|------------|
| 1 | Cons cell (head, tail) |
| 2 | Nil (empty list) |
| 3 | Tuple (length, elements...) |
| 4 | Closure (code pointer, capture count, captures...) |
| 5 | ADT (constructor id, fields...) |
| 6 | Float (IEEE 754 double) |

The GC mark bit is stored at bit 63 of the tag word. Constructor ids are numbered across the
whole program; each program's `_rail_ctor_arity` and `_rail_ctor_name` tables give every
constructor's field count and name, which `==` and `show` use to walk a constructed value.

## Backends

| Backend | Command | Status |
|---------|---------|--------|
| ARM64 native (macOS) | `./rail_native run file.rail` | Stable |
| ARM64 native (Linux) | `./rail_native linux file.rail` | Cross-compile from macOS |
| x86_64 | Sandboxed subset in `tools/x86_codegen.rail` | Experimental |

### Map Fusion

The optimizer fuses nested `map` calls:

```rail
-- map f (map g xs)  ->  map (f . g) xs
let result = map double (map triple [1, 2, 3])
-- Equivalent to: map (\x -> double (triple x)) [1, 2, 3]
```

## Known Limitations

1. **`split` reads only the first byte of its delimiter**: a delimiter computed at run time splits at its first byte, not on the substring. A string literal delimiter that is not one byte (`split "abc" s`, `split "" s`) is a compile error that names `str_split` or `chars`.

2. **No partial application**: nested lambdas flatten into one multi-parameter closure, and
   a closure called with the wrong number of arguments is not checked (see Nested Lambdas).

3. **Closure arity**: a lambda takes at most 15 parameters (x0..x14; x15 and x16 carry the
   closure and its code), and a top-level function at most 18 on ARM64 (arguments travel in
   registers and none is spilled to the stack). Past either it is a compile error. Captures are
   unlimited.

5. **No type annotations**: types are inferred and checked (`docs/TYPES.md`), but a program cannot write one for a function. Annotations (like `i32 -> i32`) are parsed and ignored. Dynamic typing is spelled `dyn x`.

6. **Modules for function names only, and no `export`**: a file is a module for its functions
   (Import System, above), but everything a file defines is visible to every file that imports
   it, and types and constructors are one space for the whole program: a constructor or type
   two files define differently is a compile error that names both; two identical definitions
   are one.
