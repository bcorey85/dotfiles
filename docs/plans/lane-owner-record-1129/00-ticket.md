# lane-owner-record-1129: the lane file records the live owner, and cut-off lanes go on after a crash

Source: ~/agent-evals/queue/lane-file-records-the-orchestrating-session-and-a.md
Source: ~/agent-evals/queue/lane-file-reports-to-keeps-the-orchestrator-name.md
Source: ~/agent-evals/queue/sessions-resumed-after-a-crash-sit-idle-because.md

## 1. Lane file records the orchestrating session and a takeover rewrites it

### Context
The lane file in ~/.local/state/herdr-lanes/ names the starting session only inside the free-text brief, with no field for the owner. When agent-evals-73 died, agent-evals-6b took over four of its lanes, and the lane files kept saying 73. A later session read 73 as the owner, judged the lanes orphaned, and messaged all four. One lane then got two "report to" orders, held its work until a peer ruled, and the session spent 14 calls (1.73M tokens, mostly cache reads) undoing the mixup. The lesson that adds nothing new is "ask before you adopt". The fix is a record that a script can read.

Sighting 2026-11-27 (agent-evals-6b hillclimb over its lanes): lanes code-fork-no-background-wait and land-lane-helper each had two orchestrators sending orders after the 73 loss. Priced 8,010,568 and 1,820,140 tokens of lane time spent across the double-order turns. Same fix.

### Done when
herdr-worktree writes an `orchestrator` field to the lane file. A takeover command (for example `herdr-lane-resume --reown <lane> <session>`) rewrites the field and messages nothing. A listing prints each lane with its owner and whether that session is live in ListAgents. A test starts a lane owned by A, reowns it to B, and reads B back from the listing.

## 2. Lane file reports_to keeps the orchestrator name, which goes stale when that session is renamed

### Context
Three lanes started by this orchestrator carry reports_to "agent-evals-73", but the orchestrator now runs as "agent-evals-6b". Two other sessions read the lanes as orphaned and steered them: land-orphaned-asks-done-lane told four lanes to report to it, and agent-evals-c3-owner told two lanes to commit and push. That cost four lane stops and five relay messages in one evening, and one lane was asked to commit after the permission layer had denied it the commit.

Sighting 2026-11-29: a server restart renamed agent-evals-6b to agent-evals-c3 and gave the old name to another session, so two lanes' briefs named the wrong orchestrator.

### Done when
A lane entry stores the orchestrator's session id. A lane-status read prints the live name for that id, or "orchestrator gone" when no live session has it. A test renames the session and shows that the printed owner follows the id.

## 3. Sessions resumed after a crash sit idle because nothing prompts them

### Context
2026-11-29 herdr reopened 18 sessions at 08:06 with claude --resume after an out-of-memory crash. None got a prompt, so lanes cut off mid-verify sat idle, and the orchestrator learned of it only when the user asked why nothing ran. Session names also changed on resume (see lane-file-reports-to-keeps-the-orchestrator-name).

### Done when
After a server restart, one command lists each lane whose last turn was cut off mid-run, and prompts it to go on once. A test feeds a cut-off and a finished session and shows only the cut-off one is prompted. What it lets the toolkit delete: nothing.

## Comments

none
