/** One line of a file's patch, numbered in source lines (1-based, 0 on the side that lacks it). */
export interface PatchRow {
  hunk: number;
  sign: string;
  text: string;
  old: number;
  new: number;
}

/** The rows of a unified patch: each `@@` header (sign `@`), then its context, added and removed lines. */
export function* patchRows(patch: string): Generator<PatchRow> {
  let before = 0, after = 0, hunk = -1;
  for (const raw of patch.split(/\r?\n/)) {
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
