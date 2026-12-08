#!/usr/bin/env bash
# rule-anchors: a content hash per heading block of a prompt file, matched against
# docs/rule-anchors.md so every block has a recorded reason to exist.
#
#   rule-anchors.sh list <file>...   hash, file, heading: one line per block
#   rule-anchors.sh check  every file the sidecar names, against the sidecar (in the dotfiles checkout holding the cwd, else the script's own)
#   rule-anchors.sh rehash  rewrite every row's hash from its block; first merges an unmerged sidecar, ignoring hashes
#
# A block is a heading line plus the text under it, up to the next heading outside a
# code fence. Whitespace runs collapse to one space before hashing, so a formatter's
# padding does not move a hash. File paths are relative to the .claude directory.
set -uo pipefail
CLAUDE_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
# The script is symlinked from the main checkout, so inside a linked worktree it would
# read the main checkout's files. A dotfiles checkout holds this script: use the one
# the cwd is in.
cwd_toplevel="$(git rev-parse --show-toplevel 2>/dev/null)"
if [[ -n "$cwd_toplevel" && -f "$cwd_toplevel/claude/.claude/scripts/tools/rule-anchors.sh" ]]; then
  CLAUDE_DIR="$cwd_toplevel/claude/.claude"
fi
SIDECAR="${RULE_ANCHORS:-$CLAUDE_DIR/../../docs/rule-anchors.md}"

blocks() { # <file> -> hash TAB heading
  awk '
    function flush() { if (body != "") { gsub(/[[:space:]]+/, " ", body); print (h == "" ? "(preamble)" : h) "\t" body } body = "" }
    /^```/ { fence = !fence }
    !fence && /^#{1,6} / { flush(); h = $0 }
    { body = body $0 " " }
    END { flush() }
  ' "$1" | while IFS=$'\t' read -r h body; do
    printf '%s\t%s\n' "$(printf '%s' "$body" | sha256sum | cut -c1-8)" "$h"
  done
}

sidecar_rows() { # <sidecar> -> line TAB hash TAB file TAB section; all three are "-" for a table line that is no row
  awk -F'|' '
    function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    !/^[[:space:]]*\|/ || /^[| :-]+$/ || trim($2) == "hash" { next }
    {
      hash = trim($2); file = trim($3); section = trim($4)
      if (hash !~ /^[0-9a-f]+$/ || file == "" || section == "") hash = file = section = "-"
      print NR "\t" hash "\t" file "\t" section
    }
  ' "$1"
}

set_row_hashes() { # <sidecar> <file of line TAB hash> -> the sidecar with those rows' hashes replaced
  awk -v map="$2" '
    BEGIN { while ((getline entry < map) > 0) { split(entry, field, "\t"); new_hash[field[1]] = field[2] } }
    FNR in new_hash { sub(/[0-9a-f]+/, new_hash[FNR]) }
    { print }
  ' "$1"
}

merge_unmerged_sidecar() { # merge the sidecar's three stages with every row hash blanked; 1 when rows still conflict
  local sidecar_dir sidecar_name unmerged work stage blob
  sidecar_dir="$(dirname "$SIDECAR")"
  sidecar_name="$(basename "$SIDECAR")"
  unmerged=$(git -C "$sidecar_dir" ls-files -u -- "$sidecar_name" 2>/dev/null)
  [[ -n "$unmerged" ]] || return 0
  # A sidecar without markers is already resolved; merging the stages again would overwrite it.
  grep -q '^<<<<<<<' "$SIDECAR" || return 0
  work="$(mktemp -d)"
  for stage in 1 2 3; do
    : >"$work/$stage"
    blob=$(awk -v s="$stage" '$3 == s { print $2 }' <<<"$unmerged")
    [[ -n "$blob" ]] || continue
    git -C "$sidecar_dir" cat-file blob "$blob" >"$work/blob"
    sidecar_rows "$work/blob" | awk -F'\t' '$2 != "-" { print $1 "\t00000000" }' >"$work/blank"
    set_row_hashes "$work/blob" "$work/blank" >"$work/$stage"
  done
  if git merge-file -p "$work/2" "$work/1" "$work/3" >"$work/merged"; then
    cp "$work/merged" "$SIDECAR"
    rm -rf "$work"
    return 0
  fi
  rm -rf "$work"
  echo "$SIDECAR: rows conflict beyond their hashes. Resolve the conflict by hand, then run rule-anchors.sh rehash again."
  return 1
}

rehash_sidecar() { # rewrite each row's hash from the block its section names
  [[ -f "$SIDECAR" ]] || { echo "no sidecar at $SIDECAR"; exit 1; }
  merge_unmerged_sidecar || exit 1
  local cache line_number hash rel section cached new_hash status
  cache="$(mktemp -d)"
  : >"$cache/new-hashes"
  status=0
  while IFS=$'\t' read -r line_number hash rel section; do
    if [[ "$hash" == "-" ]]; then
      echo "$SIDECAR:$line_number: not a row. Expected | hash | file | section | evidence | reason |"
      status=1
      continue
    fi
    cached="$cache/$(printf '%s' "$rel" | tr '/' '_')"
    if [[ ! -f "$cached" && -f "$CLAUDE_DIR/$rel" ]]; then
      blocks "$CLAUDE_DIR/$rel" >"$cached"
    fi
    new_hash=""
    [[ -f "$cached" ]] && new_hash=$(awk -F'\t' -v s="$section" '{ h = $2; gsub(/^ +| +$/, "", h); if (h == s) { print $1; exit } }' "$cached")
    if [[ -z "$new_hash" ]]; then
      echo "$SIDECAR:$line_number: no block for file $rel, section $section"
      status=1
      continue
    fi
    printf '%s\t%s\n' "$line_number" "$new_hash" >>"$cache/new-hashes"
  done < <(sidecar_rows "$SIDECAR")
  set_row_hashes "$SIDECAR" "$cache/new-hashes" >"$cache/sidecar"
  cp "$cache/sidecar" "$SIDECAR"
  rm -rf "$cache"
  if [[ $status -ne 0 ]]; then
    echo "Fix the rows above, then run rule-anchors.sh rehash again."
    return 1
  fi
  echo "Rehashed. Next: git add docs/rule-anchors.md"
}

case "${1:-}" in
  list)
    shift
    for f in "$@"; do
      rel="${f#"$CLAUDE_DIR"/}"
      rel="${rel#"$HOME"/.claude/}"
      blocks "$f" | awk -F'\t' -v f="$rel" '{ print $1 "\t" f "\t" $2 }'
    done ;;
  check)
    [[ -f "$SIDECAR" ]] || { echo "no sidecar at $SIDECAR"; exit 1; }
    rows=$(sidecar_rows "$SIDECAR" | awk -F'\t' '$2 != "-" { print $2 "\t" $3 "\t" $4 }')
    status=0
    for rel in $(cut -f2 <<<"$rows" | sort -u); do
      [[ -f "$CLAUDE_DIR/$rel" ]] || { echo "MISSING FILE  $rel"; status=1; continue; }
      current=$(blocks "$CLAUDE_DIR/$rel")
      anchored=$(awk -F'\t' -v f="$rel" '$2 == f' <<<"$rows")
      while IFS=$'\t' read -r hash heading; do
        [[ -n "$hash" ]] || continue
        grep -q "^$hash"$'\t' <<<"$anchored" || { echo "UNANCHORED  $rel  $hash  $heading"; status=1; }
      done <<<"$current"
      while IFS=$'\t' read -r hash _ section; do
        [[ -n "$hash" ]] || continue
        grep -q "^$hash"$'\t' <<<"$current" || { echo "STALE  $rel  $hash  $section"; status=1; }
      done <<<"$anchored"
    done
    if [[ $status -ne 0 ]]; then
      echo "After a merge or rebase, rule-anchors.sh rehash rewrites the hashes; after an edit, also update the row's evidence and reason."
    fi
    exit $status ;;
  rehash) rehash_sidecar ;;
  *) sed -n '2,11p' "$0"; exit 2 ;;
esac
