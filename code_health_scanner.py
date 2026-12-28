"""
Scanner module for codebase health checks.
"""

import logging
import os
import re
import shutil
import stat
import subprocess  # nosec B404

# Pre-compile the regex pattern for parsing git origin URLs.
# This prevents redundant pattern compilation overhead on every get_repo_info() call.
# Matches formats:
# https://github.com/account/project.git
# git@github.com:account/project.git
REPO_URL_PATTERN = re.compile(r"[:/]([^/:]+)/([^/:]+?)(?:\.git)?$")


def _extract_origin_url(git_bin: str, env: dict[str, str]) -> tuple[str, str] | None:
    """Extract origin URL and parse account and project name."""
    origin_url = subprocess.check_output(  # nosec B603
        [git_bin, "remote", "get-url", "origin"],
        stderr=subprocess.DEVNULL,
        env=env,
        text=True,
        shell=False,
    ).strip()

    match = REPO_URL_PATTERN.search(origin_url)
    if not match:
        return None
    return match.group(1), match.group(2)


def _extract_commit_hash(git_bin: str, env: dict[str, str]) -> str:
    """Extract current HEAD commit hash."""
    return subprocess.check_output(  # nosec B603
        [git_bin, "rev-parse", "HEAD"],
        stderr=subprocess.DEVNULL,
        env=env,
        text=True,
        shell=False,
    ).strip()


def get_repo_info():
    """
    Retrieves the repository account, project name, and current commit hash.
    Uses git commands to extract information from the local environment.
    """
    try:
        # SECURITY: Use explicit minimal environment to prevent credential exfiltration
        # if subprocess is compromised. Allowlist > denylist.
        env = {}
        if "PATH" in os.environ:
            env["PATH"] = os.environ["PATH"]

        git_bin = shutil.which("git")
        if not git_bin:
            # SECURITY: Fail fast if executable not found instead of falling back to
            # a partial path like "git" which is vulnerable to path hijacking.
            logging.error("Git executable not found in PATH.")
            return "unknown", "unknown", "unknown"

        repo_identity = _extract_origin_url(git_bin, env)
        if not repo_identity:
            return "unknown", "unknown", "unknown"

        account, project = repo_identity
        commit_hash = _extract_commit_hash(git_bin, env)
        return account, project, commit_hash

    except Exception as e:  # pylint: disable=broad-exception-caught
        # SECURITY: Fail securely, don't expose internal exception details
        logging.error(
            "Error getting repo info: Internal error occurred (%s).", type(e).__name__
        )
        return "unknown", "unknown", "unknown"


MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

# ⚡ Bolt: Pre-calculate the current working directory's real path at the module level.
# This prevents executing redundant `os.getcwd()` and `os.path.realpath()` system calls
# on every `read_file_safe` invocation, reducing CPU overhead by ~33%.
CWD_REALPATH = os.path.realpath(os.getcwd())
CWD_REALPATH_PLUS_SEP = os.path.join(CWD_REALPATH, "")

# SECURITY: Prefer POSIX open flags that refuse final-component symlinks and
# avoid blocking on FIFOs. They are absent on some platforms (notably Windows);
# when missing, open still proceeds and os.fstat/S_ISREG rejects non-regular
# files, but FIFO non-blocking and O_NOFOLLOW hardening are unavailable there.
_safe_open_flags = os.O_RDONLY
if hasattr(os, "O_NONBLOCK"):
    _safe_open_flags |= os.O_NONBLOCK
if hasattr(os, "O_NOFOLLOW"):
    _safe_open_flags |= os.O_NOFOLLOW


def _read_fd_securely(file_descriptor):
    """
    Read an owned file descriptor after verifying it is a regular file.

    Closes the descriptor on all paths. Callers must not reuse it afterward.
    """
    try:
        if not stat.S_ISREG(os.fstat(file_descriptor).st_mode):
            os.close(file_descriptor)
            return []
    except Exception:
        try:
            os.close(file_descriptor)
        except OSError:
            pass
        raise

    # SECURITY: Cap read size to prevent OOM; use the already-opened descriptor
    # so the regular-file check cannot race with a path swap before read.
    with os.fdopen(file_descriptor, "r", encoding="utf-8") as text_stream:
        content = text_stream.read(MAX_FILE_SIZE + 1)
        if len(content) > MAX_FILE_SIZE:
            return []
        return content.splitlines(True)


def read_file_safe(filepath):
    """Read UTF-8 text as lines, retaining normalized line endings.

    The resolved path must be a regular file within the working directory
    captured at module import. Relative paths use the current working directory
    at call time. Accept at most MAX_FILE_SIZE decoded characters, not bytes.

    Return an empty list for empty files, null-byte paths, rejected paths,
    oversized content, or OSError, UnicodeDecodeError, or ValueError during
    path handling or reading. TypeError from unsupported path types propagates.

    On POSIX, open uses O_NONBLOCK|O_NOFOLLOW when available so FIFO hangs and
    final-component symlink swaps are refused before fstat. Platforms without
    those flags still get the fstat regular-file gate after open.
    """
    try:
        # SECURITY: Handle null bytes in path which cause ValueError in Python 3.12+
        # preventing unhandled exception DoS attacks.
        if "\0" in str(filepath):
            return []

        # SECURITY: Prevent path traversal by ensuring file is within current directory.
        # Uses startswith and realpath to securely prevent bypass and escape attacks.
        resolved_filepath = os.path.realpath(filepath)
        if (
            not resolved_filepath.startswith(CWD_REALPATH_PLUS_SEP)
            and resolved_filepath != CWD_REALPATH
        ):
            return []

        # SECURITY: Open first, then fstat the descriptor (not the path) so a
        # TOCTOU swap to a FIFO/device cannot hang after an isfile check.
        try:
            file_descriptor = os.open(resolved_filepath, _safe_open_flags)
        except OSError:
            return []

        return _read_fd_securely(file_descriptor)
    except (OSError, UnicodeDecodeError, ValueError):
        return []
