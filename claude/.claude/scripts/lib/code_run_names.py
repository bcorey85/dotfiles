"""code_run_names.py: the script names of /code's phase and review steps and the wait verbs of code_wait.py (one agent,
the review step).
Imports nothing. Owner of these names. Import them; never write a second copy."""

PHASE_START_SCRIPT = "phase_start.py"
REVIEW_DRIVER_SCRIPT = "review_driver.py"
WAIT_SCRIPT = "code_wait.py"
WAIT_AGENT_VERB = "agent"
WAIT_REVIEW_VERB = "review"
# In a `code_wait.py review` call, the word before the review_driver.py flags; a call with none only waits.
DRIVER_FLAGS_MARK = "--"
# The words after `code_wait.py` in the call that starts a review, as a message shows them.
REVIEW_START_ARGS = (f"{WAIT_REVIEW_VERB} <repo> {DRIVER_FLAGS_MARK} "
                     "<review_driver.py flags, without --repo and --state>")
