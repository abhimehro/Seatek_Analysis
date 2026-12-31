library(testthat)

test_that("normalize_summary_workbook_filename rewrites case and rejects bad names", {
  source("../../Updated_Seatek_Analysis.R", local = TRUE)

  expect_equal(
    normalize_summary_workbook_filename("Report.XLSX"),
    "Report.xlsx"
  )
  expect_equal(
    normalize_summary_workbook_filename("Seatek_Summary.xlsx"),
    "Seatek_Summary.xlsx"
  )
  expect_error(
    normalize_summary_workbook_filename("Report.csv"),
    "must end with \\.xlsx"
  )
  expect_error(
    normalize_summary_workbook_filename("../escaped.xlsx"),
    "must be a basename"
  )
  expect_error(
    normalize_summary_workbook_filename(file.path("nested", "out.xlsx")),
    "must be a basename"
  )
})

test_that("execute_pipeline uses normalized summary workbook basename", {
  source("../../Updated_Seatek_Analysis.R", local = TRUE)

  temp_dir <- tempfile("seatek_summary_case_")
  dir.create(temp_dir)
  on.exit(unlink(temp_dir, recursive = TRUE), add = TRUE)

  captured <- new.env(parent = emptyenv())
  assign("process_all_data", function(data_dir) {
    list()
  }, envir = environment(execute_pipeline))
  assign("dump_summary_excel", function(res, out) {
    captured$out <- out
    invisible(NULL)
  }, envir = environment(execute_pipeline))

  expect_output(
    execute_pipeline(temp_dir, summary_filename = "Summary.XLSX"),
    "Pipeline finished"
  )
  expect_equal(
    captured$out,
    file.path(temp_dir, "Summary.xlsx")
  )
})
