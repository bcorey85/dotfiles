---
type: "Change"
change_type: "fixed"
title: "The toolkit now denies a second /code launch on a plan whose code-fork still runs"
description: "A Skill code launch on a plan whose code fork from the same session still runs is denied, with a message to use SendMessage."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T21:34:24-06:00"}
seq: 13
kind: "fix"
components: ["script/code-launch-gate"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_code_launch_gate.py::CodeLaunchGateTest.test_a_second_launch_on_the_plan_of_a_running_fork_is_denied"
---

## Change

A new PreToolUse hook on Skill denies a code launch (fresh or resume) on a plan whose code fork from the same session still runs. The deny names the fork's agent id and says to use SendMessage. To replace the fork, it says to SendMessage `stop`, wait for the stop, run fork_children.py, TaskStop each agent it names, then TaskStop the fork.

## Evidence

The gate's tests start a fake live fork, then a second launch, and see the deny. A launch after the fork ends passes. test_toolkit_self_location.py lists the one home path that the deny prints.

## Result

Once the hook line is in settings.json, a Skill code launch whose args start (after an optional `resume` and any `+` words) with the plan's path (a period after it is ignored) is denied while a fork of that plan from the same session runs. The gate is not live until then. A launch whose args do not start that way (a pathless resume too), two launches in one message, a user-typed /code and a subagent's launch pass. The hook fails open on any error.

## Watch

-

## Back-out

Remove the hook line from settings.json.
