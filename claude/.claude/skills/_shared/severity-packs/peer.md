# Pack: peer
## Scope
For `/peer-review`, decide what warrants a comment after grading, including the main agent's own findings.
## max_level
Inherited. Keep the original level; a structural concern alone never blocks the merge.
## evidence_gate
Keep a finding only if it answers one of these questions:
- Which requirement is missing or cannot be verified? Cite the AC or the promised behavior.
- What routine change now requires substantial extra work or risks inconsistent behavior? Show the affected sites.
- What serious failure did the PR introduce or leave unhandled? Trace a supported input, a real caller or a normal failure to the harm.

Verify identity and access from their source before claiming exposure. For cost, locking or compatibility, show a measurement or a concrete affected caller. An unknown production fact alone does not justify an ask.
## rules
- peer:Q1 Testability. Can QA exercise each AC through the deployed product today? If only a shell, fixture or later ticket can reach it, state that gap. Ask how and where it was verified if the source leaves that open.
- peer:Q2 When the diff misses a behavior the PR claims to deliver, quote the claim and identify the gap.
- Ask only when the answer would change an AC verdict or the decision on a supported finding. Recommend a change only if the likely harm or maintenance cost justifies the complexity it adds.
## drop_floor
Omit everything else, including from private asks and walkthroughs. Skip taste, formatting, unrequested features, speculative hardening and alternatives with no concrete maintenance benefit. A familiar pattern alone neither proves nor excuses a defect.
## tags
Keep the original tag. Present an `ask` as a decision to settle, not an assertion of failure.
