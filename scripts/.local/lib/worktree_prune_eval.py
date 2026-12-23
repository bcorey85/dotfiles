"""worktree_prune_eval.py: world-state readers and safety predicates for worktree pruning."""

import dataclasses
import json
import os
import pathlib
import sys

import lane_list
from branch_reflog import has_own_commit
from nested_repo import find_nested_repo
from worktree_git import (
    Worktree,
    git,
    inside,
    list_worktrees,
    merge_verdict,
    not_on_text,
    real,
    run,
    show,
)
from worktree_plan_files import (
    is_plan_file_entry,
    lane_plan_files,
    plan_root_files,
)
from worktree_processes import Process, read_processes
from worktree_pushed import pushed_verdict

HERDR_TIMEOUT_SECONDS = 20
SUBMODULE_MODE = "160000"
PLAN_FILES_NAMED = 3

# Reason codes: the totals line counts kept trees by these.
MAIN_CHECKOUT = "main checkout"
CURRENT_TREE = "current worktree"
BARE = "bare"
FOLDER_GONE = "folder gone"
LOCKED = "locked"
DETACHED = "detached"
DEFAULT_BRANCH = "default branch"
NOT_MERGED = "not merged"
NOT_PUSHED = "not pushed"
DIRTY = "uncommitted changes"
SUBMODULE = "submodule"
NESTED_REPO = "nested repo"
STASH = "stash entry"
PROCESS = "process running"
HERDR = "herdr workspace"
CANNOT_CHECK = "cannot check"
VANISHED = "no longer a worktree"
LANE_OPEN = "open lane"


@dataclasses.dataclass
class Keep:
    code: str
    text: str


@dataclasses.dataclass
class Stash:
    branch: str | None
    parent: str


@dataclasses.dataclass
class Workspace:
    label: str
    checkout_path: str | None


@dataclasses.dataclass
class Herdr:
    workspaces: list[Workspace] | None
    agent_cwds: list[str] | None
    problem: str | None = None  # why a list is None, bare (no `note: `)


@dataclasses.dataclass
class LaneRead:
    worktrees: list[tuple[str, str]] | None
    problem: str = ""
    base_commits: dict[str, str] = dataclasses.field(default_factory=dict)
    base_branches: dict[str, str] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class World:
    """Everything the checks read, taken fresh before each tree is judged."""

    worktrees: list[Worktree]
    stashes: list[Stash] | None
    processes: list[Process] | None
    herdr: Herdr
    notes: list[str]
    lanes: LaneRead
    closing_lane: str | None = None
    close_rules: bool = False


@dataclasses.dataclass(frozen=True)
class Wording:
    kept_line: str
    to_stderr: bool


APPLY_WORDING = Wording("kept    {path}  [{branch}]  changed since the list: {reason}", False)
REMOVE_WORDING = Wording("kept {path} ({code}): {reason}", True)


def describe(tree):
    if tree.bare:
        return "(bare)"
    return tree.branch if tree.branch else "(detached)"


@dataclasses.dataclass
class RunState:
    """What one run remembers from one world to the next."""

    checks: tuple
    closing_lane: str | None = None
    wording: Wording = APPLY_WORDING
    branch_warns_only: bool = False
    herdr_failures: dict[str, str] = dataclasses.field(default_factory=dict)
    printed_notes: set[str] = dataclasses.field(default_factory=set)

    @property
    def close_rules(self):
        return check_pushed in self.checks

    def say(self, text):
        print(text, file=sys.stderr if self.wording.to_stderr else sys.stdout, flush=True)

    def say_kept(self, tree, keep):
        text = self.wording.kept_line.format(
            path=show(tree.path),
            branch=describe(tree),
            code=keep.code,
            reason=keep.text,
        )
        self.say(text)

    def print_new_notes(self, notes):
        for note in notes:
            if note in self.printed_notes:
                continue
            self.printed_notes.add(note)
            print(note, flush=True)


class HerdrUnavailableError(Exception):
    pass


# ---- stash ----


def parse_stash_subject(subject):
    """The branch a stash subject names, or None."""
    for prefix in ("WIP on ", "On "):
        if subject.startswith(prefix):
            name, separator, _ = subject[len(prefix) :].partition(": ")
            if not separator or name == "(no branch)":
                return None
            return name
    return None


def read_stashes(main_dir):
    listed = git(main_dir, "stash", "list", "--format=%P%x09%gs")
    if listed.returncode != 0:
        is_bare = git(main_dir, "rev-parse", "--is-bare-repository")
        if is_bare.returncode != 0 or is_bare.stdout.strip() != "true":
            return None
        has_stash = git(main_dir, "rev-parse", "--verify", "--quiet", "refs/stash")
        if has_stash.returncode != 0:
            return []
        listed = git(main_dir, "log", "-g", "--format=%P%x09%gs", "refs/stash")
        if listed.returncode != 0:
            return None
    stashes = []
    for line in listed.stdout.splitlines():
        parents, _, subject = line.partition("\t")
        first_parent = parents.split(" ")[0]
        branch = parse_stash_subject(subject)
        stashes.append(Stash(branch=branch, parent=first_parent))
    return stashes


# ---- herdr ----


def herdr_json(kind):
    env = dict(os.environ)
    env["PATH"] = f"{pathlib.Path.home() / '.local' / 'bin'}:{env.get('PATH', '')}"
    asked = run(["herdr-api", kind, "list"], env=env, timeout=HERDR_TIMEOUT_SECONDS)
    if asked.returncode != 0:
        raise HerdrUnavailableError(f"herdr-api {kind} list failed: {asked.stderr.strip() or asked.returncode}")
    try:
        return json.loads(asked.stdout)
    except ValueError as error:
        raise HerdrUnavailableError(f"herdr-api {kind} list printed no JSON: {error}") from error


def workspaces_from_json(parsed):
    try:
        found = []
        for entry in parsed["result"]["workspaces"]:
            tree = entry.get("worktree") or {}
            label = entry.get("label") or ""
            checkout_path = tree.get("checkout_path") or None
            found.append(Workspace(label=label, checkout_path=checkout_path))
        return found
    except (KeyError, TypeError, AttributeError) as error:
        raise HerdrUnavailableError(f"herdr-api workspace list has an unexpected shape: {error!r}") from error


def agent_cwds_from_json(parsed):
    try:
        return [entry["cwd"] for entry in parsed["result"]["agents"] if entry.get("cwd")]
    except (KeyError, TypeError, AttributeError) as error:
        raise HerdrUnavailableError(f"herdr-api agent list has an unexpected shape: {error!r}") from error


def ask_herdr_list(state, name, kind, read_answer):
    if name in state.herdr_failures:
        return None
    try:
        parsed = herdr_json(kind)
        return read_answer(parsed)
    except HerdrUnavailableError as error:
        state.herdr_failures[name] = str(error)
        return None


def read_herdr(state):
    workspaces = ask_herdr_list(state, "workspaces", "workspace", workspaces_from_json)
    agent_cwds = ask_herdr_list(state, "agents", "agent", agent_cwds_from_json)
    if not state.herdr_failures:
        return Herdr(workspaces, agent_cwds)
    names = " and ".join(state.herdr_failures)
    problems = "; ".join(state.herdr_failures.values())
    problem = f"herdr {names} were not checked ({problems})"
    return Herdr(workspaces, agent_cwds, problem)


# ---- lanes ----


def read_lanes():
    """The open lanes as (name, worktree) pairs from `lanes.py list`, or None with the reason."""
    try:
        entries = lane_list.read_lane_entries(HERDR_TIMEOUT_SECONDS)
        worktrees = [(entry["name"], entry["worktree"]) for entry in entries]
        base_commits = {entry["name"]: entry["base_commit"] for entry in entries if "base_commit" in entry}
        base_branches = {entry["name"]: entry["base_branch"] for entry in entries if "base_branch" in entry}
        return LaneRead(worktrees, base_commits=base_commits, base_branches=base_branches)
    except lane_list.LaneListError as error:
        return LaneRead(None, str(error))
    except (KeyError, TypeError) as error:
        return LaneRead(None, f"lanes list has an unexpected answer: {error!r}")


# ---- world & checks ----


def take_world(repo, state, *, read_processes_fn=read_processes):
    notes = []
    worktrees = list_worktrees(repo.main_path)
    stashes = read_stashes(repo.main_path)
    if stashes:
        unnamed = sum(1 for stash in stashes if stash.branch is None)
        if unnamed:
            notes.append(
                f"note: {unnamed} stash entries name no branch; each keeps only the tree whose "
                "branch tip is its first parent"
            )
    processes = read_processes_fn()
    herdr = read_herdr(state)
    if herdr.problem is not None:
        notes.append(f"note: {herdr.problem}")
    lanes = read_lanes()
    if lanes.worktrees is None:
        notes.append(f"note: open lanes were not checked ({lanes.problem})")
    return World(worktrees, stashes, processes, herdr, notes, lanes, state.closing_lane, state.close_rules)


def check_main(repo, world, tree):
    if real(tree.path) == real(world.worktrees[0].path):
        return Keep(MAIN_CHECKOUT, "the main checkout")
    return None


def check_current(repo, world, tree):
    tree_real = real(tree.path)
    if inside(repo.cwd_real, tree_real):
        return Keep(CURRENT_TREE, "the command runs from this worktree")
    return None


def check_bare(repo, world, tree):
    if tree.bare:
        return Keep(BARE, "a bare repository entry")
    return None


def check_folder(repo, world, tree):
    if tree.prunable:
        return Keep(FOLDER_GONE, "the folder is gone; `git worktree prune` clears the entry")
    return None


def check_locked(repo, world, tree):
    if not tree.locked:
        return None
    detail = f": {tree.lock_reason}" if tree.lock_reason else ""
    return Keep(LOCKED, f"locked{detail}")


def check_detached(repo, world, tree):
    if tree.detached or tree.branch is None:
        return Keep(DETACHED, "detached HEAD (also a rebase or bisect in progress)")
    return None


def check_default(repo, world, tree):
    if tree.branch == repo.default_branch:
        return Keep(DEFAULT_BRANCH, f"checked out on the default branch {repo.default_branch}")
    return None


def is_closing_entry(name, worktree_real, tree_real, closing_lane):
    return name == closing_lane and worktree_real == tree_real


def open_lane_of(tree, lanes, closing_lane=None):
    tree_real = real(tree.path)
    for name, worktree in lanes.worktrees:
        worktree_real = real(worktree)
        if is_closing_entry(name, worktree_real, tree_real, closing_lane):
            continue
        if inside(tree_real, worktree_real):
            return name
    return None


def check_lane_open(repo, world, tree):
    if world.lanes.worktrees is None:
        return Keep(CANNOT_CHECK, f"the lane list could not be read: {world.lanes.problem}")
    name = open_lane_of(tree, world.lanes, world.closing_lane)
    if name is None:
        return None
    if world.closing_lane is None:
        return Keep(LANE_OPEN, f"lane {name} is open; herdr-lane-resume --close {name} closes it")
    other_worktree = dict(world.lanes.worktrees)[name]
    if real(other_worktree) == real(tree.path):
        return Keep(LANE_OPEN, f"lane {name} also names this worktree; remove its entry (lanes.py remove {name}) first")
    return Keep(LANE_OPEN, f"it lies inside open lane {name}'s worktree; close {name} first")


def lane_name_of(tree, lanes, closing_lane=None):
    if lanes.worktrees is None:
        return None
    tree_real = real(tree.path)
    matched = None
    for name, worktree in lanes.worktrees:
        if real(worktree) != tree_real:
            continue
        if name == closing_lane:
            return name
        if matched is None:
            matched = name
    return matched


def base_branch_worktrees(worktrees, lanes, lane_name=None):
    if lanes.worktrees is None or not lane_name:
        return []
    base_branch = lanes.base_branches.get(lane_name)
    if not base_branch:
        return []
    return [tree for tree in worktrees[1:] if tree.branch == base_branch and open_lane_of(tree, lanes) is None]


def base_worktrees_and_verdict(repo, world, tree):
    lane_name = lane_name_of(tree, world.lanes, getattr(world, "closing_lane", None))
    base_worktrees = base_branch_worktrees(world.worktrees, world.lanes, lane_name)
    return base_worktrees, merge_verdict(repo, tree.head, base_worktrees, tree.branch)


def check_merged(repo, world, tree):
    base_worktrees, verdict = base_worktrees_and_verdict(repo, world, tree)
    if verdict.target is not None:
        return None
    if verdict.error is not None:
        return Keep(CANNOT_CHECK, verdict.error)
    targets = repo.merge_targets(except_name=tree.branch, base_worktrees=base_worktrees)
    target_hashes = [target_hash for _, target_hash in targets]
    counted = git(repo.main_path, "rev-list", "--count", tree.head, "--not", *target_hashes)
    count = counted.stdout.strip() if counted.returncode == 0 else "an unknown number of"
    missing_from = not_on_text(repo, tree.branch, base_worktrees)
    reason = f"{count} commits not on {missing_from}; a squash or rebase merge looks the same, check by hand"
    if world.lanes.worktrees is None and world.worktrees[1:]:
        reason += f"; linked worktree branches were not counted: the lane list could not be read: {world.lanes.problem}"
    return Keep(NOT_MERGED, reason)


def check_pushed(repo, world, tree):
    verdict = pushed_verdict(repo, tree.branch, tree.head)
    if verdict.error is not None:
        return Keep(CANNOT_CHECK, f"cannot tell whether the branch is on origin: {verdict.error}")
    if verdict.unpushed_count:
        return Keep(NOT_PUSHED, f"{verdict.unpushed_count} commits not on any branch of origin")
    return None


def has_closing_entry(world, tree):
    tree_real = real(tree.path)
    return any(
        is_closing_entry(name, real(worktree), tree_real, world.closing_lane)
        for name, worktree in world.lanes.worktrees
    )


def plan_files_are_leftover(repo, world, tree):
    _, verdict = base_worktrees_and_verdict(repo, world, tree)
    if verdict.target is None:
        return False
    if not world.close_rules or not has_closing_entry(world, tree):
        return True
    base_commit = world.lanes.base_commits.get(world.closing_lane)
    if base_commit is None or base_commit == tree.head:
        return False
    return has_own_commit(tree.path, tree.branch)


def check_plan_files(repo, world, tree):
    names = plan_root_files(tree)
    if isinstance(names, str):
        return Keep(CANNOT_CHECK, names)
    lane_files = lane_plan_files(tree, names)
    held = [name for name in names if name not in lane_files]
    if lane_files and not plan_files_are_leftover(repo, world, tree):
        held = names
    if not held:
        return None
    shown = ", ".join(held[:PLAN_FILES_NAMED])
    more = f" and {len(held) - PLAN_FILES_NAMED} more" if len(held) > PLAN_FILES_NAMED else ""
    return Keep(DIRTY, f"uncommitted changes: {len(held)} plan files stay: {shown}{more}")


def gitlink_commits(tree_path):
    staged = git(tree_path, "ls-files", "-s", "-z")
    if staged.returncode != 0:
        return [], f"git ls-files failed: {staged.stderr.strip()}"
    links = []
    for entry in staged.stdout.split("\0"):
        if not entry.startswith(SUBMODULE_MODE + " "):
            continue
        meta, _, rel_path = entry.partition("\t")
        parts = meta.split()
        sha = parts[1] if len(parts) >= 2 else ""
        links.append((rel_path, sha))
    return links, None


def gitlink_paths(tree_path):
    links, error = gitlink_commits(tree_path)
    return [rel_path for rel_path, _ in links], error


def _tree_modules_dir(tree_path):
    git_dir = git(tree_path, "rev-parse", "--git-dir")
    if git_dir.returncode != 0:
        return None, f"git rev-parse --git-dir failed: {git_dir.stderr.strip()}"
    raw_dir = git_dir.stdout.strip()
    resolved = pathlib.Path(raw_dir) if os.path.isabs(raw_dir) else pathlib.Path(tree_path) / raw_dir
    modules = resolved / "modules"
    return (modules if modules.exists() else None), None


def tree_has_modules_dir(tree_path):
    modules, error = _tree_modules_dir(tree_path)
    if error is not None:
        return True, error
    return modules is not None, None


def is_empty_gitlink(tree_path, rel_path, has_modules_dir):
    if has_modules_dir:
        return False
    full = pathlib.Path(tree_path) / rel_path
    if not full.exists():
        return True
    if not full.is_dir():
        return False
    return not any(full.iterdir())


def _submodule_head_keep(sub_str, rel_path, pinned_sha):
    top = git(sub_str, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return Keep(CANNOT_CHECK, f"cannot inspect submodule {rel_path}: {top.stderr.strip()}")
    if real(top.stdout.strip()) != real(sub_str):
        return Keep(SUBMODULE, f"holds a submodule: {rel_path}")
    head = git(sub_str, "rev-parse", "--verify", "--quiet", "HEAD")
    if head.returncode != 0:
        return Keep(SUBMODULE, f"holds a submodule with unreadable HEAD: {rel_path}")
    if head.stdout.strip() != pinned_sha:
        return Keep(SUBMODULE, f"holds a submodule not at pinned commit: {rel_path}")
    return None


def _submodule_work_keep(sub_str, rel_path, pinned_sha):
    sub_status = git(
        sub_str,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=none",
    )
    if sub_status.returncode != 0:
        return Keep(CANNOT_CHECK, f"git status failed in submodule {rel_path}: {sub_status.stderr.strip()}")
    if sub_status.stdout:
        return Keep(SUBMODULE, f"holds a dirty submodule: {rel_path}")
    stashes = git(sub_str, "stash", "list")
    if stashes.returncode != 0:
        return Keep(CANNOT_CHECK, f"git stash list failed in submodule {rel_path}: {stashes.stderr.strip()}")
    if stashes.stdout.strip():
        return Keep(SUBMODULE, f"holds a submodule with stash entries: {rel_path}")
    remotes = git(sub_str, "for-each-ref", "--format=%(refname)", "refs/remotes")
    if remotes.returncode == 0 and remotes.stdout.strip():
        unpushed = git(sub_str, "rev-list", "--branches", "--not", "--remotes", pinned_sha)
        if unpushed.returncode != 0:
            return Keep(CANNOT_CHECK, f"cannot check local commits in submodule {rel_path}: {unpushed.stderr.strip()}")
        if unpushed.stdout.strip():
            return Keep(SUBMODULE, f"holds a submodule with unpushed commits: {rel_path}")
    return None


def _submodule_keep(tree_path, rel_path, pinned_sha):
    sub_path = pathlib.Path(tree_path) / rel_path
    if not pinned_sha or sub_path.is_symlink() or not sub_path.is_dir() or not (sub_path / ".git").exists():
        return Keep(SUBMODULE, f"holds a submodule: {rel_path}")
    sub_str = str(sub_path)
    return (
        _submodule_head_keep(sub_str, rel_path, pinned_sha)
        or _submodule_work_keep(sub_str, rel_path, pinned_sha)
        or _check_submodules(sub_str)
    )


def _check_submodules(tree_path):
    links, link_error = gitlink_commits(tree_path)
    if link_error is not None:
        return Keep(CANNOT_CHECK, link_error)
    if not links:
        return None
    modules_dir, mod_error = _tree_modules_dir(tree_path)
    if mod_error is not None:
        return Keep(CANNOT_CHECK, mod_error)
    for rel_path, pinned_sha in links:
        has_module = modules_dir is not None and (modules_dir / rel_path).exists()
        if is_empty_gitlink(tree_path, rel_path, has_module):
            continue
        keep = _submodule_keep(tree_path, rel_path, pinned_sha)
        if keep is not None:
            return keep
    return None


def _check_nested_repos(tree_path, entries):
    for entry in entries:
        try:
            nested = find_nested_repo(tree_path, entry[3:])
        except OSError as error:
            return Keep(CANNOT_CHECK, f"cannot scan {entry[3:]} for nested repositories: {error}")
        if nested is not None:
            return Keep(NESTED_REPO, f"holds an ignored nested repository: {nested}")
    return None


def check_tree_state(repo, world, tree):
    status = git(
        tree.path,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=none",
        "--ignored=matching",
    )
    if status.returncode != 0:
        return Keep(CANNOT_CHECK, f"git status failed: {status.stderr.strip()}")
    sub_keep = _check_submodules(tree.path)
    if sub_keep is not None:
        return sub_keep
    entries = [entry for entry in status.stdout.split("\0") if entry]
    changes = [entry for entry in entries if not entry.startswith("!! ") and not is_plan_file_entry(entry)]
    if changes:
        return Keep(DIRTY, f"uncommitted changes: {len(changes)} staged, modified or untracked entries")
    plan_keep = check_plan_files(repo, world, tree)
    if plan_keep is not None:
        return plan_keep
    return _check_nested_repos(tree.path, entries)


def check_stash(repo, world, tree):
    if world.stashes is None:
        return Keep(CANNOT_CHECK, "cannot read the stash list")
    for stash in world.stashes:
        if stash.branch == tree.branch:
            return Keep(STASH, f"a stash entry was made on branch {tree.branch}")
        if stash.branch is None and stash.parent == tree.head:
            return Keep(STASH, "a stash entry sits on this branch's tip")
    return None


def check_process(repo, world, tree):
    if world.processes is None:
        return Keep(CANNOT_CHECK, "cannot check running processes")
    tree_real = real(tree.path)
    holders = sorted(
        (proc for proc in world.processes if inside(proc.cwd, tree_real) and not getattr(proc, "bg_spare", False)),
        key=lambda proc: proc.pid,
    )
    if holders:
        return Keep(PROCESS, f"process {holders[0].pid} ({holders[0].name}) has its working directory inside")
    return None


def folder_labels(tree):
    """The workspace labels that name this tree: its folder, and <repo>-<folder> in a bare layout."""
    parent, folder = os.path.split(tree.path.rstrip(os.sep))
    labels = {folder}
    if os.path.isdir(os.path.join(parent, ".bare")):
        labels.add(f"{os.path.basename(parent)}-{folder}")
    return labels


def carries_folder_name(workspace, labels):
    return not workspace.checkout_path and workspace.label in labels


def label_keep(workspace):
    return Keep(HERDR, f"herdr workspace {workspace.label!r} carries this folder's name")


def check_herdr_read(repo, world, tree):
    if world.herdr.workspaces is not None and world.herdr.agent_cwds is not None:
        return None
    return Keep(CANNOT_CHECK, f"the herdr workspace or agent list could not be read: {world.herdr.problem}")


def check_herdr_label(repo, world, tree):
    labels = folder_labels(tree)
    for workspace in world.herdr.workspaces or []:
        if carries_folder_name(workspace, labels):
            return label_keep(workspace)
    return None


def check_herdr(repo, world, tree):
    tree_real = real(tree.path)
    labels = folder_labels(tree)
    for workspace in world.herdr.workspaces or []:
        if workspace.checkout_path and inside(real(workspace.checkout_path), tree_real):
            return Keep(HERDR, f"herdr workspace {workspace.label!r} is on this tree")
        if carries_folder_name(workspace, labels):
            return label_keep(workspace)
    for cwd in world.herdr.agent_cwds or []:
        if inside(real(cwd), tree_real):
            return Keep(HERDR, f"a herdr agent works inside it ({cwd})")
    return None


CHECKS_BEFORE_BRANCH = (
    check_main,
    check_current,
    check_bare,
    check_folder,
    check_locked,
    check_detached,
    check_default,
    check_lane_open,
)
CHECKS_AFTER_BRANCH = (check_tree_state, check_stash, check_process)
CHECKS = (*CHECKS_BEFORE_BRANCH, check_merged, *CHECKS_AFTER_BRANCH, check_herdr)
CLOSE_CHECKS = (*CHECKS_BEFORE_BRANCH, check_pushed, *CHECKS_AFTER_BRANCH, check_herdr_read, check_herdr)
CLOSE_CLEARS = (check_current, check_process, check_herdr)


def check_verb_checks(under_tuios):
    checks = tuple(check for check in CLOSE_CHECKS if check not in CLOSE_CLEARS)
    if under_tuios:
        return checks
    return (*checks, check_herdr_label)


def evaluate(repo, world, tree, checks):
    for check in checks:
        keep = check(repo, world, tree)
        if keep is not None:
            return keep
    return None
