# Seatek Analysis (R-Tier)

[![CodeScene general](https://codescene.io/images/analyzed-by-codescene-badge.svg)](https://codescene.io/projects/80826)
[![renv Reproducibility](https://img.shields.io/badge/reproducible%20environment-renv-blue?logo=R)](https://rstudio.github.io/renv/)
[![Changelog Status](https://github.com/abhimehro/Seatek_Analysis/actions/workflows/changelog.yml/badge.svg)](https://github.com/abhimehro/Seatek_Analysis/actions/workflows/changelog.yml)

[![CodeScene Average Code Health](https://codescene.io/projects/80826/status-badges/average-code-health)](https://codescene.io/projects/80826)
[![CodeScene Hotspot Code Health](https://codescene.io/projects/80826/status-badges/hotspot-code-health)](https://codescene.io/projects/80826)
[![CodeScene System Mastery](https://codescene.io/projects/80826/status-badges/system-mastery)](https://codescene.io/projects/80826)
[![CodeScene Missed Goals](https://codescene.io/projects/80826/status-badges/missed-goals)](https://codescene.io/projects/80826)
![CodeRabbit Pull Request Reviews](https://img.shields.io/coderabbit/prs/github/abhimehro/Seatek_Analysis?utm_source=oss&utm_medium=github&utm_campaign=abhimehro%2FSeatek_Analysis&labelColor=171717&color=FF570A&link=https%3A%2F%2Fcoderabbit.ai&label=CodeRabbit+Reviews)

[![SonarQube Cloud](https://sonarcloud.io/images/project_badges/sonarcloud-highlight.svg)](https://sonarcloud.io/summary/new_code?id=abhimehro_Seatek_Analysis)

---

## Project Overview

This repository contains the R-based analysis tier for processing Seatek sensor
data and generating Excel workbooks. It is part of a three-tier analysis system:

1. **R-Tier (This Repository):** Ingests, validates, and processes raw Series 28
   sensor data from tracked `Data/SS_Yxx.txt` files, exports cleaned data and
   summary metrics (first 10, last 5, full, and within_diff for each sensor) to
   Excel, and generates a combined summary workbook. Series 26 text stays under
   `Series_26/Raw_Data/Text_Files/` for older manual processing. File layout is
   in [docs/data-format.md](docs/data-format.md). Robust logging and error
   handling are included.
2. **Excel-Tier:** Manages intermediate data processing and basic
   visualizations.
3. **Python-Tier:** Handles advanced data visualization and large-scale data
   processing.

---

## Setup

To get started with this project and ensure all dependencies are correctly
installed, please run the setup script:

```bash
./setup.sh
```

This script will:

- Install system packages (R, Python, and required build libraries) if missing.
- Restore the R environment from `renv.lock` using `renv::restore()`.
- Create a Python virtual environment (if it doesn't exist) and install required
  Python packages.

Sensor text-file layout and canonical input locations are documented in
[docs/data-format.md](docs/data-format.md).

### Regenerable local artifacts

`Seatek_Analysis_project_code.txt` concatenates repository code for external
review or LLM context. It is untracked and ignored, safe to delete locally, and
regenerable from the source tree; neither the application nor CI reads it.

---

## Repository Structure

```Markdown
├── Data/                             # Primary working directory for Updated_Seatek_Analysis.R
│   ├── SS_Yxx.txt                    # Raw Series 28 data files (input, tracked)
│   ├── SS_Yxx.xlsx                   # Processed Series 28 data per year (output, gitignored / regenerable)
│   ├── Seatek_Summary.xlsx           # Main summary Excel workbook (output, gitignored / regenerable)
│   ├── Seatek_Summary.csv            # Main summary CSV (output, gitignored / regenerable)
│   ├── Seatek_Summary_all.csv        # Comprehensive summary CSV (output, gitignored / regenerable)
│   ├── Seatek_Summary_robust.csv     # Summary with robust statistics (output, gitignored / regenerable)
│   ├── Seatek_Summary_sufficient.csv # Summary for sensors with sufficient data (output, gitignored / regenerable)
│   └── Seatek_Summary_top_sensors.csv # Summary for top sensors (output, gitignored / regenerable)
├── Series_26/                        # Data and analysis specific to Series 26 sensors
│   ├── Raw_Data/
│   │   ├── Text_Files/
│   │   │   └── S26_Yxx.txt           # Raw Series 26 text for older manual processing (see docs/data-format.md)
│   │   └── Excel_Files/
│   │       └── Raw_Data_Year_*.xlsx  # Raw Series 26 data in Excel format (often manually curated or from other processes)
│   ├── Processed_Data/
│   │   └── Year_YYYY (Yxx)_Data.xlsx # Processed Series 26 data per year (output of older scripts or specific S26 processing)
│   └── Analysis/                     # Analysis summaries and logs for Series 26
│       ├── Seatek_Summary.xlsx
│       ├── Seatek_Comprehensive_Analysis.xlsx
│       ├── analysis_report_log.txt
│       └── processing_log.txt        # Optional local artifact (gitignored)
├── Series_27/                        # Data and analysis specific to Series 27 sensors
│   └── Analysis/                     # Main working directory for Series 27
│       ├── Raw_Data/                 # Raw data for Series 27 (organized by year within Text_Files/ and Excel_Files/)
│       │   ├── Text_Files/S27_Yxx.txt #(example, actual names might vary, typically not processed by Updated_Seatek_Analysis.R)
│       │   └── Excel_Files/Raw_Data_Year_*.xlsx #(example)
│       ├── Processed_Data/           # Processed data for Series 27
│       │   └── Year_YYYY (Yxx)_Data.xlsx #(example)
│       ├── outlier_analysis_series27.py # Python script for S27 outlier detection and correction
│       ├── Data_Validation_Report.xlsx
│       ├── Seatek_Summary.xlsx
│       ├── Seatek_Comprehensive_Analysis.xlsx
│       ├── analysis_report_log.txt
│       ├── processing_log.txt        # Optional local artifact (gitignored)
│       ├── requirements.txt          # Python requirements for outlier_analysis_series27.py
│       └── validation_log.txt
├── Series_28/                        # Processed data and analysis for Series 28; raw SS inputs live in Data/
│   ├── Processed_Data/
│   │   └── SS_Yxx.xlsx               # Tracked Series 28 outputs (archival; current pipeline writes Data/SS_Yxx.xlsx)
│   └── Analysis/                     # Summary outputs specific to Series 28 processing (often mirrors content of top-level Data/ for SS_Yxx files)
│       ├── Seatek_Summary.xlsx
│       ├── Seatek_Summary.csv
│       └── (other Seatek_Summary*.csv files like _all, _robust, _sufficient, _top_sensors)
├── Updated_Seatek_Analysis.R   # Primary R analysis script.
│                                     # Reads Data/SS_Yxx.txt (Series 28).
│                                     # Key outputs are generated in the top-level Data/ directory:
│                                     #   - Individual year Excel files: Data/SS_Yxx.xlsx
│                                     #   - Main summary workbook: Data/Seatek_Summary.xlsx
│                                     #   - Summary CSVs: Data/Seatek_Summary.csv, Data/Seatek_Summary_all.csv,
│                                     #     Data/Seatek_Summary_robust.csv, Data/Seatek_Summary_sufficient.csv,
│                                     #     Data/Seatek_Summary_top_sensors.csv.
├── requirements.R              # R package requirements for R scripts, managed by renv (see renv.lock).
├── processing_warnings.log     # Log written by Updated_Seatek_Analysis.R (gitignored).
├── Seatek_Analysis.Rproj       # RStudio Project file.
├── renv.lock                   # renv lockfile for reproducible R environment.
├── renv/                         # renv library and activation scripts.
├── .github/.github_changelog_generator # Changelog label config. The workflow does not load it yet.
└── README.md                   # This file.
```

---

## Visual Summary: Automated Changelog Workflow

Below is a high-level diagram of the changelog automation process, designed for
clarity and reproducibility in collaborative research environments:

```mermaid
flowchart TD
    A[Push to main branch] --> B[GitHub Actions Workflow Triggered]
    B --> C[Install github_changelog_generator]
    C --> D[Run github_changelog_generator without --config-file]
    D --> E[Generate/Update CHANGELOG.md]
    E --> F[Commit & Push if changes detected]
    F --> G[Changelog Status Badge Updated]
```

**How it works:**

- Every push to `main` triggers the changelog workflow.
- The workflow installs dependencies and generates or updates `CHANGELOG.md`.
  It does not pass `--config-file`, so the published headings are the
  generator defaults. The label config at
  `.github/.github_changelog_generator` is not loaded.
- If there are changes, it commits and pushes them back to the repository.
- The
  [Changelog Status badge](https://github.com/abhimehro/Seatek_Analysis/actions/workflows/changelog.yml)
  at the top of this README reflects the latest workflow run.

(Checkpoint: This step involves continuous integration and automated
documentation, which are foundational for reproducible research and
collaborative data science.)

---

## Changelog Automation

This project uses
[github_changelog_generator](https://github.com/github-changelog-generator/github-changelog-generator)
for automated changelog management.\
**Configuration:**

- Label sections live in `.github/.github_changelog_generator`. There is no
  copy at the repository root.
- The changelog workflow on `main` does not pass that file to
  `github_changelog_generator`. Wiring `--config-file` would change the
  headings on the next push; leave that decision until the label sections are
  accepted.
- The changelog is still updated on each push to `main`.

**Label conventions:**\
To ensure your contributions are categorized correctly in the changelog, please
use the following labels on issues and pull requests:

| Section              | Example Labels                       | Description                                  |
| -------------------- | ------------------------------------ | -------------------------------------------- |
| **Enhancements**     | `enhancement`, `type: enhancement`   | New features, improvements                   |
| **Bug Fixes**        | `bug`, `type: bug`                   | Fixes for errors or unexpected behavior      |
| **Breaking Changes** | `breaking`, `backwards incompatible` | Changes that may break existing workflows    |
| **Deprecated**       | `deprecated`                         | Features scheduled for removal               |
| **Removed**          | `removed`                            | Features or code that have been removed      |
| **Security**         | `security`                           | Security-related fixes or updates            |
| **Data Updates**     | `data update`, `dataset`             | Updates to datasets or data sources          |
| **Analysis**         | `analysis`, `results`                | New or updated analyses, results, or methods |
| **Documentation**    | `documentation`                      | Improvements to docs, guides, or READMEs     |

_Excluded from changelog:_ `duplicate`, `question`, `invalid`, `wontfix`,
`Meta: Exclude From Changelog`

**Tip:**\
If you're unsure which label to use, see [CONTRIBUTING.md](./CONTRIBUTING.md)
for detailed guidance.

---

## Contributing

We welcome contributions from all backgrounds!\
Please see [CONTRIBUTING.md](./CONTRIBUTING.md) for our workflow, label
conventions, and best practices for reproducible, transparent research and
development.

---

## Changelog

See [CHANGELOG.md](./CHANGELOG.md) for a detailed, automatically generated
history of project changes. This file is updated automatically by a GitHub
Actions workflow using `github_changelog_generator`. Refer to the "Changelog
Automation" section for more details on labels and configuration.

---

## License

Verify license compatibility before use.

---

**Checkpoint:**\
This README reflects the latest automation, changelog, and contribution
practices. If you update label conventions, workflows, or project structure,
please revise this document to keep it current and clear for all collaborators.

---

**Next Steps & Recommendations:**

- If you're contributing, review the [CONTRIBUTING.md](./CONTRIBUTING.md) for
  label usage and workflow details.
- For changelog questions, read `.github/.github_changelog_generator` and
  `.github/workflows/changelog.yml`. The workflow does not load the config
  file yet.
- Use browser-based features (e.g., highlight-to-note, integrated search) to
  streamline your workflow and documentation review.

## Robust Sensor Statistics and Outputs

The analysis now computes and exports robust statistics for each sensor and
metric, including:

- **Mean** and **Standard Deviation (SD)**
- **Median** and **Median Absolute Deviation (MAD)**
- **3-year Rolling Mean** (where possible)

These are available in the main summary workbook and in
`Data/Seatek_Summary_robust.csv`.

**Sufficient data threshold:** Sensors are included in the filtered summary if
they have at least 5 valid data points.

All outputs are updated automatically as new data is added to the `Data/`
directory.

These robust statistics support more reliable sensor diagnostics and anomaly
detection.

## Linting

This project uses `lintr` for static code analysis of R scripts. The `lintr`
package is managed via `renv`. To run the linter locally, ensure `lintr` is
installed in your project environment (`renv::install("lintr")` if needed,
though it should be picked up from `requirements.R` during `renv::restore()`).
You can then run the linter using:

```R
lintr::lint_dir(
  ".",
  exclusions = list(
    "renv/",
    "backups/",
    "Series_27/Analysis/venv/",
    "implementation/"
  )
)
```

The linter configuration is currently the default provided by `lintr`. Key
changes during the recent linter upgrade (February 2025):

- `lintr` was added to `requirements.R` and its version (and dependencies) are
  now tracked in `renv.lock`.
- Several style issues (line length, spacing, brace placement, etc.) were
  autofixed across project R files.
- Some variable names in `Updated_Seatek_Analysis.R` (`headerStyle`,
  `highlightStyle`) were refactored to `header_style`, `highlight_style_yearly`,
  and `highlight_style_summary` for style consistency. These were internal
  changes to a function and are not expected to be breaking.
- `lintr` currently flags potential `object_usage_linter` warnings for the
  'Timestamp' variable within `data.table` assignments. These are believed to be
  false positives due to `data.table`'s non-standard evaluation and have been
  left as is for now.

When a workflow installs packages with `install.packages()` instead of `renv`,
set `RENV_CONFIG_AUTOLOADER_ENABLED=FALSE` so the autoloader does not fight
that install. This repo has no lintr workflow. `.github/workflows/r-testthat.yml`
restores the lockfile with `r-lib/actions/setup-renv` and does not set that
variable.
