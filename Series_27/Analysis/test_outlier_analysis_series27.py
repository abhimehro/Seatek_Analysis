import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Add the current directory to sys.path so we can import outlier_analysis_series27
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Mock dependencies that might be missing in the environment
try:
    import numpy as np
    import pandas as pd

    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False
    # Mock pandas
    pd = MagicMock()
    pd.DataFrame = MagicMock
    pd.Series = MagicMock
    sys.modules["pandas"] = pd

    # Mock numpy
    np = MagicMock()
    sys.modules["numpy"] = np

    # Mock matplotlib
    sys.modules["matplotlib"] = MagicMock()
    sys.modules["matplotlib.pyplot"] = MagicMock()

import pytest
from outlier_analysis_series27 import (
    _is_safe_path,
    _process_single_sheet,
    _sanitize_dataframe_for_export,
    apply_corrections,
    detect_outliers,
    main,
    parse_args,
    prepare_outliers_df,
    sanitize_cell,
    secure_filename,
    YearPairParseError,
)


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_prepare_outliers_df_real_year_pair_format():
    outliers = pd.DataFrame(
        {
            "Year_Pair": [
                "1996 (Y02) to 1995 (Y01)",
                "2014 (Y20) to 2013 (Y19)",
            ],
            "Sensor": ["Sensor 01", "Sensor 12"],
            "Difference": [0.5, -0.2],
        }
    )

    result = prepare_outliers_df(outliers)

    assert len(result) == 2
    assert result["next_year"].tolist() == [1996, 2014]
    assert result["sheet"].tolist() == ["Raw Data 1996", "Raw Data 2014"]
    assert result["Sensor"].tolist() == [1, 12]
    assert result["Difference"].tolist() == [0.5, -0.2]


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_prepare_outliers_df_rejects_malformed_year_pair(caplog):
    outliers = pd.DataFrame(
        {
            "Year_Pair": ["1996 (Y02) to 1995 (Y01)", "1996 to"],
            "Sensor": ["Sensor 01", "Sensor 02"],
            "Difference": [0.5, 0.2],
        }
    )

    with pytest.raises(ValueError, match="1 of 2"):
        prepare_outliers_df(outliers)

    assert "1 of 2" in caplog.text


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_prepare_outliers_df_bad_sensor_header_raises_plain_value_error():
    outliers = pd.DataFrame(
        {
            "Year_Pair": ["1996 (Y02) to 1995 (Y01)"],
            "Sensor": ["Sensor XX"],
            "Difference": [0.5],
        }
    )

    with pytest.raises(ValueError) as exc_info:
        prepare_outliers_df(outliers)

    assert not isinstance(exc_info.value, YearPairParseError)


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_prepare_outliers_df_rejects_legacy_year_pair_format():
    outliers = pd.DataFrame(
        {
            "Year_Pair": ["1996-1995"],
            "Sensor": ["Sensor 01"],
            "Difference": [0.5],
        }
    )

    with pytest.raises(ValueError, match="1 of 1"):
        prepare_outliers_df(outliers)


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_prepare_outliers_df_empty_input():
    result = prepare_outliers_df(pd.DataFrame())

    assert result.empty
    assert result.columns.tolist() == [
        "Year_Pair",
        "Sensor",
        "Difference",
        "next_year",
        "sheet",
    ]


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_main_exits_on_unparseable_year_pair(tmp_path):
    test_args = [
        "outlier_analysis_series27.py",
        "-i",
        "data.xlsx",
        "-o",
        str(tmp_path),
    ]
    diff_df = pd.DataFrame({"Year_Pair": ["1996 to"], "Sensor 01": [5.0]})

    with (
        patch.object(sys, "argv", test_args),
        patch(
            "outlier_analysis_series27._load_and_validate_file", return_value=b"data"
        ),
        patch("outlier_analysis_series27._read_excel_summary", return_value=diff_df),
        patch("outlier_analysis_series27.apply_corrections") as apply_corrections_mock,
    ):
        with pytest.raises(SystemExit) as exc_info:
            main()

    assert exc_info.value.code == 1
    apply_corrections_mock.assert_not_called()
    assert not (tmp_path / "corrections_summary.xlsx").exists()


@pytest.mark.skipif(
    not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
)
def test_detect_outliers_abs_real():
    df = pd.DataFrame({"Difference": [0.05, 0.15, -0.02, -0.2, 0.1]})
    # Method 'abs': Outliers are where abs(Difference) >= abs_thr
    result = detect_outliers(df, "abs", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)
    assert len(result) == 3
    assert all(result["Difference"].abs() >= 0.1)


@pytest.mark.skipif(
    not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
)
def test_detect_outliers_zscore_real():
    # Create a distribution where one value is far out
    data = [10, 10.1, 10.2, 10, 9.9, 10, 10, 10, 20]  # 20 is the outlier
    df = pd.DataFrame({"Difference": data})
    # Mean is ~11.1, Std is ~3.3. (20 - 11.1) / 3.3 = 2.69
    # If we set z_thr = 2.0, 20 should be an outlier.
    result = detect_outliers(df, "zscore", abs_thr=0.1, z_thr=2.0, iqr_fac=1.5)
    assert len(result) == 1
    assert result.iloc[0]["Difference"] == 20


class TestZscoreConstantSeries(unittest.TestCase):
    """Regression tests for z-score detection on constant and near-constant data."""

    @pytest.mark.skipif(
        not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
    )
    def test_zscore_constant_series(self):
        """Zero/NaN std (float64, float32, single-row) must not flag every row."""
        for dtype in ("float64", "float32"):
            flat = pd.DataFrame({"Difference": pd.Series([1.0, 1.0, 1.0], dtype=dtype)})
            result = detect_outliers(flat, "zscore", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)
            self.assertTrue(result.empty)
            self.assertEqual(list(result.columns), ["Difference"])

        single = pd.DataFrame({"Difference": [5.0]})
        single_result = detect_outliers(
            single, "zscore", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5
        )
        self.assertTrue(single_result.empty)


    @pytest.mark.skipif(
        not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
    )
    def test_zscore_fractional_constant(self):
        """Rounding error must not turn a fractional constant series into outliers."""
        flat = pd.DataFrame({"Difference": [0.1] * 7})
        with_missing = pd.concat(
            [flat, pd.DataFrame({"Difference": [float("nan")]})], ignore_index=True
        )
        for frame in (flat, with_missing):
            for threshold in (0.0, 0.5, 3.0):
                result = detect_outliers(
                    frame, "zscore", abs_thr=0.1, z_thr=threshold, iqr_fac=1.5
                )
                self.assertTrue(result.empty)
                self.assertEqual(list(result.columns), ["Difference"])


    @pytest.mark.skipif(
        not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
    )
    def test_zscore_small_nonzero_std(self):
        """A very small but nonzero standard deviation still detects outliers."""
        frame = pd.DataFrame({"Difference": [1e-14, 2e-14, 1e-14, 1e-14, 9e-14]})
        result = detect_outliers(frame, "zscore", abs_thr=0.1, z_thr=1.5, iqr_fac=1.5)
        self.assertEqual(list(result.index), [4])


@pytest.mark.skipif(
    not HAS_PANDAS, reason="Pandas not available, using mocks for logic check"
)
def test_detect_outliers_iqr_real():
    # IQR method
    data = [10, 10.1, 10.2, 10, 9.9, 10, 10, 10, 20]
    df = pd.DataFrame({"Difference": data})
    # Q1=10, Q3=10.1, IQR=0.1. Upper = 10.1 + 1.5*0.1 = 10.25. 20 is > 10.25
    result = detect_outliers(df, "iqr", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)
    assert len(result) == 1
    assert result.iloc[0]["Difference"] == 20


def test_detect_outliers_invalid_method():
    df = MagicMock()
    if HAS_PANDAS:
        df = pd.DataFrame({"Difference": [1, 2]})

    with pytest.raises(ValueError, match="Unknown method: invalid"):
        detect_outliers(df, "invalid", 0.1, 3.0, 1.5)


# Mocked tests for when pandas is missing or for pure logic verification
def test_detect_outliers_abs_mock():
    mock_df = MagicMock()
    mock_col = MagicMock()
    mock_df.__getitem__.return_value = mock_col

    # In the code: return df[col.abs() >= abs_thr]
    mock_abs = MagicMock()
    mock_col.abs.return_value = mock_abs

    # mock_abs >= 0.1
    mock_mask = MagicMock()
    mock_abs.__ge__.return_value = mock_mask

    detect_outliers(mock_df, "abs", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)

    mock_col.abs.assert_called_once()
    mock_abs.__ge__.assert_called_once_with(0.1)
    mock_df.__getitem__.assert_any_call("Difference")
    mock_df.__getitem__.assert_any_call(mock_mask)


def test_detect_outliers_zscore_mock():
    mock_df = MagicMock()
    mock_col = MagicMock()
    mock_df.__getitem__.return_value = mock_col

    # In code: return df[(col - col.mean()).abs() >= z_thr * col.std()]
    mock_mean = MagicMock()
    mock_col.mean.return_value = mock_mean
    mock_diff = MagicMock()
    mock_col.__sub__.return_value = mock_diff
    mock_abs = MagicMock()
    mock_diff.abs.return_value = mock_abs
    mock_std = MagicMock()
    mock_col.std.return_value = mock_std

    mock_mask = MagicMock()
    mock_abs.__ge__.return_value = mock_mask

    filtered_df = MagicMock()
    mock_df.__getitem__.side_effect = lambda key: (
        mock_col if key == "Difference" else filtered_df
    )

    result = detect_outliers(mock_df, "zscore", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)

    assert result is filtered_df
    mock_col.mean.assert_called_once()
    mock_col.std.assert_called_once()
    mock_col.__sub__.assert_called_with(mock_mean)
    mock_diff.abs.assert_called_once()
    mock_df.iloc.__getitem__.assert_not_called()


class TestZscoreMockZeroStd(unittest.TestCase):
    """Regression test for zero standard deviation with mocked data."""

    def test_zscore_mock_zero_std(self):
        """Zero numeric std returns df.iloc[0:0] without running the mask filter."""
        mock_df = MagicMock()
        mock_col = MagicMock()
        mock_df.__getitem__.return_value = mock_col
        mock_col.std.return_value = 0.0

        result = detect_outliers(mock_df, "zscore", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)

        self.assertIs(result, mock_df.iloc.__getitem__.return_value)
        mock_df.iloc.__getitem__.assert_called_once_with(slice(0, 0, None))


def test_detect_outliers_iqr_mock():
    mock_df = MagicMock()
    mock_col = MagicMock()
    mock_df.__getitem__.return_value = mock_col

    # In code:
    # q1, q3 = col.quantile([0.25, 0.75])
    # iqr = q3 - q1
    # lower, upper = q1 - iqr_fac * iqr, q3 + iqr_fac * iqr
    # return df[(col < lower) | (col > upper)]

    mock_col.quantile.return_value = [10, 20]  # q1, q3

    mock_lower_mask = MagicMock()
    mock_upper_mask = MagicMock()
    mock_col.__lt__.return_value = mock_lower_mask
    mock_col.__gt__.return_value = mock_upper_mask

    mock_or_mask = MagicMock()
    mock_lower_mask.__or__.return_value = mock_or_mask

    detect_outliers(mock_df, "iqr", abs_thr=0.1, z_thr=3.0, iqr_fac=1.5)

    mock_col.quantile.assert_called_once_with([0.25, 0.75])
    mock_col.__lt__.assert_called()
    mock_col.__gt__.assert_called()
    mock_lower_mask.__or__.assert_called_with(mock_upper_mask)
    mock_df.__getitem__.assert_any_call(mock_or_mask)


def test_secure_filename():
    assert (
        secure_filename("../../../outside/traversal_target")
        == "outside_traversal_target"
    )
    assert secure_filename("C:\\Windows\\System32") == "C__Windows_System32"
    assert secure_filename("..") == "unnamed"
    assert secure_filename(".hidden") == "hidden"
    assert secure_filename("valid-name_1.2.3") == "valid-name_1.2.3"
    assert secure_filename("Raw Data 2024") == "Raw Data 2024"
    assert secure_filename("") == "unnamed"


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_apply_corrections_path_traversal(tmp_path):
    # Create dummy outliers df with malicious sheet name
    outliers_df = pd.DataFrame(
        {
            "Year_Pair": ["2023-2024"],
            "Sensor": [1],
            "Difference": [0.5],
            "next_year": ["2024"],
            "sheet": ["../../../outside/traversal_target"],
        }
    )

    output_dir = str(tmp_path)

    with (
        patch("pandas.ExcelFile") as mock_excel,
        patch("pandas.read_excel") as mock_read,
    ):
        mock_xls = MagicMock()
        mock_xls.sheet_names = ["../../../outside/traversal_target"]
        mock_excel.return_value.__enter__.return_value = mock_xls

        mock_df_raw = MagicMock()
        mock_df_raw.empty = False
        mock_df_raw.columns = ["V1"]
        mock_df_raw.copy.return_value = mock_df_raw
        mock_read.return_value = {"../../../outside/traversal_target": mock_df_raw}

        # Exercise the real os.path.join / _is_safe_path defense-in-depth check
        result = apply_corrections(b"dummy", "dummy.xlsx", output_dir, outliers_df)

        # The MagicMock-based df_raw still records the to_excel call
        mock_df_raw.to_excel.assert_called()
        out_file = mock_df_raw.to_excel.call_args[0][0]
        filename = os.path.basename(out_file)
        assert "/" not in filename, f"Path traversal character / found in {filename}"
        assert "\\" not in filename, f"Path traversal character \\ found in {filename}"
        assert "outside_traversal_target" in filename

        # Defense-in-depth: resolved path must remain within output_dir
        assert os.path.realpath(out_file).startswith(os.path.realpath(output_dir)), (
            f"Output path {out_file} escapes {output_dir}"
        )

        # The corrections summary should also reference the safe path
        assert not result.empty
        assert result.iloc[0]["CorrectedFile"] == out_file


def test_parse_args_defaults():
    # Test parse_args with required -i argument and verify default options
    test_args = ["outlier_analysis_series27.py", "-i", "data.xlsx"]
    with patch.object(sys, "argv", test_args):
        args = parse_args()
        assert args.input == "data.xlsx"
        assert args.sheet_summary == "Year-to-Year Differences"
        assert args.method == "abs"
        assert args.threshold == 0.1
        assert args.zscore == 3.0
        assert args.iqr_factor == 1.5
        assert args.output == "output"


def test_parse_args_custom_values():
    # Test parse_args with all custom arguments supplied
    test_args = [
        "outlier_analysis_series27.py",
        "-i",
        "custom_data.xlsx",
        "-s",
        "Custom Differences",
        "-m",
        "zscore",
        "-t",
        "0.25",
        "-z",
        "2.5",
        "-q",
        "2.0",
        "-o",
        "custom_output",
    ]
    with patch.object(sys, "argv", test_args):
        args = parse_args()
        assert args.input == "custom_data.xlsx"
        assert args.sheet_summary == "Custom Differences"
        assert args.method == "zscore"
        assert args.threshold == 0.25
        assert args.zscore == 2.5
        assert args.iqr_factor == 2.0
        assert args.output == "custom_output"


def test_parse_args_no_args_exits(capsys):
    # Test parse_args exits with status 1 when len(sys.argv) == 1
    test_args = ["outlier_analysis_series27.py"]
    with patch.object(sys, "argv", test_args):
        with pytest.raises(SystemExit) as exc_info:
            parse_args()
        assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "usage:" in captured.err.lower() or "examples:" in captured.err.lower()


def test_parse_args_missing_required_input():
    # Test parse_args exits when required argument -i is missing but other arguments are present
    test_args = ["outlier_analysis_series27.py", "-m", "iqr"]
    with patch.object(sys, "argv", test_args):
        with pytest.raises(SystemExit) as exc_info:
            parse_args()
        assert exc_info.value.code == 2


def test_safe_path_valid_contained(tmp_path):
    """Test path containment for valid subpaths and exact base path."""
    base_dir = tmp_path / "basedir"
    base_dir.mkdir()
    child_file = base_dir / "report.xlsx"
    child_file.touch()
    nested_dir = base_dir / "sub" / "folder"
    nested_dir.mkdir(parents=True)
    nested_file = nested_dir / "data.csv"
    nested_file.touch()

    # Exact base path is considered contained
    assert _is_safe_path(str(base_dir), str(base_dir))
    # Directly contained file
    assert _is_safe_path(str(base_dir), str(child_file))
    # Deeply nested file
    assert _is_safe_path(str(base_dir), str(nested_file))
    # Relative path within base directory
    rel_path = os.path.join(str(base_dir), ".", "report.xlsx")
    assert _is_safe_path(str(base_dir), rel_path)


def test_safe_path_traversal(tmp_path):
    """Test that path traversal using parent directory dots is blocked."""
    base_dir = tmp_path / "basedir"
    base_dir.mkdir()

    # Direct parent traversal escape
    escape_path = str(base_dir / ".." / "escaped.txt")
    assert not _is_safe_path(str(base_dir), escape_path)

    # Multi-level parent traversal escape
    deep_escape = str(base_dir / "sub" / ".." / ".." / "etc" / "passwd")
    assert not _is_safe_path(str(base_dir), deep_escape)

    # Completely external path
    outside_dir = tmp_path / "other"
    outside_dir.mkdir()
    assert not _is_safe_path(str(base_dir), str(outside_dir))


def test_safe_path_sibling_prefix(tmp_path):
    """Test that sibling directories sharing prefix name are rejected."""
    # basedir: /tmp/.../base
    # sibling: /tmp/.../base_evil (starts with prefix but not inside)
    base_dir = tmp_path / "data"
    base_dir.mkdir()
    sibling_dir = tmp_path / "data_extra"
    sibling_dir.mkdir()
    sibling_file = sibling_dir / "leak.txt"
    sibling_file.touch()

    assert not _is_safe_path(str(base_dir), str(sibling_file))
    assert not _is_safe_path(str(base_dir), str(sibling_dir))


def test_safe_path_null_byte(tmp_path):
    """Test that null byte injection in either argument is rejected."""
    base_dir = tmp_path / "basedir"
    base_dir.mkdir()

    # Null byte in target path
    assert not _is_safe_path(str(base_dir), f"{base_dir}/file.xlsx\0.evil")
    assert not _is_safe_path(str(base_dir), "\0/etc/passwd")

    # Null byte in base directory
    valid_file = str(base_dir / "test.txt")
    assert not _is_safe_path(f"{base_dir}\0", valid_file)


def test_safe_path_symlink(tmp_path):
    """Test symlinks resolving outside versus inside basedir."""
    base_dir = tmp_path / "basedir"
    base_dir.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    secret_file = outside_dir / "secret.txt"
    secret_file.touch()

    # Symlink inside basedir pointing to outside target should be rejected
    symlink_escape = base_dir / "symlink_to_secret"
    try:
        os.symlink(str(secret_file), str(symlink_escape))
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation not supported in this environment")

    assert not _is_safe_path(str(base_dir), str(symlink_escape))

    # Symlink inside basedir pointing to inside target should be accepted
    internal_file = base_dir / "internal.txt"
    internal_file.touch()
    internal_symlink = base_dir / "symlink_to_internal"
    os.symlink(str(internal_file), str(internal_symlink))

    assert _is_safe_path(str(base_dir), str(internal_symlink))


def test_parse_args_invalid_method():
    # Test parse_args exits when invalid choice for -m is provided
    test_args = [
        "outlier_analysis_series27.py",
        "-i",
        "data.xlsx",
        "-m",
        "invalid_method",
    ]
    with patch.object(sys, "argv", test_args):
        with pytest.raises(SystemExit) as exc_info:
            parse_args()
        assert exc_info.value.code == 2


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_sanitize_formula_triggers():
    """Leading formula trigger characters must be neutralized (CWE-1236)."""
    assert sanitize_cell("=cmd|/c calc") == "'=cmd|/c calc"  # nosec B101
    assert sanitize_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"  # nosec B101
    assert sanitize_cell("-2+3|cmd") == "'-2+3|cmd"  # nosec B101
    assert sanitize_cell("@SUM(A1)") == "'@SUM(A1)"  # nosec B101
    # Control-character smuggling (newline, tab, CR)
    assert sanitize_cell("\n=HYPERLINK('http://evil')") == (
        "'\n=HYPERLINK('http://evil')"
    )  # nosec B101
    assert sanitize_cell("\t=1+1") == "'\t=1+1"  # nosec B101
    assert sanitize_cell("\r=1+1") == "'\r=1+1"  # nosec B101


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_sanitize_cell_passthrough():
    """Non-formula values pass through sanitize_cell unchanged."""
    assert sanitize_cell("normal value") == "normal value"  # nosec B101
    # Trigger char must be leading; embedded equals are fine
    assert sanitize_cell("a = b") == "a = b"  # nosec B101
    assert sanitize_cell(42) == 42  # nosec B101
    assert sanitize_cell(3.14) == 3.14  # nosec B101
    assert sanitize_cell(None) is None  # nosec B101
    assert not sanitize_cell("")  # nosec B101


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_sanitize_dataframe_export():
    """DataFrame export sanitization covers formulas and passthrough."""
    frame = pd.DataFrame(
        {
            "a": ["=cmd", "normal", 42, None, "+SUM(A1)", "\n=1+1"],
            "b": ["plain", "-1", "text", 0, "@x", "ok"],
        }
    )
    out = _sanitize_dataframe_for_export(frame)
    assert out["a"][0] == "'=cmd"  # nosec B101
    assert out["a"][1] == "normal"  # nosec B101
    assert out["a"][2] == 42  # nosec B101
    assert out["a"][4] == "'+SUM(A1)"  # nosec B101
    assert out["a"][5] == "'\n=1+1"  # nosec B101
    assert out["b"][1] == "'-1"  # nosec B101
    assert out["b"][4] == "'@x"  # nosec B101
    # Non-DataFrame objects pass through unchanged
    sentinel = object()
    assert _sanitize_dataframe_for_export(sentinel) is sentinel  # nosec B101


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_process_single_sheet_empty(tmp_path):
    """An empty sheet returns None before any output path is built."""
    df_empty = pd.DataFrame()
    group = pd.DataFrame(
        {
            "Year_Pair": ["2023-2024"],
            "Sensor": [1],
            "Difference": [0.5],
            "next_year": ["2024"],
        }
    )
    result = _process_single_sheet(
        df_empty, "EmptySheet", group, "input.xlsx", str(tmp_path)
    )
    assert result is None  # nosec B101


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_process_single_sheet_success(tmp_path):
    """Time column dropped, offsets applied, corrections frame and export."""
    output_dir = str(tmp_path)
    input_path = "test_run.xlsx"
    sheet = "Raw Data 2024"

    df_raw = pd.DataFrame(
        {
            "V1": [10.0, 20.0],
            "V2": [5.0, 15.0],
            "Time": ["12:00:00", "12:01:00"],
        }
    )
    group = pd.DataFrame(
        {
            "Year_Pair": ["2023-2024", "2023-2024"],
            "Sensor": [1, 2],
            "Difference": [0.5, -0.2],
            "next_year": ["2024", "2024"],
        }
    )

    with patch.object(pd.DataFrame, "to_excel") as mock_to_excel:
        corrections = _process_single_sheet(
            df_raw, sheet, group, input_path, output_dir
        )

        # "Time" column should be deleted from df_raw
        assert "Time" not in df_raw.columns  # nosec B101
        assert list(df_raw.columns) == ["V1", "V2"]  # nosec B101

        # Differences subtracted: V1 -> -0.5, V2 -> -(-0.2) = +0.2
        assert df_raw["V1"].tolist() == [9.5, 19.5]  # nosec B101
        assert df_raw["V2"].tolist() == [5.2, 15.2]  # nosec B101

        # Corrections DataFrame validation
        assert corrections is not None  # nosec B101
        assert len(corrections) == 2  # nosec B101
        assert corrections["Year_Pair"].tolist() == ["2023-2024", "2023-2024"]  # nosec B101
        assert corrections["Sensor"].tolist() == [1, 2]  # nosec B101
        assert corrections["OrigDiff"].tolist() == [0.5, -0.2]  # nosec B101
        assert corrections["OffsetApplied"].tolist() == [-0.5, 0.2]  # nosec B101

        expected_outfile = os.path.join(
            output_dir, "test_run_2024_Raw Data 2024_corrected.xlsx"
        )
        assert corrections["CorrectedFile"].tolist() == [  # nosec B101
            expected_outfile,
            expected_outfile,
        ]

        # Verify to_excel was called with expected arguments
        mock_to_excel.assert_called_once_with(
            expected_outfile, sheet_name=sheet, index=False
        )


@pytest.mark.skipif(not HAS_PANDAS, reason="Pandas not available")
def test_process_single_sheet_unsafe_path(tmp_path):
    """An unsafe output path (_get_safe_output_path -> None) skips the sheet."""
    output_dir = str(tmp_path)
    input_path = "test_run.xlsx"
    sheet = "Sheet1"

    df_raw = pd.DataFrame({"V1": [10.0]})
    group = pd.DataFrame(
        {
            "Year_Pair": ["2023-2024"],
            "Sensor": [1],
            "Difference": [0.5],
            "next_year": ["2024"],
        }
    )

    # Patch _get_safe_output_path to simulate an unsafe path detection
    with patch(
        "outlier_analysis_series27._get_safe_output_path", return_value=None
    ) as mock_safe_path:
        result = _process_single_sheet(df_raw, sheet, group, input_path, output_dir)
        assert result is None  # nosec B101
        mock_safe_path.assert_called_once_with(input_path, output_dir, "2024", sheet)


def test_process_single_sheet_mock():
    """Empty-frame branch with a mocked DataFrame (runs without pandas)."""
    # Verify logic branches using mocks when pandas is mocked
    mock_df_empty = MagicMock()
    mock_df_empty.empty = True
    # output_dir is a placeholder, not a temp path: the empty-frame branch
    # returns before _get_safe_output_path ever sees it. A real /tmp here would
    # trip bandit B108 for a directory that is never touched.
    assert (  # nosec B101
        _process_single_sheet(
            mock_df_empty, "Sheet1", MagicMock(), "in.xlsx", "/never-written"
        )
        is None
    )
