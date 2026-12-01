# Configurable logging for Seatek Analysis.
# SECURITY: Sourcing this file must not create, truncate, or delete log files.

SEATEK_LOG_ALIAS <- "log_file"

.seatek_log_state <- new.env(parent = emptyenv())
.seatek_log_state$path <- NULL
.seatek_log_state$alias_env <- NULL

#' Register the environment that may hold a legacy `log_file` alias.
#'
#' `set_seatek_log_file()` only refreshes a plain binding in this env.
#' Active bindings already resolve live and are left alone.
#'
#' @param env Environment that owns the Seatek script aliases.
#' @return Invisible `env`.
register_seatek_log_alias_env <- function(env) {
  stopifnot(is.environment(env))
  .seatek_log_state$alias_env <- env
  invisible(env)
}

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
#' Refreshes a registered plain `log_file` alias when present. Does not
#' walk caller frames or overwrite unrelated bindings.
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
  alias_env <- .seatek_log_state$alias_env
  if (!is.null(alias_env) &&
    exists(SEATEK_LOG_ALIAS, envir = alias_env, inherits = FALSE) &&
    !bindingIsActive(SEATEK_LOG_ALIAS, alias_env)) {
    assign(SEATEK_LOG_ALIAS, resolved, envir = alias_env)
  }
  invisible(resolved)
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
    removed <- file.remove(path)
    if (!isTRUE(removed)) {
      stop(sprintf("Failed to remove log file: %s", path), call. = FALSE)
    }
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
