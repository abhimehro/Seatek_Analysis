#!/usr/bin/env python3
import argparse
import logging
import math
import numbers
import os
import re
import sys
from io import BytesIO

import matplotlib.pyplot as plt
import pandas as pd

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
LOGGER = logging.getLogger(__name__)


class CustomHelpFormatter(
    argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter
):
    pass


def parse_args():
    parser = argparse.ArgumentParser(
        description="🌊 Series 27 Outlier Analysis and Correction\n\nAnalyzes Seatek sensor data for outliers across year-to-year differences.",
        formatter_class=CustomHelpFormatter,
        epilog="Examples:\n  python outlier_analysis_series27.py -i data.xlsx -o output_dir\n  python outlier_analysis_series27.py -i data.xlsx -m zscore -z 2.5",
    )
    parser.add_argument(
        "-i",
        "--input",
        required=True,
        help="Path to Seatek Comprehensive Analysis workbook",
    )
    parser.add_argument(
        "-s",
        "--sheet_summary",
        default="Year-to-Year Differences",
        help="Summary sheet name containing year-to-year diffs",
    )
    parser.add_argument(
        "-m",
        "--method",
        choices=["abs", "zscore", "iqr"],
        default="abs",
        help="Outlier detection method: abs (|Δ|>=thr), zscore, or iqr",
    )
    parser.add_argument(
        "-t",
        "--threshold",
        type=float,
        default=0.1,
        help="Threshold for absolute method (cm)",
    )
    parser.add_argument(
        "-z",
        "--zscore",
        type=float,
        default=3.0,
        help="Z-score threshold for zscore method",
    )
    parser.add_argument(
        "-q", "--iqr_factor", type=float, default=1.5, help="IQR factor for iqr method"
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output",
        help="Directory to save corrected files and summaries",
    )

    if len(sys.argv) == 1:
        parser.print_help(sys.stderr)
        sys.exit(1)

    return parser.parse_args()


_MAX_FILENAME_LEN = 128

# ⚡ Bolt: Pre-compile regex for secure_filename to avoid compilation overhead on every call
SECURE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9_\.\- ]")
YEAR_PAIR_PATTERN = re.compile(
    r"^\s*(\d{4})\s*\(Y\d{2}\)\s+to\s+(\d{4})\s*\(Y\d{2}\)\s*$"
)


class YearPairParseError(ValueError):
    """Raised when Year_Pair values do not match '<year> (Yxx) to <year> (Yxx)'."""


def secure_filename(filename: str) -> str:
    """Sanitize a string to be used as a safe filename.

    Applies an ASCII-only allowlist, strips leading dots/dashes to prevent
    hidden files and option-injection, and caps the length to avoid
    exceeding filesystem limits when combined with other path components.
    """
    filename = str(filename)
    filename = filename.replace("/", "_").replace("\\", "_")
    filename = SECURE_FILENAME_PATTERN.sub("_", filename)
    filename = filename.strip("._- ")
    # SECURITY: Cap length to avoid OS filename limits (255 on most filesystems)
    # when combined with the input basename and other components in the output path.
    if len(filename) > _MAX_FILENAME_LEN:
        filename = filename[:_MAX_FILENAME_LEN].rstrip("._- ")
    return filename if filename else "unnamed"


# Characters that mark a cell as a formula in Excel/Sheets/LibreOffice.
# A leading apostrophe is the standard neutralizer: it forces the cell to
# be treated as text by every major spreadsheet application.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\v", "\f")


def sanitize_cell(value):
    """Neutralize spreadsheet formula injection (CWE-1236) in cell values."""
    if not isinstance(value, str):
        return value
    if value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _sanitize_dataframe_for_export(frame):
    """Return a formula-injection-safe DataFrame copy for Excel export."""
    if isinstance(frame, pd.DataFrame):
        # Lazy getattr: frame.applymap no longer exists on pandas >= 2.1 (and
        # eager evaluation of the default would raise AttributeError before
        # the fallback could be used), so resolve the method lazily.
        sanitize = getattr(frame, "map", None) or frame.applymap
        return sanitize(sanitize_cell)
    return frame


def _is_zero_or_nan_std(std, col=None) -> bool:
    """
    Return True for constant series or a zero/NaN numeric standard deviation.

    Handles Python int/float as well as NumPy/pandas scalar types (e.g.
    np.float32) while leaving non-numeric mocks unaffected.
    """
    if isinstance(std, bool) or not isinstance(std, numbers.Real):
        return False
    value = float(std)
    if math.isnan(value) or math.isclose(value, 0.0):
        return True
    # Check the values themselves: rounding can give a constant floating-point
    # series a tiny nonzero standard deviation.
    if col is not None and isinstance(col, pd.Series):
        return col.nunique(dropna=True) <= 1
    return False


def detect_outliers(df, method, abs_thr, z_thr, iqr_fac):
    """Detects outliers in a DataFrame based on a specified method.

    Args:
        df (pd.DataFrame): DataFrame containing a 'Difference' column to check for outliers.
        method (str): The outlier detection method. Choices: 'abs', 'zscore', 'iqr'.
        abs_thr (float): Absolute threshold for the 'abs' method.
                         Outliers are where abs(Difference) >= abs_thr.
        z_thr (float): Z-score threshold for the 'zscore' method.
                       Outliers are where abs(Z-score of Difference) >= z_thr.
        iqr_fac (float): IQR factor for the 'iqr' method.
                         Outliers are < Q1 - iqr_fac * IQR or > Q3 + iqr_fac * IQR.

    Returns:
        pd.DataFrame: A DataFrame containing only the rows identified as outliers.

    Raises:
        ValueError: If an unknown method is specified.
    """
    col = df["Difference"]
    if method == "abs":
        return df[col.abs() >= abs_thr]
    if method == "zscore":
        # A constant or single-row series has zero/NaN std; 0 >= 0 would flag
        # every row as an outlier, so return an empty frame preserving schema.
        centered = (col - col.mean()).abs()
        std = col.std()
        if _is_zero_or_nan_std(std, col):
            return df.iloc[0:0]
        return df[centered >= z_thr * std]
    if method == "iqr":
        q1, q3 = col.quantile([0.25, 0.75])
        iqr = q3 - q1
        lower, upper = q1 - iqr_fac * iqr, q3 + iqr_fac * iqr
        return df[(col < lower) | (col > upper)]
    raise ValueError(f"Unknown method: {method}")


def _report_unparsed_year_pairs(year_pairs, valid_mask):
    unparsed_year_pairs = year_pairs[~valid_mask]
    examples = ", ".join(repr(value) for value in unparsed_year_pairs.head(5))
    message = (
        f"Unable to parse {len(unparsed_year_pairs)} of {len(year_pairs)} "
        f"Year_Pair values; examples: {examples}"
    )
    LOGGER.error(message)
    raise YearPairParseError(message)


def prepare_outliers_df(outliers):
    """Group outliers by target sheet to batch Excel I/O and prevent overriding corrections."""
    if not outliers.empty:
        # ⚡ Bolt: Replace .str.findall() with .str.extract() to avoid O(N) intermediate Python list allocations
        extracted_years = (
            outliers["Year_Pair"].astype(str).str.extract(YEAR_PAIR_PATTERN)
        )
        valid_mask = extracted_years.notna().all(axis=1)
        if not valid_mask.all():
            _report_unparsed_year_pairs(outliers["Year_Pair"], valid_mask)

        valid_outliers = outliers[valid_mask].copy()

        # ⚡ Bolt: Replace .str.replace() with string slicing to avoid regex engine overhead
        # Slicing bypasses the string replacement and regex engines entirely for faster parsing
        sensors = valid_outliers["Sensor"].astype(str).str[7:].astype(int)
        next_years = extracted_years.loc[valid_mask, 0].astype(int)

        outliers_df = pd.DataFrame(
            {
                "Year_Pair": valid_outliers["Year_Pair"],
                "Sensor": sensors,
                "Difference": valid_outliers["Difference"],
                "next_year": next_years,
                "sheet": "Raw Data " + next_years.astype(str),
            }
        )
    else:
        outliers_df = pd.DataFrame(
            columns=["Year_Pair", "Sensor", "Difference", "next_year", "sheet"]
        )

    return outliers_df


def _is_safe_path(basedir: str, path: str) -> bool:
    """Verify that path is inside basedir to prevent path traversal escapes.

    Uses ``os.path.realpath`` to resolve symlinks so that an attacker cannot
    bypass the containment check via a symlinked component.
    """
    if "\0" in str(basedir) or "\0" in str(path):
        return False

    try:
        abs_base = os.path.realpath(basedir)
        abs_path = os.path.realpath(path)
        # ⚡ Bolt: Use native string operations for path traversal checks to avoid
        # os.path.commonpath overhead, which iterates over path components in Python.
        # This achieves the same traversal protection ~37x faster.
        abs_base_plus_sep = os.path.join(abs_base, "")
        return abs_path.startswith(abs_base_plus_sep) or abs_path == abs_base
    except ValueError:
        # realpath raises ValueError in Python 3.12+ if path contains a null byte
        return False


def _get_safe_output_path(input_path: str, output_dir: str, next_year, sheet):
    """Generates a safe output path, preventing traversal escapes."""
    safe_sheet = secure_filename(sheet)
    safe_next_year = secure_filename(next_year)

    out_file = os.path.join(
        output_dir,
        f"{os.path.splitext(os.path.basename(input_path))[0]}_{safe_next_year}_{safe_sheet}_corrected.xlsx",
    )

    if not _is_safe_path(output_dir, out_file):
        logging.error(f"Path traversal detected: {out_file} escapes {output_dir}")
        return None
    return out_file


def _process_single_sheet(df_raw, sheet, group, input_path, output_dir):

    if df_raw.empty:
        logging.info(f"Sheet '{sheet}' is empty, skipping.")
        return None

    last_col = df_raw.columns[-1]
    if "time" in last_col.lower():
        del df_raw[last_col]

    next_year = group.iloc[0]["next_year"]
    out_file = _get_safe_output_path(input_path, output_dir, next_year, sheet)
    if out_file is None:
        return None

    sensor_diffs = group.groupby("Sensor")["Difference"].sum()
    update_cols = [f"V{sensor}" for sensor in sensor_diffs.index]
    sensor_diffs.index = update_cols
    df_raw[update_cols] = df_raw[update_cols].sub(sensor_diffs)

    new_corrections = pd.DataFrame(
        {
            "Year_Pair": group["Year_Pair"],
            "Sensor": group["Sensor"],
            "OrigDiff": group["Difference"],
            "OffsetApplied": -group["Difference"],
            "CorrectedFile": out_file,
        }
    )

    df_raw = _sanitize_dataframe_for_export(df_raw)
    df_raw.to_excel(out_file, sheet_name=sheet, index=False)
    return new_corrections


def _bulk_read_excel_sheets(xls, grouped_list, available_sheets):
    """Helper to bulk load target sheets to reduce cognitive complexity."""
    target_sheets = [sheet for sheet, _ in grouped_list if sheet in available_sheets]
    if target_sheets:
        return pd.read_excel(xls, sheet_name=target_sheets)
    return {}


def _apply_corrections_to_sheets(
    parsed_sheets, grouped_list, available_sheets, input_path, output_dir
):
    """Iterates over sheets and applies corrections, returning the correction DataFrames."""
    corrections_dfs = []
    for sheet, group in grouped_list:
        if sheet not in available_sheets:
            logging.warning(f"Could not read sheet '{sheet}': Sheet not found.")
            continue

        try:
            df_raw = (
                parsed_sheets[sheet]
                if isinstance(parsed_sheets, dict)
                else parsed_sheets
            )
            new_corrections = _process_single_sheet(
                df_raw.copy(), sheet, group, input_path, output_dir
            )
            if new_corrections is not None:
                corrections_dfs.append(new_corrections)
        except Exception as e:
            logging.warning(
                f"Could not read sheet '{sheet}': Internal error occurred ({type(e).__name__})."
            )
            continue
    return corrections_dfs


def _process_excel_sheets(file_buffer, input_path, output_dir, grouped):
    """Process grouped sheets to apply corrections and return dataframe list."""
    grouped_list = list(grouped)
    try:
        with pd.ExcelFile(BytesIO(file_buffer)) as xls:
            available_sheets = set(xls.sheet_names)
            parsed_sheets = _bulk_read_excel_sheets(xls, grouped_list, available_sheets)
            return _apply_corrections_to_sheets(
                parsed_sheets, grouped_list, available_sheets, input_path, output_dir
            )
    except (FileNotFoundError, PermissionError, OSError) as e:
        # SECURITY: Do not leak stack traces in logs to prevent information disclosure
        logging.error(f"Could not open file '{input_path}': {e}")
    except (ValueError, KeyError) as e:
        # SECURITY: Do not leak stack traces in logs to prevent information disclosure
        logging.error(
            f"Error reading or processing Excel data from '{input_path}': {e}"
        )
    return []


def apply_corrections(file_buffer, input_path, output_dir, outliers_df):
    """Applies offsets to the Excel file and generates a list of corrections."""
    corrections_dfs = []

    if not outliers_df.empty:
        grouped = outliers_df.groupby("sheet")
        corrections_dfs = _process_excel_sheets(
            file_buffer, input_path, output_dir, grouped
        )

    if corrections_dfs:
        return pd.concat(corrections_dfs, ignore_index=True)
    else:
        return pd.DataFrame(
            columns=[
                "Year_Pair",
                "Sensor",
                "OrigDiff",
                "OffsetApplied",
                "CorrectedFile",
            ]
        )


def plot_outliers(outliers, method, threshold, output_dir):
    """Generates and saves the scatter plot for outliers."""
    if outliers.empty:
        logging.info("No outliers to plot. Skipping plot generation.")
        return

    plt.figure(figsize=(12, 6))
    plt.scatter(range(len(outliers)), outliers["Difference"], s=50)
    plt.axhline(0, color="gray")
    if method == "abs":
        plt.axhline(threshold, linestyle="--", color="red")
        plt.axhline(-threshold, linestyle="--", color="red")
    # ⚡ Bolt: Replace .str.replace() with string slicing to avoid regex engine overhead
    sensor_nums = outliers["Sensor"].astype(str).str[7:].astype(int).astype(str)
    x_labels = outliers["Year_Pair"].astype(str) + "/S" + sensor_nums

    plt.xticks(range(len(outliers)), x_labels, rotation=90)
    plt.ylabel("Difference (cm)")
    plt.title("Outlier Differences")
    plt.tight_layout()
    plot_file = os.path.join(output_dir, "outliers_plot.png")
    plt.savefig(plot_file)
    logging.info(f"Saved plot to '{plot_file}'")


def _load_and_validate_file(input_file):
    # SECURITY: Handle null bytes in path which cause ValueError in Python 3.12+
    # preventing unhandled exception DoS attacks.
    if "\0" in str(input_file):
        logging.error("Invalid input file path: contains null byte.")
        return None

    if not os.path.isfile(input_file):
        logging.error(
            f"Input file not found or is not a file: '{input_file}'. "
            "Action: Verify the file path and ensure it points to a valid Excel file."
        )
        return None

    try:
        with open(input_file, "rb") as f:
            file_buffer = f.read(MAX_FILE_SIZE + 1)
    except OSError as e:
        logging.error(f"Error reading input file {input_file}: {e}")
        return None

    if len(file_buffer) > MAX_FILE_SIZE:
        logging.error(
            f"Input file exceeds maximum allowed size of {MAX_FILE_SIZE // (1024 * 1024)}MB."
        )
        return None
    return file_buffer


def _read_excel_summary(file_buffer, sheet_summary):
    try:
        return pd.read_excel(BytesIO(file_buffer), sheet_name=sheet_summary)
    except Exception as e:
        logging.error(
            f"Failed to read the Excel file: Internal error occurred ({type(e).__name__}).\n"
            "Action: Verify that the summary sheet exists and contains valid data."
        )
        return None


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    file_buffer = _load_and_validate_file(args.input)
    if not file_buffer:
        sys.exit(1)

    os.makedirs(args.output, exist_ok=True)
    logging.info("Loading year-to-year differences")

    diff_df = _read_excel_summary(file_buffer, args.sheet_summary)
    if diff_df is None:
        sys.exit(1)

    long_df = diff_df.melt(
        id_vars="Year_Pair", var_name="Sensor", value_name="Difference"
    )
    outliers = detect_outliers(
        long_df, args.method, args.threshold, args.zscore, args.iqr_factor
    ).reset_index(drop=True)
    logging.info(f"Detected {len(outliers)} outliers using '{args.method}' method")

    # Group outliers by target sheet to batch Excel I/O and prevent overriding corrections
    try:
        outliers_df = prepare_outliers_df(outliers)
    except YearPairParseError:
        sys.exit(1)

    # Apply corrections and write to disk
    corr_df = apply_corrections(file_buffer, args.input, args.output, outliers_df)

    corr_file = os.path.join(args.output, "corrections_summary.xlsx")
    corr_df = _sanitize_dataframe_for_export(corr_df)
    corr_df.to_excel(corr_file, index=False)
    logging.info(f"Saved corrections summary to '{corr_file}'")

    # Plotting
    plot_outliers(outliers, args.method, args.threshold, args.output)

    # Display table
    if corr_df.empty:
        print("No outliers detected. No corrections applied.")
    elif len(corr_df) > 20:
        print(corr_df.head(20).to_string(index=False))
        print(f"...\n[Output truncated. See '{corr_file}' for full details.]")
    else:
        print(corr_df.to_string(index=False))


if __name__ == "__main__":
    main()
