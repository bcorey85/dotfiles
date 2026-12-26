// Marks NOTE: and TODO: in comments in the diff.
import type { ExtensionDiffFile, ExtensionLineHighlight, HunkExtensionAPI } from 'hunkdiff/extension';

const supported = (file: ExtensionDiffFile) => /\.(?:pyi?|[cm]?tsx?|vue)$/i.test(file.path);

// Use patch source coordinates, not screen columns. A context line only needs one mark.
function* rows(file: ExtensionDiffFile) {
  let before = 0, after = 0, hunk = -1;
  for (const raw of file.patch.split(/\r?\n/)) {
    const header = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw);
    if (header) {
      before = Number(header[1]);
      after = Number(header[2]);
      hunk++;
      yield { hunk, sign: '@', text: raw, old: 0, new: 0 };
      continue;
    }
    if (hunk < 0 || !raw || !' +-\\'.includes(raw[0])) continue;
    const sign = raw[0];
    yield { hunk, sign, text: raw.slice(1), old: sign === '+' || sign === '\\' ? 0 : before++,
      new: sign === '-' || sign === '\\' ? 0 : after++ };
  }
}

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
      for (const row of rows(file)) {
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
