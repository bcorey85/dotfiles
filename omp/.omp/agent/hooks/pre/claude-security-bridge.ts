/**
 * claude-security-bridge.ts — omp hook that delegates tool-call gating to the
 * Claude Code security hooks in ~/.claude/scripts/.
 *
 * The CB gates are generated and versioned, so a port drifts silently; the
 * bash scripts stay the single source of truth for both harnesses.
 *
 * Which gates run and how their verdicts are read: scripts/.local/lib/claude-gates.mjs.
 *
 * Session id: a per-session UUID that quality-check-cap keys its state to.
 *
 * Known gaps (inherent to bridging, not fixable here):
 *   - omp's eval tool executes arbitrary JS/Python with no bash string to
 *     inspect — no Claude equivalent exists, so no gate covers it.
 *   - omp's event carries no agent_type, so test-ownership-gate is inert
 *     here, as under any harness that does not name the dispatched agent.
 *   - xd:// device tools (ast_edit etc.) are gated IF they surface under
 *     their own tool name; if one ever surfaces as a generic write with an
 *     xd:// path, its inner target paths are not inspected.
 *   CLAUDE_SKIP_HOOKS is honored by the scripts themselves (env inherited).
 */

import { randomUUID } from "node:crypto";

import { findBlockReason, recordToolUse } from "../../../../../scripts/.local/lib/claude-gates.mjs";

const SESSION_ID = randomUUID();

/** omp tool name → Claude tool name, which picks the gate scripts. */
const CLAUDE_TOOLS: Record<string, string> = {
  bash: "Bash",
  read: "Read",
  grep: "Grep",
  glob: "Glob",
  write: "Write",
  edit: "Edit",
  ast_edit: "Edit",
};

/** Minimal structural slice of omp's hook event (tool_call / tool_result). */
interface ToolEvent {
  toolName: string;
  input?: Record<string, unknown>;
  isError?: boolean;
}

/** Minimal structural slice of omp's hook context. */
interface HookCtx {
  cwd?: string;
}

interface HookPi {
  on(
    event: "tool_call",
    handler: (
      event: ToolEvent,
      ctx: HookCtx,
    ) => Promise<{ block: boolean; reason?: string } | undefined>,
  ): void;
  on(
    event: "tool_result",
    handler: (event: ToolEvent, ctx: HookCtx) => Promise<undefined>,
  ): void;
}

export default function bridge(pi: HookPi): void {
  pi.on("tool_call", async (event, ctx) => {
    const tool = CLAUDE_TOOLS[event.toolName];
    if (!tool) {
      return undefined;
    }

    const cwd = ctx?.cwd ?? process.cwd();
    const input = event.input ?? {};

    // Fan out path-arrays (ast_edit-style) so per-path gates see every target.
    const inputs =
      Array.isArray(input.paths) && input.paths.length > 0
        ? input.paths.map((p: unknown) => ({ ...input, path: p }))
        : [input];

    for (const toolInput of inputs) {
      const reason = await findBlockReason({ sessionId: SESSION_ID, tool, input: toolInput, cwd });
      if (reason !== undefined) {
        return { block: true, reason };
      }
    }
    return undefined;
  });

  pi.on("tool_result", async (event, ctx) => {
    const tool = CLAUDE_TOOLS[event.toolName];
    const cwd = ctx?.cwd ?? process.cwd();
    if (tool === "Bash") {
      const input = { command: event.input?.command ?? "" };
      await recordToolUse({ sessionId: SESSION_ID, tool, input, cwd });
      return undefined;
    }

    if (!event.isError && (tool === "Write" || tool === "Edit")) {
      await recordToolUse({ sessionId: SESSION_ID, tool, input: {}, cwd });
    }
    return undefined;
  });
}
