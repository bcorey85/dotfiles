"""Reads a repo's pytest options from the files pytest reads them from."""

import configparser
import contextlib
import os
import pathlib
import re

from command_words import without_flag_values
from toml_file import read_toml

DJANGO_SETTINGS = re.compile(r"DJANGO_SETTINGS_MODULE|--ds\b", re.IGNORECASE)
PYTEST_VALUE_OPTIONS = {
    "-c",
    "--config-file",
    "--maxfail",
    "-o",
    "--override-ini",
    "--tb",
    "--color",
    "--code-highlight",
    "--junitxml",
    "--junit-xml",
    "--junit-prefix",
    "--durations",
    "--durations-min",
    "--rootdir",
    "--basetemp",
    "--log-level",
    "--log-file",
    "--log-file-level",
    "--log-format",
    "--capture",
    "-r",
    "-p",
    "--log-cli-level",
    "--log-cli-format",
    "--log-cli-date-format",
    "--log-date-format",
    "--log-file-format",
    "--log-file-date-format",
    "--log-auto-indent",
    "--show-capture",
    "--verbosity",
    "--log-disable",
    "--log-file-mode",
    "--junitprefix",
    "-W",
    "--pythonwarnings",
    "--max-warnings",
    "--import-mode",
    "--assert",
}

# The file and the section of it that holds the pytest options, outside pyproject.toml.
INI_SECTIONS = (("pytest.ini", "pytest"), ("tox.ini", "pytest"), ("setup.cfg", "tool:pytest"))


def pytest_options(repo_dir):
    """The pytest option tables of the repo, one dict per config file that has one: pyproject.toml
    [tool.pytest.ini_options] (values as TOML typed them), then the pytest section of pytest.ini, tox.ini and
    setup.cfg (values as strings, names lower-cased). A file that cannot be parsed has none."""
    repo_dir = pathlib.Path(repo_dir)
    tables = []

    pyproject = read_toml(repo_dir / "pyproject.toml")
    options = pyproject.get("tool", {}).get("pytest", {}).get("ini_options")
    if isinstance(options, dict):
        tables.append(options)

    for name, section in INI_SECTIONS:
        config_file = repo_dir / name
        if not config_file.is_file():
            continue

        parser = configparser.ConfigParser(interpolation=None, strict=False)
        with contextlib.suppress(configparser.Error):
            parser.read_string(config_file.read_text())
        if parser.has_section(section):
            tables.append(dict(parser[section]))
    return tables


def has_django_settings(repo_dir):
    """True when pytest finds Django settings in the repo (DJANGO_SETTINGS_MODULE or the --ds option) in a pytest
    option table of pytest_options, or in the repo's conftest.py."""
    repo_dir = pathlib.Path(repo_dir)
    texts = [str(options) for options in pytest_options(repo_dir)]

    conftest = repo_dir / "conftest.py"
    if conftest.is_file():
        texts.append(conftest.read_text())
    return any(DJANGO_SETTINGS.search(text) for text in texts)


def pytest_testpaths(repo_dir):
    # The directories the repo's pytest config names as `testpaths`: pytest.ini, pyproject.toml
    # [tool.pytest.ini_options], tox.ini [pytest] and setup.cfg [tool:pytest]. Empty when none names any.
    testpaths = set()
    for options in pytest_options(repo_dir):
        value = options.get("testpaths", [])
        names = value.split() if isinstance(value, str) else [name for name in value if isinstance(name, str)]
        testpaths |= {os.path.normpath(name) for name in names}
    return testpaths


def configured_test_roots(repo_dir):
    # The paths that a test path may name to run the whole suite: the folders or files the pytest
    # `testpaths` name (globs expanded), else the top-level `tests` folder when it is a folder in the repo.
    repo_path = pathlib.Path(repo_dir)
    testpaths = pytest_testpaths(repo_dir)
    if not testpaths:
        return {"tests"} if (repo_path / "tests").is_dir() else set()

    roots = set()
    for testpath in testpaths:
        if os.path.isabs(testpath):
            continue
        matches = repo_path.glob(testpath)
        roots |= {os.path.normpath(match.relative_to(repo_path)) for match in matches if match.exists()}
    return roots


def pytest_scope_args(args):
    # --debug takes an optional filename, not the next option when the filename is omitted.
    kept = [
        word
        for i, word in enumerate(args)
        if word != "--debug" and not (i and args[i - 1] == "--debug" and not word.startswith("-"))
    ]
    return without_flag_values(kept, PYTEST_VALUE_OPTIONS)
