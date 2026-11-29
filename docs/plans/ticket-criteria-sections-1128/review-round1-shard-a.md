DUCK     Phase 1: replaces `criteria_heading_choice` with `criteria_sections`, flattens its items in `ticket_criteria`, takes the first pair in `queue_ticket_text.criteria_span`, adds tests in 4 files, writes a change note, and sweeps real tickets.
DUCK     Phase 2: /close-branch over the branch diff, touched tests and lint again, CI on the pushed hash, recap.

I applied the spec's exact code block and caller edits to a scratch copy of HEAD 028c0b739. There I ran lint and 9 test files (the 5 the plan names, plus test_verify_prep_shared_rules, test_plan_check, test_phase_asks and test_spec_ac_check). I also ran the reader sweep and the drift measurement over the real files.

BLOCKER  Phase 1 / #3 Tests, and Success Criteria 1 and 4  Two existing tests pin the behaviour the ticket removes. The plan names neither, so its own checks cannot pass.
         Evidence: both fail with the spec's code applied verbatim, and both pass on the unpatched tree.
         - `tests/scripts/test_verify_prep_queue_ticket.py:84` `test_with_acceptance_criteria_and_done_when_the_first_one_with_items_wins`: `## Done when` then `## Acceptance Criteria`. It expects only `["Ticket #1: From done when"]`; the new reader gives `['Ticket #1: From done when', 'Ticket #2: From acceptance']`.
         - `tests/scripts/test_verify_branch_script.py:978` `test_the_verifier_payload_lists_each_ticket_label_with_its_text_in_prep_order`: uses `REQUIREMENTS_TICKET` (line 1107), `## Requirements` then `## Acceptance Criteria`. It asserts `assertNotIn("Criterion gamma", payload)`; the new reader lists `Ticket #3: Criterion gamma`.
         The spec covers existing tests only with "Move no existing test" (Phase 1 #3) and "The level 2 preference test already there stays unedited" (Testing Strategy). The second is a different test (`test_verify_prep_queue_ticket.py:245`).
         Reading: two competent readings.
         (a) Same-level headings of different names merge too. That is AC1 and the code block as written. The coder must flip or rename both tests with no instruction to do so, and the review sees a weakened assertion that the plan does not sanction.
         (b) The two tests are kept behaviour. The coder merges only headings with the same text, or keeps "first heading name wins", which contradicts the code block and AC1.
         The plan must state the mixed-name same-level rule. It must also name both tests as edits with their new expected values and new names, and list the change in the change note, where only the level preference, the bad later section and the queue refusal are stated now.
         Enumerated: `parallel_tests.py` over the 9 files on the patched copy -> 2 failing tests; the unpatched tree -> 0 failing (5 files: both failing files, test_queue_ticket, test_plan_format, test_plan_check). The full suite was not run, as instructed, so other test files are not covered.

NIT      Phase 1 #4 Change note  "new drift rows measured: code-gates-1123 3 to 4" is the total `spec_ac_failures` row count, not drift rows. The drift rows there go 0 to 1; the 3 existing rows hold no `ticket criterion`. The other five figures are drift rows and are right.
         Evidence: `spec_ac_failures` old/new, (all rows, `ticket criterion` rows): code-gates (3,0) to (4,1); code-skill (0,0) to (1,1); review-loop (0,0) to (2,2); review-owner (0,0) to (1,1); review-put-back (0,0) to (1,1); toolkit-prose (0,0) to (3,3).

NIT      Phase 1 Success Criteria  No criterion covers the change note of #4. `build_changes.py --check` exists ("validate only; write nothing") and would settle it.
         Evidence-class: declared-only `python3 ~/agent-evals/bin/build_changes.py --help`

Claims settled true:
- `plan_format.py` has 1838 lines.
- `criteria_heading_choice` has exactly the two code callers named. Outside code it remains only in `docs/`.
- The `ticket_criteria` callers listed match the tree.
- `AcDriftTest` and `AcQuotesTest` are in the named files.
- The 12 multi-section ticket counts match exactly (4, 6, 9, 16, 10, 5, 9, 2, 12, 7, 5, 5), and the first section is a prefix in each.
- No ticket file or queue item that parsed before now stops (1512 of 5058 ticket files and 1680 of 1806 queue files parse).
- No queue item yields two filled same-level sections.
- `test_queue_ticket.py` passes unedited, and its second-heading refusal still fires.
- Lint passes on both scripts.
- `build_changes.py new` exists in `~/agent-evals/bin`.
- code-gates-1123 does write `Ticket #2` for a queue item (spec.md:29-31).

Doubted but not settleable: the GitHub script-tests result on the pushed hash, and the user's no-full-suite ruling.

Hook block: one test run of mine was denied for having no memory cap. I reran it under `systemd-run --user --scope --quiet --slice=tests.slice`. I removed the scratch copies; the worktree is unchanged.

VERDICT: NEEDS CHANGES (1 blocker, 0 gap)
