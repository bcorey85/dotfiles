# Acceptance Criteria — ticket-criteria-sections-1128

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A ticket with several criteria sections at the same level yields the items of each section, numbered in document order, and a test shows it.
- **AC2** — A test covers a ticket with one section under a top-level heading and one nested under it, so the existing preference for the higher-level section is kept or its change is stated.
- **AC3** — A batch ticket with several `Done when` sections has the items of every section checked, not only the first section's.
- **AC4** — Items of a later section keep the numbers the first section's items already had, so a recorded `Ticket #n` still points at the same criterion.
- **AC5** — When a ticket has criteria sections at two heading levels, only the highest level that holds items is read, and the lower-level section is left unread.
- **AC6** — An empty criteria section beside filled ones is skipped, and the filled ones are numbered from 1.
- **AC7** — A later criteria section that does not parse stops the check with an error naming the ticket and the bad line, instead of being skipped.
- **AC8** — A criterion of a later section that the criteria file lacks fails the drift check with a row naming its number and the start of its text.
- **AC9** — The verify step lists every later section's items in its dispatch and refuses verdict rows that omit one, naming its `Ticket #n` label.
- **AC10** — A ticket with no criteria heading at all still stops with the existing "no criteria heading" error rather than passing with zero criteria.
- **AC11** — A queue item that holds a second criteria heading is still refused, as before.
