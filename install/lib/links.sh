# Sourced by install/stow and install/toolkit-migrate: which home links are left from an older layout.

# One hop, lexical: a chain through an old link is never followed.
lexical_target() {
    local link="$1" raw="$2" absolute part result=""
    local -a parts
    case "$raw" in
        /*) absolute="$raw" ;;
        *) absolute="$(dirname "$link")/$raw" ;;
    esac
    IFS=/ read -r -a parts <<< "$absolute"
    for part in "${parts[@]}"; do
        case "$part" in
            ""|.) ;;
            ..) result="${result%/*}" ;;
            *) result="$result/$part" ;;
        esac
    done
    echo "$result"
}

# True when tests.slice in the home still links to the copy dotfiles held before agent-toolkit owned it.
# A real file and a link to any other place are never matched.
links_to_old_tests_slice() {
    local dotfiles_dir="$1" unit=".config/systemd/user/tests.slice" link target base physical_dir
    link="$HOME/$unit"
    if [ ! -L "$link" ]; then
        return 1
    fi
    target="$(lexical_target "$link" "$(readlink "$link")")"
    physical_dir="$(cd -P "$dotfiles_dir" && pwd)"
    for base in "$dotfiles_dir" "$physical_dir"; do
        if [ "$target" = "$base/systemd/$unit" ]; then
            return 0
        fi
    done
    return 1
}
