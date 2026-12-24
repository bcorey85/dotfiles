"""Single-source theme switcher: one palette file per family, rendered into per-app templates."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import string
import subprocess
import sys
import tempfile

DEFAULT_FAMILY = "dredge"
HUNK_BLOCK_BEGIN = "# >>> theme-mode custom_theme (do not edit inside markers)"
HUNK_BLOCK_END = "# <<< theme-mode custom_theme"
TUIOS_SLOTS = ("black", "red", "green", "yellow", "blue", "purple", "cyan", "white")
TUIOS_KEY_ORDER = (
    "fg",
    "bg",
    "cursor",
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "purple",
    "cyan",
    "white",
    "bright_black",
    "bright_red",
    "bright_green",
    "bright_yellow",
    "bright_blue",
    "bright_purple",
    "bright_cyan",
    "bright_white",
)


def data_dir() -> pathlib.Path:
    override = os.environ.get("THEME_MODE_DATA_DIR")
    if override:
        return pathlib.Path(override)
    return pathlib.Path(__file__).resolve().parent.parent / "share" / "theme-mode"


def palettes_dir() -> pathlib.Path:
    return data_dir() / "palettes"


def home_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("HOME") or os.path.expanduser("~"))


def list_families() -> list[str]:
    pdir = palettes_dir()
    if not pdir.is_dir():
        return []
    return sorted(p.stem for p in pdir.glob("*.json"))


def load_palette(family: str) -> dict:
    path = palettes_dir() / f"{family}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def render_template(name: str, values: dict[str, str]) -> str:
    text = (data_dir() / "templates" / name).read_text(encoding="utf-8")
    return string.Template(text).substitute(values)


def resolve_write_target(path: pathlib.Path) -> pathlib.Path:
    if path.is_symlink():
        return pathlib.Path(os.path.realpath(path))
    return path


def write_atomic(path: pathlib.Path, content: str) -> None:
    target = resolve_write_target(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".theme-mode.", dir=target.parent)
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        if target.exists():
            os.chmod(tmp_path, target.stat().st_mode & 0o777)
        else:
            os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def read_state(path: pathlib.Path) -> str:
    try:
        return "".join(path.read_text(encoding="utf-8").split())
    except OSError:
        return ""


def current_mode() -> str:
    mode = read_state(home_dir() / ".cache" / "theme-mode")
    return mode if mode in ("dark", "light") else "dark"


def current_family() -> str:
    family = read_state(home_dir() / ".cache" / "theme-family")
    return family if family in list_families() else DEFAULT_FAMILY


def prepare_ghostty_file(ghostty_cfg: dict) -> tuple[pathlib.Path | None, str]:
    """Return (custom_file_path_or_None, theme_name_or_empty)."""
    home = home_dir()
    if "colors" in ghostty_cfg:
        rendered = home / ".cache" / "theme-ghostty"
        write_atomic(rendered, "\n".join(ghostty_cfg["colors"]) + "\n")
        return rendered, ""
    theme_name = ghostty_cfg.get("theme", "")
    custom = home / ".config" / "ghostty" / "themes" / theme_name
    if theme_name and custom.is_file():
        return custom, theme_name
    return None, theme_name


def ghostty_apply(mode_data: dict) -> None:
    ghostty_cfg = mode_data.get("ghostty", {})
    custom, theme_name = prepare_ghostty_file(ghostty_cfg)
    if custom is not None:
        directive = f"config-file = {custom}"
    elif theme_name:
        directive = f"theme = {theme_name}"
    else:
        return
    rendered = render_template("ghostty.conf.tmpl", {"directive": directive})
    write_atomic(home_dir() / ".config" / "ghostty" / "theme-switch.conf", rendered)
    if shutil.which("pkill"):
        subprocess.run(
            ["pkill", "-USR2", "-x", "ghostty"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


def claude_apply(family: str, mode: str, mode_data: dict) -> None:
    home = home_dir()
    settings_path = home / ".claude" / "settings.json"
    if not settings_path.is_file():
        return
    claude_cfg = mode_data.get("claude", {})
    theme_file = claude_cfg.get("theme_file", "")
    active_name = f"Active ({family} {mode})"
    active_data: dict | None = None
    if theme_file:
        source = home / ".claude" / "themes" / theme_file
        if source.is_file():
            try:
                loaded = json.loads(source.read_text(encoding="utf-8"))
                loaded["name"] = active_name
                active_data = loaded
            except (OSError, json.JSONDecodeError):
                active_data = None
    if active_data is None:
        active_data = {"name": active_name, "base": mode}
    write_atomic(
        home / ".claude" / "themes" / "active.json",
        json.dumps(active_data, indent=2) + "\n",
    )
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    settings["theme"] = "custom:active"
    write_atomic(settings_path, json.dumps(settings, indent=2) + "\n")


def starship_apply(family: str, mode: str, mode_data: dict) -> None:
    home = home_dir()
    tmpl_path = home / ".config" / "starship.toml.template"
    if not tmpl_path.is_file():
        return
    starship_cfg = mode_data.get("starship")
    if not starship_cfg:
        return
    palette_name = f"{family}-{mode}"
    values = {"palette_name": palette_name, **starship_cfg}
    palette_block = render_template("starship.toml.tmpl", values).rstrip("\n")
    lines: list[str] = []
    for line in tmpl_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("palette = "):
            lines.append(f'palette = "{palette_name}"')
        elif line == "# __THEME_MODE_PALETTE__":
            lines.append(palette_block)
        else:
            lines.append(line)
    write_atomic(home / ".config" / "starship.toml", "\n".join(lines) + "\n")


def herdr_apply(mode: str, mode_data: dict) -> None:
    home = home_dir()
    tmpl_path = home / ".config" / "herdr" / "config.toml.template"
    if not tmpl_path.is_file():
        return
    herdr_cfg = mode_data.get("herdr")
    if not herdr_cfg:
        return
    default_base = "one-light" if mode == "light" else "one-dark"
    values = {"base_name": default_base, **herdr_cfg}
    palette_block = render_template("herdr.toml.tmpl", values).rstrip("\n")
    lines = [
        palette_block if line == "# __THEME_MODE_PALETTE__" else line
        for line in tmpl_path.read_text(encoding="utf-8").splitlines()
    ]
    write_atomic(home / ".config" / "herdr" / "config.toml", "\n".join(lines) + "\n")
    if shutil.which("herdr"):
        subprocess.run(
            ["herdr", "server", "reload-config"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


def prepare_ghostty_theme_file(mode_data: dict) -> pathlib.Path | None:
    ghostty_cfg = mode_data.get("ghostty", {})
    custom, theme_name = prepare_ghostty_file(ghostty_cfg)
    if custom is not None:
        return custom
    if not theme_name:
        return None
    resources = os.environ.get("GHOSTTY_RESOURCES_DIR", "/usr/share/ghostty")
    search_dirs = [
        home_dir() / ".config" / "ghostty" / "themes",
        pathlib.Path(resources) / "themes",
        pathlib.Path("/Applications/Ghostty.app/Contents/Resources/ghostty/themes"),
    ]
    for directory in search_dirs:
        candidate = directory / theme_name
        if candidate.is_file():
            return candidate
    return None


def render_tuios_theme(ghostty_file: pathlib.Path, family: str, mode: str) -> str:
    colours: dict[str, str] = {}
    for raw_line in ghostty_file.read_text(encoding="utf-8").splitlines():
        compact = re.sub(r"[ \t]", "", raw_line)
        parts = compact.split("=")
        if parts[0] == "palette" and len(parts) >= 3 and parts[1].isdigit():
            slot = int(parts[1])
            if slot < 8:
                colours[TUIOS_SLOTS[slot]] = parts[2]
            elif slot < 16:
                colours[f"bright_{TUIOS_SLOTS[slot - 8]}"] = parts[2]
        elif parts[0] == "background" and len(parts) >= 2:
            colours["bg"] = parts[1]
        elif parts[0] == "foreground" and len(parts) >= 2:
            colours["fg"] = parts[1]
        elif parts[0] == "cursor-color" and len(parts) >= 2:
            colours["cursor"] = parts[1]

    payload: dict = {
        "id": "theme-mode",
        "display_name": f"theme-mode ({family} {mode})",
        "dark": mode != "light",
    }
    for key in TUIOS_KEY_ORDER:
        if key in colours:
            payload[key] = colours[key]
    chrome: dict[str, str] = {
        "accent": "cyan",
        "accent_bright": "cyan",
        "success": "cyan",
    }
    if "bg" in colours:
        chrome["surface"] = colours["bg"]
    payload["chrome"] = chrome
    return json.dumps(payload, indent=2) + "\n"


def tuios_apply(family: str, mode: str, mode_data: dict) -> None:
    if not shutil.which("tuios"):
        return
    ghostty_file = prepare_ghostty_theme_file(mode_data)
    if ghostty_file is None:
        return
    xdg = os.environ.get("XDG_CONFIG_HOME")
    config_root = pathlib.Path(xdg) if xdg else home_dir() / ".config"
    target = config_root / "tuios" / "themes" / "theme-mode.json"
    write_atomic(target, render_tuios_theme(ghostty_file, family, mode))
    subprocess.run(
        ["tuios", "theme", "reload"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def resolve_hunk_syntax(chrome: dict[str, str], raw_syntax: dict[str, str]) -> dict[str, str]:
    s = dict(raw_syntax)
    s.setdefault("konst", s["num"])
    s.setdefault("esc", s["str"])
    s.setdefault("cmt", chrome["muted"])
    s.setdefault("mem", chrome["text"])
    s.setdefault("param", s["punct"])
    s.setdefault("attr", s["punct"])
    s.setdefault("tag", s["fn"])
    s.setdefault("vbi", s["kw"])
    s.setdefault("imp", s["typ"])
    s.setdefault("pre", s["num"])
    s.setdefault("prim", s["num"])
    s.setdefault("ns", s["typ"])
    s.setdefault("mac", s["esc"])
    s.setdefault("bfn", s["esc"])
    s.setdefault("var", chrome["text"])
    s.setdefault("lang", s["num"])
    s.setdefault("cls", s["typ"])
    s.setdefault("use", s["var"])
    s.setdefault("call", s["fn"])
    return s


def format_scope_line(scope: str, color: str) -> str:
    quoted = f'"{scope}"'
    if len(quoted) < 35:
        return f'{quoted:<35} = "{color}"'
    return f'{quoted} = "{color}"'


def render_hunk_custom(hunk_cfg: dict) -> str:
    chrome = hunk_cfg.get("chrome")
    if not chrome:
        return ""
    values = {
        "base": hunk_cfg.get("base", ""),
        **chrome,
        "addWord": chrome.get("addWord", chrome["addedBg"]),
        "remWord": chrome.get("remWord", chrome["removedBg"]),
        **resolve_hunk_syntax(chrome, hunk_cfg.get("syntax", {})),
    }
    body = render_template("hunk-custom.toml.tmpl", values)
    if hunk_cfg.get("has_key_scopes"):
        body += render_template("hunk-key-scopes.toml.tmpl", values)
    extra: dict[str, str] = hunk_cfg.get("extra", {})
    if extra:
        overridden = {f'"{scope}"' for scope in extra}
        kept_lines = []
        for line in body.splitlines():
            match = re.match(r'^"[^"]+"', line)
            if match and match.group(0) in overridden:
                continue
            kept_lines.append(line)
        kept_lines.extend(format_scope_line(scope, color) for scope, color in extra.items())
        return "\n".join(kept_lines) + "\n"
    return body


def hunk_leak_scopes(base: str, block: str) -> str:
    hunk_bin = ""
    if shutil.which("mise"):
        proc = subprocess.run(
            ["mise", "which", "hunk"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            hunk_bin = proc.stdout.strip()
    if not hunk_bin:
        hunk_bin = shutil.which("hunk") or ""
    if not hunk_bin:
        return ""
    hunk_path = pathlib.Path(hunk_bin)
    hunk_root = pathlib.Path(os.path.realpath(hunk_path)).parent.parent
    node_candidate = hunk_path.parent / "node"
    node_bin = str(node_candidate) if os.access(node_candidate, os.X_OK) else (shutil.which("node") or "")
    if not node_bin:
        return ""
    leaks_script = pathlib.Path(__file__).resolve().parent.parent / "bin" / "hunk-theme-leaks"
    if not leaks_script.is_file():
        leaks_script = home_dir() / ".local" / "bin" / "hunk-theme-leaks"
    proc = subprocess.run(
        [node_bin, str(leaks_script), str(hunk_root / "dist" / "npm" / "main.js"), base],
        input=block,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print("theme-mode: hunk base theme leaks not closed (hunk-theme-leaks failed)", file=sys.stderr)
        return ""
    return proc.stdout.rstrip("\n")


def strip_hunk_marked_blocks(lines: list[str]) -> list[str]:
    result: list[str] = []
    idx = 0
    total = len(lines)
    while idx < total:
        if lines[idx] == HUNK_BLOCK_BEGIN:
            end_idx = -1
            for probe in range(idx + 1, total):
                if lines[probe] == HUNK_BLOCK_END:
                    end_idx = probe
                    break
            if end_idx != -1:
                idx = end_idx + 1
                continue
        result.append(lines[idx])
        idx += 1
    return result


def hunk_write_config(cfg_path: pathlib.Path, theme_val: str, trans_val: str, block: str) -> None:
    target = resolve_write_target(cfg_path)
    out_lines: list[str] = []
    if not target.is_file():
        out_lines = [f"theme = {theme_val}", f"transparent_background = {trans_val}"]
    else:
        existing = strip_hunk_marked_blocks(target.read_text(encoding="utf-8").splitlines())
        in_table = False
        seen_theme = False
        seen_trans = False
        for line in existing:
            if not in_table and re.match(r"^[ \t]*\[", line):
                if not seen_theme:
                    out_lines.append(f"theme = {theme_val}")
                    seen_theme = True
                if not seen_trans:
                    out_lines.append(f"transparent_background = {trans_val}")
                    seen_trans = True
                in_table = True
            if not in_table and re.match(r"^theme[ \t]*=", line):
                if not seen_theme:
                    out_lines.append(f"theme = {theme_val}")
                    seen_theme = True
                continue
            if not in_table and re.match(r"^transparent_background[ \t]*=", line):
                if not seen_trans:
                    out_lines.append(f"transparent_background = {trans_val}")
                    seen_trans = True
                continue
            out_lines.append(line)
        if not seen_theme:
            out_lines.append(f"theme = {theme_val}")
        if not seen_trans:
            out_lines.append(f"transparent_background = {trans_val}")
    if block:
        out_lines.append(HUNK_BLOCK_BEGIN)
        out_lines.extend(block.rstrip("\n").splitlines())
        out_lines.append(HUNK_BLOCK_END)
    write_atomic(cfg_path, "\n".join(out_lines) + "\n")


def hunk_apply(mode_data: dict) -> None:
    hunk_cfg = mode_data.get("hunk", {})
    base = hunk_cfg.get("base", "")
    custom = render_hunk_custom(hunk_cfg)
    if custom:
        theme_val = '"custom"'
    elif base:
        theme_val = f'"{base}"'
    else:
        return
    if "\nbackground " in custom:
        trans_val = "false"
        leaks = hunk_leak_scopes(base, custom)
        if leaks:
            custom = custom.rstrip("\n") + "\n" + leaks + "\n"
    else:
        trans_val = "true"
    hunk_write_config(home_dir() / ".config" / "hunk" / "config.toml", theme_val, trans_val, custom)


def delta_apply(mode: str, mode_data: dict) -> None:
    content = render_template("delta.gitconfig.tmpl", {"mode": mode})
    chrome = mode_data.get("hunk", {}).get("chrome", {})
    if chrome.get("addedBg"):
        diff_values = {
            **chrome,
            "addWord": chrome.get("addWord", chrome["addedBg"]),
            "remWord": chrome.get("remWord", chrome["removedBg"]),
        }
        content += render_template("delta-diff.gitconfig.tmpl", diff_values)
    write_atomic(home_dir() / ".config" / "delta" / "theme.gitconfig", content)


def quickshell_apply(family: str, mode: str, mode_data: dict) -> None:
    qs = mode_data.get("quickshell")
    if not qs:
        return
    payload = {"family": family, "mode": mode, **qs}
    write_atomic(home_dir() / ".cache" / "theme-quickshell.json", json.dumps(payload, indent=2) + "\n")


def collect_own_picker_dir_schemes() -> list[str]:
    schemes: list[str] = []
    for fam_name in list_families():
        data = load_palette(fam_name)
        nvim_top = data.get("nvim", {})
        if nvim_top.get("own_picker_dir"):
            cname = nvim_top.get("colors_name") or fam_name
            schemes.append(cname)
    return schemes


def nvim_apply(family: str, mode: str, family_data: dict, mode_data: dict) -> None:
    nvim_top = family_data.get("nvim", {})
    nvim_mode = mode_data.get("nvim", {})
    if not nvim_mode:
        return
    payload: dict = {
        "family": family,
        "mode": mode,
        "scheme": nvim_mode["scheme"],
        "accents": nvim_mode["accents"],
        "own_picker_dir_schemes": collect_own_picker_dir_schemes(),
    }
    if "colors_name" in nvim_top:
        payload["colors_name"] = nvim_top["colors_name"]
    if nvim_top.get("own_comment_contrast"):
        payload["own_comment_contrast"] = True
    if "globals" in nvim_top:
        payload["globals"] = nvim_top["globals"]
    if "setup" in nvim_mode:
        payload["setup"] = nvim_mode["setup"]
    post = nvim_mode.get("post") or nvim_top.get("post")
    if post:
        payload["post"] = post
    write_atomic(home_dir() / ".cache" / "theme-nvim.json", json.dumps(payload, indent=2) + "\n")


def apply_all(family: str, mode: str) -> None:
    family_data = load_palette(family)
    mode_data = family_data[mode]
    home = home_dir()
    nvim_apply(family, mode, family_data, mode_data)
    quickshell_apply(family, mode, mode_data)
    write_atomic(home / ".cache" / "theme-mode", mode + "\n")
    write_atomic(home / ".cache" / "theme-family", family + "\n")
    ghostty_apply(mode_data)
    claude_apply(family, mode, mode_data)
    starship_apply(family, mode, mode_data)
    herdr_apply(mode, mode_data)
    tuios_apply(family, mode, mode_data)
    hunk_apply(mode_data)
    delta_apply(mode, mode_data)
    print(f"{family} {mode}")


def apply_single(consumer: str, family: str, mode: str) -> None:
    family_data = load_palette(family)
    mode_data = family_data[mode]
    if consumer == "herdr":
        herdr_apply(mode, mode_data)
    elif consumer == "tuios":
        tuios_apply(family, mode, mode_data)
    elif consumer == "starship":
        starship_apply(family, mode, mode_data)
    elif consumer == "nvim":
        nvim_apply(family, mode, family_data, mode_data)
    elif consumer == "quickshell":
        quickshell_apply(family, mode, mode_data)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "toggle"

    if cmd in ("dark", "light"):
        apply_all(current_family(), cmd)
        return 0
    if cmd == "toggle":
        next_mode = "dark" if current_mode() == "light" else "light"
        apply_all(current_family(), next_mode)
        return 0
    if cmd == "use":
        family = args[1] if len(args) > 1 else ""
        if family not in list_families():
            print(f"unknown family: '{family}' (see: theme-mode list)", file=sys.stderr)
            return 2
        mode = args[2] if len(args) > 2 else current_mode()
        if mode not in ("dark", "light"):
            print(f"unknown mode: '{mode}' (use dark or light)", file=sys.stderr)
            return 2
        apply_all(family, mode)
        return 0
    if cmd == "list":
        for family in list_families():
            print(family)
        return 0
    if cmd == "status":
        print(f"{current_family()} {current_mode()}")
        return 0
    if cmd in ("herdr", "tuios", "starship", "nvim", "quickshell"):
        apply_single(cmd, current_family(), current_mode())
        return 0

    print(
        "usage: theme-mode [dark|light|toggle] | use <family> [mode] | list | status | herdr | tuios",
        file=sys.stderr,
    )
    return 2
