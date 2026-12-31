library(testthat)
library(data.table) # process_all_data likely uses data.table indirectly via read_sensor_data

# The process_all_data function is expected to be in the global environment
# as Updated_Seatek_Analysis.R should be sourced by the testthat.R helper.

test_that("process_all_data correctly processes valid data", {
  temp_dir_name <- "temp_valid_data_for_process"
  # temp_dir_path is relative to tests/testthat
  # testthat runs tests with the working directory set to the directory containing the test file.
  # So getwd() inside tests/testthat/test-process_all_data.R will be tests/testthat
  temp_dir_path <- file.path(getwd(), temp_dir_name)

  # Clean up before test, in case of previous failed run
  if (dir.exists(temp_dir_path)) {
    unlink(temp_dir_path, recursive = TRUE, force = TRUE)
  }
  dir.create(temp_dir_path, recursive = TRUE, showWarnings = FALSE)

  # Path to the source data file, assuming getwd() is tests/testthat/
  source_data_file <- file.path(getwd(), "data", "SS_Y01_valid.txt")
  # Check if source data file exists, for robust testing
  if (!file.exists(source_data_file)) {
    stop(paste("Test setup error: Source data file not found at", source_data_file))
  }
  # Needs to match pattern ^SS_Y[0-9]{2}\.txt$
  file.copy(source_data_file, file.path(temp_dir_path, "SS_Y01.txt"))

  results <- process_all_data(data_dir = temp_dir_path)

  expect_true(is.list(results), info = "Results should be a list")
  expect_equal(length(results), 1, info = "Results list should have 1 element for SS_Y01.txt")
  expect_true("1995" %in% names(results), info = "Year '1995' should be a name in the results list")

  year_data <- results[["1995"]]
  expect_true(is.data.frame(year_data), info = "Element for '1995' should be a data.frame")
  expect_equal(nrow(year_data), 32, info = "Data.frame should have 32 rows (Sensor01 to Sensor32)")
  expect_equal(ncol(year_data), 5, info = "Data.frame should have 5 columns")
  expect_equal(colnames(year_data), c("Sensor", "first10", "last5", "full", "within_diff"), info = "Column names mismatch")
  expect_equal(year_data$Sensor[1], "Sensor01", info = "First row name should be 'Sensor01'")

  # Values for Sensor01 in SS_Y01.txt are 10.1, 10.2, 10.3
  # The processing logic filters for > 0, which these are.
  # For SS_Y01.txt (3 data points):
  # first10: uses all 3 points as 3 < 10
  # last5: uses all 3 points as 3 < 5
  # full: uses all 3 points
  expected_mean_val <- mean(c(10.1, 10.2, 10.3)) # This is 10.2

  s01_row <- year_data[year_data$Sensor == "Sensor01", ]
  expect_equal(s01_row$first10, expected_mean_val, info = "Mismatch in 'first10' for Sensor01")
  expect_equal(s01_row$last5, expected_mean_val, info = "Mismatch in 'last5' for Sensor01")
  expect_equal(s01_row$full, expected_mean_val, info = "Mismatch in 'full' for Sensor01")
  expect_equal(s01_row$within_diff, expected_mean_val - expected_mean_val, info = "Mismatch in 'within_diff' for Sensor01") # Should be 0

  # Check for Excel file creation
  expected_excel_file <- file.path(temp_dir_path, "SS_Y01.xlsx")
  expect_true(file.exists(expected_excel_file), info = paste("Excel file not found at:", expected_excel_file))

  # Cleanup after test
  unlink(temp_dir_path, recursive = TRUE, force = TRUE)
})

test_that("process_all_data handles no matching files", {
  temp_dir_name <- "temp_empty_data_for_process"
  temp_dir_path <- file.path(getwd(), temp_dir_name)

  if (dir.exists(temp_dir_path)) {
    unlink(temp_dir_path, recursive = TRUE, force = TRUE)
  }
  dir.create(temp_dir_path, recursive = TRUE, showWarnings = FALSE)

  # Expect an error if no files matching "SS_Y*.txt" are found
  expect_error(process_all_data(data_dir = temp_dir_path), regexp = "No sensor files found matching")

  unlink(temp_dir_path, recursive = TRUE, force = TRUE)
})

test_that("process_all_data handles non-existent data directory", {
  non_existent_dir_path <- file.path(getwd(), "non_existent_dir_for_process_test")

  # Ensure the directory does not exist before the test
  if (dir.exists(non_existent_dir_path)) {
    unlink(non_existent_dir_path, recursive = TRUE, force = TRUE)
  }

  expect_error(process_all_data(data_dir = non_existent_dir_path), regexp = "Data directory not found:")
})

test_that("process_all_data handles explicit sensor_files vector", {
  temp_dir_name <- "temp_valid_explicit_files"
  temp_dir_path <- file.path(getwd(), temp_dir_name)

  if (dir.exists(temp_dir_path)) {
    unlink(temp_dir_path, recursive = TRUE, force = TRUE)
  }
  dir.create(temp_dir_path, recursive = TRUE, showWarnings = FALSE)
  on.exit(unlink(temp_dir_path, recursive = TRUE, force = TRUE), add = TRUE)

  source_data_file <- file.path(getwd(), "data", "SS_Y01_valid.txt")
  if (!file.exists(source_data_file)) {
    stop(paste("Test setup error: Source data file not found at", source_data_file))
  }
  target_file <- file.path(temp_dir_path, "SS_Y01.txt")
  file.copy(source_data_file, target_file)

  # Explicit sensor_files vector passed to process_all_data
  results <- process_all_data(sensor_files = c(target_file))

  expect_true(is.list(results))
  expect_equal(length(results), 1)
  expect_true("1995" %in% names(results))
  expect_equal(nrow(results[["1995"]]), 32)
  expect_true(file.exists(file.path(temp_dir_path, "SS_Y01.xlsx")))
})

test_that("process_all_data enforces path traversal guard on explicit sensor_files", {
  outside_file <- file.path(tempdir(), "SS_Y01.txt")
  expect_error(
    process_all_data(sensor_files = c(outside_file)),
    regexp = "SECURITY: Path traversal detected"
  )
})

test_that("resolve_sensor_inputs rejects traversal in every explicit sensor file", {
  base <- tempfile("temp_containment_", tmpdir = getwd())
  dir.create(base)
  on.exit(unlink(base, recursive = TRUE, force = TRUE), add = TRUE)
  data_path <- file.path(base, "data")
  sibling <- file.path(base, "data-sibling")
  dir.create(data_path)
  dir.create(sibling)

  first <- file.path(data_path, "SS_Y01.txt")
  second <- file.path(data_path, "SS_Y02.txt")
  outside <- tempfile("SS_Y03_", fileext = ".txt", tmpdir = tempdir())
  sibling_file <- file.path(sibling, "SS_Y03.txt")
  for (f in c(first, second, outside, sibling_file)) writeLines("test", f)
  on.exit(unlink(outside), add = TRUE)
  if (startsWith(normalizePath(outside, winslash = "/"),
                 paste0(normalizePath(getwd(), winslash = "/"), "/"))) {
    skip("Temporary directory is inside the working directory")
  }

  expect_equal(
    resolve_sensor_inputs(sensor_files = c(first, second))$files,
    c(first, second)
  )
  expect_equal(
    resolve_sensor_inputs(sensor_files = c(first, second), data_dir = data_path)$files,
    c(first, second)
  )

  traversal <- file.path(data_path, "..", "data-sibling", "SS_Y03.txt")
  for (bad in c(outside, sibling_file, traversal)) {
    expect_error(
      resolve_sensor_inputs(sensor_files = c(first, bad)),
      regexp = "SECURITY: Path traversal detected"
    )
    expect_error(
      resolve_sensor_inputs(sensor_files = c(first, bad), data_dir = data_path),
      regexp = "SECURITY: Path traversal detected"
    )
  }
  expect_error(
    process_all_data(sensor_files = c(first, outside)),
    regexp = "SECURITY: Path traversal detected"
  )
  expect_error(
    resolve_sensor_inputs(sensor_files = c(first, NA_character_), data_dir = data_path),
    regexp = "SECURITY: Path traversal detected"
  )

  if (.Platform$OS.type != "windows") {
    link <- file.path(data_path, "SS_Y04.txt")
    expect_true(file.symlink(outside, link))
    expect_error(
      resolve_sensor_inputs(sensor_files = c(first, link), data_dir = data_path),
      regexp = "SECURITY: Path traversal detected"
    )
    expect_error(
      resolve_sensor_inputs(data_dir = data_path),
      regexp = "SECURITY: Path traversal detected"
    )
  }
})

test_that("named data_dir and execute_pipeline support directories ending in .txt", {
  data_path <- tempfile("temp_named_", tmpdir = getwd(), fileext = ".txt")
  dir.create(data_path)
  on.exit(unlink(data_path, recursive = TRUE, force = TRUE), add = TRUE)
  target <- file.path(data_path, "SS_Y01.txt")
  expect_true(file.copy(file.path(getwd(), "data", "SS_Y01_valid.txt"), target))

  resolved <- resolve_sensor_inputs(data_dir = data_path)
  expect_equal(normalizePath(resolved$files, winslash = "/"),
               normalizePath(target, winslash = "/"))
  expect_equal(resolved$data_dir, normalizePath(data_path))

  results <- process_all_data(data_dir = data_path)
  expect_true(is.list(results))
  expect_equal(nrow(results[["1995"]]), 32)

  captured <- new.env(parent = emptyenv())
  original_dump <- get("dump_summary_excel", envir = environment(execute_pipeline))
  assign("dump_summary_excel", function(res, out) {
    captured$res <- res
  }, envir = environment(execute_pipeline))
  on.exit(assign("dump_summary_excel", original_dump,
                 envir = environment(execute_pipeline)), add = TRUE)

  expect_output(execute_pipeline(data_dir = data_path), "Pipeline finished")
  expect_equal(nrow(captured$res[["1995"]]), 32)
})
