# Sourced by bookmark and research: the note a background claude writes into the vault.
. "$(dirname "${BASH_SOURCE[0]}")/claude-bg-log.bash"
# shellcheck source-path=SCRIPTDIR source=vault-dir.bash
. "$(dirname "${BASH_SOURCE[0]}")/vault-dir.bash"

NOTE_EMPTY_SECTIONS="- Leave 'Quick Reactions', 'Explain It Back', 'Related', and 'Open Questions For Later' as empty scaffolding for the human to fill."

NOTE_TAG_RULE="End the note with at most ONE tag from the vault's current vocabulary — #backend #devops #architecture #llms #linux — or no tag at all. The tag is a retrieval handle: pick the word that would be searched for, not the one that classifies correctly (#linux is Linux as a personal OS; #devops is infrastructure work). The vocabulary is open and grows, but this is an unattended capture, so do not add to it here — if nothing above fits, use no tag and the filename prefix will find it."

# The topic prefix is the vault's index (see its CLAUDE.md). The headless run
# cannot list notes/, so the live prefix list goes into its prompt.
note_prefixes() {
    [ -d "$VAULT/notes" ] || return 0
    { ls "$VAULT/notes" 2>/dev/null || true; } | sed -n 's/^\(.*\) - .*/\1/p' \
        | sort | uniq -c | sort -rn | awk '$1 >= 2 { $1 = ""; sub(/^ /, ""); print }' | paste -sd '|' -
}

# note_opening <extra title rule>: the prompt from "Create" to the Date field.
note_opening() {
    local prefixes
    prefixes="$(note_prefixes)"
    printf '%s\n%s' \
        "Create exactly ONE new markdown file in 'notes/' (flat — never a subfolder). Filename: '<Topic> - <Descriptive Title>.md' — Title Case, spaces around the hyphen, never a kebab-case slug$1. The topic prefix is the vault's taxonomy, so reuse one of these existing prefixes whenever one fits: $prefixes. Mint a new prefix only if none of those applies. Mirror the section structure of 'templates/Note.md' exactly, filled as follows:" \
        "- Date: today's date"
}

# capture_note <script> <org file> <stub kind> <prompt> <allowed tool>...
capture_note() {
    local script="$1" org_file="$2" stub="$3" prompt="$4"
    shift 4

    if ! command -v claude >/dev/null; then
        printf '✓ logged to %s (claude not installed — no %s stub)\n' "$org_file" "$stub"
        sleep 1
        return 0
    fi

    local detach
    detach="$(dirname "$0")/detach"
    if [ ! -x "$detach" ]; then
        echo "$script: logged to $org_file, no $stub stub: $detach missing; run install/stow" >&2
        sleep 2
        return 1
    fi

    local log prompt_file tools runner
    log="$LOG_DIR/$(date +%Y%m%d-%H%M%S)-$script.log"
    prompt_file="$(mktemp "${TMPDIR:-/tmp}/$script-prompt.XXXXXX")"
    printf '%s' "$prompt" >"$prompt_file"
    # Stdin, not an argument: --allowedTools is variadic and swallows a positional prompt.
    tools="$(printf '%q ' "$@")"
    runner="cd $(printf %q "$VAULT") && $(printf %q "$(command -v claude)") -p --model sonnet --allowedTools $tools<$(printf %q "$prompt_file") >$(printf %q "$log") 2>&1; rm -f $(printf %q "$prompt_file")"
    "$detach" sh -c "$runner" >/dev/null 2>&1 &
    disown
    printf '✓ logged — %s stub landing in notes/ (log: %s)\n' "$stub" "${log/#$HOME/\~}"
    sleep 1
}
