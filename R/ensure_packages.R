# Runtime dependency checks for Seatek Analysis.
# SECURITY: Never install packages as a side effect of sourcing analysis code.
# Use requirements.R, renv::restore(), or SEATEK_ALLOW_INSTALL=TRUE explicitly.

SEATEK_RUNTIME_PACKAGES <- c("data.table", "openxlsx")

#' Return package names that are not installed.
#'
#' @param packages Character vector of package names.
#' @return Character vector of missing package names.
missing_seatek_packages <- function(packages = SEATEK_RUNTIME_PACKAGES) {
  packages[!vapply(
    packages,
    FUN.VALUE = logical(1L),
    FUN = function(pkg) requireNamespace(pkg, quietly = TRUE)
  )]
}

#' Ensure required runtime packages are available.
#'
#' By default this only checks and fails closed. Installation is allowed only
#' when `install = TRUE` or `SEATEK_ALLOW_INSTALL=TRUE` in the environment.
#'
#' @param packages Character vector of package names.
#' @param install Logical; attempt install when packages are missing.
#' @param repos CRAN mirror URL (HTTPS only).
#' @return Invisible TRUE on success.
ensure_seatek_packages <- function(packages = SEATEK_RUNTIME_PACKAGES,
                                   install = FALSE,
                                   repos = "https://cloud.r-project.org") {
  missing <- missing_seatek_packages(packages)
  if (length(missing) == 0L) {
    return(invisible(TRUE))
  }

  allow_env <- toupper(Sys.getenv("SEATEK_ALLOW_INSTALL", unset = ""))
  allow_install <- isTRUE(install) || identical(allow_env, "TRUE")

  if (!allow_install) {
    stop(
      paste0(
        "Missing required R packages: ",
        paste(missing, collapse = ", "),
        ". Install via renv::restore() or source('requirements.R'). ",
        "Set SEATEK_ALLOW_INSTALL=TRUE only if an explicit install is intended."
      ),
      call. = FALSE
    )
  }

  # SECURITY: HTTPS repos only to reduce MITM risk during explicit installs.
  if (!is.character(repos) || length(repos) < 1L || any(!nzchar(repos))) {
    stop("`repos` must be a non-empty character vector.", call. = FALSE)
  }
  if (any(!startsWith(tolower(repos), "https://"))) {
    stop(
      "`repos` must use HTTPS (https://...) to reduce MITM risk.",
      call. = FALSE
    )
  }

  for (pkg in missing) {
    install.packages(pkg, repos = repos)
  }

  still_missing <- missing_seatek_packages(packages)
  if (length(still_missing) > 0L) {
    stop(
      paste0(
        "Failed to install required packages: ",
        paste(still_missing, collapse = ", ")
      ),
      call. = FALSE
    )
  }

  invisible(TRUE)
}
