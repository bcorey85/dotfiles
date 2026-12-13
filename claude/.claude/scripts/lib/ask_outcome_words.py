"""The ask outcome words and the relay option names. Imports nothing."""

ACCEPTED = "accepted"
# The ask entry key the loop sets on a wanted-change ask (a coder's edit to a protected file that the ask
# proposes to keep). A reader never works this out from the change text.
WANTED_CHANGE_KEY = "wanted_change"
SESSION_MAY_REJECT_WANTED = "a session may reject a wanted change itself; only an accept needs the user"
# The ask entry key that lists the AC ids a user-only phase ask names.
CRITERIA_KEY = "criteria"
APPROVAL_REASON = "a fix coder edited a protected file"
REJECTED = "rejected"


# The options that relay a user ruling given to another session, as the ruling parsers accept them and as the
# refusals and usage lines print them.
RELAYED_BY_FLAG = "--relayed-by"
# The retired option that carried the user's words. A call that still passes it is refused: no ruling stores
# the user's words.
RETIRED_QUOTE_FLAG = "--quote"
RELAY_USAGE = f"{RELAYED_BY_FLAG} <session name or id>"

