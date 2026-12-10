import { execFile, spawn } from "node:child_process";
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

/** The wrapper runs the tool written to HUNK_REVIEW_HANDOFF when hunk exits. */
export function handoff(
  target: "lazygit" | "nvim",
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
