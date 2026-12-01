# Configurable logging for Seatek Analysis.
# SECURITY: Sourcing this file must not create, truncate, or delete log files.

.seatek_log_state <- new.env(parent = emptyenv())
.seatek_log_state$path <- NULL

#' Resolve the active Seatek log file path.
#'
#' Precedence: explicit `set_seatek_log_file()`, option `seatek.log_file`,
#' env `SEATEK_LOG_FILE`, then `processing_warnings.log` under `getwd()`.
#'
#' @return Character scalar path.
get_seatek_log_file <- function() {
  explicit <- .seatek_log_state$path
  if (!is.null(explicit) && nzchar(explicit)) {
    return(explicit)
  }

  opt <- getOption("seatek.log_file", default = NULL)
  if (!is.null(opt) && nzchar(opt)) {
    return(opt)
  }

  env <- Sys.getenv("SEATEK_LOG_FILE", unset = "")
  if (nzchar(env)) {
    return(env)
  }

  file.path(getwd(), "processing_warnings.log")
}

#' Set the active Seatek log file path for this session.
#'
#' Also refreshes any legacy `log_file` binding in the caller/script
#' environment so it cannot drift from `get_seatek_log_file()`.
#'
#' @param path Character scalar path, or NULL to clear the override.
#' @return Invisible resolved path.
set_seatek_log_file <- function(path) {
  if (is.null(path)) {
    .seatek_log_state$path <- NULL
  } else {
    stopifnot(is.character(path), length(path) == 1L, nzchar(path))
    .seatek_log_state$path <- path
  }

  resolved <- get_seatek_log_file()
  # Refresh plain legacy aliases only. Active bindings already resolve live;
  # assigning into them would recurse through this setter.
  .seatek_sync_plain_log_file_alias(resolved)
  invisible(resolved)
}

.seatek_sync_plain_log_file_alias <- function(resolved) {
  env <- parent.frame(2L)
  visited <- new.env(parent = emptyenv())
  while (!identical(env, emptyenv())) {
    key <- format(env)
    if (exists(key, envir = visited, inherits = FALSE)) {
      break
    }
    assign(key, TRUE, envir = visited)

    if (exists("log_file", envir = env, inherits = FALSE) &&
      !bindingIsActive("log_file", env)) {
      assign("log_file", resolved, envir = env)
      break
    }
    env <- parent.env(env)
  }
  invisible(NULL)
}

#' Delete an existing log file so a new run starts clean.
#'
#' Call this explicitly from pipeline entry points — never at source time.
#'
#' @param path Log file path; defaults to `get_seatek_log_file()`.
#' @return Invisible path.
reset_seatek_log <- function(path = get_seatek_log_file()) {
  stopifnot(is.character(path), length(path) == 1L, nzchar(path))
  if (file.exists(path)) {
    file.remove(path)
  }
  invisible(path)
}

#' Append a structured log line.
#'
#' @param type Log channel label (e.g. WARNING, MESSAGE).
#' @param msg Message text.
#' @param log_file Destination path; defaults to `get_seatek_log_file()`.
#' @return Invisible NULL.
log_handler <- function(type, msg, log_file = get_seatek_log_file()) {
  cat(sprintf("[%s] %s\n", type, msg), file = log_file, append = TRUE)
  invisible(NULL)
}
