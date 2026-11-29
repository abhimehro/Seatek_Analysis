# Security model

## Scope

`Updated_Seatek_Analysis.R` transforms local sensor readings into analysis
workbooks. The Series 27 Python analysis reads workbooks and produces analysis
outputs. CI and dependency restoration run across separate trust boundaries.

## Assets and trust boundaries

Protect source readings, workbook integrity, reproducible analysis, local
output directories, and repository and CI access. Upstream dependencies and
contributor-controlled GitHub inputs remain relevant threat sources.

## Security invariants

Use these requirements when reviewing changes.

- Validate input schemas and keep reads and writes within their intended data
  directories.
- Write data-derived spreadsheet cells as data. Apply formula neutralization
  at workbook or CSV export boundaries where required.
- Restore dependencies from reviewed lockfiles and retain pinned CI action
  versions.

## GitHub Actions

GitHub Actions is a separate trust boundary. Assume contributors can control
pull request content and any comments or issue text they can submit. Authorize
the actor and verify the source revision before a job can access secrets,
write to a repository, or publish a release. Use scoped, step-local
credentials and reviewed action versions pinned to commit SHAs. Treat PR and
issue content as data when passing it to shells or AI tools.

## Assumptions

The maintainer supplies the local Seatek data. Findings that require a
malicious Seatek input file may be assigned lower priority. This assumption
applies to local data ingestion. Forks, comments, CI inputs, and dependencies
are independently evaluated.

## Security reporting

Follow the [security policy](SECURITY.md) to report vulnerabilities.
