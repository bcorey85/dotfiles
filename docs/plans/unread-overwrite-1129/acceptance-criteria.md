# Acceptance Criteria — unread-overwrite-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A test: a code-fork payload whose transcript holds a Read of the run-folder file after its own last Write passes the unread-overwrite check.
- **AC2** — A subagent that has read a file after it last changed may write over it, whether its transcript records that read with or without the extra result detail.
- **AC3** — A subagent whose own successful Write or Edit of a file is the latest thing it did to that file may write over it again.
- **AC4** — A write over a file that another session changed after this session's read is still refused, and the refusal names that session when it is live, even when that session's own result lacks the extra detail.
- **AC5** — A read or write that failed, was refused, or has not finished yet does not count as seen, so a write over an unseen file is still refused.
- **AC6** — A result for a different file or a different tool does not count as a read of this file.
- **AC7** — The time of the result decides whether the file was seen after it changed, never the time the call was made.
- **AC8** — Repeated copies of a call or result in the request-log lines of a transcript do not count as a read or a write.
- **AC9** — A main session or other writer whose transcript already has the usual recorded read is allowed or refused exactly as before.
- **AC10** — A matching result with no readable timestamp is reported on stderr and never shows up as a silent wrong refusal.

## Manual only

None.
