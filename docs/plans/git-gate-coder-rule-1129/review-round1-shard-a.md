# Plan review, round 1 (spec.md whole)

VERDICT: NEEDS CHANGES (0 blocker, 2 gap)

- GAP, Phase 1 `test_the_index_text_comes_first` / Constraints, against AC2, AC5, AC9: discards a coder can spell still pass: `xargs git checkout --`, `xargs git restore`, `git checkout-index -f f` (not on the left-out list), `restore f --`, `restore f{,}` (on it). The xargs row contradicts AC9 as worded. The left-out list has no ruler recorded.
- GAP, AC7 against Decision 9: AC7 is unconditional, the `cd $D && git checkout other` row denies. `git status && cd sub && git checkout other` is unplaced and denied too.
- NIT: "RED before: every form passes" is false for `git restore .` (rule 7 denies it today).
- NIT: criterion 1.2 needs `rg --hidden` or the two file names.
- NIT: `test_a_failed_read_is_none_and_the_read_is_timed` returns after the first read; the `-d` read is unexercised.
- NIT: no criterion runs the new class against the old gate (AC3); `HOOK_SCRIPTS_DIR` can point at one.
