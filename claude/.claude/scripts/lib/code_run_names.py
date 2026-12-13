"""code_run_names.py: the script names of /code's phase and review steps, the wait verbs of code_wait.py (one agent,
the review step), and which review wait call starts the driver.
Imports nothing. Owner of these names. Import them; never write a second copy."""

# The /code run folder under the git dir: `git rev-parse --git-path code-phase`.
RUN_FOLDER_NAME = "code-phase"
PHASE_START_SCRIPT = "phase_start.py"
# The prose loop's end of a phase: its targeted check, the change-file check and the plan tick.
FULL_CHECK_SCRIPT = "full_check.py"
TARGETED_FLAG = "--targeted"
PHASE_CHANGE_FILE_SCRIPT = "phase_change_file.py"
PLAN_EDIT_SCRIPT = "plan_edit.py"
TICK_VERB = "tick"
REVIEW_DRIVER_SCRIPT = "review_driver.py"
WAIT_SCRIPT = "code_wait.py"
# code_phase.py runs a phase's handoff steps: `start` runs phase_start.py, `after-coder` starts and waits on the review.
PHASE_SCRIPT = "code_phase.py"
PHASE_START_VERB = "start"
AFTER_CODER_VERB = "after-coder"
# Printed by an `after-coder` call once the review driver started: the hand-back gate counts only such a call.
REVIEW_RUNS_LINE = "Review driver started for this phase."
WAIT_AGENT_VERB = "agent"
# The first words of a `code_wait.py agent` result that holds no report: the agent still runs, or left none.
STILL_WORKING = "Still working. Run the same command again."
NO_REPORT = "The agent finished with no report."
WAIT_REVIEW_VERB = "review"
# In a `code_wait.py review` call, the word before the review_driver.py flags; a call with none only waits.
DRIVER_FLAGS_MARK = "--"
# The words after `code_wait.py` in the call that starts a review, as a message shows them.
REVIEW_START_ARGS = (f"{WAIT_REVIEW_VERB} <repo> {DRIVER_FLAGS_MARK} "
                     "<review_driver.py flags, without --repo and --state>")


def review_start_flags(words):
    """The review_driver.py flags of a review wait call that starts the driver, from the words after the review verb
    (`<repo> -- <flags>`); None for any other call."""
    if len(words) >= 3 and words[1] == DRIVER_FLAGS_MARK:
        return words[2:]
    return None
