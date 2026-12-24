# Rail's documents

What each document is for. Start with the first group.

## Learn the language

| Document | What it is |
|---|---|
| [getting-started.md](getting-started.md) | The first program, the commands, pinning a project |
| [language-reference.md](language-reference.md) | The whole language: syntax, types, modules, tail calls (`try` and errors are in builtins.md) |
| [builtins.md](builtins.md) | Every builtin function |
| [stdlib.md](stdlib.md) | The core standard library modules |
| [site/stdlib.md](site/stdlib.md) | Every standard library module, generated from the sources |
| [examples.md](examples.md) | Annotated examples of the major features |
| [CONTRACTS.md](CONTRACTS.md) | `requires` and `ensures`: what is checked and when |
| [TYPES.md](TYPES.md) | The type checker and how types decide a value's storage |

## What Rail promises, and how to check it

| Document | What it is |
|---|---|
| [../VERIFY.md](../VERIFY.md) | Every check, one command each, and what each does not prove |
| [STATUS.md](STATUS.md) | The tree's numbers, generated and compared in CI |
| [NUMERICS.md](NUMERICS.md) | The numerics contract, one tested sentence at a time |
| [INDEPENDENCE.md](INDEPENDENCE.md) | Why a second implementation is needed, and the double-compile |
| [THREAT_MODEL.md](THREAT_MODEL.md) | What a signed record defends against and what it does not |
| [RELEASES.md](RELEASES.md) | How a release is built, signed and verified |
| [LOUD_ERROR_AUDIT.md](LOUD_ERROR_AUDIT.md) | Every place an unhandled error stops the program, and the open cases |
| [OVERFLOW_AUDIT.md](OVERFLOW_AUDIT.md) | Every place `--trap-overflow` checks |

## How the compiler is built

| Document | What it is |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | The parts in one page |
| [COMPILER_TOUR.md](COMPILER_TOUR.md) | The compiler section by section, in file order |
| [COMPILER_BOOTSTRAP.md](COMPILER_BOOTSTRAP.md) | Changing the compiler and rebuilding the seed |
| [SEED_FORMAT.md](SEED_FORMAT.md) | The binary's container, byte by byte |
| [NAMESPACES_DESIGN.md](NAMESPACES_DESIGN.md) | The design of modules and names |

## The record

- `research/`: research notes behind the larger changes.
- `site/`: the source of the published docs at ledatic.org/rail/docs/, including the generated
  full stdlib reference.
- `entropy/`: architecture decisions about the tree's layering and what gets deleted.
- `history/`: the 2026-09-22 history rewrite and the map from old commit ids to new ones.
- `archive/`: closed plans and investigations, kept for the history. Among them
  `archive/TLS_DESIGN.md` (the design debate behind HTTPS in Rail, from before it was built),
  `archive/backend-adaptation.md` (an early plan for porting the code generator) and
  `archive/rail-tier3-record-plan.md` (the October 2026 restructure, complete).

Session notes are kept outside the repository.
