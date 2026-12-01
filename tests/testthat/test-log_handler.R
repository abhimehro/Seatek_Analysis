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
})
