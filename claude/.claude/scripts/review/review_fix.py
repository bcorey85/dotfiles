#!/usr/bin/env python3
"""review_fix.py: the fixed steps of /review and /fix as a script. Both skills run `launch`, which runs the review
loop as a script, then `packet`, and do exactly what the ACTION lines say. The script reads the packet through
handback.py, routes on status, renders the packet, logs the rows, posts the Aikido replies, and prints what the model
still judges.

  review_fix.py packet --skill review|fix [options] [< packet]
      --scope branch-exit|standalone   scope of the rows of an ask with no row_identity (review: branch-exit with base=)
      --lane <lane>  lane of those rows and the escape rows (default none for review, code for fix); `ledger registry`
                     lists the allowed values
      --source conversation|cc|handoff (fix, required: from the launch record or here) where the findings came
                     from; escapes log only for conversation. A packet whose record and command line name none exits 2
      --escape "file=<p>|class=<c>|severity=<s>|gate_missed=<g>|guard=<r>|desc=<one line>"   (fix, repeatable)
      --aikido "<path>:<line>=<comment_id>"                                                 (fix, repeatable)
      --pr <number>  (fix) the PR the Aikido comments are on; without it gh asks the current branch
                     (--source, --aikido and --pr merge with the launch record's: a comment id named twice posts once,
                     two different --source or --pr values exit 2)
      --plan <path>  the run's plan: a held plan impact that only rewords a criterion is adopted when the plan holds
                     a standing ruling that covers rewords (the packet command of a /code run carries it)
      --launch <launch.json>  the run's launch record, which `launch` adds to the packet command it prints; asks-done
                     reads the fix run's flags from it, and `packet` reads its `user_ruled` findings
      With empty stdin, `packet` reads this session's latest review-loop hand-back: the loop script stores it
      itself (write_handback_rows) after `launch`, and handback.py's hook stores it for a dispatched agent. It
      refuses when the session has no dispatch on record. When the loop ended without handing back, it prints
      `ACTION: stop-no-handback` and leaves the saved state alone: re-dispatch once, then stop and show the user the
      loop's final text on a second miss.
      A re-run on the same hand-back (the same stored row; the same text, for a packet on stdin) repeats no side
      effect: posted replies, logged escapes and hunk-notes are kept in the state. Two dispatches that return the
      same text are two runs.
  review_fix.py launch [--repo <abs path>] [--fix <findings file> --source conversation|cc|handoff [--no-review]
                       [--also-fix <findings file>] [--aikido <path>:<line>=<id>]... [--pr <N>]
                       [--user-ruled <N>]... [--session-ruled <N>]...] [--base <ref>] [--plan <path>] [--file <path>]...
                       [--ruled-out <path>]... [--handoff <file>] [--test <cmd>]... [--ci-gate <run>] [--fast|--deep]
                       [--skip-gate <gate>]... [--run-notes <file>] [--iter N] [--fix-rounds N]
                       [--post-cap-passes <kinds>] [--lane <lane>] [--detach]
                                         start the scripted review loop as a detached process (review_launch.py; `launch
                                         --help` lists the flags). It returns when the loop asks for reviewers
                                         (`ACTION: dispatch-reviewer`, see reviewer_dispatch.py) or when the loop
                                         script exits, and then names the packet command to run. --detach returns
                                         once the loop started and names the code_wait.py wait. Exits 2 when
                                         CLAUDE_CODE_SESSION_ID is not set, on a bad flag or findings file, on a
                                         review-first run with nothing to review, and when a live loop of the repo
                                         started in the other mode (fix or review) still runs.
  review_fix.py escape --escape "..."...   log escape rows from the saved packet state (fix, repeatable)
  review_fix.py asks-done --by <user|session> [--packet <packet_id>] [--correct] <outcome>...
                                         one outcome per ask, in order: {outcomes},
                                         optional ":<one line note>" after it; modified needs the note, the
                                         ruler's change.
                                         accepted: {accept_means}; rejected: {reject_means};
                                         applied: {applied_means}.
                                         held: {held_means}.
                                         Logs one row per ask, once. With an ask accepted or modified it writes them
                                         to <git dir>/review-fix/ask-findings.md and prints `ACTION: redispatch`
                                         with the fix run's launch line (review_fix_asks.py). `ACTION: done` when
                                         all are rejected or applied, when only plan-impact asks were accepted
                                         (they write no findings), and on a retry after the launch line printed
                                         (it prints the stored launch line again). A retry with outcomes that
                                         differ from the ones already logged is refused (exit 2); --correct
                                         changes an answer of the current packet once every ask of the first
                                         asks-done has logged and until its fix run launches (printed or not).
                                         `ACTION: launch-fix-run` when the run has no
                                         launch flags on record: the findings file is written and the line is
                                         `review_fix.py launch --fix <file> [--user-ruled <N>]...
                                         --source conversation --iter <n>
                                         [--fix-rounds <n>] [--post-cap-passes <kinds>]
                                         --repo <repo> --detach`. Both launch lines carry `--user-ruled <N>` for
                                         each finding N of the findings file whose ask the user answered
                                         (asks-done or --correct --by user); a finding only a session
                                         answered carries `--session-ruled <N>` instead (the coder's re-ask of it is
                                         a skip), and a session correction that changes a
                                         user-ruled ask's answer drops its `--user-ruled <N>`.
                                         An {plain_outcomes} outcome on an ask whose proposed
                                         change is conditional ("if not confirmed, revert X") is refused with
                                         exit 2 and nothing logged:
                                         answer it with '{modified}:<the change to make, with no condition>'.
                                         --correct <outcome>... re-answers the asks until the packet's fix run
                                         has launched: it logs a row for each changed ask (an unchanged ask keeps
                                         its earlier decider), rewrites the findings file
                                         and prints the launch line (`ACTION: done` when no ask is left to
                                         apply). It refuses after the launch, at stage plan-impact or redispatch,
                                         while the first asks-done has unlogged asks, and for another packet.
                                         --by is required: user when the user gave the answer, session when the
                                         session ruled on the asks itself. A call without it exits 2 and logs nothing.
                                         A user ruling given to another live session: add to --by user
                                         `{relay_usage}`
                                         The script needs a real user turn of that session's transcript typed
                                         after the asks were filed, and exits 2 with nothing logged when any
                                         lookup fails. The user's words are never passed or stored.
                                         Answers one packet. When a second packet handed back before the first one's
                                         asks were answered, both wait: asks-done then refuses and lists them, and
                                         --packet <packet_id> names the one the outcomes belong to.
  review_fix.py decide <adopt|keep> --by <user|session> --ruling "<the decision in one line>" [--plan <path>]
                                         Only --by user is the user's own word. adopt prints `ACTION: redispatch`
                                         unless every held impact is applied and nothing else is open (then `done`,
                                         or `stop` when the gate cannot be credited); when the run has launch flags
                                         on record, it writes the first handoff plus the RESOLVED lines to <git
                                         dir>/review-fix/adopt-handoff.md and prints the ready launch line (`launch
                                         --iter <n> [--fix-rounds <n>]
                                         [--post-cap-passes <kinds>] <the first run's flags>
                                         --handoff <that file> --detach`);
                                         otherwise it prints the lines to build it by hand.
                                         With no saved state, a finished one, or one that waits on a different plan
                                         impact than the hand-back holds, it reads the held plan impacts from this
                                         session's hand-back: keep records the ruling; adopt with every impact
                                         applied and nothing else open in the packet records it and clears the gate;
                                         any other adopt logs the deviation and stops (the caller reruns its
                                         review). --by session is refused with no --plan, an unreadable criteria
                                         owner, or owner `user`. A user ruling given to another live session:
                                         add to --by user
                                         `{relay_usage}`
                                         That session must hold a user turn typed after the impact was filed;
                                         the entry and a plan-ruling-relayed row record the relayer and the
                                         turn's time.
  review_fix.py decide discuss          print the decide commands for a plan-impact ruling and record nothing.
  review_fix.py defer <handoff file>    /code's phase-end deferral of held plan impacts. The handoff file must hold
                                         `plan_impact: RESOLVED: deferred to phase end by the session, <date>:
                                         <summary>`; records the ruling so the push check counts the review as clean.

State lives in <git dir>/review-fix/state.json. A packet that does not parse stops with exit 2. Env
REVIEW_FIX_CLAUDE_DIR overrides the toolkit folder; REVIEW_FIX_HUNK_NOTES and REVIEW_FIX_GH override the hunk-notes
and gh commands; REVIEW_FIX_LOOP_SCRIPT overrides the loop script `launch` runs; HANDBACK_STORE_DIR overrides the
hand-back store; CLAUDE_CODE_SESSION_ID names the session."""
import json
import os
import pathlib
import shlex
import sys
import time
from typing import NamedTuple

SIBLING_FOLDERS = (".", "../lib", "../code", "../telemetry")
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in SIBLING_FOLDERS]
import capped_review
import handback
import handback_store
import handoff_files
import plan_format
import review_asks
import review_launch
import review_scope_names
import review_user_ruled
import script_utils
import uncommitted_hunks
from aikido_targets import AikidoSpecError, parse_targets
from ask_outcome_words import RELAY_USAGE
from capped_review import CAP_REACHED
from handback import FIX_REMOVED_CHANGE, PLAN_IMPACT_STATUS, PacketError, item_text
from review_blocker_text import blocker_text
from review_fix_adopted import ADOPTED_KEEP_LINE, adopted_keep_source, adopted_row_impacts
from review_fix_asks import (
    command_asks_done,
    findings_covered_by_impact,
    missing_packet_repo_reason,
    packet_repo,
    relaunch_line,
    required_packet_repo,
)
from review_fix_names import PACKET_IDENTITY_KEYS
from review_fix_plan_impacts import (
    APPLIED_ADOPT_LINE,
    APPLIED_KEEP_LINE,
    PlanImpactSource,
    pop_decide_relay,
    present_plan_impacts,
    print_settled,
    record_ruling,
    refuse_session_ruling,
    settle_ruling,
    settle_stage,
    verified_decide_relay,
    write_ruling_entry,
)
from review_fix_state import (
    ADD_DEVIATIONS_LINE,
    ASK_LOGGER,
    CLAUDE_DIR,
    DEFER_LINE,
    DEFER_LINE_PREFIX,
    PLAN_IMPACT_FILED_AT_KEY,
    REVIEW_FIX_COMMAND,
    UsageError,
    add_carried_keys,
    argument_parser,
    load_fix_state,
    missing_fix_state_error,
    print_action,
    print_user_block,
    read_state,
    repo_that_logged_packet_asks,
    review_fix_dir,
    review_fix_state_file,
    save_fix_state,
)
from review_loop_post_cap import cap_summary_line
from saved_handback import NoHandbackError, dispatched_repo, read_message
from script_utils import one_line, run_command, split_location

NOTHING_OUTSTANDING = "No issues found that warrant auto-fix. Ready for `/commit`."
LOGGED_HEADING = "LOGGED / POSTED (mention failures, never block on them):"
FINISHED_STAGES = ("done", "redispatch")
ADOPT_HANDOFF_NAME = "adopt-handoff.md"
LOOP_SCRIPT = pathlib.Path(os.environ.get("REVIEW_FIX_LOOP_SCRIPT",
                                          pathlib.Path(__file__).resolve().parent / "review_loop_script.py"))

# ---------- options ----------

def parse_escape(spec):
    fields = {}
    for part in spec.split("|"):
        name, separator, value = part.partition("=")
        if not separator:
            raise UsageError(f"--escape part {part!r} is not key=value (separate parts with |)")
        fields[name.strip()] = value.strip()
    missing = [name for name in ("file", "class", "severity", "gate_missed", "guard", "desc") if not fields.get(name)]
    if missing:
        raise UsageError(f"--escape {spec!r} lacks {', '.join(missing)}")
    extra = sorted(set(fields) - {"file", "class", "severity", "gate_missed", "guard", "desc", "lane"})
    if extra:
        raise UsageError(f"--escape has unknown keys: {', '.join(extra)}")
    return fields


def aikido_targets_of(specs):
    try:
        return parse_targets(specs)
    except AikidoSpecError as error:
        raise UsageError(str(error)) from error


def packet_parser():
    parser = argument_parser("packet")
    parser.add_argument("--skill", required=True, choices=["review", "fix"])
    parser.add_argument("--scope", default=review_scope_names.SCOPE_STANDALONE,
                        choices=[review_scope_names.SCOPE_BRANCH_EXIT, review_scope_names.SCOPE_STANDALONE])
    parser.add_argument("--lane")
    review_launch.add_fix_only_flags(parser)
    parser.add_argument("--escape", action="append", default=[])
    parser.add_argument("--launch")
    parser.add_argument("--plan", default="")
    return parser


def packet_arguments(argv):
    parser = packet_parser()
    options = parser.parse_args(argv)
    options.relaunch_args = []
    options.user_ruled = []
    packet_args = argv
    try:
        if options.launch:
            recorded = review_launch.read_packet_args(options.launch)
            options.relaunch_args = review_launch.read_relaunch_args(options.launch)
            options.user_ruled = review_launch.read_user_ruled(options.launch)
            packet_args = [*recorded, *argv]
        options.source, options.aikido, options.pr = review_launch.fix_only_values(packet_args)
    except review_launch.LaunchError as error:
        raise UsageError(str(error)) from error
    options.plan_path = pathlib.Path(options.plan) if options.plan else None
    if options.plan_path is not None and not options.plan_path.is_file():
        raise UsageError(f"--plan {options.plan} does not exist")
    if options.skill == "fix" and options.source is None:
        raise UsageError("a fix packet needs --source conversation|cc|handoff: the packet got no launch "
                         "record or the record names none, so name where the findings came from")
    options.source = options.source or review_launch.HANDOFF_SOURCE
    options.lane = options.lane or ("code" if options.skill == "fix" else "none")
    options.escapes = [parse_escape(spec) for spec in options.escape]
    options.aikido_targets = aikido_targets_of(options.aikido)
    if options.skill == "review" and (options.escapes or options.aikido_targets or options.pr):
        raise UsageError("--escape, --aikido and --pr belong to /fix only")
    return options


# ---------- actions ----------

def is_outstanding(packet):
    findings_left = any(packet[key] for key in ("fixed", "ask", "skipped_fp", "nit", "findings_remaining"))
    return findings_left or bool(packet["handback_edits"]) or bool(handback.held_plan_impacts(packet))


def stop_for_parse_failure(error, raw_message):
    print_action("stop-parse-failure",
                 "The review-loop packet did not parse. Nothing was routed, logged or posted.",
                 *[f"- {problem}" for problem in error.problems],
                 "Then show the user the raw packet and the problems above. Do not guess the missing fields.",
                 "Do not re-dispatch to repair the packet unless the user asks.")
    print("RAW PACKET (first 1500 chars):")
    print(raw_message[:1500])


def update_skill_file(name, skill, update):
    """Run `update(saved entry of this caller or None)` on <name> in the review-fix dir. It returns (the entry to save,
    the result). The file is written only when the entry changed. Returns the result."""
    path = review_fix_dir() / name
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        saved = {}
    entry, result = update(saved.get(skill))
    if saved.get(skill) != entry:
        saved[skill] = entry
        path.parent.mkdir(parents=True, exist_ok=True)
        script_utils.write_text_atomically(path, json.dumps(saved))
    return result


def count_hand_back_miss(skill, last_hand_back_id):
    """Misses of this caller since the session's last hand-back. /review and /fix each keep their own count; a new
    hand-back starts it again."""
    def count_miss(entry):
        entry = entry or {}
        count = (entry.get("count", 0) if entry.get("since") == last_hand_back_id else 0) + 1
        return {"since": last_hand_back_id, "count": count}, count

    return update_skill_file("misses.json", skill, count_miss)


def stop_for_missing_hand_back(skill, last_hand_back_id):
    """The loop ended without calling SubagentHandback. The saved stage of any earlier run is left alone."""
    misses = count_hand_back_miss(skill, last_hand_back_id)
    if misses < 2:
        print_action("stop-no-handback",
                     "The review-loop ended without calling SubagentHandback, so no packet is stored. Nothing was "
                     "routed, logged or posted, and the earlier run's state is untouched.",
                     "Run `launch` once more with the same flags, then run `packet` again.")
        return
    print_action("stop-no-handback",
                 f"The review-loop ended {misses} times in a row without calling SubagentHandback. Nothing was routed, "
                 "logged or posted, and the earlier run's state is untouched.",
                 "Stop. Do not re-dispatch again. Show the user the loop's final text as it returned.")


def cap_flags_text(target):
    """The cap-count flags of a packet or saved state as text to append after `--iter N`: empty when it has none.
    The flags are one backticked unit that replaces the first run's cap flags."""
    cap_args = review_launch.cap_count_args(target)
    if not cap_args:
        return ""
    return f", with `{shlex.join(cap_args)}` in place of any `--fix-rounds`/`--post-cap-passes`"


def stop_for_unreviewed(skill, packet, unreviewed_in_a_row):
    """The loop handed back clean with no reviewer run. The first time, the caller re-dispatches it at the same round
    count; the second time in a row, it stops."""
    if unreviewed_in_a_row < 2:
        lines = ("The review-loop handed back clean but dispatched no reviewer. Nothing was routed, logged or posted.",
                 f"Run `launch` once more with the same flags plus `--iter {packet['iter']}` in place of any "
                 f"`--iter`{cap_flags_text(packet)}, then run `packet --skill {skill}` again.")
    else:
        lines = (f"The review-loop handed back clean with no reviewer run {unreviewed_in_a_row} times in a row. "
                 "Nothing was routed, logged or posted.",
                 "Stop. Do not re-dispatch again. Tell the user no reviewer ran, so the push check stays closed.")
    print_action("stop-no-reviewer", *lines)
    return 2


def save_packet_asks(packet, state):
    """Run hunk-notes once, save the packet's asks with stage `asks`, and return them."""
    asks = packet["ask"]
    if "jumped" not in state:
        state["jumped"] = review_asks.run_hunk_notes(os.environ.get("REVIEW_FIX_HUNK_NOTES", "hunk-notes"), asks)
    review_asks.stamp_filed_at(asks, time.time())
    state.update({"stage": "asks", "asks": asks})
    save_fix_state(state)
    return asks


def jumped_line(state):
    return f"The script ran hunk-notes for all asks ({state['jumped']}). Do not run it again."


def present_packet_asks(packet, state):
    asks = save_packet_asks(packet, state)
    done = review_asks.asks_done_lines(asks, state)
    lines = [
        jumped_line(state),
        "Present each ask below with its question and its proposed change. Never auto-fix an ask. " + done.guidance,
        done.done_line,
        *done.numbered_lines,
    ]
    print_action("present-asks", *lines)


def log_escapes(state, escapes, lane):
    """Escape rows from the saved packet state. A file that was logged already is skipped."""
    if not escapes:
        return []
    if state.get("source") != review_launch.CONVERSATION_SOURCE:
        return [f"escape rows skipped: findings came from {state.get('source')}, not the conversation."]
    if state.get("status") not in handback.CLEAN_STATUSES:
        return [f"escape rows skipped: the packet status was {state.get('status')}, so no fix was applied."]
    notes = []
    logged = state.setdefault("escapes_logged", [])
    for fields in escapes:
        named_file = script_utils.normalize_path(fields["file"])
        fixed_files = handback.touched_paths_named(named_file, state.get("fixed_paths", []))
        if not fixed_files:
            notes.append(f"escape for {named_file} not logged: no fixed[] entry names that file (not applied).")
            continue

        file = fixed_files[0] if len(fixed_files) == 1 else named_file
        if file in logged:
            notes.append(f"escape for {file} already logged: skipped.")
            continue
        repo = script_utils.repo_name(".")
        code, output = run_command(["bash", str(CLAUDE_DIR / "scripts/telemetry/log-escape"), f"repo={repo}",
                                    "stage_found=walkthrough", f"gate_missed={fields['gate_missed']}",
                                    f"class={fields['class']}", f"severity={fields['severity']}",
                                    f"lane={fields.get('lane') or lane}", f"guard={fields['guard']}",
                                    "miss_reason=unknown", f"desc={one_line(fields['desc'])}", f"file={file}"])
        if code == 0:
            logged.append(file)
            notes.append(f"escape logged for {file} (guard={fields['guard']})")
        else:
            notes.append(f"escape log FAILED for {file}: {output}. Mention it and continue.")
    save_fix_state(state)
    return notes


AIKIDO_FIXED = "fixed"
AIKIDO_IGNORED = "ignored"
AIKIDO_NOT_FIXED = "not fixed"
AIKIDO_NO_ENTRY = "no entry"


class AikidoReply(NamedTuple):
    outcome: str
    text: str


def aikido_reply(target, packet):
    where = (script_utils.normalize_path(target["path"]), target["line"])
    named = f"{where[0]}:{where[1]}"
    for item in packet["fixed"]:
        if where in handback.entry_locations(item):
            return AikidoReply(AIKIDO_FIXED, f"Fixed — {one_line(item.get('finding', ''), 160)}")
    for item in packet["skipped_fp"]:
        if named in item_text(item, "item", "finding", "file_line") or where in handback.entry_locations(item):
            reason = one_line(item.get("reason", "no reason given"), 200)
            return AikidoReply(AIKIDO_IGNORED, f"@AikidoSec ignore: {reason}")
    for item in packet["findings_remaining"] + packet["ask"]:
        if where in handback.entry_locations(item):
            reason = item.get("question") or item.get("finding") or "open"
            reply_text = f"Not fixed in this pass: {packet['status']} — {one_line(reason, 160)}"
            return AikidoReply(AIKIDO_NOT_FIXED, reply_text)
    return AikidoReply(AIKIDO_NO_ENTRY, f"Not fixed in this pass: {packet['status']} — no matching entry in the packet")


def pr_number_from_gh(gh):
    """(exit code, output) of `gh pr view` for the current branch's PR number."""
    return run_command([gh, "pr", "view", "--json", "number", "--jq", ".number"])


def posted_line(stored):
    """The reply line of an `aikido_posted` entry; an older entry is the line itself."""
    if isinstance(stored, dict):
        return stored["line"]
    return stored


def already_posted_outcome(target, posted, reply):
    """Whether `posted` holds a reply for this comment id that this packet need not replace: the same outcome, or a
    packet with no entry for the comment (a relaunch whose packet holds only some findings)."""
    stored = posted.get(target["comment_id"])
    if stored is None:
        return False
    if reply.outcome == AIKIDO_NO_ENTRY:
        return True
    stored_outcome = stored.get("outcome") if isinstance(stored, dict) else None
    return stored_outcome == reply.outcome


def post_aikido_replies(packet, targets, state, pr_number=None):
    """(reply lines for the user text, failure notes). A reply is posted per comment id and outcome; a later packet
    posts a follow-up only when it has an entry for the comment whose outcome differs from the stored one (Not
    fixed, then Fixed). A packet with no entry for a comment that already has a reply posts nothing.
    `pr_number` (from --pr) names the PR; without it gh asks the current branch, which fails on a detached HEAD."""
    if not targets:
        return [], []
    posted = state.setdefault("aikido_posted", {})
    replies = {target["comment_id"]: aikido_reply(target, packet) for target in targets}
    pending = [t for t in targets if not already_posted_outcome(t, posted, replies[t["comment_id"]])]
    pending_ids = {target["comment_id"] for target in pending}
    already_posted = [t for t in targets if t["comment_id"] not in pending_ids]
    lines = [f"- {posted_line(posted[t['comment_id']])} (already posted)" for t in already_posted]
    if not pending:
        return lines, []
    gh = os.environ.get("REVIEW_FIX_GH", "gh")
    code_repo, repo_slug = run_command([gh, "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"])
    code_pr = 0
    if pr_number is None:
        code_pr, pr_number = pr_number_from_gh(gh)
    if code_repo != 0 or code_pr != 0:
        return lines, [
            "Aikido replies NOT posted: gh could not name the repo or PR "
            f"({one_line(repo_slug + ' ' + pr_number, 160)}). "
            "Report it and continue."
        ]
    failures = []
    for target in pending:
        reply = replies[target["comment_id"]].text
        code, output = run_command([gh, "api", "--method", "POST",
                                    f"repos/{repo_slug}/pulls/{pr_number}/comments/{target['comment_id']}/replies",
                                    "-f", f"body={reply}"])
        where = f"{target['path']}:{target['line']}"
        if code == 0:
            posted[target["comment_id"]] = {"line": f"{where}: {reply}",
                                            "outcome": replies[target["comment_id"]].outcome}
            lines.append(f"- {where}: {reply}")
        else:
            failures.append(f"{where} reply FAILED: {one_line(output, 160)}")
    save_fix_state(state)
    return lines, failures


# ---------- the packet ----------

def new_state(options, packet, packet_id):
    previous = read_state() or {}
    fixed_paths = handback.fixed_paths(packet)
    identity = {"skill": options.skill, "scope": options.scope, "lane": options.lane, "iter": packet["iter"],
                "review_round": packet["review_round"], "spec_iter": packet["spec_iter"],
                "fix_rounds": packet["fix_rounds"], "post_cap_passes": packet["post_cap_passes"],
                "status": packet["status"], "branch": script_utils.branch_or_placeholder("."),
                "source": options.source, "fixed_paths": fixed_paths,
                "files_touched": [str(path) for path in packet["files_touched"]]}
    state = {key: identity[key] for key in PACKET_IDENTITY_KEYS}
    state["packet_id"] = packet_id
    if options.relaunch_args:
        state["relaunch_args"] = options.relaunch_args
    add_carried_keys(state, previous, packet_id)
    return state


def print_logged(notes):
    if not notes:
        return
    print(LOGGED_HEADING)
    print("\n".join("- " + note for note in notes))


def blocker_lines(packet):
    return ["- " + blocker_text(item_text(item, "finding", "item")) for item in packet["blockers"]]


def remaining_lines(packet):
    return ["- " + item_text(item, "disposition", "finding", "file_line") for item in packet["findings_remaining"]]


def plan_impact_lines(packet):
    return ["- " + blocker_text(packet["plan_impact"])]


# The statuses that stop the caller: (the instruction, the packet's entry lines under it).
STOP_STATUSES = {
    "critical-blocker": ("Present these blockers and wait for direction. Do not re-dispatch. Do not run /fix.",
                         blocker_lines),
    "setup-fault": ("The full check could not run in this environment. This is a toolkit or environment fault, not a "
                    "code failure. Present these lines and wait for direction. Do not re-dispatch. Do not run /fix.",
                    blocker_lines),
    FIX_REMOVED_CHANGE: ("The fix passes removed half or more of the change under review. Present these lines "
                         "and wait for direction. Do not re-dispatch. Do not run /fix.",
                         blocker_lines),
    PLAN_IMPACT_STATUS: ("The review loop no longer emits plan-impact; present the plan_impact text and wait for "
                         "direction. Do not re-dispatch.",
                         plan_impact_lines),
    CAP_REACHED: ("The review cap was reached. Report these findings; the user decides. Do not re-dispatch. Do not "
                    "run /fix. The session stays dirty, so git commit stays blocked.",
                    remaining_lines),
}


SCOPED_RERUN = ("The review cap was reached with a class still open. Report these findings. Another full review "
                "would find one more member at a time, so do not offer one: the next run is a scoped review of the "
                "files the capped run's fixes touched. When the user asks to go on, Write the handoff lines below to a "
                "file and run the launch line below with `--handoff <that file>` added, in the foreground. "
                "Do not run /fix. The session stays dirty, so git commit stays blocked.")


def scoped_rerun_lines(packet, state):
    """(lines, note): the launch line and handoff of the next scoped review after a cap-reached with an open class,
    and a note. The lines are [] when the packet's open_classes is empty, it names no file the fix touched, the launch
    record's repo is gone (then the note says so), or git shows no change. The files are the ones git shows changed
    against HEAD in the packet's repo (`packet_repo`; the packet names no start commit, and the loop reviews the
    working tree against HEAD); a file the fixes touched keeps its own change text. The note is "" otherwise."""
    if not packet["open_classes"]:
        return [], ""
    fix_files = [str(path) for path in packet["files_touched"]]
    if not fix_files:
        return [], ""

    relaunch_args = state.get("relaunch_args") or []
    repo = packet_repo(relaunch_args)
    if repo is None:
        # The stop's other lines still print: this runs after the state, asks and replies are already saved.
        return [], f"The scoped rerun was not printed: {missing_packet_repo_reason(relaunch_args)}"
    changed = script_utils.changed_files(repo, "HEAD")
    if not changed:
        return [], ""

    touched_text = dict.fromkeys(fix_files, "touched by the capped run's fixes")
    file_flags = " ".join(f"--file {shlex.quote(path)}" for path in changed)
    run_notes = review_launch.relaunch_run_notes(relaunch_args)
    notes_flag = f" --run-notes {shlex.quote(run_notes)}" if run_notes else ""
    lines = [f"Launch line: {REVIEW_FIX_COMMAND} launch --repo {shlex.quote(str(repo))} --iter 0 {file_flags}"
             f"{notes_flag} --detach",
             "Handoff lines (write exactly these):", "handoff:", "  files:",
             *handoff_files.file_entry_lines(changed, touched_text, "changed in the working tree against HEAD")]
    lines += ["  tests-run: none", f"  flagged: the open class - {one_line('; '.join(packet['open_classes']))}",
              "  prior-issues:"]
    for item in packet["findings_remaining"]:
        file_path, _line = split_location(item.get("file_line", ""))
        lines += [f"    - issue: {one_line(item_text(item, 'finding'))}", "      status: partial",
                  f"      file: {file_path or '-'}"]
    return lines, ""


def stop_for_status(packet, options, state):
    save_fix_state(state)
    if packet["ask"]:
        fill_packet_ask_ids(packet, state)
        save_packet_asks(packet, state)
    replies, failures = post_aikido_replies(packet, options.aikido_targets, state, options.pr)

    instruction, entry_lines = STOP_STATUSES[packet["status"]]
    lines = entry_lines(packet)
    summary_line = cap_summary_line(packet) if packet["status"] == CAP_REACHED else None
    if summary_line:
        lines.insert(0, summary_line)
    lines += uncommitted_hunks.cap_stop_lines(packet, state) + handback.handback_edit_lines(packet)
    rerun_lines, rerun_note = scoped_rerun_lines(packet, state) if packet["status"] == CAP_REACHED else ([], "")
    if rerun_lines:
        instruction = SCOPED_RERUN
        lines += rerun_lines
    if rerun_note:
        lines.append(rerun_note)
    ask_lines = []
    if packet["ask"]:
        done = review_asks.asks_done_lines(packet["ask"], state)
        ask_lines = [jumped_line(state), done.guidance, done.done_line, *done.numbered_lines]
    print_action("stop", instruction, *lines, *ask_lines)
    present_plan_impacts(packet, state, options.plan_path)
    if replies:
        print("AIKIDO REPLIES POSTED:")
        print("\n".join(replies))
    print_logged(failures)


def commit_credit_refusal(packet):
    """Why the push check does not credit a clean packet's review, as a line for the session, or None. The loop
    records the credit when it hands back, so a refusal there would otherwise surface only as a denied push."""
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not session_id or packet["status"] not in handback.CLEAN_STATUSES:
        return None
    reason = handback.false_clean_reason(session_id)
    if not reason:
        return None
    return f"REVIEW CREDIT: the push check does not credit this review yet: {reason}."


def command_packet(argv):
    options = packet_arguments(argv)
    try:
        message, packet_id, unreviewed_in_a_row, unreviewed_fix = read_message()
    except NoHandbackError as error:
        stop_for_missing_hand_back(options.skill, error.last_hand_back_id)
        return 2
    packet = handback.load(message)
    handback.print_dropped_asks(packet)
    stored_status = packet["status"]
    ruled_repo = required_packet_repo(options.relaunch_args) if options.user_ruled else None
    review_user_ruled.apply_user_ruled(packet, options.user_ruled, ruled_repo)
    # A capped packet reads as deferred only for a dispatched repo: with none on record the status stays a stop.
    # The repos differ on purpose: this uses the store's latest dispatch repo, the ruled-impact read the launch --repo.
    packet["status"] = capped_review.effective_status(packet, dispatched_repo())
    capped_defer = packet["status"] != stored_status
    if unreviewed_in_a_row:
        return stop_for_unreviewed(options.skill, packet, unreviewed_in_a_row)
    state = new_state(options, packet, packet_id)
    if state.get("stage") in FINISHED_STAGES:
        return print_action("done", f"This packet was already processed (stage {state['stage']}). Nothing was "
                            "logged or posted again. Continue from the step the first output named.")
    logged_in_repo = repo_that_logged_packet_asks(packet_id)
    if logged_in_repo:
        return print_action("done", f"This packet's ask outcomes were already logged in "
                            f"{logged_in_repo}. Nothing was logged or posted again. Run any later step there.")

    if packet["status"] in STOP_STATUSES:
        return stop_for_status(packet, options, state)

    save_fix_state(state)
    notes = log_escapes(state, options.escapes, options.lane)
    replies, failures = post_aikido_replies(packet, options.aikido_targets, state, options.pr)
    notes += failures
    if packet["ask"]:
        fill_packet_ask_ids(packet, state)
        present_packet_asks(packet, state)
    else:
        print_action("render-and-finish")
    sections = packet_sections(packet, state, replies, unreviewed_fix, capped_defer)
    print_user_block(handback.render(packet, options.skill, sections))
    present_plan_impacts(packet, state, options.plan_path)
    print_logged(notes)
    credit_refusal = commit_credit_refusal(packet)
    if credit_refusal:
        print(credit_refusal)
    if options.skill == "review" and not is_outstanding(packet):
        print(f"Nothing is outstanding: say \"{NOTHING_OUTSTANDING}\"")
    print("MODEL STILL DOES: " + model_duties(packet, options))


def deferred_files_line(packet):
    """One line that states the findings left open at the cap are deferred, then names the files the capped loop
    touched: files_touched, else the paths fixed[] names."""
    touched_paths = packet["files_touched"] or handback.fixed_paths(packet)
    named_paths = ", ".join(touched_paths) or "none named in files_touched or fixed[]"
    return f"The findings left open at the cap are deferred, not fixed. Files the loop touched: {named_paths}"


def deferred_from_cap_section(packet):
    """The (heading, lines) section for a packet that deferred from the cap."""
    return ("Deferred at the review cap",
            ["- The review capped with no blocker and a passed full check of the final tree, so its leftovers are "
             "deferred to the branch-exit queue.",
             "- " + deferred_files_line(packet)])


def packet_sections(packet, state, replies, unreviewed_fix, capped_defer):
    sections = [("Aikido replies", replies)] if replies else []
    if capped_defer:
        sections.append(deferred_from_cap_section(packet))
    if unreviewed_fix:
        sections.append(handback.unreviewed_fix_section(packet))
    ledger_warning = script_utils.missing_ledger_warning()
    if ledger_warning:
        sections.append(("Ledger", [ledger_warning]))
    return sections


def model_duties(packet, options):
    duties = []
    if packet["ask"]:
        duties.append("present each ask and judge the user's answer")
    if options.skill == "fix":
        duties.append("recommend /eng-spec if a finding needs architectural rethinking")
        if options.source == review_launch.CONVERSATION_SOURCE and not options.escapes:
            duties.append("if a fixed finding was a defect in code /review already passed, run "
                          "`review_fix.py escape --escape ...` (class, severity, gate_missed, guard)")
    if packet["handback_edits"]:
        duties.append(handback.HANDBACK_EDIT_APPLY)
    duties.append("write the closing line to the user; add nothing the block already says")
    return "; ".join(duties) + "."


def command_launch(argv):
    try:
        return review_launch.command_launch(argv, LOOP_SCRIPT)
    except review_launch.LaunchError as error:
        raise UsageError(str(error)) from error


def command_escape(argv):
    parser = argument_parser("escape")
    parser.add_argument("--escape", action="append", default=[])
    options = parser.parse_args(argv)
    escapes = [parse_escape(spec) for spec in options.escape]
    if not escapes:
        raise UsageError("escape needs at least one --escape")
    state = load_fix_state()
    if state.get("skill") != "fix":
        raise UsageError("escape rows belong to /fix; the saved packet came from /review.")
    print_action("done", *["- " + note for note in log_escapes(state, escapes, state["lane"])])


# ---------- asks ----------

def fill_packet_ask_ids(packet, state):
    """Give every ask without a valid finding_id the id of the ask row the loop logged for it, matched on file and
    line, or of an ask row logged here when the loop logged none. A valid id the loop wrote stays. A plan-impact ask
    is not a finding and gets none. An ask whose row cannot be logged gets none, and asks-done reports it. A repeat of
    the same packet keeps the asks saved the first time, so no ask row is logged twice. A first fill also prints, to
    stderr, one line per quoted span in none of the files the ask names, plus one per ask with a file it cannot read."""
    if state.get("asks"):
        packet["ask"] = state["asks"]
        return

    repo = packet_repo(state.get("relaunch_args") or [])
    if repo is not None:
        for line in review_asks.stale_quote_lines(packet["ask"], repo):
            print(line, file=sys.stderr)
    review_asks.supply_finding_ask_ids(packet["ask"], os.environ.get("CLAUDE_CODE_SESSION_ID", ""), ASK_LOGGER, state)


# ---------- plan-impact ruling ----------

def discuss_commands():
    commands = []
    rulers = (
        (plan_format.USER_RULING, "the decision in one line", plan_format.PLAN_ARG_NOTE),
        (plan_format.SESSION_RULING, "your reason", plan_format.SESSION_PLAN_ARG_NOTE),
    )
    for by, words, plan_note in rulers:
        for decision in (plan_format.ADOPT_DECISION, plan_format.KEEP_DECISION):
            commands.append(f'{REVIEW_FIX_COMMAND} decide {decision} --by {by} --ruling "<{words}>" {plan_note}')
    return commands


def command_decide(argv):
    parser = argument_parser("decide")
    parser.add_argument("decision", choices=sorted(plan_format.DECISION_WORDS))
    parser.add_argument("--ruling", default="")
    parser.add_argument("--plan", default="")
    parser.add_argument("--by", nargs="?", const="", default=None)
    argv, relay = pop_decide_relay(argv)
    options = parser.parse_args(argv)
    source = waiting_plan_impact_source(options.decision)
    if options.decision == "discuss":
        return print_action("discuss", "Discuss the plan impact with the user, then run one of these. Do not "
                            "re-dispatch yet.", *discuss_commands(), plan_format.DECIDE_BY_NOTE)
    if not plan_format.is_ruling_by(options.by):
        raise UsageError(f"decide {options.decision} needs --by user or --by session. "
                         f"Usage: `{plan_format.DECIDE_USAGE}`. "
                         f"{plan_format.DECIDE_BY_NOTE}")
    plan_path = pathlib.Path(options.plan) if options.plan else None
    if plan_path is not None:
        if not plan_path.exists():
            raise UsageError(f"--plan {options.plan} does not exist")
        try:
            plan_path = plan_format.plan_file_of(plan_path)
        except plan_format.PlanFormatError as error:
            raise UsageError(str(error)) from error
    if options.by == plan_format.SESSION_RULING:
        refuse_session_ruling(options.decision, options.plan)
    if not options.ruling.strip():
        raise UsageError(f"decide {options.decision} needs --ruling. Usage: `{plan_format.DECIDE_USAGE}`.")
    relayed = verified_decide_relay(relay, options.by, source)

    if source.state is None:
        return decide_from_hand_back(source, options.decision, options.by, options.ruling, plan_path, relayed)
    record_plan_ruling(source.state, options.decision, options.by, options.ruling, plan_path, relayed)


def waiting_plan_impact_source(decision):
    """The PlanImpactSource for `decide`: either its state or its held impacts are set. The packet state is used while
    it waits and the latest hand-back's packet is missing, holds no impact (a fix round's hand-back) or holds the same
    impact, ruled or not. When the packet holds another impact, the state is stale, because the packet state outlives
    its packet: the unruled held impacts of the latest hand-back are used, as the push check's record reads them.
    Failing those, a `keep` takes an adopted impact the packet's `adopted_unapplied` list names.
    Raises UsageError when an existing state file is not readable, whatever the hand-back holds, and when no
    source holds an impact."""
    state = read_state()
    if state is None and review_fix_state_file().exists():
        raise missing_fix_state_error()
    hand_back = handback.current_session_held_impact_hand_back(".")
    if state is not None and plan_impact_waits(state):
        packet_held = [] if hand_back.packet is None else handback.held_plan_impacts(hand_back.packet)
        if not packet_held or state["plan_impact"] == handback.held_plan_impact_text(packet_held):
            return PlanImpactSource(state, [], None, state.get(PLAN_IMPACT_FILED_AT_KEY))
    if hand_back.held:
        return PlanImpactSource(None, hand_back.held, hand_back.packet, hand_back.handed_back_at)
    adopted_source = adopted_keep_source(decision, hand_back)
    if adopted_source is not None:
        return adopted_source
    if state is None:
        raise missing_fix_state_error()  # no packet was processed
    raise UsageError("no plan-impact is waiting in this session's packet or latest hand-back, so the push check is "
                     "already clear (a `defer` clears it too). Add the ruling under the plan's decision log "
                     "(`03-decisions.md` or `## Plan Deviations`) by hand. `decide` reads the packet state while it "
                     "waits on the hand-back's impact, else this session's hand-back.")


def plan_impact_waits(state):
    """True when the packet state holds a plan impact that waits for a ruling."""
    return state.get("stage") == "plan-impact" or bool(state.get("plan_impact_held"))


NO_PLAN_LINE = f"No --plan was given. {ADD_DEVIATIONS_LINE}"


def ruling_logged_line(plan_path):
    return f"Recorded in {plan_path} under ## Plan Deviations." if plan_path is not None else NO_PLAN_LINE


def decide_from_hand_back(source, decision, by, ruling, plan_path, relayed=None):
    """`decide` for a run whose packet never went through `packet` (the caller read it through code_wait.py): the
    held plan impacts come from the hand-back store. `keep` records the ruling; `adopt` too when handback.adopt_settles
    says so, else it logs the deviation and sends the caller back to its own review loop (no launch state)."""
    impact_text = handback.held_plan_impact_text(source.held)
    rows_repo = handback_store.ruled_rows_repo(".")
    row_impacts = adopted_row_impacts(source.held) if source.row_per_text else []
    settles = decision == plan_format.ADOPT_DECISION and handback.adopt_settles(source.packet, source.held)
    entry = write_ruling_entry(decision, by, ruling, plan_path, impact_text, rows_repo, relayed=relayed,
                               row_impacts=row_impacts, applied=settles)
    logged_line = ruling_logged_line(plan_path)
    if decision == "keep":
        kept_line = ADOPTED_KEEP_LINE if source.row_per_text else "The plan stays as written: nothing is re-dispatched."
        return print_settled(settle_ruling("keep"), logged_line, *entry, kept_line)
    if settles:
        return print_settled(settle_ruling("adopt"), logged_line, *entry, APPLIED_ADOPT_LINE)
    return print_action("stop", logged_line, *entry,
                 "No review-fix launch state exists for this run, so `decide adopt` cannot re-dispatch. Run the review "
                 "again through your own loop (`/code resume`) now that the plan is changed. The push check stays "
                 "closed until it hands back.")


def record_plan_ruling(state, decision, by, ruling, plan_path, relayed=None):
    """Log a plan-impact ruling under ## Plan Deviations (in plan_path, else as lines the session adds). A held keep,
    or an adopt whose settle flag is set, settles the gate: it prints done, or stop when the credit is refused, and
    keeps the `asks` stage while asks wait. Every other adopt prints the re-dispatch."""
    choice = plan_format.DECISION_WORDS[decision]
    ruled_repo = required_packet_repo(state.get("relaunch_args") or [])
    covered = findings_covered_by_impact(state, state["plan_impact"])
    held = state.pop("plan_impact_held", False)
    adopt_settles = state.pop("plan_impact_adopt_settles", False) and held and decision == plan_format.ADOPT_DECISION
    applied = state.pop("plan_impact_applied", False)
    entry = write_ruling_entry(decision, by, ruling, plan_path, state["plan_impact"], ruled_repo, covered, relayed,
                               applied=adopt_settles)
    settled_line = None
    if decision == plan_format.KEEP_DECISION and held:
        settled_line = (APPLIED_KEEP_LINE if applied
                        else "The plan stays as written: the held fix is not applied and nothing is re-dispatched.")
    if adopt_settles:
        settled_line = APPLIED_ADOPT_LINE
    if settled_line:
        settled_line = settle_stage(state, settled_line)
        save_fix_state(state)
        return print_settled(settle_ruling(decision), ruling_logged_line(plan_path), *entry, settled_line)

    spec = state.get("spec_iter")
    session_note = " The session ruled, not the user." if by == plan_format.SESSION_RULING else ""
    lines = [f"plan_impact: RESOLVED - {choice}.{session_note} Ruling: {one_line(ruling, None)}",
             f"iter={state['iter']}"]
    if spec is not None:
        lines.append(f"spec_iter={spec}")
    carried = state.get("carried_findings") or []
    if carried:
        lines.append(f"{plan_format.CARRIED_FINDINGS_KEY}  # left open by the round the plan impact stopped; "
                     "review them too")
        lines += [f"  - {finding}" for finding in carried]

    state["stage"] = "redispatch"
    save_fix_state(state)
    print_action("redispatch", ruling_logged_line(plan_path), *entry, *redispatch_lines(state, lines))


def redispatch_lines(state, resolved_lines):
    """The re-dispatch after an adopt ruling. With the first run's launch flags on record, the script writes the
    first handoff plus resolved_lines to a file and prints the ready launch line; without them, the session builds
    both by hand."""
    if not state.get("relaunch_args"):
        return [f"Write the first run's handoff plus the lines below to a file, then run `launch` in the foreground "
                f"with the first run's flags plus `--iter {state['iter']}`{cap_flags_text(state)}, "
                "`--handoff <that file>` and `--detach`:",
                *resolved_lines]

    first_handoff_file = review_launch.relaunch_handoff(state["relaunch_args"])
    try:
        first_handoff = first_handoff_file.read_text(encoding="utf-8")
    except OSError as error:
        raise UsageError(f"decide adopt: the first run's handoff {first_handoff_file} cannot be read ({error}). The "
                         "ruling is logged. Write that handoff plus the RESOLVED lines to a file and run `launch` "
                         f"in the foreground with the first run's flags plus `--iter {state['iter']}`"
                         f"{cap_flags_text(state)}, `--handoff <that file>` and `--detach`") from error

    handoff_file = review_fix_dir() / ADOPT_HANDOFF_NAME
    resolved_text = "\n".join(resolved_lines)
    script_utils.write_text_atomically(handoff_file, f"{first_handoff.rstrip()}\n{resolved_text}\n")
    launch_line = relaunch_line(state, [], handoff_file)
    return [f"The first run's handoff plus the RESOLVED lines are in {handoff_file}. Run this launch line now, in "
            "the foreground:", launch_line]


def command_defer(argv):
    """/code defers the held plan impacts to phase end: the handoff's one-line RESOLVED row is the ruling, so the
    push check stops waiting on them."""
    parser = argument_parser("defer")
    parser.add_argument("handoff")
    options = parser.parse_args(argv)
    handoff_path = pathlib.Path(options.handoff)
    if not handoff_path.is_file():
        raise UsageError(f"defer: {options.handoff} does not exist")

    handoff = handoff_path.read_text(encoding="utf-8")
    if not any(line.strip().startswith(DEFER_LINE_PREFIX) for line in handoff.splitlines()):
        raise UsageError(f"defer: {options.handoff} holds no `{DEFER_LINE}` line. Write it there first.")

    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not session_id:
        raise UsageError("defer: CLAUDE_CODE_SESSION_ID is not set, so the deferral cannot be recorded")

    settled = record_ruling(
        session_id, "defer", "The plan impacts wait for phase end, so the push check counts the review as clean.")
    print_settled(settled)


def mark_parse_failed():
    """Saves stage `parse-failed` on the open packet's state. A finished packet keeps its stage, so a stray bad packet
    cannot reopen it."""
    if not review_fix_state_file().exists():
        return
    try:
        state = load_fix_state()
    except UsageError:
        return
    if state.get("stage") in FINISHED_STAGES:
        return
    save_fix_state({**state, "stage": "parse-failed"})


def main():
    arguments = sys.argv[1:]
    handlers = {"packet": command_packet, "launch": command_launch, "escape": command_escape,
                "asks-done": command_asks_done, "decide": command_decide, "defer": command_defer}
    if not arguments or arguments[0] not in handlers:
        outcomes = " | ".join(review_asks.ASK_OUTCOMES)
        print(__doc__.format(outcomes=outcomes, modified=review_asks.MODIFIED,
                             accept_means=review_asks.ACCEPT_MEANS, reject_means=review_asks.REJECT_MEANS,
                             applied_means=review_asks.APPLIED_MEANS,
                             held_means=review_asks.HELD_MEANS,
                             plain_outcomes=review_asks.PLAIN_OUTCOMES_TEXT,
                             relay_usage=RELAY_USAGE))
        return 2
    command = arguments[0]
    try:
        return handlers[command](arguments[1:]) or 0
    except PacketError as error:
        stop_for_parse_failure(error, error.raw)
        mark_parse_failed()
        return 2
    except UsageError as error:
        print_action("stop-usage", f"review_fix.py {command}: {error}", "Fix the call and run it again.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
