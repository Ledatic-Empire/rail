# Rail Standard Library

The module count is a row of [STATUS.md](STATUS.md), measured from the tree. This page
documents a core set; [site/stdlib.md](site/stdlib.md), generated from the sources by
`tools/docs/gen_stdlib_ref.rail`, covers every module. Every module is imported the same way:

```rail
import "stdlib/<module>.rail"
```

Or with a qualifier:

```rail
import "stdlib/<module>.rail" as M
```

---

## base64

**Pure Rail Base64 encode/decode.** Character codes go through the `char_to_int` and `char_from_int` builtins.

```rail
import "stdlib/base64.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `base64_encode` | `string -> string` | Encode a string to Base64. |
| `base64_decode` | `string -> string` | Decode a Base64 string. |

### Example

```rail
import "stdlib/base64.rail"

main =
  let encoded = base64_encode "hello, world"
  let _ = print encoded
  let decoded = base64_decode encoded
  let _ = print decoded
  0
```

---

## env

**Environment variables via FFI.** Wraps `getenv`/`setenv`.

```rail
import "stdlib/env.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `get_env` | `name -> string` | Get environment variable value. Returns empty string if not set. |
| `set_env` | `name value -> int` | Set environment variable. |

### Example

```rail
import "stdlib/env.rail"

main =
  let home = get_env "HOME"
  let _ = print (cat ["Home: ", home])
  0
```

---

## file

**File I/O via FFI.** Wraps `fopen`/`fclose`/`fread`/`fwrite`/`fseek`/`ftell`, plus convenience wrappers around the builtins.

```rail
import "stdlib/file.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `open_read` | `path -> int` | Open file for reading. Returns a file descriptor, 0 on failure. |
| `open_write` | `path -> int` | Open file for writing. |
| `open_append` | `path -> int` | Open file for appending. |
| `slurp` | `path -> string` | Read entire file contents (wraps `read_file`). |
| `spit` | `path content -> int` | Write string to file (wraps `write_file`). |

### Low-Level FFI

Also exports: `fopen`, `fclose`, `fread`, `fwrite`, `fseek`, `ftell`. Close a file with
`fclose fp`; the module defines no `close` (that name is `stdlib/socket.rail`'s, for sockets).

---

## hash

**Pure Rail hash table and string set.** The DJB2 string hash, 8192 buckets.

```rail
import "stdlib/hash.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `djb2` | `string -> int` | DJB2 hash of a string. |
| `ht_new` | `_ -> hashtable` | Create a new hash table. |
| `ht_put` | `ht key value -> hashtable` | Insert/update a key-value pair. |
| `ht_get` | `ht key -> string` | Look up a value in a table of strings. Returns "" if not found. |
| `ht_get_or` | `ht key default -> value` | Look up a value in a table of any type; the default answers for an absent key. |
| `ht_has` | `ht key -> bool` | True if the key is present. |
| `set_new` | `_ -> set` | Create a new string set. |
| `set_add` | `set key -> set` | Add a string (no duplicate check). |
| `set_contains` | `set key -> bool` | True if the string is in the set. |

### Example

```rail
import "stdlib/hash.rail"

main =
  let ht = ht_new 0
  let ht = ht_put ht "name" "Rail"
  let ht = ht_put ht "version" "1.4.0"
  let _ = print (ht_get ht "name")
  0
```

---

## json

**Pure Rail JSON parser.** Parses JSON into a `Json` value, with accessors and serialization.

```rail
import "stdlib/json.rail"
```

### Representation

A JSON value is a declared type (since 2026-12-06; before that it was a list whose head was a
tag, which no type describes):

```rail
type Json =
  | JObj [(str, Json)]
  | JArr [Json]
  | JStr str
  | JNum int str      -- the integer part and the source text ("" when built by hand)
  | JBool bool
  | JNull
```

### Functions

| Function | Type | Description |
|----------|------|-------------|
| `parse_json` | `str -> Json` | Parse a JSON string. |
| `json_get` | `(Json, str) -> Json` | A field of an object; `JNull` for an absent key or a value that is not an object. |
| `json_str` | `Json -> str` | The string ("" for any other value). |
| `json_int` | `Json -> int` | The integer part of a number (0 for any other value). |
| `json_float` | `Json -> float` | The number, read from its source text. |
| `json_num_text` | `Json -> str` | A number's source text. |
| `json_bool` | `Json -> bool` | The boolean (false for any other value). |
| `json_items` | `Json -> [Json]` | An array's items ([] for any other value). |
| `json_pairs` | `Json -> [(str, Json)]` | An object's pairs, in order. |
| `json_kind` | `Json -> str` | "obj", "arr", "str", "num", "bool" or "null". |
| `json_encode` | `Json -> str` | Serialize back to a string. |

### Example

```rail
import "stdlib/json.rail"

main =
  let data = parse_json "{\"name\": \"Rail\", \"version\": 140}"
  let name = json_str (json_get data "name")
  let ver = json_int (json_get data "version")
  let _ = print (cat [name, " v", show ver])
  0
```

---

## list

**List utilities.** Higher-order functions and common operations not in the builtins.

```rail
import "stdlib/list.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `sum` | `[int] -> int` | Sum all elements. |
| `product` | `[int] -> int` | Product of all elements. |
| `take` | `n xs -> [a]` | Take first n elements. |
| `drop` | `n xs -> [a]` | Drop first n elements. |
| `zip` | `xs ys -> [(a, b)]` | Zip two lists into pairs. |
| `nth` | `n xs -> a` | Get nth element (0-indexed). |
| `any` | `pred xs -> bool` | True if any element satisfies predicate. |
| `all` | `pred xs -> bool` | True if all elements satisfy predicate. |
| `flatten` | `[[a]] -> [a]` | Flatten a list of lists. |
| `mapi` | `f xs -> [b]` | Map with index: `f index element`. |
| `sort` | `[int] -> [int]` | Insertion sort (ascending). |

### Example

```rail
import "stdlib/list.rail"

main =
  let _ = print (show (sum [1, 2, 3, 4, 5]))
  let pairs = zip [1, 2, 3] ["a", "b", "c"]
  let first3 = take 3 (range 10)
  let _ = print (show (nth 2 first3))
  0
```

---

## math

**Math functions via FFI to libm.** All trig/exponential functions take and return floats.

```rail
import "stdlib/math.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `sin` | `float -> float` | Sine. |
| `cos` | `float -> float` | Cosine. |
| `sqrt` | `float -> float` | Square root. |
| `pow` | `float float -> float` | Power. |
| `log` | `float -> float` | Natural logarithm. |
| `exp` | `float -> float` | e^x. |
| `floor` | `float -> float` | Floor. |
| `ceil` | `float -> float` | Ceiling. |
| `fabs` | `float -> float` | Absolute value (float). |
| `atan2` | `float float -> float` | Two-argument arctangent. |
| `abs_int` | `int -> int` | Absolute value (integer). |
| `min` | `int int -> int` | Minimum. |
| `max` | `int int -> int` | Maximum. |
| `clamp` | `lo hi x -> int` | Clamp x to [lo, hi]. |

### Constants

- `pi` -- computed via `atan2(0, -1)`
- `e` -- computed via `exp(1)`

### Example

```rail
import "stdlib/math.rail"

main =
  let _ = print (show (sqrt (to_float 144)))
  let _ = print (show (abs_int (-42)))
  let _ = print (show (clamp 0 100 150))
  0
```

---

## mmap

**Memory-mapped I/O via FFI.** Wraps `mmap`/`munmap` from libSystem.

```rail
import "stdlib/mmap.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `alloc_pages` | `len -> ptr` | Allocate anonymous memory pages (MAP_PRIVATE + MAP_ANON). |
| `free_pages` | `addr len -> int` | Unmap memory. |

### Constants

- `prot_none`, `prot_read`, `prot_write`, `prot_exec`, `prot_rw`
- `map_shared`, `map_private`, `map_anon`

---

## socket

**BSD sockets via FFI.** Low-level socket operations.

```rail
import "stdlib/socket.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `tcp_socket` | `_ -> int` | Create a TCP socket (AF_INET, SOCK_STREAM). |
| `udp_socket` | `_ -> int` | Create a UDP socket (AF_INET, SOCK_DGRAM). |
| `close_socket` | `fd -> int` | Close a socket. |

### Low-Level FFI

Also exports: `socket`, `bind`, `listen`, `accept`, `connect`, `send`, `recv`, `close`, `htons`.

### Constants

- `af_inet` = 2
- `sock_stream` = 1
- `sock_dgram` = 2

---

## sqlite

**SQLite3 via FFI.** The system `libsqlite3` is linked automatically: no flag is needed.

```rail
import "stdlib/sqlite.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `exec` | `db sql -> int` | Execute SQL statement. Returns 0 on success. |
| `close_db` | `db -> int` | Close database. |

### Low-Level FFI

Also exports: `sqlite3_open`, `sqlite3_exec`, `sqlite3_close`.

### Constants

- `sqlite_ok` = 0
- `sqlite_error` = 1
- `sqlite_busy` = 5

---

## stat

**File metadata via FFI.** Uses `access()` for permission checks and `shell` for size/mtime.

```rail
import "stdlib/stat.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `file_exists` | `path -> bool` | Check if file exists. |
| `is_readable` | `path -> bool` | Check if file is readable. |
| `is_writable` | `path -> bool` | Check if file is writable. |
| `file_size` | `path -> int` | Get file size in bytes. Returns -1 on failure. |
| `file_mtime` | `path -> int` | Get modification time as Unix timestamp. |

### Example

```rail
import "stdlib/stat.rail"

main =
  if file_exists "/tmp/data.txt" then
    let size = file_size "/tmp/data.txt"
    let _ = print (cat ["Size: ", show size, " bytes"])
    0
  else
    let _ = print "File not found"
    0
```

---

## string

**String utilities.** Common operations not in the builtins.

```rail
import "stdlib/string.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `starts_with` | `prefix s -> bool` | Check if string starts with prefix. |
| `contains_char` | `c s -> bool` | Check if string contains a character. |
| `repeat_str` | `s n -> string` | Repeat string n times. |
| `pad_right` | `s width -> string` | Right-pad with spaces to width. |
| `pad_left` | `s width -> string` | Left-pad with spaces to width. |
| `intercalate` | `sep xs -> string` | Join with separator (alias for `join`). |
| `from_chars` | `[string] -> string` | Convert list of single-char strings back to a string. |

---

## time

**Time functions via FFI.** Unix timestamp and sleep.

```rail
import "stdlib/time.rail"
```

### Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `now` | `_ -> int` | Get current Unix timestamp (seconds since epoch). |
| `wait` | `n -> int` | Sleep for n seconds. |

### Example

```rail
import "stdlib/time.rail"

main =
  let t = now 0
  let _ = print (cat ["Timestamp: ", show t])
  0
```

---
