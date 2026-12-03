# crossbill-location

A standalone Python library: it takes an EPUB as bytes and answers position questions about it (resolving KOReader xpointers, computing character offsets). It knows nothing about any application that uses it.

- Source: `src/crossbill_location/`. Tests: `tests/`.
- Tooling: uv, ruff, pyright (strict), import-linter, pytest, jscpd.

## Make targets

| Target | What it runs |
|---|---|
| `make check` | Everything CI runs: `format-check`, `lint`, `test`, `duplication-check` |
| `make test` | pytest |
| `make lint` | `ruff check`, pyright and `lint-imports` (the module dependency contracts in `pyproject.toml`) |
| `make format` | `ruff format` |
| `make format-check` | `ruff format --check` |
| `make duplication-check` | jscpd against the threshold in `.jscpd.json` |
| `make pin-corpus` | Rewrites `tests/corpus/pins.json`; only for a deliberate offset change, which is a major version bump |
| `make validate-corpus CORPUS=<folder>` | Runs `validation/` against a private folder of KOReader `*.sdr` folders; not part of `make check`, because CI has no corpus. Never commit or print a corpus book or its text |

`make check` must pass before committing.

All `uv run` calls in the Makefile use the lock file as is (`UV_LOCKED=1`). After changing dependencies in `pyproject.toml`, run `uv lock`.

## Duplication threshold

The `threshold` in `.jscpd.json` is a ratchet. Lower it when duplication drops. Never raise it to make the check pass; extract the shared code instead.
