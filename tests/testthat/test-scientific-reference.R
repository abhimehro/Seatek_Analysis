library(testthat)
library(data.table)

# Fixtures are coordinated across Seatek_Analysis, Hydrograph, and Series Correction.
# Keep golden numbers aligned with tests/fixtures/scientific-reference/v1/expected.json.
fixture_dir <- normalizePath(
  file.path("..", "fixtures", "scientific-reference", "v1"),
  winslash = "/",
  mustWork = TRUE
)

read_contract_blob <- function(filename) {
  paste(readLines(file.path(fixture_dir, filename), warn = FALSE), collapse = "\n")
}

test_that("scientific reference contract version is consistent", {
  expected_blob <- read_contract_blob("expected.json")
  manifest_blob <- read_contract_blob("manifest.json")
  expect_true(grepl('"contract_version": "1.0.0"', expected_blob, fixed = TRUE))
  expect_true(grepl('"contract_version": "1.0.0"', manifest_blob, fixed = TRUE))
  expect_true(grepl('"contract_id": "seatek-scientific-reference"', expected_blob, fixed = TRUE))
  expect_true(grepl('"contract_id": "seatek-scientific-reference"', manifest_blob, fixed = TRUE))
  expect_true(file.exists(file.path("..", "..", "docs", "scientific-reference-contract.md")))
})

test_that("scientific reference sensor metrics match golden values", {
  series_path <- file.path(fixture_dir, "sensor_metrics_series.csv")
  df <- fread(series_path)
  res <- compute_sensor_metrics(df, "SS_Y01.txt")

  expect_equal(res$sheet_name, "1995")
  expect_equal(res$dt$Sensor, c("Sensor1", "Sensor2"))

  # Golden values from expected.json sensor_metrics (contract 1.0.0)
  expect_equal(res$dt$first10[[1]], 10.0, tolerance = 1e-6)
  expect_true(is.nan(res$dt$first10[[2]]) || is.na(res$dt$first10[[2]]))
  expect_equal(res$dt$last5, c(20.0, 5.0), tolerance = 1e-6)
  expect_equal(res$dt$full, c(13.333333333333334, 5.0), tolerance = 1e-6)
  expect_equal(res$dt$within_diff[[1]], 3.333333333333334, tolerance = 1e-6)
  expect_true(is.nan(res$dt$within_diff[[2]]) || is.na(res$dt$within_diff[[2]]))
})
