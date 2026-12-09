# Pack: peer
## Scope
The comment bar for `/peer-review`: whether a finding earns a comment on a colleague's PR. It runs after a finding
is graded by the core and its own pack, on every finding the main agent presents: reviewer output, AC verdicts,
surprise-lens findings and the main agent's own suggestions. It never raises a level; it only drops or reroutes.
## max_level
Inherited. A finding keeps the level its own pack gave it.
## evidence_gate
- An exposure or privacy finding names what the identity is (a person, a shared account, a service) from its source:
  settings, the model, the account's creation code. No source means no finding.
- A cost, lock or compatibility finding cites a measured number or a named consumer in the repo. With neither, it
  goes to the user as a question, never to the author.
## rules
- peer:Q1 Testability. For each acceptance criterion, can QA exercise it on a deployed build today, through the
  product? An AC that only a shell, a fixture or a later ticket can reach is an `ask` to the author: how was it
  verified, and where is it QA'd.
- peer:Q2 A claim in the PR body the diff does not deliver (a chip, a surface, a column) is an `ask` that quotes the
  body line.
## drop_floor
Never presented:
- a choice that matches an existing pattern in the same module or the sibling it copies (name the sibling);
- a design idea or feature the ticket does not ask for; at most one line under "Out of scope ideas", never a comment;
- whitespace or formatter-only hunks;
- a gap the ticket's own scope creates (fields added ahead of their writer, as the ticket asks);
- a question whose answer is an unmeasured prod fact (table size, outside consumers), unless it carries a number;
- a finding whose premise rests on what an identity, field or flag is, before that has been read from its source.
## tags
Survivors keep their pack's tag. A reroute to the user is listed under "Questions for you", not drafted as a comment.
