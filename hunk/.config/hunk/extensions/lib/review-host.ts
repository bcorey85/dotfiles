import { execFile, execFileSync, spawn } from "node:child_process";
import { writeFileSync } from "node:fs";

interface SessionInfo {
  sessionId?: string;
  pid?: number;
  repoRoot?: string;
  inputKind?: string;
}

/** How to re-invoke the hunk CLI from inside the running hunk process. */
function hunkCli(): { command: string; args: string[] } {
  const entry = process.argv[1];
  if (entry && /hunk[^/]*\.(c?js|mjs)$/.test(entry)) {
    return { command: process.execPath, args: [entry] };
  }
  return { command: "hunk", args: [] };
}

/** This process's `hunk diff` args, or null when it was not started as `hunk diff`. */
export function ownDiffArgs(): string[] | null {
  const at = process.argv.indexOf("diff", 1);
  return at < 0 ? null : process.argv.slice(at + 1);
}

/** Reload asynchronously: the RPC comes back into this process. */
export function reloadReview(repoRoot: string, onError: (message: string) => void): void {
  const { command, args } = hunkCli();
  execFile(
    command,
    [...args, "session", "list", "--json"],
    { encoding: "utf8" },
    (error, stdout) => {
      if (error) {
        onError("could not reach the hunk session daemon — press r to reload");
        return;
      }
      let sessions: SessionInfo[] = [];
      try {
        sessions = JSON.parse(stdout).sessions ?? [];
      } catch {
        sessions = [];
      }
      // The launcher re-execs a native binary, so the pid can miss: fall back to the repo.
      const inRepo = sessions.filter((session) => session?.repoRoot === repoRoot);
      const own = sessions.find((session) => session?.pid === process.pid) ??
        (inRepo.length === 1 ? inRepo[0] : undefined);
      if (!own?.sessionId) {
        onError(inRepo.length > 1
          ? "several hunk sessions share this repo — press r to reload"
          : "could not identify this hunk session — press r to reload");
        return;
      }
      // A piped patch (the lazygit pager path) has no source to re-read.
      if (own.inputKind === "patch") {
        onError("a piped patch review cannot refresh — reopen to see the result");
        return;
      }
      const diffArgs = ownDiffArgs();
      if (!diffArgs) {
        onError("this review cannot refresh here — press r to reload");
        return;
      }
      const child = spawn(command, [...args, "session", "reload", own.sessionId, "--", "diff", ...diffArgs], {
        detached: true,
        stdio: "ignore",
      });
      child.on("error", () => onError("reload failed to launch — press r to reload"));
      child.unref();
    },
  );
}

/** The wrapper runs the tool written to HUNK_REVIEW_HANDOFF when hunk exits; `claude` runs none. */
export function handoff(
  target: "lazygit" | "claude",
  notify: (message: string, type: "warning" | "error") => void,
): void {
  const path = process.env.HUNK_REVIEW_HANDOFF;
  if (!path) {
    notify(
      "claude-review: no handoff target — $HUNK_REVIEW_HANDOFF is unset (hunk-review-pane outside herdr, or hunk not started by a wrapper)",
      "warning",
    );
    return;
  }
  try {
    writeFileSync(path, `${target}\n`);
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    notify(`claude-review: handoff failed — ${detail}`, "error");
    return;
  }
  process.kill(process.pid, "SIGTERM");
}

interface HerdrAgent {
  agent?: string;
  pane_id?: string;
  workspace_id?: string;
  cwd?: string;
  focused?: boolean;
  tab_id?: string;
  agent_status?: string;
}

interface ClaudePane extends HerdrAgent {
  pane_id: string;
}

const HERDR_TIMEOUT_MS = 5000;

/** Run a herdr CLI command through herdr-api, which also reaches tuios; parsed JSON result. */
function herdr(args: string[]): unknown {
  const stdout = execFileSync("herdr-api", args, {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    timeout: HERDR_TIMEOUT_MS,
  });
  return JSON.parse(stdout)?.result;
}

interface HunkPlace {
  workspaceId?: string;
  tabId?: string;
}

function herdrPlace(): HunkPlace {
  try {
    const current = herdr(["pane", "current"]) as { pane?: { workspace_id?: string; tab_id?: string } };
    if (current?.pane?.workspace_id) {
      return { workspaceId: current.pane.workspace_id, tabId: current.pane.tab_id };
    }
  } catch {
    // If `herdr-api pane current` fails, the start-time workspace in the env is the best guess.
  }
  return { workspaceId: process.env.HERDR_WORKSPACE_ID || undefined };
}

const isUnder = (dir: string | undefined, root: string) =>
  dir !== undefined && (dir === root || dir.startsWith(`${root}/`));

/**
 * The Claude pane of this workspace working in `repoRoot`: the only one, else the one
 * in hunk's own tab, else the focused one (herdr's focus is global, so it rarely
 * names a Claude pane while hunk has it). The pane, or `{ error }` explaining a miss.
 */
function pickClaudePane(
  agents: readonly HerdrAgent[],
  workspaceId: string,
  hunkTabId: string | undefined,
  repoRoot: string,
): ClaudePane | { error: string } {
  const inWorkspace = agents.filter(
    (agent): agent is ClaudePane =>
      agent.agent === "claude" && agent.workspace_id === workspaceId && Boolean(agent.pane_id),
  );
  if (inWorkspace.length === 0) return { error: "no Claude pane in this workspace" };
  const candidates = inWorkspace.filter((agent) => isUnder(agent.cwd, repoRoot));
  if (candidates.length === 0) return { error: "no Claude pane in this repo" };
  if (candidates.length === 1) return candidates[0];
  const inHunkTab = candidates.filter((agent) => hunkTabId !== undefined && agent.tab_id === hunkTabId);
  if (inHunkTab.length === 1) return inHunkTab[0];
  const focused = candidates.filter((agent) => agent.focused);
  if (focused.length === 1) return focused[0];
  return { error: `${candidates.length} Claude panes in this repo — quit and run /cc in the one you want` };
}

/**
 * Type `/cc` into this workspace's Claude pane. Outside herdr, with no pane to
 * send to, or with that pane at an input or approval dialog, warn and return false.
 * Only a blocked pane refuses; a working pane gets the prompt.
 */
export function sendNotesToClaude(
  repoRoot: string,
  notify: (message: string, type: "warning" | "error") => void,
): boolean {
  if (!process.env.HERDR_ENV && !process.env.TUIOS_SOCKET) {
    notify("claude-review: not inside herdr — quit and run /cc in the Claude pane", "warning");
    return false;
  }
  const { workspaceId, tabId } = herdrPlace();
  if (!workspaceId) {
    notify("claude-review: could not find this herdr workspace", "warning");
    return false;
  }
  let agents: HerdrAgent[] = [];
  try {
    const listed = herdr(["agent", "list"]) as { agents?: HerdrAgent[] };
    agents = listed?.agents ?? [];
  } catch (error) {
    notify(`claude-review: herdr agent list failed — ${failure(error)}`, "error");
    return false;
  }
  const pane = pickClaudePane(agents, workspaceId, tabId, repoRoot);
  if ("error" in pane) {
    notify(`claude-review: ${pane.error}`, "warning");
    return false;
  }
  if (pane.agent_status === "blocked") {
    notify("claude-review: Claude is waiting on your answer — answer it, then press S again", "warning");
    return false;
  }
  try {
    execFileSync("herdr-api", ["agent", "prompt", pane.pane_id, "/cc"], {
      stdio: ["ignore", "ignore", "pipe"],
      timeout: HERDR_TIMEOUT_MS,
    });
  } catch (error) {
    notify(`claude-review: sending /cc failed — ${failure(error)}`, "error");
    return false;
  }
  return true;
}

/** Quit hunk after the notes went to Claude: the popup wrapper opens no tool for `claude`. */
export function quitWithNotesSent(notify: (message: string, type: "warning" | "error") => void): void {
  if (process.env.HUNK_REVIEW_HANDOFF) {
    handoff("claude", notify);
    return;
  }
  process.kill(process.pid, "SIGTERM");
}

/** One line for the notice bar: the command's stderr, else the error message. */
function failure(error: unknown): string {
  const stderr = String((error as { stderr?: unknown }).stderr ?? "").trim().split("\n")[0];
  return stderr || (error instanceof Error ? error.message : String(error));
}

/** The pane needs the real hunk pid, not the launching shim's. */
export function recordPid(): void {
  const path = process.env.HUNK_REVIEW_PIDFILE;
  if (!path) return;
  try {
    writeFileSync(path, `${process.pid}\n`);
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    console.error(`claude-review: could not record pid — ${detail}`);
  }
}
