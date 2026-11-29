# Security model

## Scope

`Updated_Seatek_Analysis.R` transforms local sensor readings into analysis
workbooks. The Series 27 Python analysis reads the Seatek Comprehensive
Analysis workbook and produces analysis outputs.

## Assets and trust boundaries

Protect source readings, workbook integrity, reproducible analysis, local
output directories, and repository and CI access. Dependency installation
trusts upstream R and Python package sources through `renv.lock` and the
Python requirements files.

## Observed input checks

In R, `auto_detect_data_dir` checks that the data directory resolves inside
the working directory. `validate_sensor_file` checks the `.txt` extension
and enforces a 50 MiB size limit before parsing. `read_sensor_data` warns
when fewer than 33 columns are present. In Series 27, `_load_and_validate_file`
enforces the 50 MiB workbook limit, and `_get_safe_output_path` checks that
generated correction paths stay inside the selected output directory.

## Security invariants

Use these requirements when reviewing changes.

- Preserve path containment and file size limits. Check for required
  columns, workbook sheets, and value types before analysis.
- Write data-derived spreadsheet cells as data. If exports start accepting
  inputs from outside the trusted sources in [Assumptions](#assumptions),
  write imported strings as literal text in workbooks. Test that Excel
  cells are stored as text and that the intended spreadsheet reader opens
  CSV fields as text.
- Restore R dependencies from the reviewed lockfile and review changes to
  Python requirements.

## GitHub Actions

GitHub Actions runs [R tests](./.github/workflows/r-testthat.yml) and
[generates the changelog](./.github/workflows/changelog.yml). Assume
contributors can control pull request content and any comments or issue text
they can submit. Authorize the actor and verify the source revision before a
job can access secrets, write to a repository, or publish a release. Use
scoped, step-local credentials and verify that action references in
`.github/workflows/` use reviewed full commit SHAs. Treat PR and issue
content as data when passing it to shells or AI tools.

## Assumptions

The maintainer supplies the local Seatek data. Findings that require a
malicious Seatek input file may be assigned lower priority. This assumption
applies to local data ingestion. Forks, comments, CI inputs, and dependencies
are independently evaluated.

## Security reporting

Follow the [security policy](./SECURITY.md) to report vulnerabilities.
