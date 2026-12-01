# GPA-5: Eliminate R analysis source-time side effects

## Plan

- [ ] Index GitNexus; impact on `log_handler`, `run_pipeline`, package bootstrap
- [ ] Extract deps check (no auto-install on source) into `R/ensure_packages.R`
- [ ] Extract configurable logging into `R/logging.R` (no delete on source)
- [ ] Refactor `Updated_Seatek_Analysis.R`: load modules, pure functions, guarded entry
- [ ] Make `run_pipeline` accept configurable log/data/output paths; reset log only at run
- [ ] Update existing log/pipeline tests for new API
- [ ] Add tests: sourcing analytical functions installs nothing and does not mutate logs
- [ ] Run test suite; fix failures
- [ ] GitNexus detect-changes; commit; push; open draft PR
- [ ] Internal notes for coordinator if needed

## Security notes

- Fail closed when packages missing (point to `renv::restore()` / `requirements.R`)
- Install only via explicit allow (`SEATEK_ALLOW_INSTALL=TRUE`) or `requirements.R`
- Log delete only on explicit pipeline start when reset requested
