library(testthat)

.seatek_repo_script <- function() {
  candidates <- c(
    "Updated_Seatek_Analysis.R",
    file.path("..", "..", "Updated_Seatek_Analysis.R")
  )
  for (path in candidates) {
    if (file.exists(path)) {
      return(normalizePath(path))
    }
  }
  stop("Updated_Seatek_Analysis.R not found")
}

.seatek_repo_file <- function(...) {
  file.path(dirname(.seatek_repo_script()), ...)
}

test_that("ensure_seatek_packages fails closed without installing", {
  local_env <- new.env(parent = globalenv())
  sys.source(.seatek_repo_file("R", "ensure_packages.R"), envir = local_env)

  install_calls <- 0L
  unlockBinding("install.packages", as.environment("package:utils"))
  original_install <- get("install.packages", envir = as.environment("package:utils"))
  assign(
    "install.packages",
    function(...) {
      install_calls <<- install_calls + 1L
      invisible(NULL)
    },
    envir = as.environment("package:utils")
  )
  lockBinding("install.packages", as.environment("package:utils"))
  on.exit(
    {
      unlockBinding("install.packages", as.environment("package:utils"))
      assign(
        "install.packages",
        original_install,
        envir = as.environment("package:utils")
      )
      lockBinding("install.packages", as.environment("package:utils"))
    },
    add = TRUE
  )

  expect_error(
    local_env$ensure_seatek_packages(
      packages = "definitely_missing_seatek_pkg_xyz",
      install = FALSE
    ),
    "Missing required R packages"
  )
  expect_equal(install_calls, 0L)
})

test_that("main analysis script does not auto-install packages", {
  lines <- readLines(.seatek_repo_script())
  # Strip full-line comments before asserting.
  code_lines <- sub("#.*$", "", lines)
  expect_false(any(grepl("install\\.packages\\s*\\(", code_lines)))
})

test_that("sourcing Updated_Seatek_Analysis.R does not mutate existing logs", {
  script_path <- .seatek_repo_script()

  temp_dir <- tempfile("seatek_source_safe_")
  dir.create(temp_dir)
  on.exit(unlink(temp_dir, recursive = TRUE), add = TRUE)

  sentinel_log <- file.path(temp_dir, "processing_warnings.log")
  writeLines(c("[INFO] sentinel", "[WARNING] do-not-delete"), sentinel_log)
  before <- readLines(sentinel_log)

  old_wd <- setwd(temp_dir)
  on.exit(setwd(old_wd), add = TRUE)

  old_opt <- getOption("seatek.log_file", default = NULL)
  old_env <- Sys.getenv("SEATEK_LOG_FILE", unset = NA_character_)
  options(seatek.log_file = NULL)
  Sys.unsetenv("SEATEK_LOG_FILE")
  on.exit(
    {
      options(seatek.log_file = old_opt)
      if (is.na(old_env)) {
        Sys.unsetenv("SEATEK_LOG_FILE")
      } else {
        Sys.setenv(SEATEK_LOG_FILE = old_env)
      }
    },
    add = TRUE
  )

  expect_error(source(script_path, local = TRUE), NA)

  expect_true(file.exists(sentinel_log))
  expect_identical(readLines(sentinel_log), before)
})

test_that("run_pipeline can write logs into a temporary directory", {
  source(.seatek_repo_script(), local = TRUE)

  temp_dir <- tempfile("seatek_pipeline_log_")
  dir.create(temp_dir)
  on.exit(unlink(temp_dir, recursive = TRUE), add = TRUE)

  data_dir <- file.path(temp_dir, "Data")
  dir.create(data_dir)
  temp_log <- file.path(temp_dir, "pipeline.log")

  assign("process_all_data", function(dir) {
    list()
  }, envir = environment(run_pipeline))
  assign("dump_summary_excel", function(res, out) {
    invisible(NULL)
  }, envir = environment(run_pipeline))

  expect_output(
    run_pipeline(
      data_dir = data_dir,
      log_file = temp_log,
      reset_log = TRUE
    ),
    "Pipeline finished"
  )

  expect_true(file.exists(temp_log))
  log_lines <- readLines(temp_log)
  expect_true(any(grepl("Processing complete", log_lines)))
})
