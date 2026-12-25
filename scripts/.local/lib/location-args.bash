# Sourced by hunk-notes and nvim-jump. Fills the parallel arrays files, line_specs and notes;
# allow_push=1 also accepts --push (sets push), allow_base=1 --base REF (sets base). The caller defines usage().

parse_location_args() {
    files=(); line_specs=(); notes=()
    local pending_note= end_of_opts=0
    push=v:false; base=
    while [ $# -gt 0 ]; do
        if [ "$end_of_opts" -eq 0 ]; then
            if [ "$1" = -- ]; then
                end_of_opts=1; shift; continue
            fi
            if [ "${allow_push:-}" = 1 ] && [ "$1" = --push ]; then
                # shellcheck disable=SC2034
                push=v:true; shift; continue
            fi
            if [ "${allow_base:-}" = 1 ] && [ "$1" = --base ]; then
                [ $# -ge 2 ] || usage
                # shellcheck disable=SC2034
                base=$2; shift 2; continue
            fi
            if [ "$1" = --note ]; then
                [ $# -ge 2 ] || usage
                pending_note=$2; shift 2; continue
            fi
            case "$1" in
                -*) usage ;;
            esac
        fi
        if [[ $1 =~ ^[0-9]+(-[0-9]+)?$ && ${#files[@]} -gt 0 ]]; then
            line_specs[${#line_specs[@]}-1]=$1
        else
            case "$1" in
                *:[0-9]*) files+=("${1%:*}"); line_specs+=("${1##*:}") ;;
                *) files+=("$1"); line_specs+=(1) ;;
            esac
            notes+=("$pending_note"); pending_note=
        fi
        shift
    done
    [ ${#files[@]} -ge 1 ] || usage
    [ -z "$pending_note" ] || notes[${#notes[@]}-1]=$pending_note
}

# Checks each parsed location (exit 2 "bad line", exit 1 "no such directory"), rewrites
# files[] to absolute paths, fills firsts[] and lasts[] with each LINE-END split, and sets
# file and line_spec from the first location.
resolve_location_files() {
    local i first last file_dir
    firsts=(); lasts=()
    for i in "${!files[@]}"; do
        first=${line_specs[$i]%-*}; last=${line_specs[$i]#*-}
        [[ $first =~ ^[0-9]+$ && $last =~ ^[0-9]+$ ]] || { echo "bad line: ${line_specs[$i]}" >&2; exit 2; }
        firsts+=("$first"); lasts+=("$last")
        file_dir=$(cd "$(dirname -- "${files[$i]}")" 2>/dev/null && pwd -P) || { echo "no such directory: ${files[$i]}" >&2; exit 1; }
        files[i]=$file_dir/$(basename -- "${files[$i]}")
    done
    file=${files[0]}; line_spec=${line_specs[0]}
}
