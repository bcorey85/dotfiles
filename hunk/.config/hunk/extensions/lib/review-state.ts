import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

export interface State {
  repoRoot: string;
  hideViewed: boolean;
  /** path -> patch hash the mark was taken against */
  viewed: Record<string, string>;
}

export interface ReviewNote {
  id: string;
  filePath: string;
  hunkIndex: number;
  side: "old" | "new";
  line: number;
  body: string;
  draft: boolean;
}

interface CommentEntry {
  id: string;
  path: string;
  line: number;
  side: "old" | "new";
  hunk_index: number;
  body: string;
  timestamp: string;
}

const STATE_DIR = join(
  process.env.XDG_STATE_HOME || join(homedir(), ".local", "state"),
  "hunk-claude",
);

export function sha(text: string, length: number): string {
  return createHash("sha256").update(text).digest("hex").slice(0, length);
}

function slugFor(repoRoot: string): string {
  const name = repoRoot.split("/").filter(Boolean).pop() || "repo";
  return `${name.replace(/[^A-Za-z0-9._-]/g, "-")}-${sha(repoRoot, 12)}`;
}

function statePath(repoRoot: string, workingTree: boolean): string {
  return join(STATE_DIR, `${slugFor(repoRoot)}${workingTree ? "" : ".branch"}.json`);
}

/** Write-through cache: `matches` runs on each layout pass. */
const stateCache = new Map<string, State>();

function loadState(path: string, repoRoot: string): State {
  try {
    const raw = JSON.parse(readFileSync(path, "utf8"));
    return {
      repoRoot,
      hideViewed: raw.hideViewed === true,
      viewed: raw.viewed && typeof raw.viewed === "object" ? raw.viewed : {},
    };
  } catch {
    return { repoRoot, hideViewed: false, viewed: {} };
  }
}

export function readState(repoRoot: string, workingTree: boolean, fresh = false): State {
  const path = statePath(repoRoot, workingTree);
  if (fresh || !stateCache.has(path)) stateCache.set(path, loadState(path, repoRoot));
  return stateCache.get(path)!;
}

export function writeState(state: State, workingTree: boolean): void {
  const path = statePath(state.repoRoot, workingTree);
  stateCache.set(path, state);
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(path, `${JSON.stringify(state, null, 2)}\n`);
}

/** The JSONL's non-blank lines; a file not written yet has none. */
function readCommentLines(path: string): string[] {
  let contents: string;
  try {
    contents = readFileSync(path, "utf8");
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT") return [];
    throw error;
  }
  return contents.split("\n").filter((line) => line.trim().length > 0);
}

function readComments(path: string): CommentEntry[] {
  return readCommentLines(path).map((line) => JSON.parse(line));
}

function commentsPath(repoRoot: string): string {
  return join(STATE_DIR, `${slugFor(repoRoot)}.comments.jsonl`);
}

/** Saved notes /cc has not resolved yet; a malformed record still counts. */
export function countNotes(repoRoot: string): number {
  return readCommentLines(commentsPath(repoRoot)).length;
}

/** Mirror a saved hunk note into the JSONL that /cc reads and resolves. */
export function mirrorNote(repoRoot: string, note: ReviewNote): void {
  const path = commentsPath(repoRoot);
  const entries = readComments(path);
  const entry = {
    id: note.id,
    path: note.filePath,
    line: note.line,
    side: note.side,
    hunk_index: note.hunkIndex,
    body: note.body,
    timestamp: new Date().toISOString(),
  };
  const existing = entries.findIndex((previous) => previous.id === note.id);
  if (existing >= 0) entries[existing] = { ...entries[existing], ...entry };
  else entries.push(entry);
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(
    path,
    entries.map((comment) => JSON.stringify(comment)).join("\n") +
      (entries.length > 0 ? "\n" : ""),
  );
}
