/**
 * claude-review — GitHub-style "viewed" marks for hunk, plus the bridge into the
 * /cc skill.
 *
 * `o` (or `-`) marks the selected file viewed, collapses it in place to a single
 * summary row, and moves to the next unviewed file; `o` again reopens it (hunk owns `v`,
 * visual selection). `V` also drops
 * viewed files from the review entirely, `O` stages them (in a review that is not
 * the plain working tree, where staging cannot drop a committed file, `O` drops
 * them like `V`), `U` clears the marks,
 * `A` marks and collapses every file behind a confirm,
 * `X` discards the selected file's working-tree changes behind a confirm.
 * `C` quits into lazygit in the same herdr popup or review pane; `E` quits into nvim. Inline review notes (built-in
 * `c`) are mirrored to a JSONL the /cc skill reads and resolves.
 *
 * Collapsing is a registered file view, selected per file through
 * `ctx.fileViews`, so it lands on the keypress. Hiding and staging both change
 * what the changeset contains, which `transformChangeset` and the git index only
 * reflect at load time — so those two drive a reload through the session daemon
 * rather than telling the user to press `r`.
 *
 * Marks are file-level, not hunk-level: a transform may filter `files`, but a
 * file's hunks live in opaque `metadata` the renderer owns, so there is no
 * supported way to drop one hunk from a file.
 */

import { execFile, execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

import { groupedOrder } from "./lib/file-groups.ts";

// Declared locally rather than imported from `hunkdiff/extension`: this file is
// a single-file extension with no node_modules to resolve that package from.
type NotifyType = "info" | "warning" | "error";

interface DiffHunk {
  index: number;
}

interface DiffFile {
  id: string;
  path: string;
  patch: string;
  isUntracked?: boolean;
  stats: { additions: number; deletions: number };
  hunks?: readonly DiffHunk[];
}

interface Changeset {
  /** `<repo> working tree` for a plain `hunk diff`; a range or staged review is titled otherwise. */
  title: string;
  files: DiffFile[];
}

interface Ctx {
  cwd: string;
  notify(message: string, type?: NotifyType): void;
}

interface CommandCtx extends Ctx {
  readonly selection: { readonly file: DiffFile | null };
  readonly fileViews: {
    select(viewId: string | null): void;
    isActive(viewId: string): boolean;
    /**
     * Re-run `matches` and `layout` for every file presenting this view.
     *
     * Hunk reuses a prepared layout until the file, the width, or the
     * registration changes, so a view whose matcher reads external state has no
     * change to announce when that state moves under it.
     */
    refresh(viewId: string, options?: { fileId?: string }): void;
  };
  readonly navigation: {
    selectFile(fileId: string): void;
  };
  readonly commands: {
    /** Run one public `hunk.*` command; false when it is unknown or disabled. */
    execute(commandId: string): boolean;
  };
  readonly dialogs: {
    confirm(options: { title: string; body?: string }): Promise<boolean>;
  };
}

type Tone =
  "muted" | "accent" | "accent-muted" | "syntax" | "added" | "removed";

interface FileViewInput {
  readonly file: DiffFile;
  readonly width: number;
}

interface ReviewNote {
  id: string;
  filePath: string;
  hunkIndex: number;
  side: "old" | "new";
  line: number;
  body: string;
  draft: boolean;
}

/** The subset of hunk's lifecycle events this extension listens to. */
interface EventPayloads {
  startup: { cwd: string };
  note_created: { note: ReviewNote };
  note_edited: { note: ReviewNote };
  session_reload: { changeset: Changeset };
}

/** A context that can move the review: command and event contexts both can. */
interface Navigator {
  readonly navigation: { selectFile(fileId: string): void };
}

/** One mirrored note, as the /cc skill reads it back. */
interface CommentEntry {
  id: string;
  path: string;
  line: number;
  side: "old" | "new";
  hunk_index: number;
  body: string;
  timestamp: string;
}

/** One live review, as `hunk session list --json` reports it. */
interface SessionInfo {
  sessionId?: string;
  pid?: number;
  repoRoot?: string;
  title?: string;
  inputKind?: string;
}

interface HunkApi {
  registerCommand(
    command: { id: string; title: string; key?: string | readonly string[] },
    handler: (ctx: CommandCtx) => void | Promise<void>,
  ): void;
  registerFileView(view: {
    id: string;
    title: string;
    matches(file: DiffFile): boolean;
    layout(input: FileViewInput): unknown;
  }): void;
  transformChangeset(fn: (changeset: Changeset, ctx: Ctx) => Changeset): void;
  on<Event extends keyof EventPayloads>(
    event: Event,
    handler: (payload: EventPayloads[Event], ctx: Ctx & Navigator) => void,
  ): void;
  log(message: string): void;
}

interface State {
  repoRoot: string;
  hideViewed: boolean;
  /** path -> patch hash the mark was taken against */
  viewed: Record<string, string>;
}

const VIEW_ID = "collapsed";

const STATE_DIR = join(
  process.env.XDG_STATE_HOME || join(homedir(), ".local", "state"),
  "hunk-claude",
);

/** Repo root for a cwd, or null outside a git checkout. Cached per cwd. */
const repoRoots = new Map<string, string | null>();
function repoRootFor(cwd: string): string | null {
  if (!repoRoots.has(cwd)) {
    let root: string | null = null;
    try {
      root = execFileSync("git", ["-C", cwd, "rev-parse", "--show-toplevel"], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      }).trim();
    } catch {
      root = null;
    }
    repoRoots.set(cwd, root || null);
  }
  return repoRoots.get(cwd) ?? null;
}

/**
 * The repo the session is reviewing.
 *
 * A file view's `matches` receives only the file, so the repo cannot be derived
 * per call; it is captured from the first context that carries a cwd.
 */
let activeRepoRoot: string | null = null;
function rememberRepo(ctx: Ctx): string | null {
  const root = repoRootFor(ctx.cwd);
  if (root) activeRepoRoot = root;
  return root;
}

function sha(text: string, length: number): string {
  return createHash("sha256").update(text).digest("hex").slice(0, length);
}

/** Stable, collision-free, human-recognizable file stem for one repo root. */
function slugFor(repoRoot: string): string {
  const name = repoRoot.split("/").filter(Boolean).pop() || "repo";
  return `${name.replace(/[^A-Za-z0-9._-]/g, "-")}-${sha(repoRoot, 12)}`;
}

/**
 * Which diff the marks are hashed against. The same file hashes differently
 * against the index and against a merge base, so each review keeps its own
 * state file: one review's load would otherwise prune the other's marks.
 * Set from the changeset title, before any state is read.
 */
let reviewsWorkingTree = true;
const isWorkingTreeTitle = (title: string) => title.endsWith("working tree");

const statePath = (repoRoot: string) =>
  join(
    STATE_DIR,
    `${slugFor(repoRoot)}${reviewsWorkingTree ? "" : ".branch"}.json`,
  );
const commentsPath = (repoRoot: string) =>
  join(STATE_DIR, `${slugFor(repoRoot)}.comments.jsonl`);

/**
 * In-memory mirror of each repo's state file.
 *
 * `matches` runs on every file for every layout pass, so it must not hit the
 * disk; the cache is written through on every mutation and refreshed when a
 * changeset loads.
 */
const stateCache = new Map<string, State>();

function loadState(repoRoot: string): State {
  try {
    const raw = JSON.parse(readFileSync(statePath(repoRoot), "utf8"));
    return {
      repoRoot,
      hideViewed: raw.hideViewed === true,
      viewed: raw.viewed && typeof raw.viewed === "object" ? raw.viewed : {},
    };
  } catch {
    return { repoRoot, hideViewed: false, viewed: {} };
  }
}

function readState(repoRoot: string, fresh = false): State {
  const path = statePath(repoRoot);
  if (fresh || !stateCache.has(path)) {
    stateCache.set(path, loadState(repoRoot));
  }
  return stateCache.get(path)!;
}

function writeState(state: State): void {
  stateCache.set(statePath(state.repoRoot), state);
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(
    statePath(state.repoRoot),
    `${JSON.stringify(state, null, 2)}\n`,
  );
}

/**
 * How to re-invoke the hunk CLI from inside the running hunk process.
 *
 * `argv[1]` is hunk's own entry script when it was started through the wrapper;
 * falling back to the bare name covers a packaged binary on PATH.
 */
function hunkCli(): { command: string; args: string[] } {
  const entry = process.argv[1];
  if (entry && /hunk[^/]*\.(c?js|mjs)$/.test(entry)) {
    return { command: process.execPath, args: [entry] };
  }
  return { command: "hunk", args: [] };
}

/**
 * The arguments this process's `hunk diff` was started with, or null when it
 * was not started as `hunk diff`.
 */
function ownDiffArgs(): string[] | null {
  const at = process.argv.indexOf("diff", 1);
  return at < 0 ? null : process.argv.slice(at + 1);
}

/**
 * Reload the live review without the user pressing `r`, so a changed filter or
 * index shows.
 *
 * Everything here is async on purpose: the reload is an RPC the daemon turns
 * around and delivers back to this same process, so blocking on it while
 * handling a keypress would deadlock the UI.
 *
 * The RPC takes a diff spec rather than "whatever this session already had",
 * so it replays this process's own diff args: base ref and `--watch` included,
 * since a reload replaces the session's options. `hunk diff --staged` is
 * refused: it would grow the very files `O` just staged.
 */
function reloadReview(
  repoRoot: string,
  onError: (message: string) => void,
): void {
  const { command, args } = hunkCli();
  execFile(
    command,
    [...args, "session", "list", "--json"],
    { encoding: "utf8" },
    (error, stdout) => {
      if (error) {
        onError(`could not reach the hunk session daemon — press r to reload`);
        return;
      }
      let sessions: SessionInfo[] = [];
      try {
        sessions = JSON.parse(stdout).sessions ?? [];
      } catch {
        sessions = [];
      }
      // Prefer pid, since `--repo` is ambiguous the moment two panes review the
      // same checkout. hunk's launcher re-execs a native binary, so the pid the
      // daemon registered is not guaranteed to be ours; fall back to the repo
      // when it identifies exactly one session.
      const inRepo = sessions.filter(
        (session) => session?.repoRoot === repoRoot,
      );
      const own =
        sessions.find((session) => session?.pid === process.pid) ??
        (inRepo.length === 1 ? inRepo[0] : undefined);
      // No id is the same dead end as no session: there is nothing to reload.
      if (!own?.sessionId) {
        onError(
          inRepo.length > 1
            ? "several hunk sessions share this repo — press r to reload"
            : "could not identify this hunk session — press r to reload",
        );
        return;
      }
      // A piped patch (the lazygit pager path) has no source to re-read at
      // all, so it cannot refresh itself even on `r`.
      const diffArgs = ownDiffArgs();
      if (own.inputKind === "patch" || !diffArgs) {
        onError(
          "a piped patch review cannot refresh — reopen to see the result",
        );
        return;
      }
      if (diffArgs.includes("--staged") || diffArgs.includes("--cached")) {
        onError("a staged review cannot refresh here — press r to reload");
        return;
      }
      const child = spawn(
        command,
        [
          ...args,
          "session",
          "reload",
          own.sessionId,
          "--",
          "diff",
          ...diffArgs,
        ],
        { detached: true, stdio: "ignore" },
      );
      child.on("error", () =>
        onError("reload failed to launch — press r to reload"),
      );
      child.unref();
    },
  );
}

/**
 * Why a git command failed, in one line the notice bar can hold: its stderr
 * names the pathspec, while the Error message is the whole command line.
 */
function gitFailure(error: unknown): string {
  const stderr = String((error as { stderr?: unknown }).stderr ?? "")
    .split("\n")
    .filter((line) => line.startsWith("fatal:") || line.startsWith("error:"))
    .join(" ");
  return stderr || (error instanceof Error ? error.message : String(error));
}

/** One file of the loaded review, as navigation and staging need it. */
interface ReviewFile {
  id: string;
  path: string;
  hash: string;
}

/**
 * The loaded changeset, per repo.
 *
 * `given` is every path the review was handed, before viewed files are dropped:
 * marks outlive a changeset — a file can be staged, discarded, or deleted
 * elsewhere and its mark stays behind — and `git add` is atomic over its
 * pathspec, so one such path makes the whole stage fail. Staging is restricted
 * to this set.
 *
 * `visible` is what the review ended up showing, in review order, and is what
 * `o` walks to find the next unviewed file.
 */
interface LoadedReview {
  given: Set<string>;
  visible: ReviewFile[];
}
const loadedReviews = new Map<string, LoadedReview>();

/** A mark is only live while the file still hashes to what it did when marked. */
const patchHash = (file: DiffFile) => sha(file.patch, 16);
const isViewed = (state: State, file: DiffFile) =>
  state.viewed[file.path] === patchHash(file);

/**
 * Paths `o` collapsed since the last load. A mark read from disk opens raw, so
 * only a mark in this set is one the screen shows.
 */
const collapsedPaths = new Set<string>();

/**
 * Where to land after marking a file viewed: the next file in review order that
 * is not shown collapsed, wrapping once so a sweep ends on the work that is left.
 * Null when the review is exhausted, or when it is not the one we recorded.
 */
function nextUnviewed(state: State, fromPath: string): ReviewFile | null {
  const files = loadedReviews.get(state.repoRoot)?.visible ?? [];
  const from = files.findIndex((file) => file.path === fromPath);
  if (from < 0) return null;
  for (let step = 1; step < files.length; step++) {
    const candidate = files[(from + step) % files.length];
    const marked = state.viewed[candidate.path] === candidate.hash;
    if (!marked || !collapsedPaths.has(candidate.path)) return candidate;
  }
  return null;
}

/** Paths `o` marked in this process, per repo, newest last: what `p` walks back. */
const markHistory = new Map<string, string[]>();

/**
 * Where `p` lands: the newest history entry that still holds a live mark on a
 * visible file, else the nearest viewed file before `fromPath` in review order,
 * wrapping once. Consumes the history it skips past.
 */
function popLastMarked(
  state: State,
  fromPath: string | undefined,
): ReviewFile | null {
  const files = loadedReviews.get(state.repoRoot)?.visible ?? [];
  const isMarked = (file: ReviewFile) => state.viewed[file.path] === file.hash;
  const history = markHistory.get(state.repoRoot) ?? [];
  for (let path = history.pop(); path !== undefined; path = history.pop()) {
    const file = files.find((candidate) => candidate.path === path);
    if (file && isMarked(file)) return file;
  }
  const from = files.findIndex((file) => file.path === fromPath);
  if (from < 0) return null;
  for (let step = 1; step < files.length; step++) {
    const candidate = files[(from - step + files.length) % files.length];
    if (isMarked(candidate)) return candidate;
  }
  return null;
}

/**
 * Jump only once a just-selected collapse has landed. `select` prepares its
 * layout asynchronously while `selectFile` scrolls to an offset read from the
 * layout on screen and stops correcting once that scroll settles, so jumping in
 * the same tick aims at the file's full height and the one-row layout then
 * shifts the stream up under a viewport nothing re-reveals. Fixed delay: the
 * host resolves no layout callback. `navigation` is live, not a snapshot.
 */
const COLLAPSE_SETTLE_MS = 50;
/** Host command: give the selected file's view to every file it matches. */
const APPLY_VIEW_TO_ALL = "hunk.view.applyFilePresentationToAllMatching";
let pendingJump: ReturnType<typeof setTimeout> | null = null;
function jumpAfterCollapse(ctx: Navigator, fileId: string): void {
  if (pendingJump) clearTimeout(pendingJump);
  pendingJump = setTimeout(() => {
    pendingJump = null;
    ctx.navigation.selectFile(fileId);
  }, COLLAPSE_SETTLE_MS);
}

/**
 * Where to land once a requested reload lands. A reload rebuilds the review
 * from scratch and selection falls back to the first file, so record the way
 * back before asking for one — in order of preference, since the reason for
 * the reload is usually that some of these paths no longer exist.
 */
let landingPaths: string[] = [];
function landAfterReload(state: State, fromPath: string, keep: boolean): void {
  const files = loadedReviews.get(state.repoRoot)?.visible ?? [];
  const from = files.findIndex((file) => file.path === fromPath);
  landingPaths = keep ? [fromPath] : [];
  if (from >= 0) {
    landingPaths.push(...files.slice(from + 1).map((file) => file.path));
  }
}

export default function claudeReview(hunk: HunkApi): void {
  /** Resolve repo + state, or explain why the command cannot run. */
  function withState(ctx: Ctx): State | null {
    const root = rememberRepo(ctx);
    if (!root) {
      ctx.notify("claude-review: not inside a git repository", "error");
      return null;
    }
    return readState(root);
  }

  // ── Collapsed presentation ────────────────────────────────────────────────
  // Registered for viewed files only, so it also serves as the indicator: a
  // file offering this presentation under View → File presentation is viewed.
  hunk.registerFileView({
    id: VIEW_ID,
    title: "Viewed (collapsed)",
    matches(file) {
      if (!activeRepoRoot) return false;
      return isViewed(readState(activeRepoRoot), file);
    },
    layout(input) {
      const { additions, deletions } = input.file.stats;
      const hunks = input.file.hunks ?? [];
      const row = {
        id: "claude-review-collapsed",
        spans: [
          { text: "✓ viewed", tone: "accent" as Tone, attributes: ["bold"] },
          { text: "  ", tone: "muted" as Tone },
          { text: `+${additions}`, tone: "added" as Tone },
          { text: " ", tone: "muted" as Tone },
          { text: `-${deletions}`, tone: "removed" as Tone },
          {
            text: `  ${hunks.length} hunk${hunks.length === 1 ? "" : "s"} collapsed · v to reopen`,
            tone: "muted" as Tone,
          },
        ],
      };
      return {
        rows: [row],
        // Every hunk maps onto the one row: hunk navigation still lands on the
        // file, and the validator requires one bound per hunk.
        hunkRows: hunks.map(() => ({ startRow: 0, endRow: 0 })),
      };
    },
  });

  hunk.registerCommand(
    {
      id: "toggleViewed",
      title: "Toggle viewed on the selected file",
      key: ["o", "-"],
    },
    (ctx) => {
      const file = ctx.selection.file;
      if (!file) {
        ctx.notify("claude-review: no file selected", "warning");
        return;
      }
      const state = withState(ctx);
      if (!state) return;

      // Toggle what the screen shows, not what the disk holds: a mark from an
      // earlier load opens raw, and `p` leaves the view selected on raw.
      const viewSelected = ctx.fileViews.isActive(VIEW_ID);
      if (viewSelected && isViewed(state, file)) {
        delete state.viewed[file.path];
        writeState(state);
        collapsedPaths.delete(file.path);
        // Restore raw diff before the view stops matching the file.
        ctx.fileViews.select(null);
        ctx.notify(`reopened ${file.path}`);
        return;
      }

      state.viewed[file.path] = patchHash(file);
      writeState(state);
      collapsedPaths.add(file.path);
      const history = markHistory.get(state.repoRoot) ?? [];
      history.push(file.path);
      markHistory.set(state.repoRoot, history);
      // The mark is on disk first, so `matches` is already true here. Collapse
      // before navigating: it acts on whichever file is selected right now. A
      // view still selected from `p` makes `select` a no-op, so re-lay it out.
      if (viewSelected) {
        ctx.fileViews.refresh(VIEW_ID, { fileId: file.id });
      } else {
        ctx.fileViews.select(VIEW_ID);
      }
      const count = Object.keys(state.viewed).length;
      const next = nextUnviewed(state, file.path);
      if (next) jumpAfterCollapse(ctx, next.id);
      ctx.notify(
        next
          ? `viewed ${file.path} · ${count} marked`
          : `viewed ${file.path} · ${count} marked · nothing left unviewed`,
      );
    },
  );

  hunk.registerCommand(
    {
      id: "undoViewed",
      title: "Reopen the last file marked viewed and jump back to it",
      key: "p",
    },
    (ctx) => {
      const state = withState(ctx);
      if (!state) return;
      const file = popLastMarked(state, ctx.selection.file?.path);
      if (!file) {
        ctx.notify("claude-review: no viewed file to reopen", "warning");
        return;
      }
      delete state.viewed[file.path];
      writeState(state);
      // The target is rarely the selected file, which is all `select(null)`
      // reaches. Jumping through the settle also cancels a jump `o` left pending.
      ctx.fileViews.refresh(VIEW_ID, { fileId: file.id });
      jumpAfterCollapse(ctx, file.id);
      ctx.notify(
        `reopened ${file.path} · ${Object.keys(state.viewed).length} marked`,
      );
    },
  );

  hunk.registerCommand(
    {
      id: "toggleHideViewed",
      title: "Drop viewed files from the review entirely",
      key: "V",
    },
    (ctx) => {
      const state = withState(ctx);
      if (!state) return;
      state.hideViewed = !state.hideViewed;
      writeState(state);
      const count = Object.keys(state.viewed).length;
      ctx.notify(
        state.hideViewed
          ? `dropping ${count} viewed file(s) from the review`
          : "viewed files will stay in the review, collapsed",
      );
      if (ctx.selection.file) {
        landAfterReload(state, ctx.selection.file.path, true);
      }
      // The filter itself only runs at changeset load, so ask for one.
      reloadReview(state.repoRoot, (message) =>
        ctx.notify(`claude-review: ${message}`, "warning"),
      );
    },
  );

  /** Drop viewed files from the review, as `V` does, but never bring them back. */
  function hideViewed(ctx: CommandCtx, state: State): void {
    state.hideViewed = true;
    writeState(state);
    ctx.notify(
      `dropping ${Object.keys(state.viewed).length} viewed file(s) from the review`,
    );
    if (ctx.selection.file) {
      landAfterReload(state, ctx.selection.file.path, true);
    }
    reloadReview(state.repoRoot, (message) =>
      ctx.notify(`claude-review: ${message}`, "warning"),
    );
  }

  hunk.registerCommand(
    {
      id: "stageViewed",
      title: "Stage every viewed file (drop them outside the working tree)",
      key: "O",
    },
    async (ctx) => {
      const state = withState(ctx);
      if (!state) return;
      const marked = Object.keys(state.viewed).sort();
      if (marked.length === 0) {
        ctx.notify("claude-review: nothing marked viewed", "warning");
        return;
      }
      // `git add` leaves a committed file in a review against a merge base.
      if (!reviewsWorkingTree) {
        hideViewed(ctx, state);
        return;
      }

      // Stage what this review shows, not every mark on file. A review can also
      // be narrower than the whole working tree (a path-filtered diff), so the
      // difference is skipped rather than pruned — those marks are still good.
      const inReview = loadedReviews.get(state.repoRoot)?.given;
      const paths = inReview
        ? marked.filter((path) => inReview.has(path))
        : marked;
      const skipped = marked.length - paths.length;
      const tail = skipped > 0 ? ` · ${skipped} not in this review` : "";
      if (paths.length === 0) {
        ctx.notify(
          `claude-review: no viewed file is in this review — ${skipped} stale mark(s), U to clear`,
          "warning",
        );
        return;
      }

      const ok = await ctx.dialogs.confirm({
        title: `git add ${paths.length} viewed file${paths.length === 1 ? "" : "s"}?${tail}`,
        body:
          paths.slice(0, 10).join("\n") +
          (paths.length > 10 ? `\n… and ${paths.length - 10} more` : ""),
      });
      if (!ok) return;

      try {
        execFileSync("git", ["-C", state.repoRoot, "add", "--", ...paths], {
          stdio: ["ignore", "ignore", "pipe"],
        });
      } catch (error) {
        ctx.notify(
          `claude-review: git add failed — ${gitFailure(error)}`,
          "error",
        );
        return;
      }

      // Staged files leave the working-tree diff, so their marks have nothing
      // left to describe. Marks outside this review keep theirs.
      for (const path of paths) delete state.viewed[path];
      writeState(state);
      // Not just the selected file: the reload below drops all of them, but a
      // review that cannot reload would otherwise keep them collapsed unmarked.
      ctx.fileViews.refresh(VIEW_ID);
      ctx.notify(`staged ${paths.length} file(s)${tail}`);
      if (ctx.selection.file) {
        landAfterReload(state, ctx.selection.file.path, true);
      }
      reloadReview(state.repoRoot, (message) =>
        ctx.notify(`claude-review: ${message}`, "warning"),
      );
    },
  );

  hunk.registerCommand(
    {
      id: "discardFile",
      title: "Discard the selected file's working-tree changes",
      key: "X",
    },
    async (ctx) => {
      const file = ctx.selection.file;
      if (!file) {
        ctx.notify("claude-review: no file selected", "warning");
        return;
      }
      const state = withState(ctx);
      if (!state) return;

      const { additions, deletions } = file.stats;
      const ok = await ctx.dialogs.confirm({
        title: file.isUntracked
          ? `Delete untracked file ${file.path}?`
          : `Discard working-tree changes to ${file.path}?`,
        body: file.isUntracked
          ? `${additions} line(s) are lost permanently — git holds no copy of this file to restore.`
          : `+${additions} -${deletions} are lost permanently. Anything already staged is kept.`,
      });
      if (!ok) return;

      try {
        if (file.isUntracked) {
          rmSync(join(state.repoRoot, file.path), { force: true });
        } else {
          execFileSync(
            "git",
            ["-C", state.repoRoot, "checkout", "--", file.path],
            { stdio: ["ignore", "ignore", "pipe"] },
          );
        }
      } catch (error) {
        ctx.notify(
          `claude-review: discarding ${file.path} failed — ${gitFailure(error)}`,
          "error",
        );
        return;
      }

      delete state.viewed[file.path];
      writeState(state);
      ctx.notify(
        file.isUntracked ? `deleted ${file.path}` : `discarded ${file.path}`,
      );
      landAfterReload(state, file.path, false);
      reloadReview(state.repoRoot, (message) =>
        ctx.notify(`claude-review: ${message}`, "warning"),
      );
    },
  );

  hunk.registerCommand(
    { id: "clearViewed", title: "Clear every viewed mark", key: "U" },
    async (ctx) => {
      const state = withState(ctx);
      if (!state) return;
      const count = Object.keys(state.viewed).length;
      if (count === 0) {
        ctx.notify("claude-review: nothing marked viewed", "warning");
        return;
      }
      const ok = await ctx.dialogs.confirm({
        title: `Clear ${count} viewed mark${count === 1 ? "" : "s"}?`,
      });
      if (!ok) return;
      state.viewed = {};
      writeState(state);
      // `select` reaches only the selected file, and every other file already
      // collapsed keeps its prepared rows — the matcher does not re-run on its
      // own when the state behind it moves.
      ctx.fileViews.refresh(VIEW_ID);
      ctx.notify(`cleared ${count} mark(s)`);
    },
  );

  hunk.registerCommand(
    { id: "markAllViewed", title: "Mark every file viewed", key: "A" },
    async (ctx) => {
      const state = withState(ctx);
      if (!state) return;
      const files = loadedReviews.get(state.repoRoot)?.visible ?? [];
      const unmarked = files.filter(
        (file) => state.viewed[file.path] !== file.hash,
      );
      // `p` unmarks a file but leaves its path in `collapsedPaths`, so a file
      // counts as done only when it is both marked and collapsed.
      const raw = files.filter(
        (file) =>
          state.viewed[file.path] !== file.hash ||
          !collapsedPaths.has(file.path),
      );
      if (raw.length === 0) {
        ctx.notify("claude-review: every file is already viewed", "warning");
        return;
      }
      const ok = await ctx.dialogs.confirm({
        title: `Mark ${raw.length} file${raw.length === 1 ? "" : "s"} viewed?`,
      });
      if (!ok) return;
      const history = markHistory.get(state.repoRoot) ?? [];
      for (const file of unmarked) {
        state.viewed[file.path] = file.hash;
        history.push(file.path);
      }
      markHistory.set(state.repoRoot, history);
      writeState(state);

      const selected = ctx.selection.file;
      if (!selected) {
        ctx.notify(
          `marked ${unmarked.length} file(s) · select one and press A to collapse`,
          "warning",
        );
        return;
      }
      // The extension API collapses only the selected file. The host's own
      // apply-to-all command spreads that view to every file it matches, and it
      // is enabled only once a selection change lands with the marks on disk:
      // drop the view first so an already collapsed file still counts as one.
      ctx.fileViews.select(null);
      ctx.fileViews.select(VIEW_ID);
      // Every file `p` reopened still presents the view with raw rows prepared.
      ctx.fileViews.refresh(VIEW_ID);
      const others = raw.filter(
        (file) => file.path !== selected.path && !collapsedPaths.has(file.path),
      );
      collapsedPaths.add(selected.path);
      if (others.length === 0) {
        ctx.notify(`viewed all ${files.length} file(s)`);
        return;
      }
      setTimeout(() => {
        const spread = ctx.commands.execute(APPLY_VIEW_TO_ALL);
        if (!spread) {
          ctx.notify(
            `marked ${unmarked.length} file(s) · only ${selected.path} collapsed`,
            "warning",
          );
          return;
        }
        for (const file of files) {
          collapsedPaths.add(file.path);
        }
        ctx.notify(`viewed all ${files.length} file(s)`);
      }, COLLAPSE_SETTLE_MS);
    },
  );

  // ── Handoff out of the review popup and pane ──────────────────────────────
  // herdr popups are session-modal, so review -> git costs a quit plus a prefix
  // key. `hunk-review-popup` and `hunk-review-pane` run hunk and then whatever
  // tool this writes into HUNK_REVIEW_HANDOFF, keeping both inside the one
  // popup or pane. SIGTERM is the same shutdown path as `q` — hunk installs it
  // alongside SIGINT — so the terminal is restored exactly as on a normal quit
  // before the wrapper takes over.
  const registerHandoff = (
    command: { id: string; title: string; key: string },
    target: "lazygit" | "nvim",
  ): void => {
    hunk.registerCommand(command, (ctx) => {
      const handoff = process.env.HUNK_REVIEW_HANDOFF;
      if (!handoff) {
        ctx.notify(
          "claude-review: no handoff target — $HUNK_REVIEW_HANDOFF is unset (hunk-review-pane outside herdr, or hunk not started by a wrapper)",
          "warning",
        );
        return;
      }
      try {
        writeFileSync(handoff, `${target}\n`);
      } catch (error) {
        const detail = error instanceof Error ? error.message : String(error);
        ctx.notify(`claude-review: handoff failed — ${detail}`, "error");
        return;
      }
      process.kill(process.pid, "SIGTERM");
    });
  };
  registerHandoff(
    { id: "handoffToLazygit", title: "Quit and open lazygit here", key: "C" },
    "lazygit",
  );
  registerHandoff(
    { id: "handoffToNvim", title: "Quit and open nvim here", key: "E" },
    "nvim",
  );

  // hunk-review-pane cannot signal the real hunk process (shim and node wrappers
  // sit between), so the process records its own pid for nvim-jump's handoff.
  const pidFile = process.env.HUNK_REVIEW_PIDFILE;
  if (pidFile) {
    try {
      writeFileSync(pidFile, `${process.pid}\n`);
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error);
      console.error(`claude-review: could not record pid — ${detail}`);
    }
  }

  hunk.transformChangeset((changeset, ctx) => {
    const root = rememberRepo(ctx);
    if (!root) return changeset;
    reviewsWorkingTree = isWorkingTreeTitle(changeset.title);
    const state = readState(root, true);
    const given = new Set(changeset.files.map((file) => file.path));

    /** Record what the review will show, in order, and hand it back. */
    const show = (files: DiffFile[]): Changeset => {
      loadedReviews.set(root, {
        given,
        // Grouped like the feed, whichever extension transforms first.
        visible: groupedOrder(files).map((file) => ({
          id: file.id,
          path: file.path,
          hash: patchHash(file),
        })),
      });
      return files === changeset.files ? changeset : { ...changeset, files };
    };

    // Drop marks whose file is present but no longer hashes the same — the file
    // changed under the mark, so it needs reviewing again.
    let pruned = false;
    for (const file of changeset.files) {
      if (
        state.viewed[file.path] &&
        state.viewed[file.path] !== patchHash(file)
      ) {
        delete state.viewed[file.path];
        pruned = true;
      }
    }
    if (pruned) writeState(state);

    const marked = changeset.files.filter((file) => isViewed(state, file));
    if (marked.length === 0) return show(changeset.files);

    if (!state.hideViewed) {
      ctx.notify(
        `claude-review: ${marked.length} viewed file(s) — select one and press v to reopen`,
      );
      return show(changeset.files);
    }

    const visible = changeset.files.filter((file) => !isViewed(state, file));
    if (visible.length === 0) {
      // Hiding everything leaves nothing to review and no way back from inside
      // the stream; show the changeset and let the user stage or clear.
      ctx.notify(
        reviewsWorkingTree
          ? "claude-review: every file is viewed — O to stage, U to clear"
          : "claude-review: every file is viewed — U to clear",
      );
      return show(changeset.files);
    }
    ctx.notify(`claude-review: ${marked.length} viewed file(s) dropped`);
    return show(visible);
  });

  // ── Inline notes → /cc queue ──────────────────────────────────────────────
  // Hunk's own notes (`c`) are the comment surface; this only mirrors them into
  // a queue the /cc skill lists and resolves. We own the file, so /cc gets a
  // real resolve rather than a consumed-ids sidecar.
  function readComments(repoRoot: string): CommentEntry[] {
    try {
      return readFileSync(commentsPath(repoRoot), "utf8")
        .split("\n")
        .filter((line) => line.trim().length > 0)
        .map((line) => JSON.parse(line));
    } catch {
      return [];
    }
  }

  function writeComments(repoRoot: string, entries: CommentEntry[]): void {
    mkdirSync(STATE_DIR, { recursive: true });
    writeFileSync(
      commentsPath(repoRoot),
      entries.map((entry) => JSON.stringify(entry)).join("\n") +
        (entries.length > 0 ? "\n" : ""),
    );
  }

  function recordNote(note: ReviewNote, ctx: Ctx): void {
    if (!note || note.draft) return;
    const root = rememberRepo(ctx);
    if (!root) return;
    const entries = readComments(root);
    const entry = {
      id: note.id,
      path: note.filePath,
      line: note.line,
      side: note.side,
      hunk_index: note.hunkIndex,
      body: note.body,
      timestamp: new Date().toISOString(),
    };
    const existing = entries.findIndex((e) => e.id === note.id);
    if (existing >= 0) entries[existing] = { ...entries[existing], ...entry };
    else entries.push(entry);
    try {
      writeComments(root, entries);
    } catch (error) {
      hunk.log(`failed to record note ${note.id}: ${String(error)}`);
    }
  }

  hunk.on("startup", (_payload, ctx) => rememberRepo(ctx));
  hunk.on("note_created", ({ note }, ctx) => recordNote(note, ctx));
  hunk.on("note_edited", ({ note }, ctx) => recordNote(note, ctx));
  hunk.on("session_reload", ({ changeset }, ctx) => {
    // A load opens every file raw.
    collapsedPaths.clear();
    const paths = landingPaths;
    landingPaths = [];
    for (const path of paths) {
      const file = changeset.files.find((candidate) => candidate.path === path);
      if (file) {
        jumpAfterCollapse(ctx, file.id);
        return;
      }
    }
  });
}
