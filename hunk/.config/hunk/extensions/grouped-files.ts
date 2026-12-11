/**
 * grouped-files — reorders the review feed into review groups (GROUP_RULES.order)
 * (files cluster by directory inside a group) and shows the files sidebar under
 * the same headings, one directory row above its files.
 */

import { createElement, useEffect, useRef } from "react";

import {
  buildGroups,
  groupedOrder,
  type DirectoryRun,
  type Group,
} from "./lib/file-groups.ts";

// Declared locally rather than imported from `hunkdiff/extension`: this file is
// a single-file extension with no node_modules to resolve that package from.
interface PaneFile {
  id: string;
  path: string;
  previousPath?: string;
  changeType?: "change" | "rename-pure" | "rename-changed" | "new" | "deleted";
  isUntracked?: boolean;
  stats: { additions: number; deletions: number };
  statsTruncated?: boolean;
}

interface PaneTheme {
  panel: string;
  panelAlt: string;
  accent: string;
  text: string;
  muted: string;
  badgeAdded: string;
  badgeRemoved: string;
  fileNew: string;
  fileDeleted: string;
  fileRenamed: string;
  fileModified: string;
  fileUntracked: string;
}

interface PaneProps {
  files: readonly PaneFile[];
  selectedFileId: string | null;
  width: number;
  theme: PaneTheme;
  actions: { selectFile(fileId: string): void };
}

interface ScrollBoxHandle {
  scrollChildIntoView(id: string): void;
}

interface Changeset {
  files: { path: string }[];
}

interface HunkApi {
  transformChangeset<C extends Changeset>(fn: (changeset: C) => C): void;
  registerSidebarView(view: {
    id: string;
    title: string;
    placement: "left";
    defaultOpen: boolean;
    replacesDefault: boolean;
    component: (props: PaneProps) => unknown;
  }): void;
}

const VIEW_ID = "grouped-files";
const ROW_ID_PREFIX = "grouped-file-row:";
const FILE_INDENT = "  ";

/** Keeps the end of a path, where the file name is. */
function fitPath(path: string, width: number): string {
  if (width <= 0) return "";
  if (path.length <= width) return path;
  if (width === 1) return "…";
  return `…${path.slice(path.length - (width - 1))}`;
}

function stateIcon(
  file: PaneFile,
  theme: PaneTheme,
): { icon: string; color: string } {
  if (file.isUntracked) return { icon: "?", color: theme.fileUntracked };
  if (file.changeType === "new") return { icon: "A", color: theme.fileNew };
  if (file.changeType === "deleted")
    return { icon: "D", color: theme.fileDeleted };
  if (
    file.changeType === "rename-pure" ||
    file.changeType === "rename-changed"
  ) {
    return { icon: "R", color: theme.fileRenamed };
  }
  return { icon: "M", color: theme.fileModified };
}

function statTexts(
  file: PaneFile,
): { text: string; kind: "added" | "removed" }[] {
  const stats: { text: string; kind: "added" | "removed" }[] = [];
  if (file.stats.additions > 0) {
    const marker = file.statsTruncated ? "+" : "";
    stats.push({ text: `+${file.stats.additions}${marker}`, kind: "added" });
  }
  if (file.stats.deletions > 0) {
    stats.push({ text: `-${file.stats.deletions}`, kind: "removed" });
  }
  return stats;
}

function headingRow(group: Group<PaneFile>, props: PaneProps) {
  const label = `${group.name} (${group.files.length})`;
  const text = fitPath(label, Math.max(1, props.width - 2));
  return createElement(
    "box",
    {
      key: `heading:${group.name}`,
      style: {
        width: "100%",
        height: 1,
        paddingLeft: 1,
        backgroundColor: props.theme.panel,
      },
    },
    createElement("text", { fg: props.theme.muted }, text),
  );
}

function directoryRow(
  groupName: string,
  run: DirectoryRun<PaneFile>,
  props: PaneProps,
) {
  const label = run.directory === "" ? "./" : `${run.directory}/`;
  const text = fitPath(label, Math.max(1, props.width - 3));
  return createElement(
    "box",
    {
      key: `directory:${groupName}:${run.directory}`,
      style: {
        width: "100%",
        height: 1,
        paddingLeft: 2,
        backgroundColor: props.theme.panel,
      },
    },
    createElement("text", { fg: props.theme.accent }, text),
  );
}

function basename(path: string): string {
  return path.slice(path.lastIndexOf("/") + 1);
}

function fileRow(file: PaneFile, props: PaneProps) {
  const { theme } = props;
  const selected = file.id === props.selectedFileId;
  const background = selected ? theme.panelAlt : theme.panel;
  const { icon, color } = stateIcon(file, theme);
  const stats = statTexts(file);
  const statsWidth = stats.reduce((sum, stat) => sum + stat.text.length + 1, 0);
  const nameWidth = Math.max(
    1,
    props.width - 2 - 1 - FILE_INDENT.length - 2 - statsWidth,
  );
  const name = fitPath(basename(file.path), nameWidth).padEnd(nameWidth, " ");

  const statCells = stats.map((stat) =>
    createElement(
      "text",
      {
        key: stat.kind,
        fg: stat.kind === "added" ? theme.badgeAdded : theme.badgeRemoved,
      },
      ` ${stat.text}`,
    ),
  );

  return createElement(
    "box",
    {
      key: file.id,
      id: `${ROW_ID_PREFIX}${file.id}`,
      style: {
        width: "100%",
        height: 1,
        flexDirection: "row",
        backgroundColor: background,
      },
      onMouseUp: () => props.actions.selectFile(file.id),
    },
    createElement("box", {
      style: {
        width: 1,
        height: 1,
        backgroundColor: selected ? theme.accent : background,
      },
    }),
    createElement(
      "box",
      {
        style: {
          flexGrow: 1,
          height: 1,
          paddingLeft: 1,
          flexDirection: "row",
          backgroundColor: background,
        },
      },
      createElement("text", { fg: color }, `${FILE_INDENT}${icon} `),
      createElement("text", { fg: theme.text }, name),
      ...statCells,
    ),
  );
}

function GroupedFilesPane(props: PaneProps) {
  const scrollRef = useRef<ScrollBoxHandle | null>(null);
  const { selectedFileId } = props;

  useEffect(() => {
    if (!selectedFileId) return;
    scrollRef.current?.scrollChildIntoView(`${ROW_ID_PREFIX}${selectedFileId}`);
  }, [selectedFileId]);

  const rows: unknown[] = [];
  for (const group of buildGroups(props.files)) {
    rows.push(headingRow(group, props));
    for (const run of group.directories) {
      rows.push(directoryRow(group.name, run, props));
      for (const file of run.files) {
        rows.push(fileRow(file, props));
      }
    }
  }

  const panel = props.theme.panel;
  return createElement(
    "scrollbox",
    {
      ref: scrollRef,
      width: "100%",
      height: "100%",
      focused: false,
      scrollY: true,
      rootOptions: { backgroundColor: panel },
      wrapperOptions: { backgroundColor: panel },
      viewportOptions: { backgroundColor: panel },
      contentOptions: { backgroundColor: panel },
      verticalScrollbarOptions: { visible: false },
      horizontalScrollbarOptions: { visible: false },
    },
    createElement(
      "box",
      { style: { width: "100%", flexDirection: "column" } },
      ...rows,
    ),
  );
}

export default function groupedFiles(hunk: HunkApi): void {
  hunk.transformChangeset((changeset) => ({
    ...changeset,
    files: groupedOrder(changeset.files),
  }));

  hunk.registerSidebarView({
    id: VIEW_ID,
    title: "Files",
    placement: "left",
    defaultOpen: true,
    replacesDefault: true,
    component: GroupedFilesPane,
  });
}
