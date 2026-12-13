"""Shared pre-commit configurations and fake Ruff executable for formatter and lint tests."""

# A real repo that runs ruff only through astral-sh/ruff-pre-commit: no ruff config file.
TLDR_PRE_COMMIT_CONFIG = """repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.14.11
    hooks:
      - id: ruff
        files: ^backend/
      - id: ruff-format
        files: ^backend/
  - repo: local
    hooks:
      - id: mypy
        name: mypy
        entry: uv run --directory backend mypy .
        language: system
        types: [python]
        files: ^backend/
        pass_filenames: false
      - id: eslint
        name: eslint
        entry: pnpm --dir frontend lint
        language: system
        files: ^frontend/
        pass_filenames: false
      - id: prettier
        name: prettier
        entry: pnpm --dir frontend format:check
        language: system
        files: ^frontend/
        pass_filenames: false
"""


# The top of a real repo's config: a top-level block-scalar exclude, a ruff config file beside it, and ruff hooks
# with no `files:` of their own.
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


FAKE_RUFF = """#!/bin/sh
if [ "$1" = --version ]; then echo 'ruff {version}'; exit 0; fi
echo "$@" >> {calls}
[ "$1" = format ] || exit 0
shift
for f in "$@"; do echo '# formatted' >> "$f"; done
"""
