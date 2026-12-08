# Copyright 2023-2026 SSH-MITM Dev-Team. All rights reserved.
"""Tests for the ``python -m appimage.ctl`` command line parser.

The build-configuration options belong to the commands.  Defining them on the
program *and* on its commands makes ``argparse`` overwrite a value given before
the command with the command's default, so the option was silently ignored
(CPython bpo-9351; see ``_parse_args``).  These tests pin the replacement
behaviour: every option works after every command it belongs to, and an option
before the command is a clear error instead of being dropped.
"""

import re

import pytest

from appimage.ctl.__main__ import _parse_args

# (flag, dest, value or None for a flag, expected value in the namespace)
_COMMON_OPTIONS = [
    ("--app", "app", "myapp", "myapp"),
    ("--entry-point", "entry_point", "myapp:main", "myapp:main"),
    ("--python", "python", "3.15", "3.15"),
    ("--python-date", "python_date", "20261201", "20261201"),
    ("--extras", "extras", "web", ["web"]),
    ("--package", "packages", "pkg==1", ["pkg==1"]),
    ("--project-dir", "project_dir", "/some/dir", "/some/dir"),
    ("--appimagetool", "appimagetool", "/bin/tool", "/bin/tool"),
    ("--appimagetool-version", "appimagetool_version", "13", "13"),
    ("--appimagetool-sha256", "appimagetool_sha256", "ab" * 32, "ab" * 32),
    ("--python-archive", "python_archive", "/tmp/py.tar.gz", "/tmp/py.tar.gz"),
    ("--python-sha256", "python_sha256", "cd" * 32, "cd" * 32),
    ("--appimage-version", "appimage_version", "4.1.0", "4.1.0"),
    ("--appimage-sha256", "appimage_sha256", "ef" * 32, "ef" * 32),
    ("--runtime-file", "runtime_file", "/tmp/runtime", "/tmp/runtime"),
    ("--runtime-sha256", "runtime_sha256", "01" * 32, "01" * 32),
    ("--verify-downloads", "verify_downloads", None, True),
    ("--require-zsyncmake", "require_zsyncmake", None, True),
    ("--pylock", "pylock", "pylock.toml", "pylock.toml"),
    ("--require-pylock", "require_pylock", None, True),
    ("--build-pylock", "build_pylock", "build.toml", "build.toml"),
    ("--require-build-pylock", "require_build_pylock", None, True),
    ("--reproducible", "reproducible", None, True),
]
_LOCK_ONLY_OPTION = ("--uploaded-prior-to", "uploaded_prior_to", "P7D", "P7D")
_DEFAULTS = {
    "app": None,
    "entry_point": None,
    "python": None,
    "python_date": None,
    "extras": None,
    "packages": None,
    "project_dir": ".",
    "appimagetool": None,
    "appimagetool_version": None,
    "appimagetool_sha256": None,
    "python_archive": None,
    "python_sha256": None,
    "appimage_version": None,
    "appimage_sha256": None,
    "runtime_file": None,
    "runtime_sha256": None,
    "verify_downloads": False,
    "require_zsyncmake": False,
    "pylock": None,
    "require_pylock": False,
    "build_pylock": None,
    "require_build_pylock": False,
    "reproducible": False,
}
_COMMANDS = [
    "build",
    "check",
    "init",
    "lock",
    "enable-reproducible",
    "build-appdir",
    "update-tools",
]
_LOCK_COMMANDS = ["lock", "enable-reproducible"]


def _defaults_for(command: str) -> dict[str, object]:
    defaults: dict[str, object] = dict(_DEFAULTS)
    if command in _LOCK_COMMANDS:
        defaults[_LOCK_ONLY_OPTION[1]] = None
    return defaults


def _argv(flag: str, value: str | None) -> list[str]:
    return [flag] if value is None else [flag, value]


@pytest.mark.parametrize("command", _COMMANDS)
@pytest.mark.parametrize(("flag", "dest", "value", "expected"), _COMMON_OPTIONS)
def test_every_option_works_after_every_command(
    command: str,
    flag: str,
    dest: str,
    value: str | None,
    expected: object,
) -> None:
    args = _parse_args([command, *_argv(flag, value)])

    assert args.command == command
    assert getattr(args, dest) == expected
    # Nothing else changed.
    others = {
        key: val for key, val in vars(args).items() if key not in {dest, "command"}
    }
    assert others == {
        key: val for key, val in _defaults_for(command).items() if key != dest
    }


@pytest.mark.parametrize("command", _COMMANDS)
@pytest.mark.parametrize(("flag", "dest", "value", "expected"), _COMMON_OPTIONS)
def test_an_option_before_the_command_is_an_error_not_silently_ignored(
    command: str,
    flag: str,
    dest: str,
    value: str | None,
    expected: object,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args([*_argv(flag, value), command])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert f"{flag} must come after the command" in error
    assert f"build {flag}" in error


def test_a_repeated_option_collects_every_value() -> None:
    args = _parse_args(
        ["build", "--package", "a==1", "--package", "b==2", "--extras", "x"]
    )

    assert args.packages == ["a==1", "b==2"]
    assert args.extras == ["x"]


def test_options_can_be_combined_and_follow_each_other_freely() -> None:
    args = _parse_args(
        [
            "build",
            "--reproducible",
            "--python",
            "3.15",
            "--require-pylock",
            "--app",
            "x",
        ],
    )

    assert (args.reproducible, args.python, args.require_pylock, args.app) == (
        True,
        "3.15",
        True,
        "x",
    )


@pytest.mark.parametrize("command", _COMMANDS)
def test_without_options_every_command_gets_the_defaults(command: str) -> None:
    args = _parse_args([command])

    assert vars(args) == {**_defaults_for(command), "command": command}


@pytest.mark.parametrize("command", _LOCK_COMMANDS)
def test_uploaded_prior_to_is_accepted_by_the_lock_commands(command: str) -> None:
    flag, dest, value, expected = _LOCK_ONLY_OPTION

    assert getattr(_parse_args([command, flag, value]), dest) == expected
    assert getattr(_parse_args([command]), dest) is None


@pytest.mark.parametrize("command", [c for c in _COMMANDS if c not in _LOCK_COMMANDS])
def test_uploaded_prior_to_is_rejected_by_the_other_commands(
    command: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args([command, "--uploaded-prior-to", "P7D"])

    assert exc_info.value.code == 2
    assert "unrecognized arguments: --uploaded-prior-to" in capsys.readouterr().err


def test_an_option_before_the_command_is_rejected_even_without_a_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args(["--python", "3.15"])

    assert exc_info.value.code == 2
    assert "--python must come after the command" in capsys.readouterr().err


def test_a_missing_command_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args([])

    assert exc_info.value.code == 2
    assert "required: COMMAND" in capsys.readouterr().err


def test_an_unknown_command_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args(["frobnicate"])

    assert exc_info.value.code == 2
    assert "invalid choice: 'frobnicate'" in capsys.readouterr().err


def test_an_unknown_option_after_a_command_is_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args(["build", "--no-such-option"])

    assert exc_info.value.code == 2
    assert "unrecognized arguments: --no-such-option" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_program_help_lists_the_commands_and_where_options_go(
    flag: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args([flag])

    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    for command in _COMMANDS:
        assert command in output
    assert "Options go after the command" in " ".join(output.split())
    # The program itself takes no options besides -h.
    assert output.startswith("usage: python -m appimage.ctl [-h] COMMAND ...\n")


@pytest.mark.parametrize("command", _COMMANDS)
def test_command_help_lists_exactly_the_options_the_command_accepts(
    command: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        _parse_args([command, "--help"])

    assert exc_info.value.code == 0
    # The usage synopsis names every option as "[--flag ...]"; the help texts
    # also mention other tools' flags, which must not count.
    usage = capsys.readouterr().out.split("\n\n", maxsplit=1)[0]
    listed = set(re.findall(r"\[(--[a-z0-9-]+)", usage))
    expected = {flag for flag, *_ in _COMMON_OPTIONS}
    if command in _LOCK_COMMANDS:
        expected.add(_LOCK_ONLY_OPTION[0])
    assert listed == expected


def test_command_options_are_read_from_sys_argv_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.argv", ["ctl", "build", "--python", "3.15"])

    assert _parse_args().python == "3.15"
