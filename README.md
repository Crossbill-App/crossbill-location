# crossbill-location

A Python library that takes an EPUB as bytes and answers position questions about it, such as resolving a KOReader xpointer or computing a character offset. It is part of Crossbill but does not depend on the Crossbill application.

## Development

Requires [uv](https://docs.astral.sh/uv/) and Node.js 24 (for the duplication check).

```sh
make help               # list all targets
make check              # everything CI runs
make test               # pytest
make lint               # ruff check and pyright
make format             # ruff format
make format-check       # ruff format --check
make duplication-check  # jscpd
```
