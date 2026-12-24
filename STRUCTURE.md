# STRUCTURE.md: repository layout

What every top-level entry is and why it exists. The rule: a line here
earns the entry's place. If you can't write the line, the entry is a
cleanup candidate.

## Directories

| Entry | Purpose |
|---|---|
| `tools/` | Everything Rail-source-but-not-compiler-or-stdlib: the compiler driver (`compile.rail`, `types.rail`, `ast.rail`), the runtime generator, the v5 assembler and linker (`v5/`), attestation (`attest/`), the verify scripts, the semantic oracle and GC stress driver (`fuzz/`), the independent checks in Python and C (`independence/`: the double-compile, the ARM64 model, translation validation, the seed writer), the test runner and smokes (`test/`), the seed publisher (`release/`), the REPL (`repl.rail`) and the Python language server (`lsp_server.py`), the stdlib docs generator (`docs/`), the Linux and x86-64 runtime assembly, and `fleet/`, the daemons for the project's own machines. |
| `runtime/arm64/` | The ARM64 runtime every native program links, as assembly (21 `.s` files). `tools/gen_runtime.rail` carries it into the compiler as the generated `tools/runtime_arm64.rail`. Root `runtime/` is otherwise gitignored build output. See its README. |
| `stdlib/` | Rail's standard library; the module count is a measured row of `docs/STATUS.md`. Everything `import`-able, each module on its own imports: `tools/verify/stdlib_alone.rail` compiles every one alone in CI. |
| `examples/` | Hand-curated `.rail` programs that demonstrate language features, each with its expected output under `examples/expected/`; `tools/verify/examples_check.rail` runs them in CI. |
| `tests/` | The suite itself is inside `tools/compile.rail` as `run_test` calls (see `tests/README.md`). This directory holds the cases that need files of their own: `modnames_loud/`, the catalogue of module-name cases. |
| `docs/` | Current-truth documentation, indexed in `docs/README.md`: the language reference, the stdlib, the contracts (numerics, `requires`/`ensures`), the release runbook, active design docs. Research notes are in `docs/research/`, the source of the published docs and the generated full stdlib reference in `docs/site/`, architecture decisions in `docs/entropy/`, the 2026-09-22 history rewrite and its commit map in `docs/history/`, closed plans and investigations in `docs/archive/`. Session notes are kept outside the repository. |
| `grammar/` | EBNF grammar derived from `tools/compile.rail`'s parser, for grammar-constrained LLM decoding. One file. |
| `editors/` | Editor integrations (VS Code). |
| `tree-sitter-rail/` | Tree-sitter grammar for syntax highlighting. |
| `docs/archive/notes/` | Durable technical references (bootstrap-convergence audit, v5 feasibility, x86 conformance classification, the `v5_macho_ref/` Mach-O layout bundle). |
| `releases/` | One subdirectory per signed release holding the Ed25519 attestation JSONs + `index.json` (two of them, `v3.8.0-19-g0f1e648` and `v3.8.0-20-gaca505f`, are `git describe` names with no tag), plus `errata/` (the measured gaps in the record), `witness-fleet0/` (the witness key, signed) and `phase1-mini-handoff-2026-04-19/` (a backfilled record from before the first tags). The signed bytes (`rail_native` + `compile.rail`) are recoverable from the git tag except where `releases/errata/` says otherwise, so HEAD keeps only the proof. Published to `ledatic.org/releases/`. |
| `builds/` | One subdirectory per intermediate build: `result.json`, with its attestation where one was made, and no binary. The build-time analogue of `releases/`, for non-tagged commits. |
| `selfhost/` | Self-host fixed-point attestation artifacts: proof that a given `rail_native` 2-pass-compiles itself byte-identically. |
| `.github/` | The CI workflows (`ci.yml`, `leak-guard.yml`) and the issue and pull request templates. |
| `.githooks/` | The pre-push hook and its leak check (`git config core.hooksPath .githooks` turns them on). |
| `archive/` | **Gitignored.** Local-only retention for stale artifacts moved out of the public tree. |

## Files

| Entry | Purpose |
|---|---|
| `README.md` | Project intro. The first thing a stranger reads. |
| `VERIFY.md` | The checks a stranger can run, one command each, and what each does not prove. |
| `verify_reproducible.sh` | Rebuilds the seed from this checkout's source and compares the bytes (VERIFY.md section 1). |
| `CHANGELOG.md` | Per-version release notes. Canonical: tag annotations and commit messages reference this. |
| `CLAUDE.md` | Briefing for Claude Code sessions working in this repo. Project conventions, bootstrap pattern, current test count. |
| `CONTRIBUTING.md` | How to send a patch. |
| `SECURITY.md` | Security policy + disclosure. |
| `LICENSE` | BSL 1.1. |
| `SHIMS.md` | Ledger of every non-Rail file (asm / C) in the build and runtime, with the reason each exists and the recount command. Pure-Rail discipline made visible. |
| `STRUCTURE.md` | This file. |
| `rail_native` | Seed binary. 2-pass self-compile must produce byte-identical output. |
| `.gitignore` | What stays out of the tree: build output, local scratch, operator files. |
| `.gitattributes` | GitHub language-bar overrides (`.rail` shown as Haskell, vendored files left out). |
| `.gitleaks.toml` | Allowlist of verified false positives for a gitleaks scan run by hand. |

## Conventions enforced here

- **Dated filenames stay off the canonical surface.** A doc with `YYYY-MM-DD` in its name lives in `docs/research/`, `docs/history/`, `docs/archive/` (all tracked) or `archive/` (gitignored), not directly in `docs/`.
- **Single-file `tools/` subdirectories are intentional.** `tools/docs/` holds one tool that is one file. Not an abandoned stub: the tool *is* the dir's contents.
- **`tools/independence/` is the one deliberate non-Rail corner.** An independent check has to be written in another language; its README says why.
- **`archive/` (top-level) is gitignored.** Local-only retention. Files moved there leave git history.
- **`docs/archive/` is tracked.** Dated retros, old handoffs and closed investigations stay browsable.

## Known cleanup candidates

These don't earn their lines yet:
- `rail_native` at root → consolidate into `bin/` with checksums. Tracked as a separate task (high blast-radius: every plist, script, and CI ref needs sweeping).
