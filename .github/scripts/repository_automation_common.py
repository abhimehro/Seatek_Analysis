from __future__ import annotations

import concurrent.futures
import datetime as dt
import fnmatch
import json
import logging
import os
import re
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / ".github" / "repository-automation.yml"
OUTPUT_ROOT = ROOT / ".automation-output"
DAILY_WORKFLOW_NAME = "Repository Automation - Daily"

BASH_BIN = shutil.which("bash")
if not BASH_BIN:
    raise RuntimeError("bash executable not found in PATH")

GH_BIN = shutil.which("gh")
if not GH_BIN:
    raise RuntimeError("gh executable not found in PATH")

GIT_BIN = shutil.which("git")
if not GIT_BIN:
    raise RuntimeError("git executable not found in PATH")

ALLOWED_STATUSES = {"success", "warning", "failure", "needs_review", "skipped"}

# SECURITY: Define an explicit allowlist of safe environment variables for subprocess execution.
# This prevents credential exfiltration (e.g., AWS_ACCESS_KEY_ID, NPM_TOKEN) while allowing
# standard CI and system functionality.


def _remove_heuristic_secrets(env_dict: dict[str, str]) -> None:
    """Mutates env_dict in place to remove keys matching secret heuristic."""
    sensitive_substrings = ("TOKEN", "SECRET", "KEY", "PASSWORD", "AUTH", "CRED")
    keys_to_remove = [
        k for k in env_dict if any(sub in k.upper() for sub in sensitive_substrings)
    ]
    for k in keys_to_remove:
        env_dict.pop(k, None)


def filter_env_securely(
    base_env: dict[str, str], custom_env: dict[str, str] | None = None
) -> dict[str, str]:
    """
    Applies the SAFE_ENV_VARS allowlist to the environment to prevent credential exfiltration.
    Preserves explicitly provided custom_env variables, but strictly removes high-value tokens.
    """
    env = base_env.copy()

    # Apply allowlist to base environment first
    filtered_env = {
        k: v for k, v in env.items() if k in SAFE_ENV_VARS or k.startswith("GITHUB_")
    }

    # Ensure PATH survives
    if "PATH" not in filtered_env and "PATH" in env:
        filtered_env["PATH"] = env["PATH"]

    # Strict defense in depth removal using heuristic approach
    # We apply this BEFORE custom_env overrides, so that explicitly provided secrets
    # in custom_env are allowed, but implicit environment bleed is prevented.
    _remove_heuristic_secrets(filtered_env)

    # Now apply custom overrides, allowing explicit secrets to pass through
    if custom_env:
        filtered_env.update(custom_env)

    # Specifically strip GitHub tokens for defense in depth as they are automatically available
    # but shouldn't be passed to untrusted subprocesses unless explicitly needed.
    for token in ["GH_TOKEN", "GITHUB_TOKEN"]:
        filtered_env.pop(token, None)

    return filtered_env


SAFE_ENV_VARS = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TERM",
    "LANG",
    "LC_ALL",
    "GITHUB_WORKSPACE",
    "GITHUB_REPOSITORY",
    "GITHUB_SHA",
    "GITHUB_REF",
    "GITHUB_ACTOR",
    "GITHUB_API_URL",
    "GITHUB_SERVER_URL",
    "GITHUB_GRAPHQL_URL",
    "GITHUB_RUN_ID",
    "GITHUB_RUN_NUMBER",
    "GITHUB_RUN_ATTEMPT",
    "GITHUB_ACTION",
    "RUNNER_OS",
    "RUNNER_ARCH",
    "RUNNER_NAME",
    "RUNNER_TEMP",
    "RUNNER_TOOL_CACHE",
    "CI",
}


def command_env() -> dict[str, str]:
    return {**os.environ, "GH_PAGER": "cat"}


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def iso_day(value: dt.datetime | None = None) -> str:
    return (value or now_utc()).date().isoformat()


def load_config() -> dict[str, Any]:
    # Require a regular file. Missing or non-file paths (e.g. a directory)
    # must fail closed — returning {} makes quality-assurance report
    # success with zero commands and skips configured checks.
    if not CONFIG_PATH.is_file():
        raise ValueError(f"Config path is not a regular file: {CONFIG_PATH}")
    # SECURITY: Explicit UTF-8 avoids UnicodeDecodeError DoS on non-UTF-8 locales.
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    return data.get("automation", {})


def task_dir(task: str) -> Path:
    path = OUTPUT_ROOT / task
    path.mkdir(parents=True, exist_ok=True)
    return path


def truncate(text: str, limit: int = 4000) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 15] + "\n... [truncated]"


def run_process(
    command: list[str],
    *,
    input_text: str | None = None,
    timeout: int = 300,
    check: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    proc_env = env if env is not None else command_env()
    # SECURITY: Use an explicit allowlist to prevent credential exfiltration.
    # Third-party dependencies may attempt to scrape the environment for secrets.
    if command[0] != GH_BIN:
        fallback_env = env if env is not None else os.environ
        if "PATH" not in proc_env and "PATH" in fallback_env:
            proc_env["PATH"] = fallback_env.get("PATH", "")
        proc_env = filter_env_securely(proc_env)

    return subprocess.run(  # nosec B603
        command,
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
        input=input_text,
        timeout=timeout,
        env=proc_env,
        shell=False,
    )


def run_shell_command(
    command: list[str],
    timeout: int = 1800,
    custom_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    safe_env = filter_env_securely(command_env(), custom_env)

    if isinstance(command, str):
        raise ValueError("command must be a list of arguments to avoid shell injection")

    # Secure execution without shell wrapper
    cmd_args = command
    cmd_str = " ".join(command)

    try:
        proc = run_process(cmd_args, timeout=timeout, env=safe_env)
        exit_code = proc.returncode
        stdout = truncate(proc.stdout)
        stderr = truncate(proc.stderr)
    except FileNotFoundError as exc:
        exit_code = 127
        stdout = ""
        stderr = f"Command not found: {exc}"
    except subprocess.TimeoutExpired as exc:
        exit_code = 124
        stdout = ""
        stderr = f"Command timed out after {timeout} seconds: {exc}"

    return {
        "command": cmd_str,
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
    }


def run_checked(command: list[str]) -> subprocess.CompletedProcess[str]:
    return run_process(command, check=True)


def warn_on_default(
    param_name: str, used_value: str, default_value: str, context: str = ""
) -> None:
    if used_value == default_value:
        msg = (
            f"Warning: Using default value '{default_value}' for {param_name} in {context}"
            if context
            else f"Warning: Using default value '{default_value}' for {param_name}"
        )
        print(msg, file=sys.stderr)


def warn_on_failure(
    tool: str, args: list[str], proc: subprocess.CompletedProcess[str]
) -> None:
    error_text = proc.stderr.strip() or proc.stdout.strip()
    print(
        f"Warning: `{tool} {' '.join(args)}` failed with exit code {proc.returncode}. {error_text}",
        file=sys.stderr,
    )


def gh_json(args: list[str], default=None):
    proc = run_process([GH_BIN, *args])
    if proc.returncode != 0:
        if default is not None:
            warn_on_failure("gh", args, proc)
            return default
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    output = proc.stdout.strip()
    if not output:
        return default
    return json.loads(output)


def gh_text(args: list[str], default: str = "") -> str:
    proc = run_process([GH_BIN, *args])
    if proc.returncode != 0:
        warn_on_failure("gh", args, proc)
        return default
    return proc.stdout.strip()


def writes_allowed() -> bool:
    raw = os.environ.get("AUTOMATION_ALLOW_WRITES", "false").lower()
    return raw in {"1", "true", "yes", "on"}


def ensure_gh_token() -> bool:
    return bool(os.environ.get("GH_TOKEN"))


def normalise_status(status: str) -> str:
    return status if status in ALLOWED_STATUSES else "warning"


def build_result(
    task: str, status: str, summary: str, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    result = {
        "task": task,
        "status": normalise_status(status),
        "summary": summary,
        "generated_at": now_utc().isoformat(),
    }
    if extra:
        result.update(extra)
    return result


def write_result(
    task: str, status: str, summary: str, body: str, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    result = build_result(task, status, summary, extra)
    directory = task_dir(task)
    # SECURITY: Enforce UTF-8 encoding to prevent implicit encoding bugs across systems.
    (directory / "report.md").write_text(body.rstrip() + "\n", encoding="utf-8")
    (directory / "result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(body)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(body.rstrip() + "\n\n")
    return result


def enforce_result(path_str: str) -> int:
    # SECURITY: Contain CLI-supplied paths to OUTPUT_ROOT (CWE-22) before read.
    path = Path(path_str).resolve()
    output_root = OUTPUT_ROOT.resolve()
    try:
        path.relative_to(output_root)
    except ValueError:
        print(f"Result path outside automation output: {path}")
        return 1
    if not path.is_file():
        print(f"Missing task result: {path}")
        return 1
    # SECURITY: Explicit UTF-8 avoids UnicodeDecodeError DoS on non-UTF-8 locales.
    data = json.loads(path.read_text(encoding="utf-8"))
    return 1 if data.get("status") in {"failure", "needs_review"} else 0


def command_block(entry: dict[str, Any]) -> str:
    pieces = [f"- **{entry['name']}** -> exit `{entry['exit_code']}`"]
    if entry.get("stdout"):
        pieces.append("```text\n" + entry["stdout"].strip() + "\n```")
    if entry.get("stderr"):
        pieces.append("```text\n" + entry["stderr"].strip() + "\n```")
    return "\n".join(pieces)


def matches_any(path_str: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(path_str, pattern) for pattern in patterns)


def git_output(*args: str) -> str:
    return run_checked([GIT_BIN, *args]).stdout.strip()


def safe_pr_body(title: str, updates: list[dict[str, str]], notes: list[str]) -> str:
    lines = [
        f"## {title}",
        "",
        "This draft PR was created by the consolidated repository automation workflow.",
        "",
    ]
    if updates:
        lines.extend(
            [
                "### Updates",
                "| File | Action reference | Previous | Proposed |",
                "| --- | --- | --- | --- |",
            ]
        )
        lines.extend(
            [
                f"| `{item['file']}` | `{item['action']}` | `{item['current']}` | `{item['target']}` |"
                for item in updates
            ]
        )
    if notes:
        lines.extend(["", "### Guardrails"])
        lines.extend(f"- {note}" for note in notes)
    lines.extend(
        [
            "",
            "### Safety notes",
            "- Draft PR only",
            "- No force-pushes",
            "- No automatic merges",
        ]
    )
    return "\n".join(lines) + "\n"


def normalize_label_specs(labels: list[Any]) -> list[dict[str, str]]:
    if not labels:
        return []
    specs = []
    for entry in labels:
        if isinstance(entry, str):
            specs.append({"name": entry, "color": "1d76db", "description": ""})
        elif isinstance(entry, dict) and entry.get("name"):
            specs.append(
                {
                    "name": str(entry["name"]),
                    "color": str(entry.get("color", "1d76db")),
                    "description": str(entry.get("description", "")),
                }
            )
    return specs


def ensure_label_exists(spec: dict[str, str], known_labels: set[str]) -> None:
    name = spec["name"]
    if name in known_labels or not writes_allowed():
        return
    args = [GH_BIN, "label", "create", "--color", spec["color"]]
    if spec["description"]:
        args.extend(["--description", spec["description"]])
    # SECURITY: Use -- to prevent option injection if name starts with a dash
    args.extend(["--", name])
    proc = run_process(args)
    if proc.returncode != 0:
        warn_on_failure("gh", args[1:], proc)
        return
    known_labels.add(name)


def filter_existing_labels(labels: list[Any]) -> list[str]:
    specs = normalize_label_specs(labels)
    if not specs:
        return []
    label_rows = gh_json(
        ["label", "list", "--limit", "100", "--json", "name"], default=[]
    )
    known = {row.get("name") for row in label_rows}
    for spec in specs:
        ensure_label_exists(spec, known)
    return [spec["name"] for spec in specs if spec["name"] in known]


def gh_with_body(args: list[str], body: str) -> str:
    proc = run_process([GH_BIN, *args], input_text=body)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return proc.stdout.strip()


def create_or_update_issue(title: str, body: str, labels: list[Any]) -> str:
    # ⚡ Bolt: Using ThreadPoolExecutor to run independent GitHub API calls concurrently
    # significantly reduces blocking I/O time in create_or_update_issue.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f_search = executor.submit(
            gh_json,
            [
                "issue",
                "list",
                "--state",
                "all",
                "--limit",
                "100",
                "--json",
                "number,title,url",
            ],
            default=[],
        )
        f_labels = executor.submit(filter_existing_labels, labels)

        search = f_search.result()
        existing_labels = f_labels.result()

    existing = next((item for item in search if item.get("title") == title), None)
    if existing:
        command = ["issue", "edit", str(existing["number"]), "--body-file", "-"]
        if existing_labels:
            command.extend(["--add-label", ",".join(existing_labels)])
        gh_with_body(command, body)
        return existing["url"]
    create_command = ["issue", "create", "--title", title, "--body-file", "-"]
    for label in existing_labels:
        create_command.extend(["--label", label])
    return gh_with_body(create_command, body)


def create_pr_for_current_changes(
    branch_prefix: str, commit_message: str, pr_title: str, pr_body: str
) -> str:
    existing = gh_json(
        ["pr", "list", "--state", "open", "--json", "title,url"], default=[]
    )
    existing_match = next(
        (item for item in existing if item.get("title") == pr_title), None
    )
    if existing_match:
        return existing_match["url"]
    branch_name = f"{branch_prefix.replace('/', '-')}-{now_utc().strftime('%Y%m%d')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    run_checked([GIT_BIN, "config", "user.name", "repository-automation[bot]"])
    run_checked(
        [
            GIT_BIN,
            "config",
            "user.email",
            "repository-automation[bot]@users.noreply.github.com",
        ]
    )
    # SECURITY: checkout -b safely handles branch_name, but push needs refspec to prevent option injection
    run_checked([GIT_BIN, "checkout", "-b", branch_name])
    run_checked([GIT_BIN, "add", "-A"])
    run_checked([GIT_BIN, "commit", "-m", commit_message])
    run_checked(
        [GIT_BIN, "push", "--set-upstream", "origin", f"refs/heads/{branch_name}"]
    )
    return gh_with_body(
        ["pr", "create", "--draft", "--title", pr_title, "--body-file", "-"], pr_body
    )


def repository_slug() -> str:
    slug = os.environ.get("GITHUB_REPOSITORY", "")
    if slug:
        return slug
    return gh_text(
        ["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], ""
    )


def release_url(tag_name: str) -> str:
    slug = repository_slug()
    if not slug or not tag_name:
        return ""
    return f"https://github.com/{slug}/releases/tag/{tag_name}"


def latest_tag_for_action(repo_id: str) -> str:
    latest = gh_text(["api", f"repos/{repo_id}/releases/latest", "--jq", ".tag_name"])
    if latest:
        return latest
    return gh_text(["api", f"repos/{repo_id}/tags?per_page=1", "--jq", ".[0].name"])


# ⚡ Bolt: Hoist inline regular expressions to pre-compiled module-level constants.
# This prevents redundant pattern compilation overhead on every invocation, particularly in loops.
COMMIT_SHA_PATTERN = re.compile(r"[0-9a-fA-F]{40}")
NUMERIC_VERSION_PATTERN = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")
SIMPLE_VERSION_PATTERN = re.compile(r"v?\d+")


def is_commit_sha(ref: str) -> bool:
    return bool(COMMIT_SHA_PATTERN.fullmatch(ref))


def numeric_version(text: str) -> tuple[int, int, int] | None:
    if is_commit_sha(text):
        return None
    match = NUMERIC_VERSION_PATTERN.search(text)
    if not match:
        return None
    return tuple(int(group or 0) for group in match.groups())


def target_ref(current: str, latest: str) -> str | None:
    if is_commit_sha(current):
        return None
    current_v = numeric_version(current)
    latest_v = numeric_version(latest)
    if not current_v or not latest_v:
        return None
    if latest_v <= current_v:
        return None
    if SIMPLE_VERSION_PATTERN.fullmatch(current):
        prefix = "v" if current.startswith("v") or latest.startswith("v") else ""
        return f"{prefix}{latest_v[0]}"
    return latest


def append_publication_result(
    body: str,
    *,
    title: str,
    labels: list[Any],
    noun: str,
) -> tuple[str, str, str | None]:
    if not writes_allowed():
        body += f"\n## Write gate\n- {noun} publication skipped because this run is in report-only mode.\n"
        return body, "", None
    if not ensure_gh_token():
        body += f"\n## Publishing failure\n- GH_TOKEN is missing, so the {noun} could not be created.\n"
        return body, "", "missing GH_TOKEN"
    try:
        issue_url = create_or_update_issue(title, body, labels)
        body += f"\n## Published issue\n- {issue_url}\n"
        return body, issue_url, None
    except Exception as exc:  # pragma: no cover - runtime integration
        logging.error(f"Error publishing issue/PR: {type(exc).__name__}")
        body += f"\n## Publishing failure\n- {type(exc).__name__}\n"
        return body, "", type(exc).__name__
