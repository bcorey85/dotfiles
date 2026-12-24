// Gates opencode tool calls with the Claude Code security hooks.
// opencode runs every export of this file as a plugin, so it exports only SecurityGate.

import { resolve } from "node:path";

import { findBlockReason, recordToolUse } from "../../../../scripts/.local/lib/claude-gates.mjs";

/** opencode tool name → Claude tool name, which picks the gate scripts. */
const CLAUDE_TOOLS = {
  bash: "Bash",
  read: "Read",
  grep: "Grep",
  glob: "Glob",
  write: "Write",
  edit: "Edit",
};

/** The hooks read Claude's argument names. */
const CLAUDE_ARGUMENTS = {
  filePath: "file_path",
  oldString: "old_string",
  newString: "new_string",
};

function toClaudeInput(args) {
  const entries = Object.entries(args ?? {});
  const renamed = entries.map(([key, value]) => [CLAUDE_ARGUMENTS[key] ?? key, value]);
  return Object.fromEntries(renamed);
}

const PROC_ENVIRON = /\/proc\/(self|\$\$|[0-9]+)\/environ/i;
const CREDENTIAL_FILE = /(vault\/password|1pass\.txt|github\.txt)/i;
const WORKFLOW_PATH = /\.github\/workflows/;
const PLACEHOLDER_SUFFIX = /\.(example|sample|template|dist|defaults|schema|test)$/i;

/** The three blocks the Claude hooks do not make; undefined when none applies. */
function findPluginBlockReason({ tool, input }) {
  const target = input.file_path || input.path || "";
  const reads = ["Read", "Grep", "Glob"].includes(tool);
  if (reads && PROC_ENVIRON.test(target)) {
    return "[proc_environ] Reading /proc/self/environ exposes all environment variables";
  }
  if (reads && CREDENTIAL_FILE.test(target) && !PLACEHOLDER_SUFFIX.test(target)) {
    return `[read_creds] Reading credential/secret files is not allowed: ${target}`;
  }
  const writes = tool === "Write" || tool === "Edit";
  if (writes && WORKFLOW_PATH.test(target) && !PLACEHOLDER_SUFFIX.test(target)) {
    return `[write_protected] Writing to protected paths is not allowed: ${target}`;
  }
  return undefined;
}

export const SecurityGate = async ({ directory }) => {
  function toClaudeCall(call, args) {
    const tool = CLAUDE_TOOLS[call.tool];
    if (!tool) {
      return undefined;
    }
    const cwd = resolve(directory, args?.workdir ?? ".");
    return { sessionId: call.sessionID, tool, input: toClaudeInput(args), cwd };
  }

  return {
    "tool.execute.before": async (input, output) => {
      const call = toClaudeCall(input, output.args);
      if (!call) {
        return;
      }
      const reason = findPluginBlockReason(call) ?? (await findBlockReason(call));
      if (reason !== undefined) {
        throw new Error(reason);
      }
    },
    "tool.execute.after": async (input) => {
      const call = toClaudeCall(input, input.args);
      if (call && ["Bash", "Write", "Edit"].includes(call.tool)) {
        await recordToolUse(call);
      }
    },
  };
};
