"""The closing permission question of a final message, for the Stop hook in turn_end_gate.py.

A message ends on a permission question when its last 400 characters (counted after quoted questions are dropped)
hold a question that asks to go on: `want me to`, `do you want that|this|it|them|those|these ...`, `shall I`,
`should I`, `would you like me to`, `okay to proceed`, `go ahead and`, `ready to`, with no sentence end (`.` or `!`
before a space) between the phrase and the `?`. A question that names a step that leaves the machine or does not undo
(commit, push, merge, deploy, publish, release, delete, drop, reset, rebase, force, send, email, post, install,
upgrade, migrate, void, cancel, refund, revoke, submit, approve, archive, remove, overwrite, wipe, purge, truncate,
destroy, reply, notify, message, ping), that stops, kills, terminates, restarts or shuts down a process,
server, daemon, instance, worker, tunnel, watcher or listener, that names a ruleset or branch protection,
or that updates, changes, applies, sets or configures it, that, this, them, those or these toward an API
or, after a change verb, on GitHub, GitLab or Linear, that makes a worktree (`make`, `create`, `add`, `open`,
`start`, `use`, `set up` or `spin up` then at most two of
`a`, `an`, `new`, `separate`, `fresh`, `lane`, `git`, `own`, `another`, a number, `two` or `three`, then `worktree`
or `worktrees` and then `for`, `in` (not `in tests` or `in the tests`), `per`, `to` and a verb (work, hold, run,
try, test, keep, isolate, do, build, fix, land), a comma, a sentence end or the end of the text, so `the` and
`existing`, or a name such as `worktree support`, `worktree-prune` or `worktree.py`, leave the question as a local
step that is sent back; `in|into|to` then an optional `a`, `an` or `its` (never `the`: `the new worktree` already
exists) and `own`, `new`, `separate` or `fresh` then `worktree`; `in|into` then `a` or `an` then `worktree`; or
`run` or `do` then `git worktree add`; a rule requires the user's yes before one is made),
that files, opens, creates or raises a ticket, sub-ticket, subtask, issue, sub-issue, pull request or merge request
(a bare `task` does not count), that names Slack, or that files, opens, creates or raises
`them|these|those|this|it|each` in/on/to/into Jira, Linear or GitHub (the pronoun comes right after the verb), that
says `public` or `publicly`, that writes to a tracker (`add`, `link`, `edit`, `comment`, `label`, `assign` or
`transition`, with `s`, `ed` or `ing`, then at most two words, then a ticket, issue, PR, MR, pull request or merge
request, with the file-name guard, or Jira, GitHub, GitLab or case-sensitive Linear, with the host-name and
GitHub-product guards below; the ticket or tracker name must end the clause or be followed by `and`, `or`, `from`,
`to`, `on`, `in`, `for`, `with` or `link from|between`, so `the PR check` or `the ticket number` is a local edit), or
that names an outside destination after `to`, `on`, `in` or `off` with at most two
words between (PR, MR, pull request, merge request, issue, ticket, thread, upstream, `#<number>`; Jira, which has its
own branch that takes a `.com`, `.io` or `.app` suffix as a host name; GitHub, GitLab
and case-sensitive Linear after `to`, `in` or `off` only, so `look it up on GitHub` stays a local step; GitHub,
GitLab or Linear followed by actions, workflows, cli, pages, docs, api, copilot, desktop, codespaces, packages, gist
or interpolation is local; every OUTWARD_STEP branch that names a destination has no word character or `-`, and no
`.` or `/` followed by a word character, right after it, so a file such as `issues.py` or `github.py` is local; on
the Slack branch, the pronoun branch (Jira, Linear, GitHub) and the GitHub, GitLab and Linear branch a `.com`, `.io`
or `.app` suffix is no file name, so `github.com`, `gitlab.com`, `slack.com` and a capitalised `Linear.app` count as
outside destinations (the pronoun branch also matches lowercase `linear.app`); the outward-step search starts
after the opening phrase, so the `to` of `want me to`, `ready to` and `do you want it to` is no preposition, and
neither is `to` after try, start, begin, need, have or going), is one to ask and does not count.
A span in backticks or double quotes (straight or curly) on one line whose whole text is one permission
question is dropped first (`message_text.without_quoted_spans`): a question cited as an example is no question asked.

A reply to a user prompt that asks a question passes (`asks_a_question`): the answer stands, offer and all. The
prompt asks when the user's own words hold a `?` or open on a question word, and do not open on a request such as `can
you` or `please`. A transcript that cannot be read gives no prompt, so the message is judged alone.
"""

import pathlib
import re

import script_utils
from message_text import without_quoted_spans
from user_prompts import user_words

PERMISSION_QUESTION = re.compile(
    r"\b(?P<opening>(?:do you |would you )?want me to|do you want (?:that|this|it|them|those|these)(?: to)?|shall I|"
    r"should I(?: go ahead| proceed)?|would you like me to|ok(?:ay)? to (?:proceed|go ahead)|go ahead and|"
    r"ready (?:for me )?to)\b(?:[^?.!]|[.!](?!\s))*\?",
    re.IGNORECASE,
)
# A `to` after these verbs is an infinitive (`try to fix`), not a preposition.
INFINITIVE_LEAD_IN = r"(?<!\btry )(?<!\bstart )(?<!\bbegin )(?<!\bneed )(?<!\bhave )(?<!\bgoing )"
# What may follow a destination name: a file name (`issues.py`, `github-x`, `a/b`) means a local file.
FILE_NAME_AFTER = r"(?![\w-]|[./]\w)"
# Same, except a `.com`, `.io` or `.app` suffix is a host name, so `github.com` stays a destination.
HOST_NAME_AFTER = r"(?![\w-]|/\w|\.(?!(?:com|io|app)\b)\w)"
# GitHub, GitLab or Linear followed by one of these names a product feature or a local file topic, not the tracker.
NOT_TRACKER_PRODUCT = (
    r"(?!\s+(?:actions|workflows?|cli|pages|docs|api|copilot|desktop|codespaces|packages|gist|"
    r"interpolation)\b)"
)
# Up to two words may sit between a destination preposition and the destination name (`on the main PR`).
WORDS_BEFORE_DESTINATION = r"\s+(?:[\w-]+\s+){0,2}"
# Only words that say a worktree is new: `the` or `existing` would also match a question about a worktree that exists.
WORKTREE_GAP = r"(?:(?:an?|new|separate|fresh|lane|git|own|another|\d+|two|three)\s+){0,2}"
# What may follow the made worktree: `for|in|per`, `to` then a verb (`worktree to try it`, not `worktree to the
# docs`), a comma, or the end of the question. A name word (`worktree support`,
# `worktree-prune`, `worktree.py`) is a file or a feature, not a worktree.
# `in the tests` names where worktrees are used, not one to make.
WORKTREE_DESTINATION = (
    r"(?=\s+(?:for|per)\b|\s+in\b(?!\s+(?:the\s+)?tests?\b)"
    r"|\s+to\s+(?:work|hold|run|try|test|keep|isolate|do|build|fix|land)\b"
    r"|\s*[?.!,]|\s*$)"
)
# What may follow a tracker noun that is the target of a tracker write: the end of the clause, a preposition, or
# `link from|between`. Any other word makes the noun a modifier (`the PR check`, `the ticket number`) of a local edit.
TRACKER_NOUN_ENDS = (
    r"(?=\s*(?:[?.!,;:)]|$)|\s+(?:and|or|from|to|on|in|for|with)\b"
    r"|\s+link\s+(?:from|between)\b)"
)
OUTWARD_STEP = re.compile(
    r"\b(?:(?<!commit )message|commit(?!s?\s+messages?\b)|push|merge|deploy|publish|release|delete|drop|reset|rebase|"
    r"force|send|e-?mail|post|install|"
    r"upgrade|migrate|void|cancel|refund|revoke|submit|approve|archive|remove|overwrite|wipe|purge|truncate|destroy|"
    r"reply|replies|notify|ping)\w*"
    r"|\b(?:make|create|add|open|start|use|set\s+up|spin\s+up)\s+"
    + WORKTREE_GAP
    + r"worktrees?"
    + FILE_NAME_AFTER
    + WORKTREE_DESTINATION
    + r"|\b(?:in|into|to)\s+(?:an?\s+|its\s+)?(?:own|new|separate|fresh)\s+worktree"
    + FILE_NAME_AFTER
    + r"|\b(?:in|into)\s+an?\s+worktree"
    + FILE_NAME_AFTER
    + r"|\b(?:run|do)\s+git\s+worktree\s+add\b"
    r"|\b(?:file|open|create|raise)\s+(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,2}"
    r"(?:(?:sub-?)?(?:tickets?|issues?)|sub-?tasks?|pull\s+requests?|PRs?|MRs?)"
    + FILE_NAME_AFTER
    + r"|\bslack"
    + HOST_NAME_AFTER
    + r"|\b(?:file|open|create|raise)\s+(?:them|these|those|this|it|each)\s+(?:in|on|to|into)\s+(?:jira|linear|github)"
    + HOST_NAME_AFTER
    + r"|\b(?:add|link|edit|comment|label|assign|transition)(?:s|ed|ing)?\b"
    + WORDS_BEFORE_DESTINATION
    + r"(?:(?:PRs?|MRs?|pull\s+requests?|merge\s+requests?|tickets?|issues?)"
    + FILE_NAME_AFTER
    + TRACKER_NOUN_ENDS
    + r"|(?:jira|git(?:hub|lab)|(?-i:Linear))"
    + HOST_NAME_AFTER
    + NOT_TRACKER_PRODUCT
    + TRACKER_NOUN_ENDS
    + r")"
    r"|\b(?:publicly|public)\b(?![./]\w)"
    r"|\b(?:stop|kill|terminate|restart|halt|shut\s+down)\w*(?:\s+[\w-]+){0,3}?\s+(?:process|server|daemon|instance|worker|tunnel|watcher|listener)\b"
    r"|\bbranch\s+protection\b|\brulesets?\b"
    r"|\b(?:update|change|apply|set|configure|make)\s+(?:it|that|this|them|those|these)\b(?:\s+[\w-]+){0,4}?\s+"
    r"(?:api\b|(?:on|in|to)\s+(?:git(?:hub|lab)|(?-i:Linear))" + HOST_NAME_AFTER + NOT_TRACKER_PRODUCT + r")"
    r"|\b"
    + INFINITIVE_LEAD_IN
    + r"(?:to|on|in|off)"
    + WORDS_BEFORE_DESTINATION
    + r"(?:PRs?|MRs?|pull\s+requests?|merge\s+requests?|"
    r"issues?|tickets?|threads?|upstream|#\d+)"
    + FILE_NAME_AFTER
    + r"|\b"
    + INFINITIVE_LEAD_IN
    + r"(?:to|on|in|off)"
    + WORDS_BEFORE_DESTINATION
    + r"jira"
    + HOST_NAME_AFTER
    + r"|\b"
    + INFINITIVE_LEAD_IN
    + r"(?:to|in|off)"
    + WORDS_BEFORE_DESTINATION
    + r"(?:git(?:hub|lab)|(?-i:Linear))"
    + HOST_NAME_AFTER
    + NOT_TRACKER_PRODUCT,
    re.IGNORECASE,
)
# A quoted span counts as a cited question only when its whole inner text is the question.
OPENING_QUESTION = re.compile(r"\A(?:" + PERMISSION_QUESTION.pattern + r")\Z", re.IGNORECASE)
TAIL_CHARACTERS = 400
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
# A reply that names a repo/project rule reserving the decision for the user (e.g. glossary term changes).
RULE_SOURCE = re.compile(
    r"\b(?:CLAUDE\.md|AGENTS\.md|(?:repo|project|glossary|standing)\s+rules?|the\s+rule\s+in\s+[\w./-]+)\b",
    re.IGNORECASE,
)
USER_DECISION_REQUIRED = re.compile(
    r"\b(?:reserves?|requires?|needs?|asks?\s+for|only\s+the\s+user)\b[^.!?\n]{0,80}"
    r"\b(?:user(?:'|\N{RIGHT SINGLE QUOTATION MARK})?s?|your|human|dev)\b"
    r"|\b(?:user(?:'|\N{RIGHT SINGLE QUOTATION MARK})?s?|your|human|dev)\s+"
    r"(?:approval|ruling|sign-?off|yes|decision|go-?ahead)\b",
    re.IGNORECASE,
)
REQUEST_OPENING = re.compile(r"\A\W*(?:(?:can|could|would|will) you|please)\b", re.IGNORECASE)
QUESTION_OPENING = re.compile(
    r"\A\W*(?:what|why|how|when|where|which|who|whose|is|are|was|were|do|does|did|can|could|will|would|should|"
    r"has|have|any|whats|hows|isnt|doesnt)\b",
    re.IGNORECASE,
)
REASON = (
    "Your message ends asking permission to go on. Take the step you offer now: the user reads it at the end "
    'and can undo it. Then end your report with a "Decisions taken" list: one line for each step you took '
    "without asking, with the reason. Ask only before a step that cannot be undone, leaves this machine, or a "
    "rule requires the user's yes for (a worktree)."
)


def asks_a_question(prompt):
    """Whether the user's own words in a prompt ask a question rather than hand over a task."""
    words = user_words(prompt).strip()
    if REQUEST_OPENING.match(words):
        return False
    return "?" in words or bool(QUESTION_OPENING.match(words))


def names_rule_reserved_decision(message):
    """Whether any sentence in the message names a repo rule that reserves the decision for the user."""
    for sentence in SENTENCE_END.split(message):
        if RULE_SOURCE.search(sentence) and USER_DECISION_REQUIRED.search(sentence):
            return True
    return False


# Pair each approval rule in CLAUDE.md with the action it reserves, not every mention of the topic.
RESERVED_ACTIONS = (
    (
        re.compile(r"\bnever\s+(?:coin|add|introduce)\b[^.!?]*\b(?:domain terms?|glossary)\b[^.!?]*\bwithout\b", re.I),
        re.compile(r"\b(?:coin|add|introduce)\b[^?]*\b(?:domain terms?|(?:to|in|into) (?:the )?glossary)\b", re.I),
    ),
)


def reserved_by_repo(asked_step, cwd):
    actions = [rule for rule, action in RESERVED_ACTIONS if action.search(asked_step)]
    if not actions:
        return False
    rules = pathlib.Path(script_utils.work_tree_top(cwd) or cwd) / "CLAUDE.md"
    try:
        text = rules.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    for paragraph in re.split(r"\n\s*\n", text):
        for sentence in SENTENCE_END.split(" ".join(paragraph.split())):
            if USER_DECISION_REQUIRED.search(sentence) and any(rule.search(sentence) for rule in actions):
                return True
    return False


def closing_question(message, cwd):
    """The last permission question in the message's tail that names no outward step and no repo-rule-reserved
    decision, or None."""
    unquoted_message = without_quoted_spans(OPENING_QUESTION, message.strip())
    tail = unquoted_message[-TAIL_CHARACTERS:]
    matches = list(PERMISSION_QUESTION.finditer(tail))
    if not matches:
        return None

    last_match = matches[-1]
    # The opening phrase is not searched: its `to` is an infinitive, not a destination.
    asked_step = last_match.group(0)[last_match.end("opening") - last_match.start() :]
    if OUTWARD_STEP.search(asked_step):
        return None
    if names_rule_reserved_decision(unquoted_message) or reserved_by_repo(asked_step, cwd):
        return None
    return last_match.group(0)
