# Sourced by zsh/.zshenv. Moves the shell of each Claude Code Bash call into its own capped systemd scope.
# A script whose own memory passes the cap is killed (exit 137) and the shell goes on. Writes to tmpfs (/dev/shm, and
# /tmp where it is tmpfs) count against the call's cap (6G default); then the call's own shell can be the one killed, and its later
# steps do not run. claude and herdr are outside the scope.
# Children inherit the scope and an oom_score_adj of 500, so a global out-of-memory kill takes them first.

# Fail open: when the modules, the bus call or the move fails, one stderr line is printed and the command runs with no cap.
# With no busctl or no user bus it runs with no cap and no line.

# AGENT_SCRIPT_MEMORY_MAX (digits then K, M or G) replaces the 6G default; a bad value prints one line and 6G applies.
# No subprocess before the bus call: this runs on every Bash call.

_agent_script_cap_apply() {
    emulate -L zsh
    [[ -n $CLAUDECODE ]] || return 0
    [[ -o interactive ]] && return 0
    # A zsh nested inside a Bash call has a parent that is not claude, so it stays where it is.
    local parent_name=
    if [[ $CLAUDE_PID != $PPID ]]; then
        { read -r parent_name < /proc/$PPID/comm } 2>/dev/null
        [[ $parent_name == claude ]] || return 0
    fi
    setopt no_hash_cmds
    whence -p busctl >/dev/null || return 0
    [[ -n $XDG_RUNTIME_DIR && -e $XDG_RUNTIME_DIR/bus ]] || return 0
    # A zsh exec'd as the call's last command has claude as parent, but is already out of claude's cgroup
    # (in the call's scope, or in a scope the call started): it stays there.
    [[ $(</proc/$$/cgroup) == $(</proc/$PPID/cgroup) ]] || return 0

    local oom_adj=
    { read -r oom_adj < /proc/$$/oom_score_adj } 2>/dev/null
    if [[ $oom_adj == (|-)<-> ]] && (( oom_adj < 500 )); then
        { print -r -- 500 > /proc/$$/oom_score_adj } 2>/dev/null
    fi

    local default_cap=6G
    local cap=${AGENT_SCRIPT_MEMORY_MAX:-$default_cap}
    local -A digit_limit=(K 15 M 12 G 9)
    local cap_digits=0 significant_digits
    if [[ $cap == <->[KMG] ]]; then
        cap_digits=${cap%[KMG]}
        significant_digits=${cap_digits#${cap_digits%%[^0]*}}
        if (( ${#significant_digits} > digit_limit[${cap[-1]}] )); then
            cap_digits=0
        fi
    fi
    if (( cap_digits == 0 )); then
        print -u2 -r -- "agent-script-cap: AGENT_SCRIPT_MEMORY_MAX=${cap//$'\n'/ } is not digits then K, M or G above zero (at most ${digit_limit[K]} digits for K, ${digit_limit[M]} for M, ${digit_limit[G]} for G); using $default_cap"
        cap=$default_cap
        cap_digits=${cap%[KMG]}
    fi
    local -A unit_size=(K 1024 M 1048576 G 1073741824)
    local cap_bytes=$(( cap_digits * unit_size[${cap[-1]}] ))

    local no_cap_prefix="agent-script-cap: this command runs with no memory cap:"
    local -a added_modules
    local module
    {
        for module in zsh/datetime zsh/zselect; do
            zmodload -e $module && continue
            if ! zmodload $module 2>/dev/null; then
                zmodload -u $module 2>/dev/null
                print -u2 -r -- "$no_cap_prefix zsh module $module did not load"
                return 0
            fi
            added_modules+=$module
        done
        # A pid can come back while a background child keeps an older scope open, so the name carries the time too.
        local unit=agent-script-$$-${EPOCHREALTIME//[.,]/}.scope
        local bus_text bus_status
        bus_text=$(busctl --user --quiet --timeout=1 call org.freedesktop.systemd1 /org/freedesktop/systemd1 \
            org.freedesktop.systemd1.Manager StartTransientUnit 'ssa(sv)a(sa(sv))' $unit fail 5 \
            PIDs au 1 $$ MemoryMax t $cap_bytes MemorySwapMax t 0 OOMPolicy s continue \
            CollectMode s inactive-or-failed 0 2>&1 >/dev/null)
        bus_status=$?
        if (( bus_status != 0 )); then
            print -u2 -r -- "$no_cap_prefix busctl exited $bus_status${bus_text:+: ${bus_text//$'\n'/ }}"
            return 0
        fi

        local ten_millisecond_waits
        for (( ten_millisecond_waits = 0; ten_millisecond_waits < 50; ten_millisecond_waits++ )); do
            [[ $(</proc/$$/cgroup) == *"/$unit" ]] && return 0
            zselect -t 1
        done
        print -u2 -r -- "$no_cap_prefix the shell was not seen in $unit within 0.5 s"
        return 0
    } always {
        (( $#added_modules == 0 )) || zmodload -u $added_modules
    }
}
_agent_script_cap_apply
unfunction _agent_script_cap_apply
