# Research Questions

1. What directories and files under `claude/`, `pi/`, `gemini/`, `scripts/` and any git submodules does this repository contain, where is each submodule declared and pinned, and what do the `.gitignore` files in them mark as untracked runtime state?
2. Which files do the Claude, pi and Gemini/agy tools and their hooks or statusline read or write at runtime under `~/.claude`, `~/.pi` and `~/.gemini`, and which code or config defines each of those paths?
3. How does `install/stow` create links, including its handling of directory-level versus per-file links, pre-existing files, conflicts and already-present links whose targets do not exist, and what calls it from `setup`?
4. How do the `install/` scripts and toolkit scripts change or remove files and links that already exist on a machine, how do they behave when run again, and what output messages and error handling do they use?
5. What tests cover `install/` scripts, stow behavior and symlinks, how do they build a fake home directory and repository, and how does `bash tests/run.sh` discover and run them?
6. What workflows exist under `.github/workflows/` in this repository and in the agent-toolkit submodule, and for each what are its triggers, jobs, job conditions, permissions and tokens, including how `toolkit-release.yml` and `script-tests` name and create tags and releases?
7. What scripts, jobs or documentation in this repository and the agent-toolkit submodule read or update a submodule pin, open pull requests or merge them automatically, and what branch protection, required checks and auto-merge settings do the two GitHub repositories have?
8. Which code reads release tags or release labels matching names like `toolkit-YYYY-Www`, which repository does each reader and writer resolve them against, and how is that repository located on disk or on GitHub?

## Exploration Map

- `install/`, `setup` — link creation and machine setup
- `claude/`, `pi/`, `gemini/`, `scripts/`, submodule directories and `.gitmodules` — package layout and runtime paths
- `.gitignore` files — tracked versus untracked files
- `tests/` — test patterns and runner
- `.github/workflows/` (both repositories) — CI, tagging and merge automation
- Release tag and label readers and writers — naming and repository resolution
