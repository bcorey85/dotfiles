"""The ask outcome words and the relay option names. Imports nothing."""

ACCEPTED = "accepted"
# The ask entry key that marks an ask only the user accepts: a coder's edit to an approval-only file (except the
# scripts CLAUDE.md, which the session rules), or an ask that names a user-owned criterion (it then also carries
# CRITERIA_KEY). What a session may still rule on one: `review_asks.session_may_rule`.
USER_ONLY_KEY = "user_only"
# The ask entry key the loop sets on a wanted-change ask (a coder's edit to an approval-only file that the ask
# proposes to keep). A reader never works this out from the change text.
WANTED_CHANGE_KEY = "wanted_change"
SESSION_MAY_REJECT_WANTED = "a session may reject a wanted change itself; only an accept needs the user"
# The ask entry key that lists the criterion ids a user-only phase ask names.
CRITERIA_KEY = "criteria"
APPROVAL_REASON = "a fix coder edited an approval-only file"
# The mark a listing prints in front of or after a `user_only` ask.
USER_ONLY_MARK = "[user only]"
REJECTED = "rejected"
# A review-fix outcome: the ruler accepted the ask and its change is already in the tree. It logs as ACCEPTED and
# writes no finding.
APPLIED = "applied"
# A review-fix outcome valid only on a user-only ask in a session call: the ask is not ruled and waits for the user's
# own `--by user` call. It logs nothing.
HELD = "held"


# The options that relay a user ruling given to another session, as the ruling parsers accept them and as the
# refusals and usage lines print them.
RELAYED_BY_FLAG = "--relayed-by"
# The retired option that carried the user's words. A call that still passes it is refused: no ruling stores
# the user's words.
RETIRED_QUOTE_FLAG = "--quote"
RELAY_USAGE = f"{RELAYED_BY_FLAG} <session name or id>"

