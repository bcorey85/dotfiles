# Sourced by install/hunk. Loads the repo's hunk extensions from ~/.config/hunk/config.toml
# instead of a stowed symlink. bash 3.2 and BSD awk safe: no sed -i, no readlink -f.

HUNK_EXTENSIONS_SUFFIX="/hunk/.config/hunk/extensions"

# Prints the physical path of directory $1, or nothing when it is not a directory.
hunk_physical_dir() {
    (cd "$1" 2>/dev/null && pwd -P)
}

# Removes symlink $1 only when it resolves to a directory inside repo root $2.
# A real directory, a missing path and a foreign link are left alone.
hunk_remove_repo_link() {
    local link_path="$1"
    local repo_root
    repo_root="$(hunk_physical_dir "$2")"
    [ -L "$link_path" ] || return 0
    [ -n "$repo_root" ] || return 0

    local target
    target="$(hunk_physical_dir "$link_path")"
    [ -n "$target" ] || return 0

    case "$target" in
        "$repo_root" | "$repo_root"/*) ;;
        *) return 0 ;;
    esac
    rm "$link_path"
    echo "removed link $link_path -> $target"
}

# Rewrites the TOML on stdin so [extensions] paths lists $2 (the extensions dir's physical
# path). An entry ending in $1 (the suffix) that is not $2 is ours from another checkout
# and is replaced. Exit 3 with the reason on stderr when the file has a shape it cannot edit.
hunk_toml_with_path() {
    awk -v suffix="$1" -v entry="$2" '
    function unsafe(reason) {
        print "cannot edit config.toml safely: " reason > "/dev/stderr"
        failed = 1
    }
    function rewrite_paths(line,    head, rest, close_at, content, trailing, rebuilt, entries, count, i, item, value, probe, found, kept) {
        if (!match(line, /^[ \t]*paths[ \t]*=[ \t]*\[/)) {
            return ""
        }
        head = substr(line, 1, RLENGTH)
        rest = substr(line, RLENGTH + 1)
        close_at = index(rest, "]")
        if (close_at == 0) {
            return ""
        }
        content = substr(rest, 1, close_at - 1)
        trailing = substr(rest, close_at + 1)
        if (trailing !~ /^[ \t]*(#.*)?$/) {
            return ""
        }
        probe = content
        gsub(/"[^"]*"|\047[^\047]*\047/, "", probe)
        if (probe !~ /^[ ,\t]*$/) {
            return ""
        }
        count = 0
        found = 0
        while (match(content, /"[^"]*"|\047[^\047]*\047/)) {
            item = substr(content, RSTART, RLENGTH)
            content = substr(content, RSTART + RLENGTH)
            value = substr(item, 2, length(item) - 2)
            if (value == entry) {
                found = 1
            }
            if (value != entry && length(value) >= length(suffix) && substr(value, length(value) - length(suffix) + 1) == suffix) {
                continue
            }
            entries[++count] = item
        }
        if (!found) {
            entries[++count] = "\"" entry "\""
        }
        rebuilt = ""
        for (i = 1; i <= count; i++) {
            rebuilt = rebuilt (i > 1 ? ", " : "") entries[i]
        }
        return head rebuilt "]" trailing
    }
    { lines[++total] = $0 }
    END {
        in_extensions = 0
        in_any_table = 0
        tables = 0
        paths_count = 0
        for (i = 1; i <= total; i++) {
            line = lines[i]
            if (line ~ /^[ \t]*\[[ \t]*extensions[ \t]*\][ \t]*(#.*)?$/) {
                tables++
                in_extensions = 1
                in_any_table = 1
                header_at = i
                continue
            }
            if (line ~ /^[ \t]*\[/) {
                if (line ~ /^[ \t]*\[[ \t]*["\047]extensions["\047]/) {
                    unsafe("quoted [extensions] header")
                }
                in_extensions = 0
                in_any_table = 1
                continue
            }
            if (!in_any_table && line ~ /^[ \t]*["\047]?extensions["\047]?[ \t]*[.=]/) {
                unsafe("top-level extensions key")
            }
            if (in_extensions && line ~ /^[ \t]*paths[ \t]*=/) {
                paths_count++
                paths_at = i
            }
        }
        if (tables > 1) {
            unsafe("more than one [extensions] table")
        }
        if (paths_count > 1) {
            unsafe("more than one paths key")
        }
        if (entry ~ /["\\]/) {
            unsafe("path contains a quote or backslash")
        }
        if (!failed && paths_count == 1) {
            replacement = rewrite_paths(lines[paths_at])
            if (replacement == "") {
                unsafe("paths is not a single-line array of strings")
            }
            lines[paths_at] = replacement
        }
        if (failed) {
            exit 3
        }
        for (i = 1; i <= total; i++) {
            print lines[i]
            if (tables == 1 && paths_count == 0 && i == header_at) {
                print "paths = [\"" entry "\"]"
            }
        }
        if (tables == 0) {
            if (total > 0 && lines[total] !~ /^[ \t]*$/) {
                print ""
            }
            print "[extensions]"
            print "paths = [\"" entry "\"]"
        }
    }'
}

# Makes config file $1 list extensions dir $2. Creates the file when missing; leaves it
# untouched (return 3) when its [extensions] shape cannot be edited safely.
hunk_ensure_extensions_path() {
    local config_file="$1"
    local entry
    entry="$(hunk_physical_dir "$2")"
    [ -n "$entry" ] || {
        echo "extensions dir $2 not found" >&2
        return 1
    }

    mkdir -p "$(dirname "$config_file")"
    [ -e "$config_file" ] || : >"$config_file"

    local updated
    updated="$(mktemp "$config_file.XXXXXX")"
    if ! hunk_toml_with_path "$HUNK_EXTENSIONS_SUFFIX" "$entry" <"$config_file" >"$updated"; then
        rm -f "$updated"
        return 3
    fi
    if cmp -s "$config_file" "$updated"; then
        rm -f "$updated"
        return 0
    fi
    mv "$updated" "$config_file"
}
