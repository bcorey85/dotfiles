"""capped_review.py: the one owner of `effective_status`, the status every reader decides clean on.
It imports nothing from handback.py, which imports it."""

import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import reviewed_tree
from script_utils import is_blocker

# The status for a loop that stopped at its round budget with findings left open.
CAP_REACHED = "cap-reached"
DEFERRED = "deferred"


def passed_receipt_covers(repo):
    """True when a valid full-check receipt whose result is `passed` covers the tree at `repo` now."""
    import full_check
    import full_check_receipt

    if not repo:
        return False
    receipt = full_check_receipt.valid_receipt(repo)
    return receipt is not None and receipt["result"] == full_check.PASSED


def effective_status(packet, repo):
    """A `cap-reached` packet reads as `deferred` when it holds no blocker (no `blockers` entry, no blocker in
    findings_remaining), no open class and no scoped reviewer that could not run, and a passed full check covers the
    tree at `repo` now: either a valid full-check receipt whose result is `passed` (lib/full_check_receipt.py, which a
    commit of notes alone leaves valid), or the packet's passed full check whose tree fingerprint (`full_check_tree`)
    equals the fingerprint of the work tree now. A check older than the last change, one with no fingerprint, or a
    repo that cannot be fingerprinted keeps `cap-reached`. Any other status is returned as it is."""
    import full_check

    if packet["status"] != CAP_REACHED:
        return packet["status"]
    if packet["blockers"] or any(is_blocker(item) for item in packet["findings_remaining"]):
        return CAP_REACHED
    if packet["open_classes"] or packet["unrun_reviewer"]:
        return CAP_REACHED
    if not repo:
        return CAP_REACHED
    if passed_receipt_covers(repo):
        return DEFERRED
    if packet["full_check"] != full_check.PASSED or not packet["full_check_tree"]:
        return CAP_REACHED

    found = reviewed_tree.fingerprint(repo)
    if found is None or found[1] != packet["full_check_tree"]:
        return CAP_REACHED
    return DEFERRED
