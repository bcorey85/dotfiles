"""The announced step of a final message, for the Stop hook in turn_end_gate.py: a turn that ends by saying the
session will do, or is doing, a step it has not started, while nothing will start its next turn.

A message passes whenever work is pending (`TurnEndState.work_pending`): background work has not reported back, or
the turn messaged a peer session or started a herdr lane. A reply to any of them starts a later turn, so the step it
promises is not stranded. The word checks below judge only a turn that leaves nothing pending.

A sentence announces a step when it holds a first-person future or in-progress form of work: `I'll`, `I will`,
`I'm` or `I am` then (`now`) `going to|about to|on it|starting|doing|writing|running|working|fixing|looking|checking|
building|moving|reading|editing|adding|testing|picking`, `Next I'll`, or a progress form with no subject:
`starting (it|that|this|on it|work) now`, `on it now`, `working on it`.

A flagged sentence in a paragraph before the last paragraph that holds a sentence ending on `?` passes: the message
puts a question to the user after it. A question in the same paragraph, or an earlier one, does not. A message whose
last paragraph asks the user for a go-ahead passes whole.

Fenced blocks and blockquote lines are drafts for the user and are dropped first (`message_text.without_draft_blocks`).

A sentence is no announcement when it also:
- names a condition: `if`, `once`, `when`, `after`, `until`, `unless`, `as soon as`;
- names the user (`you`, `your`), or opens on a request with no first-person subject before `and I'll` or
  `and I will` ("Turn the gate off and I'll write the check"): the user acts first;
- says work runs or is waited on: `running`, `background`, `waiting`, `wait for`, `wait on`, `in progress`,
  `notif` (a notification), `queued`, `still runs`;
- asks a question (ends on `?`; trailing markdown or closing punctuation such as `**`, `)` or a quote is ignored);
- classifies something (`I'll count X as Y`) without promising another action;
- negates each of its first-person announcements in an allowed form, and holds no progress form: at most one start
  word (`start`, `begin`, `do`, `launch`, `open`, `run`, `touch`, `take`, `send`, `make`) then `no`, `nothing` or
  `none` ("I'm starting no lane", "I'll start nothing"), or `not` then a start word or `act` ("I will not act on
  it"). No idiom word (`NEGATION_IDIOM_ANYWHERE`:`but`, `except`, `more`, `than`, `yet`, `for now` and the like) comes
  anywhere after the announcement, and the text after it holds no clause join (`and`, `but`, `then`, `or`, `so`,
  `while`, `before`, `instead`, `,`, `;`, `:`, an em or en dash or `--`). Every other negation blocks.

A sentence that opens on `then` or `next` (after leading space or a list marker; `Next steps` is a header, not a
chain) passes when the sentence before it names a condition, another actor or running work, and a chained sentence
that passes keeps the chain open. After an ungated sentence it is judged like any other.

A span in backticks or double quotes on one line whose whole text is one announcement is dropped first: a sentence
cited as an example is no announcement.
"""
import bisect
import os
import re
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
from message_text import without_draft_blocks, without_quoted_spans

_ANNOUNCED_ACTION = (r"(?:now\s+)?(?:going\s+to|about\s+to|on\s+it|starting|doing|writing|running|working|fixing|"
                     r"looking|checking|building|moving|reading|editing|adding|testing|picking)")
FIRST_PERSON_ANNOUNCEMENT = re.compile(
    r"\b(?:I(?:'|\N{RIGHT SINGLE QUOTATION MARK})ll|I\s+will|I(?:'|\N{RIGHT SINGLE QUOTATION MARK})m\s+"
    + _ANNOUNCED_ACTION + r"|I\s+am\s+" + _ANNOUNCED_ACTION + r")\b",
    re.IGNORECASE)
# A progress line with no first-person subject.
PROGRESS_ANNOUNCEMENT = re.compile(
    r"\b(?:starting\s+(?:it|that|this|on\s+it|work)\s+now|on\s+it\s+now|working\s+on\s+it)\b", re.IGNORECASE)
ANNOUNCEMENT = re.compile(FIRST_PERSON_ANNOUNCEMENT.pattern + "|" + PROGRESS_ANNOUNCEMENT.pattern, re.IGNORECASE)
# A word or mark that joins a second clause. A negated announcement passes only when none follows it.
CLAUSE_JOIN = re.compile(r"\b(?:and|but|then|or|so|while|before|instead)\b|[,;:\N{EM DASH}\N{EN DASH}]|--",
                         re.IGNORECASE)
# A closing paragraph that asks the user for a go-ahead on a proposed plan.
GO_AHEAD_ASK = re.compile(
    r"\b(?:say|reply|give|confirm|waiting\s+(?:on|for)\s+your|let\s+me\s+know\s+if\s+you)\b[^.!?\n]*"
    r"\b(?:go(?:-?ahead)?|yes|approv(?:e|al)|proceed)\b"
    r"|\b(?:go(?:-?ahead)?|approv(?:e|al)|proceed)\b[^.!?\n]*\?"
    r"|\b(?:want\s+me\s+to|shall\s+I|should\s+I|ok(?:ay)?\s+to|ready\s+(?:for\s+me\s+)?to)\b[^.!?\n]*"
    r"\b(?:go(?:-?ahead)?|proceed|start)\b[^.!?\n]*\?",
    re.IGNORECASE)
PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
CONDITION = re.compile(r"\b(?:if|once|when|after|until|unless|as\s+soon\s+as)\b", re.IGNORECASE)
OTHER_ACTOR = re.compile(r"\b(?:you|your|yours)\b", re.IGNORECASE)
WORK_RUNS = re.compile(r"\b(?:running|background|waiting|wait\s+(?:for|on)|in\s+progress|notif\w*|queued|"
                       r"still\s+runs?)\b", re.IGNORECASE)
# The two allowed negation forms; an idiom word anywhere after the announcement blocks ("I'll do nothing but rerun it").
_START_WORD = r"(?:start|begin|do|launch|open|run|touch|take|send|make)"
_NEGATION_IDIOM = (r"(?:but|except|besides|beyond|apart|aside|other|more|fewer|less|doubt|longer|long|short|save|"
                   r"than|yet|later|till|first|for\s+now|for\s+the\s+moment|at\s+the\s+moment|"
                   r"for\s+the\s+time\s+being|right\s+now|soon|shortly|eventually|afterwards)")
NEGATION_IDIOM_ANYWHERE = re.compile(r"\b" + _NEGATION_IDIOM + r"\b", re.IGNORECASE)
CLASSIFICATION = re.compile(r"\s+(?:count|treat|regard|classify)\s+.+?\s+as\s+\S", re.IGNORECASE)
ANNOUNCEMENT_NEGATION = re.compile(
    r"\A\s*(?:(?:" + _START_WORD + r"\s+)?(?:no|nothing|none)(?![-\w])"
    r"|not\s+(?:" + _START_WORD + r"|act)\b)", re.IGNORECASE)
# A list marker: `1.`, `2)`, `-`, `*`, `+`.
_LIST_MARKER = r"(?:\d+[.)]|[-*+])"
# A sentence that opens on Then or Next: it follows the sentence before it. `Next steps:` is a header, not a chain.
CHAINED_STEP = re.compile(r"\A\s*(?:" + _LIST_MARKER + r"\s*)*(?:then|next)\b(?!\s+steps\b)", re.IGNORECASE)
# A sentence that is only a list marker: SENTENCE_END splits `1.` off its item, and leaves any marker that stands
# alone on its line as a sentence of its own.
LIST_MARKER_ONLY = re.compile(r"\A\s*" + _LIST_MARKER + r"\s*\Z")
# `<request> and I'll ...` with no `I` or `we` before `and`: the step waits on the request.
REQUEST_THEN_STEP = re.compile(r"\band\s+I(?:'|\N{RIGHT SINGLE QUOTATION MARK})ll\b|\band\s+I\s+will\b",
                               re.IGNORECASE)
FIRST_PERSON = re.compile(r"\b(?:I|we)\b", re.IGNORECASE)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
# Markdown and closing punctuation that may follow a question mark: `?**`, `?)`, `?"`, `?``, `?_`.
TRAILING_MARKUP = " \t*_`~)]}\"'\N{RIGHT SINGLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}"

REASON = ("Your message says you will do, or are doing, a step, but the turn is ending with nothing started. "
          "Start that step now with a tool call, or say plainly that it has not started and who acts next.")


def ends_in_question(sentence):
    """Whether a sentence ends on `?`, ignoring trailing markdown and closing punctuation."""
    return sentence.rstrip(TRAILING_MARKUP).endswith("?")


def non_action(sentence):
    """Every announcement must be a classification or a refusal to act, with no further clause."""
    if PROGRESS_ANNOUNCEMENT.search(sentence):
        return False
    announcements = list(FIRST_PERSON_ANNOUNCEMENT.finditer(sentence))
    if not announcements:
        return False
    for announcement in announcements:
        after_announcement = sentence[announcement.end():]
        if CLASSIFICATION.match(after_announcement):
            # A trailing adverb ("as the base instead") does not introduce a second clause.
            after_announcement = re.sub(r"\s+instead[.!]*$", "", after_announcement, flags=re.I)
        elif not ANNOUNCEMENT_NEGATION.match(after_announcement) or NEGATION_IDIOM_ANYWHERE.search(after_announcement):
            return False
        if CLAUSE_JOIN.search(after_announcement):
            return False
    return True


def gated(sentence):
    """Whether a sentence names a condition, another actor or running work: the step it holds waits on something."""
    gates = (CONDITION, OTHER_ACTOR, WORK_RUNS)
    return any(gate.search(sentence) for gate in gates)


def waits_for_go_ahead(message):
    """Whether the message's last non-empty paragraph asks the user for a go-ahead before acting."""
    stripped = message.strip()
    if not stripped:
        return False
    paragraphs = [paragraph.strip() for paragraph in PARAGRAPH_BREAK.split(stripped) if paragraph.strip()]
    if not paragraphs:
        return False
    return bool(GO_AHEAD_ASK.search(paragraphs[-1]))


def is_exempt_sentence(sentence, sentence_gated):
    """Whether a sentence with an announcement is exempt: question, gated, negated, or user request."""
    if ends_in_question(sentence):
        return True
    if sentence_gated or non_action(sentence):
        return True
    request = REQUEST_THEN_STEP.search(sentence)
    return bool(request and not FIRST_PERSON.search(sentence[:request.start()]))


def sentences_by_paragraph(text):
    """(paragraph index, sentence) for each sentence of the text, in order."""
    paragraph_ends = [paragraph_break.end() for paragraph_break in PARAGRAPH_BREAK.finditer(text)]
    sentences = []
    start = 0
    for boundary in SENTENCE_END.finditer(text):
        sentences.append((bisect.bisect_right(paragraph_ends, start), text[start:boundary.start()]))
        start = boundary.end()
    sentences.append((bisect.bisect_right(paragraph_ends, start), text[start:]))
    return sentences


def last_question_paragraph(unquoted_message):
    """The index of the last paragraph of the message that holds a sentence ending on `?`, or None. The message has
    its draft blocks and quoted announcements dropped; paragraphs split on blank lines."""
    last = None
    for paragraph, sentence in sentences_by_paragraph(unquoted_message):
        if ends_in_question(sentence):
            last = paragraph
    return last


def unstarted_announcement(message):
    """The first sentence of a message that announces a step no exemption passes, or None."""
    unquoted_message = without_quoted_spans(ANNOUNCEMENT, without_draft_blocks(message))
    if waits_for_go_ahead(unquoted_message):
        return None
    question_paragraph = last_question_paragraph(unquoted_message)
    previous_gated = False
    for paragraph, sentence in sentences_by_paragraph(unquoted_message):
        if LIST_MARKER_ONLY.match(sentence):
            continue
        if CHAINED_STEP.match(sentence) and previous_gated:
            continue
        sentence_gated = gated(sentence)
        previous_gated = sentence_gated
        if not ANNOUNCEMENT.search(sentence) or is_exempt_sentence(sentence, sentence_gated):
            continue
        if question_paragraph is not None and paragraph < question_paragraph:
            continue
        return sentence.strip()
    return None


def announced_step(message, state):
    """The reason to block an unstarted step while no work is pending, or None."""
    sentence = unstarted_announcement(message)
    if sentence is None or state.work_pending:
        return None
    return f'{REASON} Flagged line: "{sentence}"'
