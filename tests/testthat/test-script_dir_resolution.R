library(testthat)

.seatek_link_analysis_tree <- function(outer_dir, repo_root) {
  script_link_dir <- file.path(outer_dir, "analysis_tree")
  dir.create(script_link_dir, recursive = TRUE, showWarnings = FALSE)

  linked_script <- file.path(script_link_dir, "Updated_Seatek_Analysis.R")
  linked_r <- file.path(script_link_dir, "R")
  abs_script <- normalizePath(file.path(repo_root, "Updated_Seatek_Analysis.R"))
  abs_r <- normalizePath(file.path(repo_root, "R"))

  ok <- file.symlink(abs_script, linked_script)
  ok_r <- file.symlink(abs_r, linked_r)
  if (!(isTRUE(ok) || file.exists(linked_script)) ||
    !(isTRUE(ok_r) || dir.exists(linked_r))) {
    return(NULL)
  }
  list(dir = script_link_dir, script = linked_script)
}

test_that("relative source(..., chdir = TRUE) resolves helpers via owd", {
  repo_root <- normalizePath("../..")
  skip_if_not(file.exists(file.path(repo_root, "Updated_Seatek_Analysis.R")))

  outer_dir <- tempfile("seatek_chdir_")
  dir.create(outer_dir)
  on.exit(unlink(outer_dir, recursive = TRUE), add = TRUE)

  linked <- .seatek_link_analysis_tree(outer_dir, repo_root)
  skip_if(is.null(linked), "symlinks unavailable")

  old_wd <- setwd(outer_dir)
  on.exit(setwd(old_wd), add = TRUE)

  local_env <- new.env(parent = globalenv())
  expect_error(
    source(
      "analysis_tree/Updated_Seatek_Analysis.R",
      chdir = TRUE,
      local = local_env
    ),
    NA
  )
  expect_true(is.function(local_env$run_pipeline))
  expect_true(
    file.exists(
      file.path(local_env$.seatek_script_dir, "R", "ensure_packages.R")
    )
  )
})

test_that("innermost source frame wins over outer driver ofile", {
  repo_root <- normalizePath("../..")
  skip_if_not(file.exists(file.path(repo_root, "Updated_Seatek_Analysis.R")))

  outer_dir <- tempfile("seatek_nested_")
  dir.create(outer_dir)
  on.exit(unlink(outer_dir, recursive = TRUE), add = TRUE)

  linked <- .seatek_link_analysis_tree(outer_dir, repo_root)
  skip_if(is.null(linked), "symlinks unavailable")

  # Decoy helpers beside the outer driver — wrong if outer ofile wins.
  decoy_r <- file.path(outer_dir, "R")
  dir.create(decoy_r)
  writeLines(
    "stop('decoy ensure_packages loaded', call. = FALSE)",
    file.path(decoy_r, "ensure_packages.R")
  )

  driver <- file.path(outer_dir, "driver.R")
  writeLines(
    paste(
      "source(\"analysis_tree/Updated_Seatek_Analysis.R\",",
      "local = TRUE)"
    ),
    driver
  )

  old_wd <- setwd(outer_dir)
  on.exit(setwd(old_wd), add = TRUE)

  # Source driver into this test env so analysis locals stay nested.
  expect_error(source(driver, local = TRUE), NA)
  expect_true(exists("run_pipeline", inherits = FALSE))
  expect_true(
    file.exists(file.path(.seatek_script_dir, "R", "ensure_packages.R"))
  )
  expect_false(
    identical(
      normalizePath(.seatek_script_dir),
      normalizePath(outer_dir)
    )
  )
})
