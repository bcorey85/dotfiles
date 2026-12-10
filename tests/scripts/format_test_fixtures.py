"""Fake Ruff and a pre-commit config shared by formatter tests."""

FAKE_RUFF = """#!/bin/sh
echo "$@" >> {calls}
[ "$1" = format ] || exit 0
shift
for f in "$@"; do echo '# formatted' >> "$f"; done
"""

# A repo with a top-level block exclude and Ruff hooks that have no file filters.
TOP_LEVEL_EXCLUDE_CONFIG = """# See https://pre-commit.com for more information
exclude: |
    (?x)^(
        src/backend/static/.*|
        src/frontend/src/locales/.* |
        .*/migrations/.* |
        src/frontend/yarn.lock
    )$
repos:
-   repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
    -   id: check-yaml
        exclude: mkdocs.yml
-   repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.15.12
    hooks:
    - id: ruff-format
      args: [--preview]
    - id: ruff-check
      args: [
        --fix,
        --preview
      ]
- repo: https://github.com/codespell-project/codespell
  rev: v2.4.2
  hooks:
  - id: codespell
    exclude: >
      (?x)^(
          docs/docs/stylesheets/.*|
          pyproject.toml |
      )$
"""
