"""Who ruled on each ask of a review-fix packet, as the saved state keeps it under `asks_decided_by`."""
import plan_format
from review_fix_state import ASKS_DECIDED_BY_KEY, UsageError


def ask_deciders(state):
    """Who ruled on each ask of state: a list with one entry per ask, None for an ask nobody ruled on yet."""
    # A state with no key (before the first asks-done): no ask is on record as user-ruled.
    deciders = state.get(ASKS_DECIDED_BY_KEY)
    if deciders is None:
        return [None] * len(state["asks"])

    if not isinstance(deciders, list) or len(deciders) != len(state["asks"]):
        raise UsageError(f"{ASKS_DECIDED_BY_KEY} in the saved state must be a list with one entry per ask "
                         f"({len(state['asks'])}), not {deciders!r}.")
    for decider in deciders:
        if decider is not None and not plan_format.is_ruling_by(decider):
            raise UsageError(f"{ASKS_DECIDED_BY_KEY} in the saved state holds {decider!r}; each entry must be "
                             f"null, {plan_format.USER_RULING!r} or {plan_format.SESSION_RULING!r}.")
    return deciders


def uniform_deciders(asks, decided_by):
    """The deciders of a first asks-done call: `decided_by` ruled on every ask."""
    return [decided_by] * len(asks)


def set_ask_decider(state, index, decided_by):
    """Records who ruled on ask `index`: the latest decider of the ask's answer, so a session correction that
    changes a user-ruled ask's answer drops its user ruling."""
    deciders = ask_deciders(state)
    deciders[index] = decided_by
    state[ASKS_DECIDED_BY_KEY] = deciders
