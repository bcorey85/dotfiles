/**
 * walk — step through a review walk in its reading order, not in file order.
 *
 * `h` (or `o`) goes to the next stop and `H` (or `O`) to the previous one. A stop is a note that
 * an agent posted with `hunk-notes`, or a numbered `NOTE: Review <n>` comment in
 * the diff, which agent-toolkit releases up to v2.23.0 write. Stops are read
 * again on every press, so a reload keeps the place.
 */
import type {
  ExtensionCommandContext,
  ExtensionDiffFile,
  ExtensionReviewSnapshot,
  HunkExtensionAPI,
} from "hunkdiff/extension";

import { patchRows } from "./lib/patch-rows.ts";

interface Stop {
  /** The number the walk gave it; Infinity for a posted note whose text carries none. */
  number: number;
  fileId: string;
  path: string;
  side: "old" | "new";
  line: number;
  text: string;
}

const STATUS_ID = "stop";

// Written by agent-toolkit releases up to v2.23.0. The continuation lines have `|` in place of `-`.
const COMMENT_STOP = /^\s*(?:\/\/|#|--) NOTE: Review (\d+) - (.*)$/;
const NOTE_NUMBER = /^(?:(?:NOTE: )?Review (\d+)\b|(\d+)[.):] )/;

function commentStops(fileId: string, path: string, patch: string): Stop[] {
  const stops: Stop[] = [];
  for (const row of patchRows(patch)) {
    const match = row.sign === "+" ? COMMENT_STOP.exec(row.text) : null;
    if (!match) continue;
    stops.push({ number: Number(match[1]), fileId, path, side: "new", line: row.new, text: match[2] });
  }
  return stops;
}

function postedStops(review: ExtensionReviewSnapshot): Stop[] {
  const files = new Map(review.files.map((file) => [file.fileKey, file]));
  const stops: Stop[] = [];
  for (const note of review.notes) {
    const file = files.get(note.fileKey);
    const at = note.anchor.preferred;
    if (note.source === "user" || note.parentId || note.resolution === "orphaned" || !file || !at) continue;
    const match = NOTE_NUMBER.exec(note.summary);
    const number = match ? Number(match[1] ?? match[2]) : Infinity;
    stops.push({ number, fileId: file.runtimeId, path: file.path, side: at.side, line: at.line, text: note.summary });
  }
  return stops;
}

/** Numbered stops by number, then posted notes without one in the order they were posted. */
function walkStops(review: ExtensionReviewSnapshot, patches: ReadonlyMap<string, string>): Stop[] {
  const comments = review.files.flatMap((file) =>
    commentStops(file.runtimeId, file.path, patches.get(file.path) ?? ""),
  );
  const stops = [...comments, ...postedStops(review)];
  return stops.sort((a, b) => (a.number === b.number ? 0 : a.number - b.number));
}

const sameStop = (a: Stop, b: Stop) => a.path === b.path && a.text === b.text;

export default function walk(hunk: HunkExtensionAPI): void {
  let patches = new Map<string, string>();
  let current: Stop | null = null;

  function rememberPatches(files: readonly ExtensionDiffFile[]): void {
    patches = new Map(files.map((file) => [file.path, file.patch]));
  }

  function step(ctx: ExtensionCommandContext, by: 1 | -1): void {
    const review = ctx.review.snapshot();
    if (!review) return;
    const stops = walkStops(review, patches);
    if (stops.length === 0) {
      ctx.statusLine.clear(STATUS_ID);
      ctx.notify("walk: no review comments or agent notes in this diff", "info");
      return;
    }
    const last = current;
    const at = last ? stops.findIndex((stop) => sameStop(stop, last)) : -1;
    const wanted = at < 0 ? 0 : at + by;
    const next = Math.min(Math.max(wanted, 0), stops.length - 1);
    current = stops[next];
    ctx.navigation.revealLine(current.fileId, current.side, current.line);
    const end = next === wanted ? "" : ` (${by > 0 ? "last" : "first"})`;
    const text = `Stop ${next + 1} of ${stops.length}${end}: ${current.path}:${current.line}`;
    // The status row, not a toast: toasts queue, so quick presses would show an old stop.
    ctx.statusLine.set({ id: STATUS_ID, spans: [{ text }] });
  }

  hunk.on("changeset_loaded", ({ changeset }) => rememberPatches(changeset.files));
  hunk.on("session_reload", ({ changeset }, ctx) => {
    rememberPatches(changeset.files);
    ctx.statusLine.clear(STATUS_ID);
  });
  hunk.registerCommand({ id: "next", title: "Next walk stop", key: ["h", "o"] }, (ctx) => step(ctx, 1));
  hunk.registerCommand({ id: "previous", title: "Previous walk stop", key: ["H", "O"] }, (ctx) => step(ctx, -1));
}
