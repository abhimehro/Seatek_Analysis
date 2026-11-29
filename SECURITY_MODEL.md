# Security model

## Scope

`Updated_Seatek_Analysis.R` transforms local sensor readings into analysis
workbooks. The Series 27 Python analysis reads the Seatek Comprehensive
Analysis workbook and produces analysis outputs.

## Assets and trust boundaries

Protect source readings, workbook integrity, reproducible analysis, local
output directories, and repository and CI access. GitHub Actions runs tests
and updates the changelog. Dependency installation trusts upstream R and
Python package sources through `renv.lock` and the Python requirements files.

## Security invariants

Use these requirements when reviewing changes.

- Validate input schemas and keep reads and writes within their intended data
  directories.
- Write data-derived spreadsheet cells as data. If exports start accepting
  inputs from outside the trusted sources in [Assumptions](#assumptions),
  make sure workbook and CSV readers interpret those inputs as data.
- Restore R dependencies from the reviewed lockfile and review changes to
  Python requirements.

## GitHub Actions

GitHub Actions is a separate trust boundary. Assume contributors can control
pull request content and any comments or issue text they can submit. Authorize
the actor and verify the source revision before a job can access secrets,
write to a repository, or publish a release. Use scoped, step-local
credentials and pin reviewed actions to full commit SHAs. Check existing
action references when reviewing a workflow for compliance with this
requirement. Treat PR and issue content as data when passing it to shells or
AI tools.

## Assumptions

The maintainer supplies the local Seatek data. Findings that require a
malicious Seatek input file may be assigned lower priority. This assumption
applies to local data ingestion. Forks, comments, CI inputs, and dependencies
are independently evaluated.

## Security reporting

Follow the [security policy](./SECURITY.md) to report vulnerabilities.
