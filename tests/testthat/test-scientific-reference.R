library(testthat)
library(data.table)
library(jsonlite)

# Fixtures are coordinated across Seatek_Analysis, Hydrograph, and Series Correction.
# Golden numbers live only in expected.json — do not hardcode them here.
fixture_dir <- normalizePath(
  file.path("..", "fixtures", "scientific-reference", "v1"),
  winslash = "/",
  mustWork = TRUE
)
contract_doc <- normalizePath(
  file.path("..", "..", "docs", "scientific-reference-contract.md"),
  winslash = "/",
  mustWork = TRUE
)

load_fixture_json <- function(filename) {
  fromJSON(file.path(fixture_dir, filename), simplifyVector = TRUE)
}

expect_metric_matches <- function(actual, golden, tolerance) {
  for (i in seq_along(actual)) {
    if (is.na(golden[[i]])) {
      expect_true(is.nan(actual[[i]]) || is.na(actual[[i]]))
    } else {
      expect_equal(actual[[i]], golden[[i]], tolerance = tolerance)
    }
  }
}

test_that("scientific reference contract version is consistent", {
  expected <- load_fixture_json("expected.json")
  manifest <- load_fixture_json("manifest.json")

  expect_identical(expected$contract_version, "1.0.0")
  expect_identical(manifest$contract_version, expected$contract_version)
  expect_identical(expected$contract_id, "seatek-scientific-reference")
  expect_identical(manifest$contract_id, expected$contract_id)

  doc_lines <- readLines(contract_doc, warn = FALSE)
  version_line <- sprintf("**Version:** `%s`", expected$contract_version)
  expect_true(version_line %in% doc_lines)
})

test_that("scientific reference sensor metrics match golden values", {
  expected <- load_fixture_json("expected.json")
  manifest <- load_fixture_json("manifest.json")
  sm <- expected$sensor_metrics
  series_rel <- manifest$fixtures$sensor_metrics_series$path

  df <- fread(file.path(fixture_dir, series_rel))
  res <- compute_sensor_metrics(df, sm$filename)
  sensors <- sm$sensors
  tol <- sm$tolerance

  expect_equal(res$sheet_name, sm$sheet_name)
  expect_equal(res$dt$Sensor, sensors$name)
  expect_metric_matches(res$dt$first10, sensors$first10, tol)
  expect_metric_matches(res$dt$last5, sensors$last5, tol)
  expect_metric_matches(res$dt$full, sensors$full, tol)
  expect_metric_matches(res$dt$within_diff, sensors$within_diff, tol)
})
