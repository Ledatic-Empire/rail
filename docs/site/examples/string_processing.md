# string_processing: split, chars, join, reverse, append, shell

The basics of working with strings: `split " "` (a one-character delimiter; `str_split` takes a longer one), `chars`, `join`, `reverse` (on the resulting list), `append`, and dropping into `shell` for OS-level transforms.

**Source** (`examples/string_processing.rail`):

```rail
-- string_processing.rail: string manipulation
--
-- Demonstrates: split, chars, join, reverse, length, append, shell for transforms

main =
  let sentence = "the quick brown fox"

  -- Split into words (split on space)
  let words = split " " sentence
  let _ = print "Words:"
  let _ = print (show (length words))

  -- Reverse word order
  let _ = print "Reversed:"
  let _ = print (join " " (reverse words))

  -- Join with different separator
  let _ = print "Dashed:"
  let _ = print (join "-" words)

  -- String concatenation via append
  let greeting = append "hello" " world"
  let _ = print greeting

  -- The characters of a string (an empty delimiter is a compile error: split never splits on it)
  let letters = chars "abcdef"
  let _ = print (show (length letters))

  -- Use shell for more string ops (nothing that reads the clock: the output is a committed
  -- expectation, examples/expected/string_processing.txt, and a date failed it at midnight UTC)
  let upper = shell "printf hello | tr a-z A-Z"
  let _ = print upper

  0
```

**Run:**

```bash
./rail_native run examples/string_processing.rail
```

**Output** (`examples/expected/string_processing.txt`, which `tools/verify/examples_check.rail` holds the example to):

```
Words:
4
Reversed:
fox brown quick the
Dashed:
the-quick-brown-fox
hello world
6
HELLO
```

`split " "` on `"the quick brown fox"` produces 4 words. `chars "abcdef"` gives its 6 characters (an empty delimiter is a compile error: `split ""` never split). `shell` returns the command's stdout as a string.
