## 2025-02-28 - Insecure Shell Execution via bash -lc

**Vulnerability:** The automation script executed legacy string commands via
`bash -lc`. The `-l` flag creates a login shell, which automatically sources
profile scripts (e.g., `/etc/profile`, `~/.bash_profile`). If an attacker could
compromise these files, they could achieve arbitrary code execution whenever the
automation script ran. **Learning:** Using login shells (`-l`) in CI/CD
environments is rarely necessary and significantly expands the attack surface by
executing untrusted or unintended environment scripts. **Prevention:** Always
use `-c` without `-l` when shell execution is strictly required for legacy
compatibility, but prefer executing commands directly as argument lists (e.g.,
`["echo", "hello"]`) whenever possible to bypass the shell entirely and
eliminate injection risks.

## 2025-07-11 - Enforce shell=False explicitly in subprocess calls

**Vulnerability:** Subprocess calls omitted the `shell=False` parameter. While
this is the default behavior in Python, implicitly relying on the default leaves
the code vulnerable to accidental modifications (e.g., a developer explicitly
setting `shell=True` to run a complex command without realizing the security
implications) and fails static analysis checks. **Learning:** Python's default
`shell=False` is not sufficient for defense in depth. Explicitly declaring it
acts as living documentation, satisfies SAST tools like Bandit, and forces
developers to consciously consider the security implications if they ever
attempt to change it. **Prevention:** Always explicitly define `shell=False`
when using `subprocess.run`, `subprocess.check_output`, or `subprocess.Popen`
with a list of arguments. If `shell=True` is absolutely required, the inputs
must be rigorously sanitized using `shlex.quote`.

## 2025-05-18 - [Path Resolution Null Byte Denial-of-Service]

**Vulnerability:** The `read_file_safe` function in `code_health_scanner.py`
caught `OSError` and `UnicodeDecodeError`, but did not catch `ValueError`. In
Python 3.12+, `os.path.realpath()` raises a
`ValueError: lstat: embedded null character in path` if the provided filepath
string contains a null byte (`\0`). An attacker supplying a crafted path with a
null byte could cause an unhandled exception and crash the application (Denial
of Service). **Learning:** Python's path handling functions have changed their
exception behavior in newer versions regarding null bytes. We cannot rely solely
on `OSError` to catch all filesystem-related path resolution failures when
dealing with untrusted input strings. **Prevention:** When building safe file
reading wrappers or performing path sanitization on untrusted input, always
include `ValueError` in the `except` block alongside `OSError` to ensure the
application fails securely and gracefully returns an empty or default state
rather than crashing.

## 2024-06-18 - Unhandled Exception DoS via Null Bytes in File Paths

**Vulnerability:** The Python `os.path.realpath()` function (and other
filesystem functions like `open()`) in Python 3.12+ explicitly raises a
`ValueError` if the provided filepath contains a null byte (`\0`). In
`code_health_scanner.py`, `read_file_safe` was only catching `OSError` and
`UnicodeDecodeError`, meaning a crafted path containing a null byte would cause
an unhandled exception, leading to a potential Denial of Service (DoS) crash for
the entire scanner process. **Learning:** Security validations for path
traversal (like checking if the resolved path starts with the current directory)
rely on path resolution functions that can themselves become vectors for
exceptions if given anomalous input. **Prevention:** When implementing path
sanitization or reading files securely, always explicitly check for null bytes
(`if '\0' in filepath:`) or catch `ValueError` alongside `OSError` to prevent
unhandled exceptions from crafted user input.

## 2024-05-24 - Null Byte DoS in path traversal validation

**Vulnerability:** The `_is_safe_path()` function in
`outlier_analysis_series27.py` called `os.path.realpath()` outside of its
`try...except ValueError` block and lacked null byte checks. In Python 3.12+,
`os.path.realpath()` raises a `ValueError` if the provided filepath contains a
null byte (`\0`). An attacker supplying a crafted path with a null byte could
cause an unhandled exception and crash the application (Denial of Service).
**Learning:** Any path traversal validation using `os.path.realpath()` must
handle null bytes to prevent unhandled `ValueError` crashes in Python 3.12+.
Simply catching `ValueError` from `os.path.commonpath` is insufficient because
`os.path.realpath` itself will throw the exception before `commonpath` is
reached. **Prevention:** Explicitly check for null bytes
(`if '\0' in path: return False`) and ensure that calls to `os.path.realpath()`
are enclosed within a `try...except ValueError` block when processing untrusted
input.

## 2026-06-21 - [B607] Starting a process with a partial executable path

**Vulnerability:** The script executed git commands using a partial executable
path ("git") rather than an absolute path. This makes the application vulnerable
to path hijacking (where an attacker modifies the PATH environment variable to
point to a malicious executable named "git"). **Learning:** Even if the PATH is
sanitized or allowlisted, relying on the environment's PATH to resolve
executables introduces unnecessary risk. Absolute paths should always be used.
**Prevention:** Always use `shutil.which("executable_name")` to resolve the
absolute path of system binaries before passing them to `subprocess` functions.

## 2025-07-11 - [B607] Starting a process with a partial executable path (Path Hijacking Vulnerability)

**Vulnerability:** The script executed system commands via `subprocess` by
checking `shutil.which('binary')` but falling back to `"binary"` if it was not
found (e.g., `GH_BIN = shutil.which("gh") or "gh"`). This makes the application
vulnerable to path hijacking (where an attacker modifies the PATH environment
variable to point to a malicious executable, or places one in the current
working directory). **Learning:** Falling back to a bare executable name when
`shutil.which` fails defeats the purpose of the security check and introduces
unnecessary risk, especially on systems where the OS might search the current
working directory first (e.g. Windows). **Prevention:** Always exclusively use
`shutil.which("executable_name")` to resolve the absolute path of system
binaries before passing them to `subprocess` functions, and raise a clear
exception or fail gracefully if the absolute path cannot be resolved.

## 2025-07-21 - Subprocess Environment Exfiltration via Dictionary Merging

**Vulnerability:** The script manually merged external user-provided overrides
(`custom_env`) into a filtered environment dictionary `filtered_env`, and _then_
applied an explicit denylist (`GH_TOKEN`, `GITHUB_TOKEN`). If an explicit
credential was provided in `custom_env`, it was correctly allowed _unless_ it
matched the denylist. However, if a heuristic (like filtering out keys
containing `TOKEN` or `SECRET`) is added _after_ the `custom_env` is applied, it
will mistakenly strip explicitly provided credentials required by the automation
scripts. More dangerously, if the heuristic runs _before_ the overrides but is
poorly implemented, implicit secrets might bleed through. **Learning:**
Defense-in-depth environment variable filtering requires order-of-operations
awareness. Heuristics meant to prevent implicit "environment bleed" from the
runner must run on the base environment _before_ user-specified overrides are
applied, so that the overrides are trusted and not accidentally stripped.
**Prevention:** When applying heuristic filters to prevent credential
exfiltration in `subprocess` environments, apply the heuristic to the base
environment, _then_ merge explicitly provided custom overrides, and finally
apply any hardcoded strict denylists as a last line of defense.

## 2025-07-21 - Extract complex security logic to prevent Code Health decline

**Vulnerability:** Adding the heuristic environment variable filter directly
into `filter_env_securely` increased the function's complexity, triggering a
"Complex Method" hotspot decline in CodeScene. While the security logic was
correct, overly complex methods become harder to maintain and audit, which is
itself a long-term security risk. **Learning:** Security enhancements should not
degrade code health metrics like cyclomatic complexity. Code that is hard to
read is hard to secure. **Prevention:** When adding new security layers or
heuristics to existing functions, extract the logic into small, standalone,
single-responsibility helper functions (e.g.,
`_remove_heuristic_secrets(env_dict)`) to maintain the Code Health score and
improve readability.

## 2026-07-15 - [Security Improvement] SAST Tuning for Subprocess Security

**Vulnerability:** The Bandit static analysis tool flagged false positives
(`B603` and `B404`) in `code_health_scanner.py` and
`.github/scripts/repository_automation_common.py` regarding `subprocess`
executions. While the usage was actually safe (utilizing `shutil.which` and
explicitly avoiding `shell=True` with hardcoded arrays), leaving false positives
unresolved degrades the signal-to-noise ratio of security tooling, which can
lead to actual vulnerabilities being ignored.

**Learning:** Proper SAST hygiene requires explicitly addressing false
positives. Ignoring them creates alert fatigue and masks real issues. By
appending inline suppression flags (e.g., `# nosec B603`), the tool acknowledges
the manual review of the specific pattern, ensuring the scan remains clean and
actionable.

**Prevention:** When writing or auditing `subprocess` calls, ensure they
strictly use `shell=False` and array arguments. Once validated as safe against
command injection, explicitly append `# nosec B603` to the call and
`# nosec B404` to the import to document the security review and prevent SAST
noise in automated pipelines.

## 2025-07-21 - Subprocess Environment Exfiltration via Dictionary Merging

**Vulnerability:** The script manually merged external user-provided overrides
(`custom_env`) into a filtered environment dictionary `filtered_env`, and _then_
applied an explicit denylist (`GH_TOKEN`, `GITHUB_TOKEN`). If an explicit
credential was provided in `custom_env`, it was correctly allowed _unless_ it
matched the denylist. However, if a heuristic (like filtering out keys
containing `TOKEN` or `SECRET`) is added _after_ the `custom_env` is applied, it
will mistakenly strip explicitly provided credentials required by the automation
scripts. More dangerously, if the heuristic runs _before_ the overrides but is
poorly implemented, implicit secrets might bleed through. **Learning:**
Defense-in-depth environment variable filtering requires order-of-operations
awareness. Heuristics meant to prevent implicit "environment bleed" from the
runner must run on the base environment _before_ user-specified overrides are
applied, so that the overrides are trusted and not accidentally stripped.
**Prevention:** When applying heuristic filters to prevent credential
exfiltration in `subprocess` environments, apply the heuristic to the base
environment, _then_ merge explicitly provided custom overrides, and finally
apply any hardcoded strict denylists as a last line of defense.

## 2026-07-29 - [File Read DoS via Special Files]

**Vulnerability:** The `read_file_safe` function in `code_health_scanner.py`
attempted to read files using `open()` without first verifying that the file was
a regular file. If a path pointing to a special file, such as a FIFO (named
pipe) or device file, was passed to the function, the `open()` call or
subsequent `read()` could block indefinitely, causing the scanner process to
hang (Denial of Service). **Learning:** Checking for file existence and size is
insufficient when interacting with untrusted file paths. Special file types can
have blocking behaviors or infinite streams (e.g., `/dev/zero`) that circumvent
simple size checks if the check is performed after opening the file, or if the
metadata check doesn't identify the file type. **Prevention:** Always verify
that a file is a regular file using `os.path.isfile()` or
`stat.S_ISREG(os.stat(path).st_mode)` before attempting to open and read its
contents, especially in security wrappers designed to read untrusted files
safely.

## 2026-07-29 - [File Read DoS via Special Files]

**Vulnerability:** The `read_file_safe` function in `code_health_scanner.py`
attempted to read files using `open()` without first verifying that the file was
a regular file. If a path pointing to a special file, such as a FIFO (named
pipe) or device file, was passed to the function, the `open()` call or
subsequent `read()` could block indefinitely, causing the scanner process to
hang (Denial of Service). **Learning:** Checking for file existence and size is
insufficient when interacting with untrusted file paths. Special file types can
have blocking behaviors or infinite streams (e.g., `/dev/zero`) that circumvent
simple size checks if the check is performed after opening the file, or if the
metadata check doesn't identify the file type. **Prevention:** Always verify
that a file is a regular file using `os.path.isfile()` or
`stat.S_ISREG(os.stat(path).st_mode)` before attempting to open and read its
contents, especially in security wrappers designed to read untrusted files
safely.

## 2026-08-10 - [B607] Starting a process with a partial executable path (Path Hijacking Vulnerability)

**Vulnerability:** The script executed system commands via `subprocess` by
checking `shutil.which('binary')` but falling back to `"binary"` if it was not
found (e.g., `GH_BIN = shutil.which("gh") or "gh"`). This makes the application
vulnerable to path hijacking (where an attacker modifies the PATH environment
variable to point to a malicious executable, or places one in the current
working directory). **Learning:** Falling back to a bare executable name when
`shutil.which` fails defeats the purpose of the security check and introduces
unnecessary risk, especially on systems where the OS might search the current
working directory first (e.g. Windows). **Prevention:** Always exclusively use
`shutil.which("executable_name")` to resolve the absolute path of system
binaries before passing them to `subprocess` functions, and raise a clear
exception or fail gracefully if the absolute path cannot be resolved.

## 2026-07-29 - [File Read DoS via Special Files]

**Vulnerability:** The `_hotspot_line_count` function in
`.github/scripts/repository_automation_tasks.py` attempted to read files using
`open()` without first verifying that the file was a regular file. If a path
pointing to a special file, such as a FIFO (named pipe) or device file, was
passed to the function, the `open()` call or subsequent `read()` could block
indefinitely, causing the scanner process to hang (Denial of Service).
**Learning:** Checking for file existence and size is insufficient when
interacting with untrusted file paths. Special file types can have blocking
behaviors or infinite streams (e.g., `/dev/zero`) that circumvent simple size
checks if the check is performed after opening the file, or if the metadata
check doesn't identify the file type. **Prevention:** Always verify that a file
is a regular file using `os.path.isfile()` or
`stat.S_ISREG(os.stat(path).st_mode)` before attempting to open and read its
contents, especially in security wrappers designed to read untrusted files
safely.


## 2026-08-15 - [Path Traversal in Line Counter]

**Vulnerability:** `_hotspot_line_count` did not verify that the
resolved path stayed inside the repository workspace (`ROOT`).
**Learning:** `open()` follows symlinks. Without an
`os.path.realpath` bounds check, a symlink under the repo can point at
`/etc/passwd` or an external `.env` and be read by the scanner.
**Prevention:** Resolve with `os.path.realpath` and require
`resolved.startswith(base_dir + os.sep)` (or equality) before opening.

## 2026-11-01 - [Unsafe Dynamic Code Execution in Tests via eval(parse())]

**Vulnerability:** In `tests/testthat/test-execute_tasks_parallel.R`, tests mocked function behavior by deparsing function bodies into strings, performing string substitutions (`gsub`), and evaluating the resulting text using `eval(parse(text = ...))`. This anti-pattern can lead to code injection vulnerabilities, unpredictable test behavior, and dangerous precedents that risk leaking into production code.
**Learning:** String-based function patching with `eval(parse(text = ...))` is error-prone, bypasses static analysis, and creates execution risks. Modern test frameworks provide safe, structured mocking mechanisms such as `testthat::with_mocked_bindings()`.
**Prevention:** Always use safe, lexical/environment-based mocking utilities like `testthat::with_mocked_bindings()` to mock functions and namespace bindings rather than deparsing and dynamically re-evaluating source strings.

## 2026-11-11 - [Prevent TOCTOU in File Reads]

**Vulnerability:** A path-based `os.path.isfile` check followed by
`open()` races: an attacker can swap the target for a FIFO between the
two calls and hang the reader (Denial of Service).
**Learning:** File-type checks against a path are not safe if a later
`open()` uses that same path; the type can change in between.
**Prevention:** Open with `os.open(..., O_RDONLY | O_NONBLOCK |
O_NOFOLLOW)` when available, verify `stat.S_ISREG(os.fstat(fd).st_mode)`,
then read via `os.fdopen(fd)`. Without those POSIX flags, `fstat` still
rejects non-regular files after open, but FIFO non-blocking and
final-component symlink refusal need the flags.
## 2026-08-11 - [File Read DoS via IsADirectoryError]

**Vulnerability:** In `.github/scripts/repository_automation_common.py` and
`.github/scripts/repository_automation_tasks.py`, `path.exists()` or no check
at all was used before calling `path.read_text()`. If the path points to a
directory instead of a regular file, `path.read_text()` will raise an
`IsADirectoryError`, causing the script to crash.
**Learning:** `path.exists()` returns `True` for directories. Therefore, it is
unsafe to use it as a guard before reading a file's contents using
`pathlib.Path.read_text()`.
**Prevention:** When validating a path before reading its contents with
`pathlib.Path` (e.g., `path.read_text()`), always use `path.is_file()`
instead of `path.exists()`.

## 2025-05-06 - Unhandled subprocess timeout exception

**Vulnerability:** The `run_shell_command` function in
`repository_automation_common.py` did not handle `subprocess.TimeoutExpired`.
**Learning:** External automation commands can hang indefinitely or timeout.
Unhandled timeout exceptions during subprocess execution can leak stack traces
and cause Denial of Service (DoS) by crashing the orchestrating script.
**Prevention:** Always wrap `subprocess.run` calls (that use a `timeout`
argument) with a `try-except subprocess.TimeoutExpired` block to securely fail
and return a predefined error state or exit code (like 124).
