import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../.github/scripts"))
)
from repository_automation import TASK_RUNNERS, main


@patch("sys.argv", ["repository_automation.py"])
def test_main_empty_state(capsys):
    assert main() == 1
    captured = capsys.readouterr()
    assert "usage:" in captured.err
    assert "Available tasks:" in captured.err


@patch("sys.argv", ["repository_automation.py", "unknown-task"])
def test_main_unknown_task(capsys):
    assert main() == 1
    captured = capsys.readouterr()
    assert "Unknown task: unknown-task" in captured.out
    assert "Run with --help to see available tasks." in captured.out
    assert "Action: Verify the task name." in captured.out


@patch("sys.argv", ["repository_automation.py", "workflow-pdate"])
def test_main_unknown_task_with_suggestion(capsys: pytest.CaptureFixture[str]) -> None:
    assert main() == 1
    captured = capsys.readouterr()
    assert "Unknown task: workflow-pdate" in captured.out
    assert "Action: Did you mean 'workflow-updater'?" in captured.out


@patch("sys.argv", ["repository_automation.py", "enforc"])
def test_main_unknown_task_suggests_enforce(capsys: pytest.CaptureFixture[str]) -> None:
    assert main() == 1
    captured = capsys.readouterr()
    assert "Action: Did you mean 'enforce'?" in captured.out


@patch("sys.argv", ["repository_automation.py", "performance"])
def test_main_unknown_task_multiple_suggestions(capsys: pytest.CaptureFixture[str]) -> None:
    assert main() == 1
    captured = capsys.readouterr()
    assert "Unknown task: performance" in captured.out
    assert "Action: Did you mean 'performance-optimizer', 'enforce'?" in captured.out


@patch("sys.argv", ["repository_automation.py", "--help"])
def test_main_help_lists_runnable_examples(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "Examples:" in captured.out
    assert (
        "python .github/scripts/repository_automation.py quality-assurance"
        in captured.out
    )
    assert "(default: None)" not in captured.out


@patch("sys.argv", ["repository_automation.py", "enforce"])
def test_main_enforce_no_result_path(capsys):
    assert main() == 1
    captured = capsys.readouterr()
    assert "enforce requires a result path" in captured.out
    assert "Action: Provide the path to the result JSON file." in captured.out


@patch("sys.argv", ["repository_automation.py", "enforce", "path/to/result.json"])
@patch("repository_automation.enforce_result")
def test_main_enforce_with_result_path(mock_enforce_result):
    mock_enforce_result.return_value = 0
    assert main() == 0
    mock_enforce_result.assert_called_once_with("path/to/result.json")


@patch("sys.argv", ["repository_automation.py", "quality-assurance"])
@patch("repository_automation.load_config")
def test_main_valid_task(mock_load_config):
    mock_config = MagicMock()
    mock_load_config.return_value = mock_config

    # We mock the specific runner we are calling
    with patch.dict(TASK_RUNNERS, {"quality-assurance": MagicMock()}) as mock_runners:
        assert main() == 0
        mock_load_config.assert_called_once()
        mock_runners["quality-assurance"].assert_called_once_with(mock_config)
