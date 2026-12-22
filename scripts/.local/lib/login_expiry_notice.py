"""login_expiry_notice.py: detect a Claude pane stopped on an expired login (visible screen or transcript) and announce
it once per stuck spell via herdr notifications."""

import json

import api_error_stop
import claude_pane_screen
import herdr_agents
import script_utils


def load_noticed(noticed_file):
    """Pane ids kept by an earlier run; missing or corrupt reads as empty so no pane is missed."""
    try:
        loaded = json.loads(noticed_file.read_text())
    except (OSError, ValueError):
        return set()
    try:
        return set(loaded)
    except TypeError:
        return set()


def save_noticed(noticed_file, still_stuck, warn):
    """Write the current stuck pane ids atomically, warning on write failure."""
    try:
        noticed_file.parent.mkdir(parents=True, exist_ok=True)
        script_utils.write_text_atomically(noticed_file, json.dumps(sorted(still_stuck)))
    except OSError as error:
        warn(f"could not write {noticed_file}: {error}")


def detect_login_expired(agent, screen):
    """Matched login-expired label, TRANSCRIPT_UNREADABLE on a transient read error, or None."""
    login_line = claude_pane_screen.login_expired_line(screen)
    if login_line:
        return login_line
    transcript = herdr_agents.herdr_agent_transcript(agent)
    if transcript is None:
        return None
    record = script_utils.last_api_error(transcript, report_unreadable=True)
    if record == script_utils.TRANSCRIPT_UNREADABLE:
        return script_utils.TRANSCRIPT_UNREADABLE
    if record is None:
        return None
    if api_error_stop.error_reason(record) == api_error_stop.LOGIN_EXPIRED:
        return "Login expired (transcript)"
    return None


def notify_once(agent, login_line, noticed, record_action, warn):
    """Announce a stuck pane once; True when announced (now or earlier), False on notify failure."""
    pane_id = agent["pane_id"]
    if pane_id in noticed:
        return True
    cwd = agent.get("cwd", "")
    body = f"{pane_id} in {cwd} stopped on {login_line}; run /login there"
    shown = herdr_agents.herdr_api(
        "notification", "show", "herdr-wake-limited: login expired", "--body", body, "--sound", "request"
    )
    if shown is None:
        warn(f"could not notify about {pane_id}")
        return False
    record_action(agent, "login expired", "login-expired")
    return True


def check_pane(agent, screen, noticed, under_tuios, record_action, warn):
    """Check one waiting pane for an expired login; returns `(handled, stays_noticed)`."""
    pane_id = agent["pane_id"]
    if screen is None:
        return True, pane_id in noticed
    detected = detect_login_expired(agent, screen)
    if detected == script_utils.TRANSCRIPT_UNREADABLE:
        return True, pane_id in noticed
    if detected:
        return True, not under_tuios and notify_once(agent, detected, noticed, record_action, warn)
    return False, False
