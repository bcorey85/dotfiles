#!/usr/bin/env python3
"""Print the installed toolkit's weekly highlights and unexpired trials for an orchestrating session.

    toolkit_brief.py [repo]     # advisory, no state or network; empty for benches or no applicable notes
    toolkit_brief.py --check    # validate docs/changes/weekly.json and its references before committing

Select up to three new change-note stems (visible for seven UTC dates from publication) and two trials.
Each trial names its last UTC date and the trigger, observing role and positive/negative signals in `observe`.
The deadline retires the reminder, not the behavior. Only --check reads uncommitted edits.
"""

import argparse
import datetime
import os
import pathlib
import sys

TOOLS = pathlib.Path(__file__).resolve().parent
ROOT = TOOLS.parents[3]
sys.path[:0] = [str(TOOLS.parent / "lib")]
import branch_row_store
import iso_time
import script_utils
import transcript_lines
from change_note import parse_change_note

CHANGES = pathlib.Path("docs/changes")
WEEKLY = CHANGES / "weekly.json"
UTC = datetime.timezone.utc


def installed_text(path, version):
    if not version:
        return (ROOT / path).read_text(encoding="utf-8")
    # Even a Git hook running in the project must read the notes at the writer's exact revision.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    result = script_utils.run_process(["git", "show", f"{version}:{path}"], ROOT, env=env, timeout=2)
    if result.code != 0:
        raise ValueError(f"cannot read {path} at {version[:10]}")
    return result.stdout


def installed():
    result = script_utils.run_process(["bash", str(branch_row_store.APPEND_ROW), "--toolkit-version"], ROOT, timeout=3)
    stamp = transcript_lines.parse_object(result.stdout)
    if result.code != 0 or stamp is None:
        raise ValueError("could not read installed toolkit version")
    version = stamp["toolkit_version"]
    if not version:
        raise ValueError("installed toolkit revision unavailable or modified")
    release = stamp["toolkit_release"]
    label = release if stamp["toolkit_release_exact"] else f"after {release}"
    return version, f"{version[:10]} ({label})" if release else version[:10]


def single_line(value, field):
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or len(value) > 240:
        raise ValueError(f"{field}: expected one nonempty line of at most 240 characters")
    return value.strip()


def selected_notes(version):
    selection = transcript_lines.parse_object(installed_text(WEEKLY, version))
    if selection is None or set(selection) != {"new", "trials"}:
        raise ValueError("expected an object containing new and trials")
    new, trials = selection["new"], selection["trials"]
    if not script_utils.is_string_list(new) or len(new) > 3 or not isinstance(trials, dict) or len(trials) > 2:
        raise ValueError("expected up to three new note stems and up to two trials keyed by note stem")
    if len(set(new).union(trials)) != len(new) + len(trials):
        raise ValueError("list each note only once")
    return new, trials


def brief(version, today):
    new, trials = selected_notes(version)
    lines = []
    for stem in [*new, *trials]:
        if not stem or pathlib.Path(stem).name != stem:
            raise ValueError(f"invalid change-note stem: {stem!r}")
        path = CHANGES / "notes" / f"{stem}.md"
        meta = parse_change_note(installed_text(path, version)).meta
        timestamp = single_line(meta["generated"]["at"], f"{path}:generated.at")
        start = iso_time.parse_zoned_iso_timestamp(timestamp).astimezone(UTC).date()
        if stem in trials:
            trial = trials[stem]
            through = iso_time.parse_iso_timestamp(single_line(trial["through"], f"{stem}:through")).date()
            if through.isoformat() != trial["through"]:
                raise ValueError(f"{stem}: use YYYY-MM-DD for through")
            if through < start:
                raise ValueError(f"{stem}: trial ends before publication")
            title = single_line(meta["title"], f"{path}:title")
            observe = single_line(trial["observe"], f"{stem}:observe")
            if start <= today <= through:
                lines.append(f"On trial through {through}: {title}. {observe}")
        else:
            description = single_line(meta["description"], f"{path}:description")
            if 0 <= (today - start).days < 7:
                lines.append(f"What's new: {description}")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        if args.check:
            version, label = None, "preview"
        else:
            benches = (pathlib.Path.home() / "dev/evals").resolve()
            if os.environ.get("AGENT_EVALS_BENCH_RUN") or any(
                path.resolve().is_relative_to(benches) for path in (args.repo, pathlib.Path.cwd())
            ):
                return 0
            version, label = installed()
        lines = brief(version, datetime.datetime.now(UTC).date())
        if lines:
            print(f"Toolkit {label} (orchestrating session only)", *lines, sep="\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"toolkit_brief: {WEEKLY}: {error}", file=sys.stderr)
        return 1 if args.check else 0  # Optional context must not stop a dispatch.
    return 0


if __name__ == "__main__":
    sys.exit(main())
