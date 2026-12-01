library(testthat)

test_that("log_handler writes formatted messages to log_file", {
  source("../../Updated_Seatek_Analysis.R", local = TRUE)

  temp_log <- tempfile("test_log_", fileext = ".log")
  set_seatek_log_file(temp_log)

  on.exit(
    {
      set_seatek_log_file(NULL)
      if (file.exists(temp_log)) {
        suppressWarnings(file.remove(temp_log))
      }
    },
    add = TRUE
  )

  log_handler("INFO", "This is a test info message")
  log_handler("ERROR", "This is a test error message")

  expect_true(file.exists(temp_log))

  log_lines <- readLines(temp_log)

  expect_length(log_lines, 2)
  expect_equal(log_lines[1], "[INFO] This is a test info message")
  expect_equal(log_lines[2], "[ERROR] This is a test error message")
})

test_that("reset_seatek_log only deletes when explicitly called", {
  source("../../Updated_Seatek_Analysis.R", local = TRUE)

  temp_log <- tempfile("reset_log_", fileext = ".log")
  writeLines("[INFO] keep me", temp_log)
  set_seatek_log_file(temp_log)

  on.exit(
    {
      set_seatek_log_file(NULL)
      if (file.exists(temp_log)) {
        suppressWarnings(file.remove(temp_log))
      }
    },
    add = TRUE
  )

  expect_true(file.exists(temp_log))
  expect_equal(readLines(temp_log), "[INFO] keep me")

  reset_seatek_log()
  expect_false(file.exists(temp_log))

  # Absent path is a no-op success.
  expect_error(reset_seatek_log(temp_log), NA)
})

test_that("set_seatek_log_file does not overwrite unrelated caller log_file", {
  # Keep the Seatek alias in a child env so this frame's plain log_file
  # is an unrelated caller binding, matching the CodeRabbit scenario.
  # Use source() (not sys.source) so ofile resolves the analysis tree.
  script_env <- new.env(parent = globalenv())
  source("../../Updated_Seatek_Analysis.R", local = script_env)

  log_file <- "caller-owned.log"
  temp_log <- tempfile("alias_safe_", fileext = ".log")
  on.exit(script_env$set_seatek_log_file(NULL), add = TRUE)

  script_env$set_seatek_log_file(temp_log)
  expect_identical(log_file, "caller-owned.log")
  expect_identical(script_env$get_seatek_log_file(), temp_log)
})
