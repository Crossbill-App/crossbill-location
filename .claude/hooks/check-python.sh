#!/bin/bash
# PostToolUse hook: formats the edited Python file, then runs ruff check --fix and pyright on it.
# Exits 2 with the findings on stderr so they reach Claude.

file_path=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
[[ "$file_path" == *.py ]] || exit 0

root="${CLAUDE_PROJECT_DIR:-$(git -C "$(dirname "$file_path")" rev-parse --show-toplevel 2>/dev/null)}"
[[ -n "$root" && "$file_path" == "$root/"* ]] || exit 0
cd "$root" || exit 0
# Files git ignores are never committed, so the checks for committed code do not apply.
git check-ignore --quiet "$file_path" && exit 0

uv run ruff format --quiet "$file_path" >/dev/null 2>&1
lint=$(uv run ruff check --fix --quiet "$file_path" 2>&1) && lint_status=0 || lint_status=$?
types=$(uv run pyright "$file_path" 2>&1) && types_status=0 || types_status=$?

if [[ $lint_status -ne 0 || $types_status -ne 0 ]]; then
  {
    echo "Fix these findings in $file_path:"
    [[ $lint_status -ne 0 ]] && printf '%s\n' "$lint"
    [[ $types_status -ne 0 ]] && printf '%s\n' "$types"
  } >&2
  exit 2
fi

exit 0
