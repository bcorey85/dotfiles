// Marks NOTE: and TODO: in comments in the diff.
import type { ExtensionDiffFile, ExtensionLineHighlight, HunkExtensionAPI } from 'hunkdiff/extension';

import { patchRows } from './lib/patch-rows.ts';

const supported = (file: ExtensionDiffFile) => /\.(?:pyi?|[cm]?tsx?|vue)$/i.test(file.path);

// Comment-shaped text, not a language parser. Match both labels on the same line.
function labels(text: string, python: boolean) {
  const start = text.search(python ? /#/ : /\/\/|\/\*|<!--|^\s*\*/);
  if (start < 0) return [];
  const pattern = /\b(?:NOTE|TODO):/g;
  pattern.lastIndex = start;
  return Array.from(text.matchAll(pattern));
}

export default function commentLabels(hunk: HunkExtensionAPI) {
  hunk.registerLineHighlighter({
    id: 'labels',
    highlight({ file }) {
      if (!supported(file)) return null;
      const marks: ExtensionLineHighlight[] = [];
      for (const row of patchRows(file.patch)) {
        if (!row.new && !row.old) continue;
        for (const tag of labels(row.text, /\.pyi?$/i.test(file.path))) {
          marks.push({ side: row.new ? 'new' : 'old', line: row.new || row.old,
            range: [tag.index, tag.index + tag[0].length], tone: 'current' });
        }
      }
      return marks;
    },
  });
}
