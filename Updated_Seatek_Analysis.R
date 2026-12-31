# Complete Updated Seatek Analysis Script
# Author: Abhi Mehrotra
# Last Updated: 2026-03-01

# This script processes Seatek sensor data to analyze riverbed changes
# over time.
# It reads raw sensor data files (S28_Yxx.txt), validates them,
# exports each to Excel,
# computes summary metrics (first 10, last 5, full, within_diff),
# and generates a combined summary workbook.
#
# Source-time contract:
# - Loads R/ensure_packages.R and R/logging.R
# - Checks packages without installing them
# - Does not create, truncate, or delete log files
# - Does not run the pipeline unless executed as the main script

# Resolve this script's directory whether sourced or run via Rscript.
# Prefer the innermost applicable source() frame so nested drivers that
# source this file do not steal helper resolution. Relative ofile with
# source(..., chdir = TRUE) must be joined to that frame's owd (original
# working directory) before normalizePath — R keeps the pre-chdir path.
.seatek_script_dir <- local({
  resolve_source_ofile <- function(frame) {
    ofile <- tryCatch(frame$ofile, error = function(e) NULL)
    if (is.null(ofile) || !is.character(ofile) ||
      length(ofile) != 1L || !nzchar(ofile)) {
      return(NULL)
    }
    path <- ofile
    owd <- tryCatch(frame$owd, error = function(e) NULL)
    if (!is.null(owd) && is.character(owd) &&
      length(owd) == 1L && nzchar(owd) &&
      !grepl("^(/|[A-Za-z]:[/\\\\])", ofile) &&
      !startsWith(ofile, "~")) {
      path <- file.path(owd, ofile)
    }
    tryCatch(
      normalizePath(path, winslash = "/", mustWork = TRUE),
      error = function(e) NULL
    )
  }

  n <- sys.nframe()
  if (n >= 1L) {
    # Innermost first: highest frame index is the deepest source() call.
    for (i in seq.int(n, 1L)) {
      resolved <- resolve_source_ofile(sys.frame(i))
      if (is.null(resolved)) {
        next
      }
      dir <- dirname(resolved)
      if (file.exists(file.path(dir, "R", "ensure_packages.R"))) {
        return(dir)
      }
    }
    for (i in seq.int(n, 1L)) {
      resolved <- resolve_source_ofile(sys.frame(i))
      if (!is.null(resolved)) {
        return(dirname(resolved))
      }
    }
  }

  args <- commandArgs(trailingOnly = FALSE)
  file_arg <- grep("^--file=", args, value = TRUE)
  if (length(file_arg) == 1L) {
    return(dirname(normalizePath(sub("^--file=", "", file_arg))))
  }
  stop(
    paste(
      "Unable to resolve Updated_Seatek_Analysis.R directory.",
      "Source via source()/Rscript --file= so R/ helpers load correctly."
    ),
    call. = FALSE
  )
})

.seatek_script_env <- environment()

sys.source(
  file.path(.seatek_script_dir, "R", "ensure_packages.R"),
  envir = .seatek_script_env
)
sys.source(
  file.path(.seatek_script_dir, "R", "logging.R"),
  envir = .seatek_script_env
)

# Fail closed if runtime packages are missing; never install on source.
ensure_seatek_packages(install = FALSE)
library(data.table)
library(openxlsx)

# Backward-compatible alias for older tests/helpers that inspect `log_file`.
# Prefer get_seatek_log_file() / set_seatek_log_file() for new code.
# Active binding keeps the alias from going stale when cwd/option/env change.
if (exists(SEATEK_LOG_ALIAS, envir = .seatek_script_env, inherits = FALSE) &&
  !bindingIsActive(SEATEK_LOG_ALIAS, .seatek_script_env)) {
  # Drop a leftover plain binding from an older script revision so
  # makeActiveBinding can install; do not touch the log file on disk.
  rm(list = SEATEK_LOG_ALIAS, envir = .seatek_script_env)
}
if (!exists(SEATEK_LOG_ALIAS, envir = .seatek_script_env, inherits = FALSE) ||
  !bindingIsActive(SEATEK_LOG_ALIAS, .seatek_script_env)) {
  makeActiveBinding(
    SEATEK_LOG_ALIAS,
    function(value) {
      if (missing(value)) {
        get_seatek_log_file()
      } else {
        set_seatek_log_file(value)
      }
    },
    env = .seatek_script_env
  )
}
register_seatek_log_alias_env(.seatek_script_env)

# Utility: verify and normalize data directory path
auto_detect_data_dir <- function(data_dir) {
  if (missing(data_dir)) {
    stop("Data directory not provided.")
  }
  if (!dir.exists(data_dir)) {
    stop(sprintf("Data directory not found: %s", data_dir))
  }

  # SECURITY: Prevent path traversal by ensuring the data directory is
  # within the workspace
  cwd <- paste0(normalizePath(getwd(), winslash = "/"), "/")
  resolved_dir <- paste0(normalizePath(data_dir, winslash = "/"), "/")
  if (!startsWith(resolved_dir, cwd)) {
    stop(paste(
      "SECURITY: Path traversal detected.",
      "data_dir must be within the current working directory."
    ))
  }

  normalizePath(data_dir)
}

# Helper function to validate sensor data files
validate_sensor_file <- function(file_path) {
  # ⚡ Bolt: Replace regex with native endsWith for faster string matching
  if (!file.exists(file_path) || !endsWith(file_path, ".txt")) {
    stop(sprintf("Invalid file: %s", file_path))
  }

  # SECURITY: Prevent Out-Of-Memory (OOM) DoS attacks by limiting file size
  max_file_size <- 50 * 1024 * 1024 # 50 MB
  # ⚡ Bolt: file.size() is ~3-4x faster than file.info()$size
  file_size <- file.size(file_path)
  if (is.na(file_size) || file_size > max_file_size) {
    stop(sprintf(
      "File %s exceeds maximum allowed size of %d MB.",
      basename(file_path), max_file_size / (1024 * 1024)
    ))
  }
}

# Read a single sensor data file
read_sensor_data <- function(file_path,
                             sep = " ",
                             verbose = getOption(
                               "seatek.read.verbose",
                               interactive()
                             )) {
  file_path <- normalizePath(file_path)
  if (isTRUE(verbose)) {
    cat(sprintf("  📂 Reading: %s\n", basename(file_path)))
    message(sprintf("Reading sensor file: %s", basename(file_path)))
  }
  validate_sensor_file(file_path)

  dt <- tryCatch(
    fread(file_path,
      header = FALSE, sep = sep, fill = TRUE,
      na.strings = c("NA")
    ),
    error = function(e) {
      stop(sprintf("Error reading %s: %s", basename(file_path), e$message))
    }
  )
  if (ncol(dt) < 33) {
    warning(sprintf(
      "File %s has only %d columns; expected >=33.",
      basename(file_path), ncol(dt)
    ))
  }
  total_cols <- ncol(dt)
  sensor_cols <- min(total_cols - 1, 32)
  # Name sensors and timestamp
  setnames(dt, 1:sensor_cols, sprintf("Sensor%02d", 1:sensor_cols))
  if (total_cols >= sensor_cols + 1) {
    setnames(dt, sensor_cols + 1, "Timestamp")
  }
  # Keep only sensor columns + Timestamp
  # ⚡ Bolt: Use by-reference deletion to prevent deep copy memory allocations
  # and use set() instead of := for faster updates in functions
  cols_to_keep <- c(
    sprintf("Sensor%02d", 1:sensor_cols),
    "Timestamp"
  )
  cols_to_drop <- setdiff(names(dt), cols_to_keep)
  if (length(cols_to_drop) > 0) {
    set(dt, j = cols_to_drop, value = NULL)
  }
  # Convert timestamp if numeric
  # ⚡ Bolt: Prevent redundant memory allocations and full traversals
  # by using anyNA and reusing the parsed numeric timestamp vector
  # instead of calling as.numeric twice. Also, check if it's already POSIXct
  # because fread might auto-parse it.
  ts_col <- .subset2(dt, "Timestamp")
  if (!inherits(ts_col, "POSIXct")) {
    if (is.numeric(ts_col)) {
      num_ts <- ts_col
    } else {
      num_ts <- suppressWarnings(as.numeric(ts_col))
    }
    if (!anyNA(num_ts)) {
      # ⚡ Bolt: Bypass generic dispatch and origin conversion overhead
      # for numeric Unix timestamps
      set(dt, j = "Timestamp", value = .POSIXct(num_ts, tz = "UTC")) # nolint: object_name_linter
    }
  }
  dt
}

# Utility: Execute a list of tasks in parallel (or serially as fallback)
execute_tasks_parallel <- function(tasks, task_func) {
  if (length(tasks) == 0) {
    return(list())
  }

  if (requireNamespace("parallel", quietly = TRUE)) {
    cores_detected <- tryCatch(parallel::detectCores(),
      error = function(e) NA_real_
    )
    if (!is.numeric(cores_detected) || !is.finite(cores_detected) ||
      cores_detected < 1) {
      cores <- 1L
    } else {
      cores <- max(1L, as.integer(cores_detected) - 1L)
    }
    if (.Platform$OS.type == "unix") {
      out_files <- parallel::mclapply(tasks, function(task) {
        tryCatch(task_func(task), error = function(e) {
          structure(conditionMessage(e), class = "try-error", condition = e)
        })
      }, mc.cores = cores)
    } else {
      cl <- parallel::makeCluster(cores) # nolint: object_usage_linter
      on.exit(parallel::stopCluster(cl), add = TRUE)
      out_files <- parallel::parLapply(cl, tasks, task_func)
    }
    failed <- vapply(out_files, function(x) {
      is.null(x) || inherits(x, "try-error")
    }, logical(1))
    if (any(failed)) {
      failed_idx <- which(failed)
      details <- vapply(failed_idx, function(i) {
        task <- tasks[[i]]
        label <- if (is.list(task) && is.character(task$out_raw)) {
          task$out_raw
        } else {
          sprintf("task %d", i)
        }
        reason <- if (is.null(out_files[[i]])) {
          "no result returned"
        } else {
          trimws(as.character(out_files[[i]]))
        }
        sprintf("%s: %s", label, reason)
      }, character(1))
      stop(sprintf("%d of %d parallel task(s) failed:\n%s",
             length(failed_idx), length(tasks), paste(details, collapse = "\n")
           ), call. = FALSE)
    }
    out_files
  } else {
    out_files <- vector("list", length(tasks))
    pb_write <- txtProgressBar(min = 0, max = length(tasks), style = 3, char = "█")
    tryCatch(
      {
        for (i in seq_along(tasks)) {
          out_files[[i]] <- task_func(tasks[[i]])
          setTxtProgressBar(pb_write, i)
        }
      },
      finally = close(pb_write)
    )
    out_files
  }
}

# Helper to derive sheet name from sensor data filename
derive_sheet_name <- function(filename) {
  # Derive sheet/year name
  year_tag <- sub("^SS_Y([0-9]{2})\\.txt$", "\\1", basename(filename))
  # Map Y01=1995, Y02=1996, ..., Y20=2014
  year_num <- as.integer(year_tag)
  if (!is.na(year_num) && year_num >= 1 && year_num <= 20) {
    as.character(1994 + year_num)
  } else {
    basename(filename)
  }
}

# Helper to calculate summary metrics for all sensor columns
calculate_sensor_metrics_table <- function(df, sensor_names) {
  # ⚡ Bolt: Replace multiple lapply(.SD, ...) calls with a direct for loop
  # over sensor columns using pre-calculated row indices. This significantly
  # reduces execution time by avoiding .SD closure and redundant subsetting
  # overhead.
  n_rows <- nrow(df)
  idx_first <- 1:min(10, n_rows)
  idx_last <- max(1, n_rows - 4):n_rows

  len_sensors <- length(sensor_names)
  first10 <- numeric(len_sensors)
  last5 <- numeric(len_sensors)
  full <- numeric(len_sensors)

  # ⚡ Bolt: Use .subset2 to avoid [[.data.frame dispatch overhead
  for (j in seq_len(len_sensors)) {
    v <- .subset2(df, sensor_names[j])

    v_first <- v[idx_first]
    w_first <- which(v_first > 0)
    first10[j] <- sum(v_first[w_first]) / length(w_first)

    v_last <- v[idx_last]
    w_last <- which(v_last > 0)
    last5[j] <- sum(v_last[w_last]) / length(w_last)

    w_full <- which(v > 0)
    full[j] <- sum(v[w_full]) / length(w_full)
  }
  diff <- full - first10

  # ⚡ Bolt: Store results natively as data.table with explicit Sensor ID
  # Avoids data.frame/row.names overhead and enables fast rbindlist downstream
  data.table(
    Sensor = sensor_names,
    first10 = first10,
    last5 = last5,
    full = full,
    within_diff = diff
  )
}

# Helper to compute metrics for a single sensor dataframe
compute_sensor_metrics <- function(df, filename) {
  # OPTIMIZATION: which(x > 0) is natively faster at dropping NAs than
  # !is.na() &
  # ⚡ Bolt: Replace regex grep with native startsWith for faster column
  # name subsetting
  sensor_names <- names(df)[startsWith(names(df), "Sensor")]
  dt <- calculate_sensor_metrics_table(df, sensor_names)
  sheet_name <- derive_sheet_name(filename)

  list(dt = dt, sheet_name = sheet_name)
}

# Top-level helper function for parallel export
write_task <- function(task) {
  # Use full namespace just to be safe
  openxlsx::write.xlsx(task$df, task$out_raw, overwrite = TRUE)
  task$out_raw
}

# Helper for parallel export
export_raw_data_parallel <- function(raw_export_tasks) {
  if (length(raw_export_tasks) > 0) {
    out_files <- execute_tasks_parallel(raw_export_tasks, write_task)
    message(paste0(sprintf("Raw data written to %s", out_files),
      collapse = "\n"
    ))
  }
}

# Discover and validate sensor data files
find_sensor_files <- function(data_dir, pattern = "^SS_Y[0-9]{2}\\.txt$") {
  files <- list.files(data_dir, pattern = pattern, full.names = TRUE)
  if (length(files) == 0) {
    stop(sprintf("No sensor files found matching %s in %s", pattern, data_dir))
  }
  files
}

# Read and process metrics for a single sensor data file
process_sensor_file <- function(file_path, data_dir) {
  df <- read_sensor_data(file_path, verbose = FALSE)
  # Export raw data to Excel
  # ⚡ Bolt: sub() is ~3x faster than tools::file_path_sans_ext + paste0
  out_raw <- file.path(data_dir, sub("\\.txt$", ".xlsx", basename(file_path)))
  raw_task <- list(df = df, out_raw = out_raw)

  # Compute summary metrics
  metrics_res <- compute_sensor_metrics(df, file_path)

  list(
    dt = metrics_res$dt,
    sheet_name = metrics_res$sheet_name,
    raw_task = raw_task
  )
}

# Process a batch of sensor files with progress tracking
process_sensor_files_batch <- function(files, data_dir) {
  cat(sprintf(
    "\n🚀 Found %d sensor files. Starting processing...\n",
    length(files)
  ))
  # ⚡ Bolt: Pre-allocate lists to avoid O(N^2) memory reallocation overhead
  # in loops
  results <- vector("list", length(files))
  sheet_names <- character(length(files))
  raw_export_tasks <- vector("list", length(files))
  pb <- txtProgressBar(min = 0, max = length(files), style = 3, char = "█")
  on.exit(
    {
      if (!is.null(pb)) {
        close(pb)
        pb <- NULL
      }
    },
    add = TRUE
  )

  for (i in seq_along(files)) {
    item <- process_sensor_file(files[i], data_dir)
    raw_export_tasks[[i]] <- item$raw_task
    results[[i]] <- item$dt
    sheet_names[i] <- item$sheet_name
    setTxtProgressBar(pb, i)
  }
  close(pb)
  names(results) <- sheet_names

  list(
    results = results,
    raw_export_tasks = raw_export_tasks
  )
}

# SECURITY: Reject every sensor file outside the validated data directory,
# including paths that escape through ".." or symbolic links.
validate_sensor_files_containment <- function(files, target_dir) {
  if (!is.character(files)) {
    stop("SECURITY: Path traversal detected. Sensor files must be character paths.")
  }
  root <- paste0(normalizePath(target_dir, winslash = "/"), "/")
  for (file in files) {
    if (is.na(file) || !nzchar(file)) {
      stop("SECURITY: Path traversal detected. Invalid sensor file path.")
    }
    resolved <- normalizePath(file, winslash = "/", mustWork = FALSE)
    if (is.na(resolved) || !startsWith(resolved, root)) {
      stop(paste(
        "SECURITY: Path traversal detected.",
        "Every sensor file must be within the validated data directory."
      ))
    }
    # Missing paths and dangling symlinks cannot be canonicalized reliably.
    if (!file.exists(file)) {
      stop(sprintf("Invalid file: %s", file))
    }
  }
  files
}

# Resolve input files and output directory for batch processing
resolve_sensor_inputs <- function(sensor_files = NULL, data_dir = NULL) {
  if (is.null(sensor_files)) {
    if (is.null(data_dir)) {
      stop("Data directory not provided.")
    }
    target_dir <- auto_detect_data_dir(data_dir)
    files <- find_sensor_files(target_dir)
    files <- validate_sensor_files_containment(files, target_dir)
    return(list(files = files, data_dir = target_dir))
  }

  if (length(sensor_files) == 0) {
    stop("No sensor files provided.")
  }

  # If a single argument is provided without .txt extension, treat as data_dir
  if (length(sensor_files) == 1 && !is.na(sensor_files[1]) &&
      !endsWith(sensor_files[1], ".txt")) {
    target_dir <- auto_detect_data_dir(sensor_files[1])
    files <- find_sensor_files(target_dir)
    files <- validate_sensor_files_containment(files, target_dir)
    return(list(files = files, data_dir = target_dir))
  }

  if (!is.character(sensor_files) || anyNA(sensor_files) || any(!nzchar(sensor_files))) {
    stop("SECURITY: Path traversal detected. Invalid sensor file path.")
  }

  # Enforce containment on every explicit file, not only the first file.
  raw_dir <- if (!is.null(data_dir)) data_dir else dirname(sensor_files[1])
  target_dir <- auto_detect_data_dir(raw_dir)
  files <- validate_sensor_files_containment(sensor_files, target_dir)

  list(files = files, data_dir = target_dir)
}

# Process all sensor files: export raw, compute metrics
process_all_data <- function(sensor_files = NULL, data_dir = NULL) {
  inputs <- resolve_sensor_inputs(sensor_files, data_dir)
  files <- inputs$files
  target_dir <- inputs$data_dir

  batch_res <- process_sensor_files_batch(files, target_dir)
  results <- batch_res$results
  raw_export_tasks <- batch_res$raw_export_tasks

  cat(paste(
    "\nℹ Sensor files read and metrics computed;",
    "starting raw Excel exports...\n"
  ))

  # ⚡ Bolt: Parallelize raw Excel writes to remove serial I/O bottleneck
  cat("\n⚡ Writing raw Excel files in parallel...\n")
  export_raw_data_parallel(raw_export_tasks)
  cat("✅ Raw files written.\n")
  results
}

# Write a single year's sheet to the workbook
write_year_sheet <- function(wb, year, data, header_style,
                             highlight_style_yearly = NULL) {
  addWorksheet(wb, year)
  # ⚡ Bolt: No as.data.frame() conversion needed, use data.table natively
  writeData(wb,
    sheet = year, x = data, rowNames = FALSE,
    headerStyle = header_style
  )
  freezePane(wb, sheet = year, firstRow = TRUE)
  # Optional: highlight largest within_diff in each year
  if ("within_diff" %in% colnames(data) && !is.null(highlight_style_yearly) &&
    nrow(data) > 0 && is.numeric(data$within_diff)) {
    max_idx <- which.max(abs(data$within_diff))
    if (length(max_idx) == 1L) {
      addStyle(wb,
        sheet = year, style = highlight_style_yearly,
        rows = max_idx + 1,
        cols = which(colnames(data) == "within_diff"),
        gridExpand = TRUE, stack = TRUE
      )
    }
  }
}

# Compute summary statistics for a numeric vector across years
compute_vector_summary_stats <- function(v_val) {
  # ⚡ Bolt: Safe inline vector filtering with short-circuit anyNA check
  if (anyNA(v_val)) v_val <- v_val[!is.na(v_val)]
  n <- length(v_val)
  if (n == 0) {
    list(
      mean = NA_real_, sd = NA_real_, median = NA_real_, mad = NA_real_,
      min = NA_real_, max = NA_real_, count = 0L, rollmean3 = NA_real_
    )
  } else {
    # ⚡ Bolt: Pre-calculate median and pass to mad() via center argument
    # ⚡ Bolt: Bypass S3 method dispatch overhead with median.default()
    med <- median.default(v_val)
    list(
      mean      = mean.default(v_val),
      sd        = sqrt(var(v_val)),
      median    = med,
      # ⚡ Bolt: Inline mad calculation to bypass function call overhead
      mad       = 1.4826 * median.default(abs(v_val - med)),
      min       = min(v_val),
      max       = max(v_val),
      count     = n,
      rollmean3 = if (n < 3) NA_real_ else sum(v_val[(n - 2):n]) / 3
    )
  }
}

# Generate structured column names for summary statistics
generate_summary_stat_names <- function(metrics) {
  stat_names <- c(
    "mean", "sd", "median", "mad", "min", "max",
    "count", "rollmean3"
  )
  c(
    "Sensor",
    paste(rep(metrics, each = length(stat_names)),
      stat_names,
      sep = "_"
    )
  )
}

# Aggregate summary statistics per metric, grouped by Sensor
aggregate_metric_stats <- function(all_stats_dt, metrics) {
  if (!is.character(metrics) || length(metrics) == 0) {
    stop("aggregate_metric_stats: 'metrics' must be a non-empty character vector")
  }
  unknown <- setdiff(metrics, names(all_stats_dt))
  if (length(unknown) > 0) {
    stop(sprintf(
      "aggregate_metric_stats: unknown metric column(s): %s",
      paste(unknown, collapse = ", ")
    ))
  }
  # ⚡ Bolt: Use lapply(.SD) natively grouped by Sensor to bypass the expensive
  # melt -> aggregate -> melt -> dcast pipeline, reducing memory allocation.
  # ⚡ Bolt: Use keyby = "Sensor" to ensure the output is sorted like dcast.
  summary_wide <- all_stats_dt[,
    unlist(
      unname(lapply(.SD, compute_vector_summary_stats)),
      recursive = FALSE,
      use.names = FALSE
    ),
    keyby = "Sensor", .SDcols = metrics
  ]

  new_names <- generate_summary_stat_names(metrics)
  setnames(summary_wide, new_names)
  summary_wide
}

# Add percent non-missing for the 'full' metric. A zero results_count yields
# NA (never Inf/NaN).
add_pct_nonmissing <- function(summary_wide, results_count) {
  if (!"full_count" %in% names(summary_wide)) {
    stop("add_pct_nonmissing: 'summary_wide' must contain a 'full_count' column")
  }
  pct <- if (results_count > 0) {
    100 * summary_wide$full_count / results_count
  } else {
    rep(NA_real_, nrow(summary_wide))
  }
  if (is.data.table(summary_wide)) {
    set(summary_wide, j = "full_pct_nonmissing", value = pct)
  } else {
    summary_wide$full_pct_nonmissing <- pct
  }
  summary_wide
}

# Compute summary statistics across all years
calculate_summary_stats <- function(results) {
  if (length(results) == 0) {
    stop("calculate_summary_stats: 'results' must contain at least one year")
  }
  # Add summary sheet with overall stats
  # ⚡ Bolt: No lapply conversion required. results list natively contains
  # data.tables
  all_stats_dt <- rbindlist(results, idcol = "Year")

  # Identify metric columns (numeric columns excluding ID columns)
  metrics <- setdiff(names(all_stats_dt), c("Sensor", "Year"))

  summary_wide <- aggregate_metric_stats(all_stats_dt, metrics)
  summary_wide <- add_pct_nonmissing(summary_wide, length(results))

  summary_wide # Implicit return
}

# Helper function to export summary sheet and CSV
export_summary_sheet_and_csv <- function(wb, df, output_file, header_style,
                                         sheet_name, suffix, msg_prefix) {
  addWorksheet(wb, sheet_name)
  writeData(wb, sheet = sheet_name, x = df, headerStyle = header_style)
  freezePane(wb, sheet = sheet_name, firstRow = TRUE)

  csv_file <- sub("\\.xlsx$", suffix, output_file)
  data.table::fwrite(df, csv_file, row.names = FALSE)
  message(sprintf("%s CSV written to %s", msg_prefix, csv_file))
  cat(sprintf("  📄 Saved: %s\n", basename(csv_file)))
  invisible(NULL)
}

# Write top sensors summary
export_top_sensors_summary <- function(wb, summary_df, output_file,
                                       header_style) {
  if (!"within_diff_mean" %in% colnames(summary_df)) {
    return()
  }

  abs_diff <- abs(summary_df$within_diff_mean)
  top_n <- 5
  cols_to_keep <- c(
    "Sensor", "within_diff_mean",
    "full_mean", "full_sd",
    "full_pct_nonmissing"
  )
  if (is.data.table(summary_df)) {
    # use get or with=FALSE to avoid no visible binding warning for
    # ..cols_to_keep
    # ⚡ Bolt: Apply row subsetting directly to the order index to prevent
    # allocating memory for a full O(N) copy of the sorted dataset.
    top_sensors <-
      summary_df[order(-abs_diff)[1:top_n], cols_to_keep, with = FALSE]
  } else {
    top_sensors <- summary_df[order(-abs_diff)[1:top_n], cols_to_keep]
  }

  csv_top <- sub("\\.xlsx$", "_top_sensors.csv", output_file)
  data.table::fwrite(top_sensors, csv_top, row.names = FALSE)
  cat(sprintf("  📄 Saved: %s\n", basename(csv_top)))

  addWorksheet(wb, "Summary_Top_Sensors")
  writeData(
    wb,
    sheet = "Summary_Top_Sensors",
    x = top_sensors,
    headerStyle = header_style
  )
  freezePane(wb, sheet = "Summary_Top_Sensors", firstRow = TRUE)
  setColWidths(wb,
    sheet = "Summary_Top_Sensors", cols = seq_len(ncol(top_sensors)),
    widths = "auto"
  )
}

# Write main summary sheet and CSVs
export_main_summary <- function(wb, summary_df, output_file,
                                header_style, highlight_top_n,
                                highlight_style_summary = NULL) {
  addWorksheet(wb, "Summary")
  writeData(wb, sheet = "Summary", x = summary_df, headerStyle = header_style)
  freezePane(wb, sheet = "Summary", firstRow = TRUE)

  # Highlight top N sensors with largest absolute within_diff_mean
  if ("within_diff_mean" %in% colnames(summary_df) &&
    !is.null(highlight_style_summary)) {
    abs_diff <- abs(summary_df$within_diff_mean)
    top_idx <- order(abs_diff, decreasing = TRUE)[
      seq_len(min(highlight_top_n, length(abs_diff)))
    ]
    addStyle(wb,
      sheet = "Summary", style = highlight_style_summary,
      rows = top_idx + 1,
      cols = which(colnames(summary_df) == "within_diff_mean"),
      gridExpand = TRUE, stack = TRUE
    )
  }
  saveWorkbook(wb, output_file, overwrite = TRUE)
  message(sprintf("Summary written to %s", output_file))
  cat(sprintf("  📄 Saved: %s\n", basename(output_file)))

  # Also export summary as CSV for preview
  csv_out <- sub("\\.xlsx$", ".csv", output_file)
  data.table::fwrite(summary_df, csv_out, row.names = FALSE)
  message(sprintf("Summary CSV written to %s", csv_out))
  cat(sprintf("  📄 Saved: %s\n", basename(csv_out)))

  # Export robust stats as CSV
  csv_robust <- sub("\\.xlsx$", "_robust.csv", output_file)
  data.table::fwrite(summary_df, csv_robust, row.names = FALSE)
  message(sprintf("Robust summary CSV written to %s", csv_robust))
  cat(sprintf("  📄 Saved: %s\n", basename(csv_robust)))
}

# Write summary sheets and CSVs
write_summary_sheets <- function(wb, summary_df, output_file,
                                 header_style, highlight_top_n,
                                 highlight_style_summary = NULL) {
  # --- Comprehensive summary (all sensors) ---
  summary_df_all <- summary_df # keep a copy before filtering
  export_summary_sheet_and_csv(
    wb, summary_df_all, output_file, header_style,
    "Summary_All", "_all.csv",
    "Comprehensive summary"
  )

  # --- Filtered summary (sufficient data only) ---
  min_count <- 5
  summary_df_sufficient <- summary_df_all[
    summary_df_all$full_count >= min_count,
  ]
  export_summary_sheet_and_csv(
    wb, summary_df_sufficient, output_file,
    header_style, "Summary_Sufficient",
    "_sufficient.csv", "Filtered summary"
  )

  # Continue with filtered summary for top sensors and highlighting
  summary_df <- summary_df_sufficient

  # Flag high-variability sensors (e.g., full_sd > threshold)
  sd_threshold <- 2 # adjust as needed
  # Modifying in place if data.table
  # ⚡ Bolt: Direct unquoted column referencing is faster than standard
  # evaluation with get()
  if (is.data.table(summary_df)) {
    # nolint next: object_usage_linter.
    set(summary_df, j = "flag_high_variability", value = summary_df$full_sd > sd_threshold)
  } else {
    summary_df$flag_high_variability <- summary_df$full_sd > sd_threshold
  }

  export_top_sensors_summary(wb, summary_df, output_file, header_style)

  export_main_summary(
    wb, summary_df, output_file, header_style,
    highlight_top_n, highlight_style_summary
  )
}

# Helper function to create summary workbook styles
create_summary_styles <- function() {
  # ⚡ Bolt: Hoisted style definitions out of inner functions/loops
  # to avoid recreating styles redundantly on every sheet generation.
  header_style <- createStyle(
    textDecoration = "bold",
    fontColour = "#FFFFFF",
    bgFill = "#4F81BD"
  )
  highlight_style_yearly <- createStyle(
    fontColour = "#000000",
    bgFill = "#FFD700"
  )
  highlight_style_summary <- createStyle(
    fontColour = "#000000",
    bgFill = "#FF9999"
  )

  list(
    header = header_style,
    yearly = highlight_style_yearly,
    summary = highlight_style_summary
  )
}

# Helper function to write all yearly sheets to the workbook
write_all_yearly_sheets <- function(wb, results, header_style,
                                    highlight_style_yearly) {
  cat("\n📊 Generating yearly summary sheets...\n")
  message("Generating yearly summary sheets...")
  if (length(results) > 0) {
    pb <- txtProgressBar(min = 0, max = length(results), style = 3, char = "█")
    # 🎨 Palette: Add robust cleanup to prevent garbled console on error
    on.exit(
      {
        if (!is.null(pb)) {
          close(pb)
          pb <- NULL
        }
      },
      add = TRUE
    )
    i <- 0
    for (year in names(results)) {
      write_year_sheet(
        wb, year, results[[year]], header_style,
        highlight_style_yearly
      )
      i <- i + 1
      setTxtProgressBar(pb, i)
    }
    close(pb)
  }
  cat("\n✅ Yearly sheets generated.\n")
}

# Write combined summary workbook
dump_summary_excel <- function(results, output_file, highlight_top_n = 5) {
  wb <- createWorkbook()

  styles <- create_summary_styles()

  # Write each year's sheet
  write_all_yearly_sheets(wb, results, styles$header, styles$yearly)

  cat("\n📈 Computing summary statistics...\n")
  # Compute summary statistics
  summary_df <- calculate_summary_stats(results)

  cat("\n💾 Saving final workbook and CSV outputs...\n")
  # Write summary sheets and CSVs
  write_summary_sheets(
    wb, summary_df, output_file,
    styles$header, highlight_top_n, styles$summary
  )

  cat("\n✅ Summary workbook complete.\n")
}

resolve_pipeline_data_dir <- function(data_dir = NULL) {
  if (is.null(data_dir) || !nzchar(data_dir)) {
    data_dir <- getOption("seatek.data_dir", default = NULL)
  }
  if (is.null(data_dir) || !nzchar(data_dir)) {
    env_dir <- Sys.getenv("SEATEK_DATA_DIR", unset = "")
    if (nzchar(env_dir)) {
      data_dir <- env_dir
    }
  }
  if (is.null(data_dir) || !nzchar(data_dir)) {
    data_dir <- file.path(getwd(), "Data")
  }

  message(sprintf("Running main(). Data directory: %s", data_dir))
  if (!dir.exists(data_dir)) {
    stop(sprintf("Data directory does not exist: %s", data_dir))
  }
  normalizePath(data_dir)
}

#' Normalize and validate a summary workbook filename.
#'
#' Accepts case-insensitive `.xlsx` suffixes and rewrites them to lowercase
#' so case-sensitive `sub("\\\\.xlsx$", ...)` exporters cannot collapse CSV
#' destinations onto the workbook path.
#'
#' @param summary_filename Basename (or relative name) ending in `.xlsx`.
#' @return Character scalar with a lowercase `.xlsx` suffix.
normalize_summary_workbook_filename <- function(summary_filename) {
  stopifnot(
    is.character(summary_filename),
    length(summary_filename) == 1L,
    nzchar(summary_filename)
  )
  # SECURITY: basename-only — reject ../ or nested paths that would write
  # companion CSVs outside data_dir via file.path().
  if (!identical(summary_filename, basename(summary_filename))) {
    stop(
      "summary_filename must be a basename (no directories or '..')",
      call. = FALSE
    )
  }
  if (!grepl("\\.xlsx$", summary_filename, ignore.case = TRUE)) {
    stop(
      "summary_filename must end with .xlsx (case-insensitive)",
      call. = FALSE
    )
  }
  normalized <- sub(
    "\\.xlsx$", ".xlsx", summary_filename,
    ignore.case = TRUE
  )
  companions <- c(
    sub("\\.xlsx$", ".csv", normalized),
    sub("\\.xlsx$", "_robust.csv", normalized),
    sub("\\.xlsx$", "_top_sensors.csv", normalized),
    sub("\\.xlsx$", "_all.csv", normalized),
    sub("\\.xlsx$", "_sufficient.csv", normalized)
  )
  destinations <- c(normalized, companions)
  if (anyDuplicated(destinations) || any(companions == normalized)) {
    stop(
      paste(
        "summary_filename must yield distinct CSV destinations",
        "that differ from the workbook path"
      ),
      call. = FALSE
    )
  }
  normalized
}

execute_pipeline <- function(data_dir,
                             summary_filename = "Seatek_Summary.xlsx") {
  summary_filename <- normalize_summary_workbook_filename(summary_filename)
  results <- process_all_data(data_dir = data_dir)
  summary_out <- file.path(data_dir, summary_filename)
  dump_summary_excel(results, summary_out)
  message("Processing complete.")
  cat(sprintf("\n🎉 Pipeline finished! Output saved to: %s\n", summary_out))
}

handle_pipeline_warning <- function(w) {
  log_handler("WARNING", conditionMessage(w))
  invokeRestart("muffleWarning")
}

handle_pipeline_error <- function(e) {
  error_message <- conditionMessage(e)
  if (grepl("could not find function|Error in library|there is no package called", # nolint: line_length_linter
    error_message,
    ignore.case = TRUE
  )) {
    log_handler("DEPENDENCY_ERROR", error_message)
  } else {
    log_handler("PROCESSING_ERROR", error_message)
  }
  if (interactive()) {
    message(sprintf(
      "An error occurred: %s. Check '%s' for details.",
      error_message,
      get_seatek_log_file()
    ))
  }
}

handle_pipeline_message <- function(m) {
  log_handler("MESSAGE", conditionMessage(m))
  invokeRestart("muffleMessage")
}

#' Run Pipeline
#'
#' Executes the main data processing pipeline with error handling.
#' Log reset and package installs are explicit; sourcing this file is safe.
#'
#' @param data_dir Optional data directory override.
#' @param log_file Optional log path override (also via option/env).
#' @param reset_log When TRUE, delete the log file at pipeline start only.
#' @param summary_filename Summary workbook filename inside `data_dir`.
run_pipeline <- function(data_dir = NULL,
                         log_file = NULL,
                         reset_log = TRUE,
                         summary_filename = "Seatek_Summary.xlsx") {
  if (!is.null(log_file)) {
    set_seatek_log_file(log_file)
  }
  # ActiveBinding log_file already tracks get_seatek_log_file() live.
  # Only refresh plain legacy aliases to avoid setter recursion.

  if (isTRUE(reset_log)) {
    reset_seatek_log()
  }

  withCallingHandlers(
    {
      resolved_dir <- resolve_pipeline_data_dir(data_dir)
      execute_pipeline(resolved_dir, summary_filename = summary_filename)
    },
    warning = handle_pipeline_warning,
    error = handle_pipeline_error,
    message = handle_pipeline_message
  )
}

# Main execution block: only when this file is the Rscript entry point.
# Interactive `source()` loads functions without running the pipeline.
if (sys.nframe() == 0) {
  cat("\n🌊 Seatek Analysis Pipeline 🌊\n=============================\n")
  run_pipeline()
}
# End of script
