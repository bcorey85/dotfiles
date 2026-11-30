# Acceptance Criteria — commit-gate-pipeline-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — The git-discipline gate refuses a Bash command where a git commit follows && after a pipeline whose last stage is tail or head, unless pipefail is set; its deny text names `cmd > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit` as the approved form. A test under tests/scripts/ shows the refusal and shows the pipefail and rc forms pass.
- **AC2** — A commit that follows a guarded pipeline through two or more && steps (`check | tail && git add x && git commit`) is refused the same way.
- **AC3** — Pipefail turned on in zsh (`setopt pipefail`) or bash (`set -o pipefail`, or `bash -o pipefail -c`) lets the piped-check commit through, and turning it off again (`unsetopt pipefail`, `set +o pipefail`) restores the refusal.
- **AC4** — A piped check followed by `;` instead of && (`check | tail; git commit`) is not refused.
- **AC5** — Every command the gate refused or allowed before this change gets the same verdict and the same deny text, except the newly refused piped-check commits.
- **AC6** — A pipeline whose output is only inspected, with no commit after it (`check | tail`), is not refused.
