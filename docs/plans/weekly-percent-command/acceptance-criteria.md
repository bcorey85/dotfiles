# Acceptance criteria

- **AC1** — One read-only command prints the weekly usage percent and reset time that statusline-command.sh shows, from the same source, with no second parser. (Phase 1)
- **AC2** — A test covers its output on a sample status input. (Phase 1)
- **AC3** — What it lets the toolkit delete: the by-hand pane read of a lane's status line. (Phase 1)
- **AC4** — The status line prints the same bytes as before on the same input, when the save works and when it fails. (Phase 1)
- **AC5** — A missing or bad reading, or one whose reset has passed, prints that plainly, with its age when there is one, prints no percent and exits 1. (Phase 1)
- **AC6** — Only the seven-day percent, its reset time and the reading time are saved. The reading time is the transcript's mtime; with no transcript path or no such file nothing is saved. (Phase 1)
- **AC7** — Within one window a lower percent never replaces a higher one, and an earlier window never replaces a later one. (Phase 1)
