/**
 * claude-review — GitHub-style "viewed" marks for hunk, plus the bridge into the
 * /cc skill.
 *
 * `h` (or `-`) marks the selected file viewed, collapses it in place to a single
 * summary row, and moves to the next unviewed file; `h` again reopens it (hunk owns `v`,
 * visual selection). `V` also drops
 * viewed files from the review entirely, `H` stages them (in a review that is not
 * the plain working tree, where staging cannot drop a committed file, `H` drops
 * them like `V`), `U` clears the marks,
 * `A` marks and collapses every file behind a confirm,
 * `X` discards the selected file's working-tree changes behind a confirm.
 * `C` quits into lazygit in the same herdr popup or review pane. Inline review notes (built-in
 * `c`) are mirrored to a JSONL the /cc skill reads and resolves; `S` sends `/cc`
 * to the workspace's Claude pane and quits (in hunk-review-pane it keeps hunk open).
 * Design notes: .claude/rules/hunk.md.
 */

import { execFileSync } from "node:child_process";
import { rmSync } from "node:fs";
import { join } from "node:path";

import { groupedOrder } from "./lib/file-groups.ts";
import {
  handoff,
  ownDiffArgs,
  quitWithNotesSent,
  recordPid,
  sendNotesToClaude,
} from "./lib/review-host.ts";
import { countNotes, mirrorNote, readState, sha, writeState } from "./lib/review-state.ts";
import type { ReviewNote, State } from "./lib/review-state.ts";

// The extension has no node_modules to resolve `hunkdiff/extension` from.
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
    /** Re-run `matches` and `layout` for every file presenting this view. */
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

const VIEW_ID = "collapsed";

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

/** The repo under review, from the first context with a cwd: `matches` gets only the file. */
let activeRepoRoot: string | null = null;
function rememberRepo(ctx: Ctx): string | null {
  const root = repoRootFor(ctx.cwd);
  if (root) activeRepoRoot = root;
  return root;
}

/** Set at load: a branch review hashes files differently, so it keeps its own state file. */
let reviewsWorkingTree = true;
const isWorkingTreeTitle = (title: string) => title.endsWith("working tree");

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
 * The loaded changeset, per repo: `given` is every path before viewed files are
 * dropped (staging stays inside it), `visible` the shown files in review order.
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
 * Paths `h` collapsed since the last load. A mark read from disk opens raw, so
 * only a mark in this set is one the screen shows.
 */
const collapsedSinceLoad = new Set<string>();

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
    if (!marked || !collapsedSinceLoad.has(candidate.path)) return candidate;
  }
  return null;
}

/** Paths `h` marked in this process, per repo, newest last: what `p` walks back. */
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

/** Jump only once a just-selected collapse has laid out; the host gives no callback. */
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

/** Paths to land on after a reload, which resets selection, in order of preference. */
let landingPaths: string[] = [];

/** Reload the review, landing on `fromPath` (`keep`) or else the next survivor. */
function reloadLanding(
  ctx: CommandCtx,
  state: State,
  fromPath: string | undefined,
  keep: boolean,
): void {
  const files = loadedReviews.get(state.repoRoot)?.visible ?? [];
  const from = files.findIndex((file) => file.path === fromPath);
  if (fromPath !== undefined) {
    landingPaths = keep ? [fromPath] : [];
    if (from >= 0) {
      landingPaths.push(...files.slice(from + 1).map((file) => file.path));
    }
  }
  if (!ctx.commands.execute("hunk.app.refresh")) {
    ctx.notify("claude-review: this review cannot refresh here — reopen it to see the result", "warning");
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
    return readState(root, reviewsWorkingTree);
  }

  // ── Collapsed presentation ────────────────────────────────────────────────
  // Registered for viewed files only, so it also serves as the indicator: a
  // file offering this presentation under View → File presentation is viewed.
  hunk.registerFileView({
    id: VIEW_ID,
    title: "Viewed (collapsed)",
    matches(file) {
      if (!activeRepoRoot) return false;
      return isViewed(readState(activeRepoRoot, reviewsWorkingTree), file);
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
            text: `  ${hunks.length} hunk${hunks.length === 1 ? "" : "s"} collapsed · mark again to reopen`,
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
      key: ["h", "-"],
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
        writeState(state, reviewsWorkingTree);
        collapsedSinceLoad.delete(file.path);
        // Restore raw diff before the view stops matching the file.
        ctx.fileViews.select(null);
        ctx.notify(`reopened ${file.path}`);
        return;
      }

      state.viewed[file.path] = patchHash(file);
      writeState(state, reviewsWorkingTree);
      collapsedSinceLoad.add(file.path);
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
      writeState(state, reviewsWorkingTree);
      // The target is rarely the selected file, which is all `select(null)`
      // reaches. Jumping through the settle also cancels a jump `h` left pending.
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
      setHideViewed(ctx, state, !state.hideViewed);
    },
  );

  /** Turn dropping viewed files on or off, then reload the review to apply it. */
  function setHideViewed(ctx: CommandCtx, state: State, on: boolean): void {
    state.hideViewed = on;
    writeState(state, reviewsWorkingTree);
    const count = Object.keys(state.viewed).length;
    ctx.notify(
      on
        ? `dropping ${count} viewed file(s) from the review`
        : "viewed files will stay in the review, collapsed",
    );
    reloadLanding(ctx, state, ctx.selection.file?.path, true);
  }

  hunk.registerCommand(
    {
      id: "stageViewed",
      title: "Stage every viewed file (drop them outside the working tree)",
      key: "H",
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
        setHideViewed(ctx, state, true);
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
      writeState(state, reviewsWorkingTree);
      // Not just the selected file: the reload below drops all of them, but a
      // review that cannot reload would otherwise keep them collapsed unmarked.
      ctx.fileViews.refresh(VIEW_ID);
      ctx.notify(`staged ${paths.length} file(s)${tail}`);
      reloadLanding(ctx, state, ctx.selection.file?.path, true);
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

      if (!reviewsWorkingTree && !file.isUntracked) {
        let hasWorkingTreeChanges = false;
        try {
          execFileSync(
            "git",
            ["-C", state.repoRoot, "diff", "--quiet", "--", file.path],
            { stdio: ["ignore", "ignore", "pipe"] },
          );
        } catch (error) {
          const exitStatus = (error as { status?: number }).status;
          if (exitStatus !== 1) {
            ctx.notify(
              `claude-review: checking ${file.path} failed — ${gitFailure(error)}`,
              "error",
            );
            return;
          }
          hasWorkingTreeChanges = true;
        }
        if (!hasWorkingTreeChanges) {
          ctx.notify(
            `claude-review: no working-tree changes in ${file.path}`,
            "warning",
          );
          return;
        }
      }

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
      writeState(state, reviewsWorkingTree);
      ctx.notify(
        file.isUntracked ? `deleted ${file.path}` : `discarded ${file.path}`,
      );
      reloadLanding(ctx, state, file.path, false);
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
      writeState(state, reviewsWorkingTree);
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
      // `p` unmarks a file but leaves its path in `collapsedSinceLoad`, so a file
      // counts as done only when it is both marked and collapsed.
      const raw = files.filter(
        (file) =>
          state.viewed[file.path] !== file.hash ||
          !collapsedSinceLoad.has(file.path),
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
      writeState(state, reviewsWorkingTree);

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
        (file) => file.path !== selected.path && !collapsedSinceLoad.has(file.path),
      );
      collapsedSinceLoad.add(selected.path);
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
          collapsedSinceLoad.add(file.path);
        }
        ctx.notify(`viewed all ${files.length} file(s)`);
      }, COLLAPSE_SETTLE_MS);
    },
  );

  hunk.registerCommand(
    { id: "handoffToLazygit", title: "Quit and open lazygit here", key: "C" },
    (ctx) => handoff("lazygit", (message, type) => ctx.notify(message, type)),
  );

  hunk.registerCommand(
    { id: "sendNotesToClaude", title: "Send the notes to Claude (/cc); quits hunk in the popup", key: "S" },
    (ctx) => {
      const root = rememberRepo(ctx);
      if (!root) {
        ctx.notify("claude-review: not inside a git repository", "error");
        return;
      }
      let noteCount: number;
      try {
        noteCount = countNotes(root);
      } catch (error) {
        ctx.notify(`claude-review: reading the notes failed — ${String(error)}`, "error");
        return;
      }
      if (noteCount === 0) {
        ctx.notify("claude-review: no notes to send — c adds one", "warning");
        return;
      }
      const notify = (message: string, type: NotifyType) => ctx.notify(message, type);
      if (!sendNotesToClaude(root, notify)) return;
      // The review pane is a long-lived view beside Claude; the popup is a one-shot.
      if (process.env.HUNK_REVIEW_PANE) {
        ctx.notify("sent /cc to Claude");
        return;
      }
      quitWithNotesSent(notify);
    },
  );

  recordPid();

  hunk.transformChangeset((changeset, ctx) => {
    const root = rememberRepo(ctx);
    if (!root) return changeset;
    reviewsWorkingTree = isWorkingTreeTitle(changeset.title);
    const state = readState(root, reviewsWorkingTree, true);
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

    // Drop marks on files that changed since. Only a `hunk diff` load prunes:
    // lazygit's pager and `hunk show` patches hash differently.
    const ownsMarks = ownDiffArgs() !== null;
    let pruned = false;
    for (const file of ownsMarks ? changeset.files : []) {
      if (
        state.viewed[file.path] &&
        state.viewed[file.path] !== patchHash(file)
      ) {
        delete state.viewed[file.path];
        pruned = true;
      }
    }
    if (pruned) writeState(state, reviewsWorkingTree);

    const marked = changeset.files.filter((file) => isViewed(state, file));
    if (marked.length === 0) return show(changeset.files);

    if (!state.hideViewed) {
      ctx.notify(
        `claude-review: ${marked.length} viewed file(s) — select one and mark it again to reopen`,
      );
      return show(changeset.files);
    }

    const visible = changeset.files.filter((file) => !isViewed(state, file));
    if (visible.length === 0) {
      // Hiding everything leaves nothing to review and no way back from inside
      // the stream; show the changeset and let the user stage or clear.
      ctx.notify(
        reviewsWorkingTree
          ? "claude-review: every file is viewed — stage them, or U to clear"
          : "claude-review: every file is viewed — U to clear",
      );
      return show(changeset.files);
    }
    ctx.notify(`claude-review: ${marked.length} viewed file(s) dropped`);
    return show(visible);
  });

  function recordNote(note: ReviewNote, ctx: Ctx): void {
    if (!note || note.draft) return;
    const root = rememberRepo(ctx);
    if (!root) return;
    try {
      mirrorNote(root, note);
    } catch (error) {
      hunk.log(`failed to record note ${note.id}: ${String(error)}`);
      ctx.notify(`claude-review: the note was not saved for /cc — ${String(error)}`, "error");
    }
  }

  hunk.on("startup", (_payload, ctx) => rememberRepo(ctx));
  hunk.on("note_created", ({ note }, ctx) => recordNote(note, ctx));
  hunk.on("note_edited", ({ note }, ctx) => recordNote(note, ctx));
  hunk.on("session_reload", ({ changeset }, ctx) => {
    // A load opens every file raw.
    collapsedSinceLoad.clear();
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
