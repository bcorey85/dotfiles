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

ROW_HASH='^\| [0-9a-f]{8} \|'

merge_unmerged_sidecar() { # merge the sidecar's three stages with every row hash blanked; 1 when rows still conflict
  local sidecar_dir sidecar_name unmerged work stage blob
  sidecar_dir="$(dirname "$SIDECAR")"
  sidecar_name="$(basename "$SIDECAR")"
  unmerged=$(git -C "$sidecar_dir" ls-files -u -- "$sidecar_name" 2>/dev/null)
  [[ -n "$unmerged" ]] || return 0
  work="$(mktemp -d)"
  for stage in 1 2 3; do
    : >"$work/$stage"
    blob=$(awk -v s="$stage" '$3 == s { print $2 }' <<<"$unmerged")
    [[ -n "$blob" ]] || continue
    git -C "$sidecar_dir" cat-file blob "$blob" | sed -E "s/$ROW_HASH/| 00000000 |/" >"$work/$stage"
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
  local cache out line hash rest rel section cached new_hash
  cache="$(mktemp -d)"
  out="$cache/sidecar"
  : >"$out"
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" =~ ^\|\ ([0-9a-f]+)\ \|\ ([^|]+)\ \|\ ([^|]+)\ \| ]]; then
      hash="${BASH_REMATCH[1]}"
      rel="${BASH_REMATCH[2]# }"; rel="${rel% }"
      section="${BASH_REMATCH[3]# }"; section="${section% }"
      cached="$cache/$(printf '%s' "$rel" | tr '/' '_')"
      if [[ ! -f "$cached" && -f "$CLAUDE_DIR/$rel" ]]; then
        blocks "$CLAUDE_DIR/$rel" >"$cached"
      fi
      new_hash=""
      [[ -f "$cached" ]] && new_hash=$(awk -F'\t' -v s="$section" '{ h = $2; gsub(/^ +| +$/, "", h); if (h == s) { print $1; exit } }' "$cached")
      if [[ -n "$new_hash" ]]; then
        rest="${line#"| $hash "}"
        line="| $new_hash $rest"
      fi
    fi
    printf '%s\n' "$line" >>"$out"
  done <"$SIDECAR"
  cp "$out" "$SIDECAR"
  rm -rf "$cache"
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
    rows=$(awk -F'|' '$2 ~ /^ *[0-9a-f]+ *$/ { gsub(/ /, "", $2); gsub(/^ +| +$/, "", $3); gsub(/^ +| +$/, "", $4); print $2 "\t" $3 "\t" $4 }' "$SIDECAR")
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
