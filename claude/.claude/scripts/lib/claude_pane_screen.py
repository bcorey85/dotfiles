"""claude_pane_screen.py: what the visible screen of a Claude pane shows (the usage-limit reset prompt, an expired
login, typed text in the input line) and the read of that screen. Owner of these screen facts. Standard library and
herdr_agents only."""

import re

import herdr_agents

PHRASES = ("your usage limit has reset", "press enter to continue")
VISIBLE_LINES = "15"
BOTTOM_LINES = 6
LOGIN_BOTTOM_LINES = 10
# A whole line: plain words, then the hint. Quotes, prompts or other text around
# the phrase mean a pane is discussing it, not showing it.
LOGIN_LINE = re.compile(r"^(?:[●⎿]\s*)?[A-Za-z][A-Za-z ]* · Please run /login$")

# Claude's input line: `> text`, `U+276F text`, or either inside the box's side borders (`│ > text │`).
INPUT_LINE = re.compile(r"^(?:│\s*)?[>\u276f](?:\s+(?P<typed>.*?))?\s*(?:│)?$")
# The hint Claude shows in an empty input line.
INPUT_PLACEHOLDER_START = 'Try "'


def read_visible(pane_id):
    """The visible screen text of a pane, or None when herdr gives no answer."""
    return herdr_agents.herdr_api("agent", "read", pane_id, "--source", "visible", "--lines", VISIBLE_LINES)


def holds_limit_reset_prompt(text):
    """True when the prompt's lines sit at the bottom of the screen. Lines are joined with spaces, so a phrase a
    narrow pane wrapped still matches, and a pane that only quotes the phrases higher up does not."""
    lines = [line for line in text.splitlines() if line.strip()]
    bottom = " ".join(" ".join(lines[-BOTTOM_LINES:]).split()).lower()
    return all(phrase in bottom for phrase in PHRASES)


def login_expired_line(text):
    """The first whole login-expired line among the bottom lines of the screen, else None."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[-LOGIN_BOTTOM_LINES:]:
        if LOGIN_LINE.match(line):
            return line
    return None


def input_may_hold_text(text):
    """True when Claude's input line, the last prompt-marker line on the screen, holds typed text, or when the screen
    shows no input line at all (the input is unknown, so nothing may be sent). An empty line and the placeholder hint
    (`Try "..."`) are not typed text; the box's side borders are ignored."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    marker_lines = [line for line in lines if INPUT_LINE.match(line)]
    if not marker_lines:
        return True
    typed_group = INPUT_LINE.match(marker_lines[-1]).group("typed")
    typed = (typed_group or "").strip()
    if not typed:
        return False
    return not typed.startswith(INPUT_PLACEHOLDER_START)
