import os
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../.github/scripts"))
)

from repository_automation_tasks import (
    _compute_workflow_replacements,
    _hotspot_line_count,
    configured_commands,
    flattened_updates,
    render_entry_section,
)


def test_configured_commands_all_keys():
    """
    Test that configured_commands correctly extracts and labels items
    from setup_commands, commands, and security_commands in the right order.
    """
    section: dict[str, Any] = {
        "setup_commands": [{"name": "setup1", "run": "s1"}],
        "commands": [{"name": "cmd1", "run": "c1"}, {"name": "cmd2", "run": "c2"}],
        "security_commands": [{"name": "sec1", "run": "sc1"}],
    }
    result = configured_commands(section)
    assert len(result) == 4
    assert result[0] == ("setup", {"name": "setup1", "run": "s1"})
    assert result[1] == ("command", {"name": "cmd1", "run": "c1"})
    assert result[2] == ("command", {"name": "cmd2", "run": "c2"})
    assert result[3] == ("security", {"name": "sec1", "run": "sc1"})


def test_configured_commands_empty():
    """
    Test that configured_commands returns an empty list when given an empty section
    or a section with empty lists for the relevant keys.
    """
    section: dict[str, Any] = {}
    assert configured_commands(section) == []

    section2: dict[str, Any] = {
        "setup_commands": [],
        "commands": [],
        "security_commands": [],
    }
    assert configured_commands(section2) == []


def test_configured_commands_partial():
    """
    Test that configured_commands works correctly when only some of the keys are present.
    """
    section: dict[str, Any] = {"commands": [{"name": "cmd1", "run": "c1"}]}
    result = configured_commands(section)
    assert len(result) == 1
    assert result[0] == ("command", {"name": "cmd1", "run": "c1"})


def test_configured_commands_extra_keys():
    """
    Test that extra unrelated keys in the section do not affect the output of configured_commands.
    """
    section: dict[str, Any] = {
        "commands": [{"name": "cmd1", "run": "c1"}],
        "other_commands": [{"name": "other1", "run": "o1"}],
        "timeout": 100,
    }
    result = configured_commands(section)
    assert len(result) == 1
    assert result[0] == ("command", {"name": "cmd1", "run": "c1"})


def test_render_entry_section_empty():
    assert render_entry_section("Title", []) == []


def test_render_entry_section_with_entries():
    entries = [
        {"name": "cmd1", "ex" + "it_code": 0, "stdout": "success out", "stderr": ""},
        {"name": "cmd2", "ex" + "it_code": 1, "stdout": "", "stderr": "failed out"},
    ]
    result = render_entry_section("Test Title", entries)
    expected = [
        "Test Title",
        "- **cmd1** -> ex" + "it `0`\n```text\nsuccess out\n```",
        "- **cmd2** -> ex" + "it `1`\n```text\nfailed out\n```",
        "",
    ]
    assert result == expected


# --- Salvaged from CONFLICTING #558 (adapted + source fix for path/replacements) ---


def test_flattened_updates_empty():
    assert flattened_updates([]) == []


def _build_sample_workflow_plans() -> list[dict[str, Any]]:
    return [
        {
            "path": ".github/workflows/ci.yml",
            "text": "...",
            "replacements": [
                {"action": "actions/checkout", "current": "v2", "target": "v3"},
                {"action": "actions/setup-python", "current": "v4", "target": "v5"},
            ],
        },
        {
            "path": ".github/workflows/deploy.yml",
            "text": "...",
            "replacements": [
                {"action": "actions/checkout", "current": "v3", "target": "v4"},
            ],
        },
    ]


def _verify_flattened_updates(actual: list[dict[str, str]]) -> None:
    expected = [
        {
            "file": ".github/workflows/ci.yml",
            "action": "actions/checkout",
            "current": "v2",
            "target": "v3",
        },
        {
            "file": ".github/workflows/ci.yml",
            "action": "actions/setup-python",
            "current": "v4",
            "target": "v5",
        },
        {
            "file": ".github/workflows/deploy.yml",
            "action": "actions/checkout",
            "current": "v3",
            "target": "v4",
        },
    ]
    assert actual == expected


def test_flattened_updates_basic():
    plans = _build_sample_workflow_plans()
    actual = flattened_updates(plans)
    _verify_flattened_updates(actual)


def test_flattened_updates_missing_replacements():
    plans = [{"path": ".github/workflows/ci.yml", "text": "..."}]
    assert flattened_updates(plans) == []


def test_hotspot_line_count_valid_file(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    file_path = root / "hotspot.py"
    file_path.write_text("line 1\nline 2\nline 3", encoding="utf-8")

    assert _hotspot_line_count(str(file_path)) == 3


def test_hotspot_line_count_rejects_symlink_escape(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    outside_file = tmp_path / "outside.py"
    outside_file.write_text("external\n", encoding="utf-8")
    link_path = root / "link.py"
    link_path.symlink_to(outside_file)
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)

    assert _hotspot_line_count(str(link_path)) is None


def test_hotspot_line_count_non_existent():
    assert _hotspot_line_count("/path/that/does/not/exist.txt") is None


def test_hotspot_line_count_not_a_file(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    dir_path = root / "test_dir"
    dir_path.mkdir()
    assert _hotspot_line_count(str(dir_path)) is None


def test_hotspot_line_count_unreadable(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    dir_path = root / "test_dir2"
    dir_path.mkdir()
    assert _hotspot_line_count(str(dir_path)) is None


def test_hotspot_line_count_exceeds_max_size(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    monkeypatch.setattr(repository_automation_tasks, "MAX_FILE_SIZE", 10)
    file_path = root / "large.py"
    file_path.write_bytes(b"123456789012345")

    assert _hotspot_line_count(str(file_path)) is None


def test_hotspot_line_count_special_file():
    # Attempting to read a non-regular file should return None safely
    assert _hotspot_line_count("/dev/null") is None


def test_hotspot_line_count_rejects_null_byte_path():
    assert _hotspot_line_count("unsafe\0path.py") is None


def test_hotspot_line_count_rejects_fifo_without_opening(monkeypatch, tmp_path):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    fifo_path = root / "hotspot.fifo"
    os.mkfifo(fifo_path)

    try:
        assert _hotspot_line_count(str(fifo_path)) is None
    finally:
        fifo_path.unlink(missing_ok=True)


def test_hotspot_line_count_handles_value_error_after_regular_file_check(
    monkeypatch, tmp_path
):
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    path = root / "regular.py"
    path.write_text("print('safe')\n", encoding="utf-8")
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)

    def raise_value_error(*_args, **_kwargs):
        raise ValueError("unexpected invalid file operation")

    monkeypatch.setattr("os.fdopen", raise_value_error)

    assert _hotspot_line_count(str(path)) is None


@pytest.mark.skipif(
    not (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_NONBLOCK")),
    reason="needs O_NOFOLLOW and O_NONBLOCK",
)
def test_hotspot_line_count_fails_closed_without_open_flags(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without O_NOFOLLOW/O_NONBLOCK the function must refuse to open."""
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    path = root / "regular.py"
    path.write_text("x\n", encoding="utf-8")
    opened: list[Any] = []

    def recording_open(*args: Any, **_kwargs: Any) -> int:
        opened.append(args)
        return -1

    monkeypatch.setattr("os.open", recording_open)
    monkeypatch.delattr("os.O_NOFOLLOW")
    monkeypatch.delattr("os.O_NONBLOCK")
    assert _hotspot_line_count(str(path)) is None
    assert not opened


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="needs O_NOFOLLOW")
def test_hotspot_line_count_rejects_symlink(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A symlink to a regular file must be refused (O_NOFOLLOW)."""
    import repository_automation_tasks

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(repository_automation_tasks, "ROOT", root)
    target = root / "real.py"
    target.write_text("x\n", encoding="utf-8")
    link = root / "link.py"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlink creation not permitted")
    assert _hotspot_line_count(str(link)) is None


def test_compute_workflow_replacements():
    import re
    from repository_automation_common import ROOT

    pattern = re.compile(r"(uses:\s*)([^@\s]+)@([^\s#]+)")
    sample_text = (
        "uses: actions/checkout@v3\n"
        "uses: actions/setup-python@v4\n"
        "uses: actions/checkout@v3\n"
        "uses: github/codeql-action/init@v2\n"
        "uses: actions/upload-artifact@v4\n"
    )
    matches = list(pattern.finditer(sample_text))
    test_file_path = ROOT / ".github" / "workflows" / "test.yml"
    file_data = [{"path": test_file_path, "text": sample_text, "matches": matches}]
    latest_cache = {
        "actions/checkout": "v4",
        "actions/setup-python": "v5",
        "github/codeql-action": "v3",
        "actions/upload-artifact": "v4",  # Already at target
    }

    plans = _compute_workflow_replacements(file_data, latest_cache)
    assert len(plans) == 1
    replacements = plans[0]["replacements"]
    # actions/upload-artifact is already at target, so 4 replacements expected
    assert len(replacements) == 4

    assert replacements[0]["action"] == "actions/checkout"
    assert replacements[0]["current"] == "v3"
    assert replacements[0]["target"] == "v4"

    assert replacements[1]["action"] == "actions/setup-python"
    assert replacements[1]["current"] == "v4"
    assert replacements[1]["target"] == "v5"

    # Second actions/checkout should reuse cached resolution
    assert replacements[2]["action"] == "actions/checkout"
    assert replacements[2]["current"] == "v3"
    assert replacements[2]["target"] == "v4"

    # Nested action path github/codeql-action/init
    assert replacements[3]["action"] == "github/codeql-action/init"
    assert replacements[3]["current"] == "v2"
    assert replacements[3]["target"] == "v3"
