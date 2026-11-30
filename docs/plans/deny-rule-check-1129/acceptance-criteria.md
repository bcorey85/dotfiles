# Acceptance Criteria — deny-rule-check-1129

- **AC1** — A SessionStart check compares the live permissions.deny lists against the git-tracked copy in dotfiles and prints every missing rule by name; a test that removes one rule from a fixture settings file sees it reported, and an unchanged file reports nothing.
