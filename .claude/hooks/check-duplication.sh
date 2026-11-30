#!/bin/bash
# Stop hook: blocks the stop when a clone overlaps lines changed since HEAD,
# or when duplication passes the threshold in .jscpd.json (which CI enforces).

input=$(cat)

[[ "$(jq -r '.stop_hook_active // false' <<<"$input" 2>/dev/null)" == "true" ]] && exit 0

root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}"
[[ -z "$root" ]] && exit 0

git -C "$root" status --porcelain --untracked-files=all -- src tests 2>/dev/null | grep -q '\.py$' || exit 0

bin="$root/node_modules/.bin/jscpd"
if [[ ! -x "$bin" ]]; then
  jq -n '{systemMessage: "Duplication check skipped: jscpd is not installed. Run npm ci."}'
  exit 0
fi

tmp=$(mktemp -d) || exit 0
trap 'rm -rf "$tmp"' EXIT

# Output: {"<repo-relative path>": [[first line, last line], ...]} for lines changed
# since HEAD, numbered as in the working tree. Untracked files count whole.
changed_lines() {
  {
    git -C "$root" diff -U0 --no-color HEAD -- src tests 2>/dev/null | awk '
      /^\+\+\+ b\// { file = substr($0, 7); next }
      /^@@/ {
        match($0, /\+[0-9]+(,[0-9]+)?/)
        split(substr($0, RSTART + 1, RLENGTH - 1), h, ",")
        count = (h[2] == "" ? 1 : h[2])
        if (count > 0) print file "\t" h[1] "\t" h[1] + count - 1
      }'
    git -C "$root" ls-files --others --exclude-standard -- src tests 2>/dev/null |
      awk '{ print $0 "\t1\t999999999" }'
  } | jq -R -s '
    split("\n") | map(select(length > 0) | split("\t"))
    | group_by(.[0])
    | map({key: .[0][0], value: map([(.[1] | tonumber), (.[2] | tonumber)])})
    | from_entries'
}

out=$(cd "$root" && "$bin" --no-tips --absolute --reporters json,threshold \
  --output "$tmp" 2>&1) && status=0 || status=$?

report=""
json="$tmp/jscpd-report.json"
if [[ -f "$json" ]]; then
  clones=$(jq -r --argjson changed "$(changed_lines)" --arg root "$root/" '
    def overlaps($f; $path): ($changed[$path] // [])
      | any(.[0] <= $f.end and .[1] >= $f.start);
    .duplicates[]
    | .firstFile as $a | .secondFile as $b
    | ($a.name | ltrimstr($root)) as $ap
    | ($b.name | ltrimstr($root)) as $bp
    | select(overlaps($a; $ap) or overlaps($b; $bp))
    | "  \($ap):\($a.start)-\($a.end) ~ \($bp):\($b.start)-\($b.end) (\(.lines) lines)"
  ' "$json")
  if [[ -n "$clones" ]]; then
    report+="Code changed since HEAD duplicates code that already exists:"$'\n'
    report+="$clones"$'\n'
  fi
fi

if [[ $status -ne 0 ]]; then
  report+="$(grep -F 'ERROR:' <<<"$out") (.jscpd.json)"$'\n'
fi

if [[ -n "$report" ]]; then
  {
    printf '%s' "$report"
    echo "Extract the shared code into a helper both sides call. Never raise the"
    echo "threshold to make the check pass: it is a ratchet. If the duplication is"
    echo "deliberate and extracting it would make the code worse, say why and finish."
  } >&2
  exit 2
fi

exit 0
