# Acceptance Criteria — lane-ticket-1128

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — The step that writes a lane ticket from queue items adds one `Source: ~/agent-evals/queue/<slug>.md` line per item when the ticket is created, before any ruling.
- **AC2** — A test: a ticket built from several session-written items reads `session`; one human-written item among them keeps `user`.
- **AC3** — A ticket built from one queue item carries that item's single Source line and reads the same owner as the item's author implies.
- **AC4** — The human-written item keeps the ticket `user` whether it is the first or the last item given.
- **AC5** — The ticket's criteria list holds every item's criteria word for word, unprefixed and in the order the items were given, whatever the bullet style (plain, wrapped, nested, checkbox, paragraph).
- **AC6** — Each item's text outside its criteria section, before and after it, appears in the ticket under that item's title; an item with a second criteria section or a Comments section stops the run and writes nothing.
- **AC7** — Asking for a ticket at a path that already exists is refused with a clear message and leaves the existing file untouched.
- **AC8** — An item that is missing from the local queue, has no criteria, has unparseable criteria, lacks a title or generation stamp, or has a malformed name stops the whole run with the file named, writes no ticket and creates no folder; a missing item's message says to update the local agent-evals checkout.
- **AC9** — Naming the same item twice stops the run and writes nothing.
- **AC10** — An item whose text mentions another queue item's path stops the run, naming that path, rather than silently adding a source.
- **AC11** — When the session is told a ticket-only branch has no plan, the message it gets names the queue-ticket command for queue items and still gives the tracker-fetch route and the `--ticket-file` rerun for other tickets.
- **AC14** — Who counts as the ticket's owner is unchanged for every existing ticket: a missing or false Source line never turns a user-owned ticket into a session-owned one.

## Manual only

- **AC12** — The eng-spec ticket step tells a lane to create a ticket from queue items with the command instead of writing it by hand. Prompt text: an `rg` check and the metered runs cover it.
- **AC13** — Retired on the QT02 counts (`03-decisions.md`, decision 10). The verify-branch exit table for the ticket-only case says to do what the message says, not a Jira-only step. Prompt text: an `rg` check and the metered runs cover it.
- **AC15** — The eng-spec and verify-branch wording changes make lanes actually use the command (metered runs, 9 on and 9 off per scenario); no automated test can show a model's behavior change. Reported with the QT01, QT02 and QT02B counts, not as done (`03-decisions.md`).
