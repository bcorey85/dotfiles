"""Shared fixture for tests of scripts/.local/bin/herdr-wake-limited."""

import contextlib
import datetime
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from stubs import write_stub

HERDR_WAKE_LIMITED = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "herdr-wake-limited"

# Panes live in $STATE_DIR/panes.json ({pane_id: {"cwd", "text"}}); every
# send-keys call is appended to $STATE_DIR/keys. A `no-answer` file makes every
# call fail, as when no herdr socket answers.
STUB_HERDR_API = r"""
state="$STATE_DIR"
[ -f "$state/no-answer" ] && exit 1
case "$1 $2" in
    "agent list")
        python3 -I - "$state/panes.json" <<'PY'
import json, sys
panes = json.load(open(sys.argv[1]))
agents = [{"agent": pane.get("kind", "claude"), "pane_id": pid, "cwd": pane["cwd"],
           "agent_status": pane.get("status", "idle"),
           **({"agent_session": {"value": pane["session"]}} if pane.get("session") else {})}
          for pid, pane in panes.items()]
print(json.dumps({"result": {"agents": agents}}))
PY
        ;;
    "agent read")
        python3 -I - "$state/panes.json" "$3" <<'PY'
import json, sys
panes = json.load(open(sys.argv[1]))
pane = panes[sys.argv[2]]
if pane.get("fail_read"):
    sys.exit(1)
print(pane["text"])
PY
        ;;
    "agent send-keys")
        if python3 -I - "$state/panes.json" "$3" <<'PY'
import json, sys
panes = json.load(open(sys.argv[1]))
sys.exit(0 if panes[sys.argv[2]].get("fail_keys") else 1)
PY
        then
            exit 1
        fi
        echo "$3 $4" >> "$state/keys"
        echo '{"result":{}}'
        ;;
    "agent prompt")
        [ -f "$state/no-prompt" ] && exit 1
        printf '%s %s\n' "$3" "$4" >> "$state/prompts"
        echo '{"result":{}}'
        ;;
    "notification show")
        [ -f "$state/no-notify" ] && exit 1
        echo "$*" >> "$state/notifications"
        echo '{"result":{}}'
        ;;
esac
"""

RESET_PROMPT = "Your usage limit has reset\nPress enter to continue"
NORMAL_WAIT = "Usage limit reached · limit resets 3:45pm\nContinuing automatically at 3:45pm · Esc to cancel"
LOGIN_EXPIRED_TAIL = "● Login expired · Please run /login\n\n✻ Sautéed for 0s\n╭──────────╮\n│ >        │\n╰──────────╯"
PROMPT_MARKER = "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
# A usage-limit reset an hour ago: past its margin, inside the resume age cap.
RESET_AN_HOUR_AGO = int(datetime.datetime.now(datetime.timezone.utc).timestamp()) - 3600

DEFAULT_STATE_HOME = object()


def assistant_turn(uuid="a-1", text="Done."):
    content = [{"type": "text", "text": text}] if text is not None else []
    return {"type": "assistant", "uuid": uuid, "message": {"role": "assistant", "content": content}}


def load_wake_module(script_path=HERDR_WAKE_LIMITED):
    loader = importlib.machinery.SourceFileLoader("herdr_wake_limited_under_test", str(script_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class HerdrWakeLimitedTestBase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        # A link, not a copy: the script finds the toolkit lib from its real path.
        (self.bin_dir / "herdr-wake-limited").symlink_to(HERDR_WAKE_LIMITED)
        write_stub(self.bin_dir / "herdr-api", STUB_HERDR_API)

        self.state_dir = self.root / "state"
        self.state_dir.mkdir()
        self.keys = self.state_dir / "keys"
        self.log_file = self.root / "xdg-state" / "herdr-wake-limited.log"
        self.noticed_file = self.root / "xdg-state" / "herdr-wake-limited.noticed"

    def set_panes(self, panes):
        (self.state_dir / "panes.json").write_text(json.dumps(panes))

    def set_pane(self, text=RESET_PROMPT, *, cwd="/work/a", pane_id="wS:p1", **extra):
        self.set_panes({pane_id: {"cwd": cwd, "text": text, **extra}})

    def make_blocker(self):
        blocker = self.root / "not-a-dir"
        blocker.write_text("")
        return blocker

    def run_wake(self, *args, state_home=DEFAULT_STATE_HOME, tuios=False, stub_on_path=True):
        env = dict(os.environ)
        env.pop("TUIOS_SOCKET", None)
        if tuios:
            env["TUIOS_SOCKET"] = str(self.root / "tuios.sock")
        env["HOME"] = str(self.root)
        if stub_on_path:
            env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        else:
            # Drop every entry that holds a herdr-api, so only the script's own prepend can find one.
            entries = env["PATH"].split(os.pathsep)
            kept = [entry for entry in entries if not shutil.which("herdr-api", path=entry)]
            env["PATH"] = os.pathsep.join(kept)
        env["STATE_DIR"] = str(self.state_dir)
        env.pop("XDG_STATE_HOME", None)
        env.pop("CLAUDE_CONFIG_DIR", None)
        if state_home is DEFAULT_STATE_HOME:
            state_home = self.root / "xdg-state"
        if state_home is not None:
            env["XDG_STATE_HOME"] = str(state_home)
        return subprocess.run(
            [str(self.bin_dir / "herdr-wake-limited"), *args], env=env, capture_output=True, text=True, timeout=30
        )

    def sent_keys(self):
        if not self.keys.exists():
            return []
        return self.keys.read_text().splitlines()

    def notifications(self):
        notified = self.state_dir / "notifications"
        if not notified.exists():
            return []
        return notified.read_text().splitlines()

    def prompts(self):
        prompts_file = self.state_dir / "prompts"
        if not prompts_file.exists():
            return []
        return prompts_file.read_text().splitlines()

    def write_transcript(self, session, last_record, trailing=()):
        transcript = self.root / ".claude" / "projects" / "-work-a" / f"{session}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        first = {"type": "user", "uuid": "u-1", "message": {"role": "user", "content": "go"}}
        records = [first, last_record, *trailing]
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))

    def api_error(self, uuid, error, **fields):
        return {
            "type": "assistant",
            "uuid": uuid,
            "isApiErrorMessage": True,
            "error": error,
            "timestamp": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(),
            "message": {"role": "assistant", "content": [{"type": "text", "text": "API Error"}]},
            **fields,
        }

    def stopped_pane(self, session="s-1", text="> ", **extra):
        return {"wS:p1": {"cwd": "/work/a", "text": text, "session": session, **extra}}

    def stage_error(self, error="server_error", *, uuid="e-1", session="s-1", text="> ", trailing=(), **fields):
        self.write_transcript(session, self.api_error(uuid, error, **fields), trailing=trailing)
        self.set_panes(self.stopped_pane(session=session, text=text))

    def resumed_file(self):
        return self.root / "xdg-state" / "herdr-wake-limited.resumed"

    def write_resumed(self, text):
        self.resumed_file().parent.mkdir(parents=True, exist_ok=True)
        self.resumed_file().write_text(text)

    def resumed_uuids(self):
        if not self.resumed_file().exists():
            return []
        state = json.loads(self.resumed_file().read_text())
        return [entry["uuid"] for entry in state.values()]

    def resumed_counts(self):
        state = json.loads(self.resumed_file().read_text())
        return {session_id: entry["count"] for session_id, entry in state.items()}

    def reset_prompts_and_resumed(self):
        self.resumed_file().unlink(missing_ok=True)
        (self.state_dir / "prompts").unlink(missing_ok=True)

    @contextlib.contextmanager
    def unreadable_transcript(self, session="s-1"):
        transcript = next((self.root / ".claude" / "projects").rglob(f"{session}.jsonl"))
        transcript.chmod(0)
        try:
            yield transcript
        finally:
            transcript.chmod(0o644)
