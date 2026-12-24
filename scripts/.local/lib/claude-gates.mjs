// Runs the Claude Code security hooks in ~/.claude/scripts for a harness that is not Claude Code.
// The omp hook and the opencode plugin import it, so each rule lives only in the hook scripts.
// agent-model-guard.sh is left out on purpose: it would deny every dispatch of another harness.

import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";

const SCRIPTS_DIR = join(homedir(), ".claude", "scripts");
const GATE_TIMEOUT_MS = 10_000;
const CHECK_CAP_GATE = "gates/quality_check_cap.py";

/** Claude tool name → gate scripts (PreToolUse). */
const PRE_TOOL_GATES = {
  Bash: ["bash-safety-gate.sh", "gates/git_discipline_gate.py", CHECK_CAP_GATE],
  Read: ["block-credential-read.sh"],
  Grep: ["block-credential-read.sh"],
  Glob: ["block-credential-read.sh"],
  Write: ["write-edit-safety-gate.sh"],
  Edit: ["write-edit-safety-gate.sh"],
};

/**
 * The reason the gate script blocks the call, or undefined when it passes.
 * A crash or timeout blocks when `failClosed` is set: the call would run un-gated.
 */
function runGate(script, payload, cwd, failClosed) {
  return new Promise((resolve) => {
    function reportCrash(why) {
      console.error(`[claude-gates] ${script} ${why}`);
      if (!failClosed) {
        return undefined;
      }
      return `[claude-gates] ${script} ${why} - blocking the call. Fix the gate, then retry.`;
    }
    let stdout = "";
    let stderr = "";
    let timer;
    function finish(reason) {
      clearTimeout(timer);
      resolve(reason);
    }

    let child;
    try {
      // A .py gate runs through hook-python, as settings.json runs it, so an old python3 cannot crash it into a deny.
      const scriptPath = join(SCRIPTS_DIR, script);
      const [interpreter, interpreterArgs] = script.endsWith(".py")
        ? ["sh", [join(SCRIPTS_DIR, "tools", "hook-python"), scriptPath]]
        : ["bash", [scriptPath]];
      child = spawn(interpreter, interpreterArgs, { cwd, stdio: ["pipe", "pipe", "pipe"] });
    } catch (error) {
      finish(reportCrash(`spawn failed: ${error}`));
      return;
    }

    timer = setTimeout(() => {
      child.kill("SIGKILL");
      finish(reportCrash(`timed out after ${GATE_TIMEOUT_MS}ms`));
    }, GATE_TIMEOUT_MS);

    child.stdout.on("data", (data) => (stdout += data));
    child.stderr.on("data", (data) => (stderr += data));
    child.on("error", (error) => finish(reportCrash(`error: ${error}`)));
    child.on("close", (code) => {
      // CB Security Hooks convention: single-line JSON verdict on stdout.
      for (const line of stdout.split("\n")) {
        const text = line.trim();
        if (!text.startsWith("{")) {
          continue;
        }
        let verdict;
        try {
          verdict = JSON.parse(text)?.hookSpecificOutput;
        } catch {
          continue;
        }
        // These harnesses have no confirm prompt, so "ask" stops the call like "deny".
        if (verdict?.permissionDecision === "deny" || verdict?.permissionDecision === "ask") {
          return finish(verdict.permissionDecisionReason ?? `${script} denied`);
        }
      }
      // Custom gates convention: exit 2, human reason on stderr.
      if (code === 2) {
        return finish(stderr.trim() || `${script} blocked`);
      }
      if (code === 0) {
        return finish(undefined);
      }
      finish(reportCrash(`exited ${code ?? "on a signal"} with no verdict`));
    });

    child.stdin.on("error", () => {});
    child.stdin.end(JSON.stringify(payload));
  });
}

/** Expand a leading ~ so gates that exact-prefix-match $HOME see the real path. */
function expandTilde(input) {
  const expanded = { ...input };
  for (const key of ["path", "file_path"]) {
    const value = expanded[key];
    if (typeof value === "string" && (value === "~" || value.startsWith("~/"))) {
      expanded[key] = join(homedir(), value.slice(1));
    }
  }
  return expanded;
}

/** Resolves to the reason the call must not run, or undefined when every gate passes. */
export async function findBlockReason({ sessionId, tool, input, cwd }) {
  const payload = {
    hook_event_name: "PreToolUse",
    session_id: sessionId,
    tool_name: tool,
    tool_input: expandTilde(input),
  };
  const gates = PRE_TOOL_GATES[tool];
  const reasons = await Promise.all(gates.map((gate) => runGate(gate, payload, cwd, true)));
  return reasons.find((reason) => reason !== undefined);
}

/** PostToolUse: records a check that ran or an edit that landed. It gates nothing, so it fails open. */
export async function recordToolUse({ sessionId, tool, input, cwd }) {
  const payload = {
    hook_event_name: "PostToolUse",
    session_id: sessionId,
    tool_name: tool,
    tool_input: input,
  };
  await runGate(CHECK_CAP_GATE, payload, cwd, false);
}
