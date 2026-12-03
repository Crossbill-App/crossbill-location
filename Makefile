.PHONY: help check test lint format format-check duplication-check pin-corpus validate-corpus

export UV_LOCKED := 1

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

check: format-check lint test duplication-check ## Run everything CI runs

test: ## Run tests
	uv run pytest

lint: ## Run ruff linter, pyright type checker and import-linter contracts
	uv run ruff check .
	uv run pyright
	uv run lint-imports

format: ## Format code with ruff
	uv run ruff format .

format-check: ## Check formatting with ruff
	uv run ruff format --check .

duplication-check: node_modules/.package-lock.json ## Report copy-paste duplication (jscpd)
	node_modules/.bin/jscpd --no-tips

node_modules/.package-lock.json: package.json package-lock.json
	npm ci

pin-corpus: ## Rewrite the pinned corpus offsets; only for a deliberate offset change
	uv run python tests/pin_corpus.py

validate-corpus: ## Check the library against a private corpus: make validate-corpus CORPUS=<folder>
	uv run python -m validation "$(CORPUS)"
