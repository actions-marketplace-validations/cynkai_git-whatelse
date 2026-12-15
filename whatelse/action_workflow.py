"""Install the versioned GitHub Actions starter in a local working tree."""

from __future__ import annotations

import argparse
import os
import re
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NewType

from . import __version__
from .repository import GitError, Repository

WORKFLOW_PATH: Final = Path(".github/workflows/companion-files.yml")
ActionSHA = NewType("ActionSHA", str)
_WORKFLOW_TEMPLATE: Final = """name: Check companion files

on:
  pull_request:
  merge_group:
    types: [checks_requested]
  workflow_dispatch:
    inputs:
      base:
        description: "Base ref or commit (leave blank to use the default branch)"
        required: false
        type: string

permissions:
  contents: read

jobs:
  review:
    name: Review companion files
    runs-on: ubuntu-latest
    steps:
      - name: Check out the reviewed commit
        uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          ref: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.sha }}
          fetch-depth: 0
          persist-credentials: false
      - name: Review companion files
        uses: cynkai/git-whatelse@@ACTION_REF@
        with:
          base: >-
            ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha
                || inputs.base || format('refs/remotes/origin/{0}', github.event.repository.default_branch) }}
          require-full-history: 'true'
          summary-notice: 'true'
"""
_PR_ONLY_TEMPLATE: Final = """name: Check companion files
on: pull_request
permissions:
  contents: read
jobs:
  review:
    name: Review companion files
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          ref: ${{ github.event.pull_request.head.sha }}
          fetch-depth: 0
          persist-credentials: false
      - uses: cynkai/git-whatelse@@ACTION_REF@
        with:
          require-full-history: 'true'
          summary-notice: 'true'
"""
_WORKFLOW_ANNOTATIONS: Final = "          suggestion-annotations: 'true'\n"
_STEP_TEMPLATE: Final = """- uses: cynkai/git-whatelse@@ACTION_REF@
  id: whatelse
  if: github.event_name == 'pull_request' || github.event_name == 'merge_group'
  with:
    head: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}
    require-full-history: 'true'
    summary-notice: 'true'
"""


@dataclass(frozen=True, slots=True)
class WorkflowSetupError(Exception):
    path: Path
    reason: str

    def __str__(self) -> str:
        return f"{str(self.path)!a}: {self.reason}"


def _action_sha(value: str) -> ActionSHA:
    """Parse a full commit SHA before any repository or filesystem access."""
    if re.fullmatch(r"[0-9a-fA-F]{40}", value) is None:
        raise argparse.ArgumentTypeError(
            "expected a full 40-character hexadecimal commit SHA"
        )
    return ActionSHA(value.lower())


def workflow_text(
    *, action_sha: ActionSHA | None = None, suggestion_annotations: bool = False
) -> str:
    """Return the same release-pinned starter distributed in examples."""
    rendered = _WORKFLOW_TEMPLATE.replace(
        "@ACTION_REF@", action_sha or f"v{__version__}"
    )
    if suggestion_annotations:
        rendered += _WORKFLOW_ANNOTATIONS
    return rendered


def step_text(
    *, action_sha: ActionSHA | None = None, suggestion_annotations: bool = False
) -> str:
    """Return an unindented action step for an existing PR or merge queue job."""
    rendered = _STEP_TEMPLATE.replace("@ACTION_REF@", action_sha or f"v{__version__}")
    if suggestion_annotations:
        rendered += "    suggestion-annotations: 'true'\n"
    return rendered


def _workflow_path(root: Path, *, create_parents: bool) -> Path:
    """Reject redirected workflow directories for both checking and installing."""
    directory = root.resolve()
    for component in WORKFLOW_PATH.parent.parts:
        directory /= component
        if directory.is_symlink() or directory.resolve() != directory:
            raise WorkflowSetupError(
                directory,
                "refusing a redirected directory; use a real directory inside the repository",
            )
        if create_parents:
            directory.mkdir(exist_ok=True)
        elif not stat.S_ISDIR(directory.lstat().st_mode):
            raise WorkflowSetupError(directory, "expected a directory")
    return directory / WORKFLOW_PATH.name


def _starter_ref(template: str, actual: bytes) -> str | None:
    """Recognize a version or pin only when every other byte matches the template."""
    prefix, suffix = template.encode().split(b"@ACTION_REF@")
    match = re.fullmatch(
        re.escape(prefix)
        + rb"(v[0-9]+\.[0-9]+\.[0-9]+|[0-9a-f]{40})"
        + re.escape(suffix),
        actual.removesuffix(_WORKFLOW_ANNOTATIONS.encode()),
    )
    return match[1].decode("ascii") if match else None


def _starter_difference(
    actual: bytes, *, action_sha: ActionSHA | None, suggestion_annotations: bool
) -> str:
    """Diagnose known starters without quoting the installed workflow."""
    ref = _starter_ref(_WORKFLOW_TEMPLATE, actual)
    if ref is None:
        # The Marketplace copy button omits the README snippet's final newline.
        copied = actual if actual.endswith(b"\n") else actual + b"\n"
        if _starter_ref(_PR_ONLY_TEMPLATE, copied) is None:
            return ""
        return (
            "This follows the README's PR-only example. Keep this layout for pull "
            "requests alone. The full starter also supports merge queues and manual runs. "
        )

    notes = []
    if action_sha and ref != action_sha:
        notes.append(
            "Git Whatelse uses a release tag. Expected the SHA from --action-sha."
            if ref.startswith("v")
            else "Git Whatelse uses a different SHA from --action-sha."
        )
    elif not action_sha and ref != f"v{__version__}":
        notes.append(
            f"The Git Whatelse release tag differs. Expected v{__version__}."
            if ref.startswith("v")
            else f"Git Whatelse is pinned to a commit SHA. Expected release tag v{__version__}. "
            "To check the pin, pass --action-sha with a trusted SHA."
        )
    installed_annotations = actual.endswith(_WORKFLOW_ANNOTATIONS.encode())
    if installed_annotations != suggestion_annotations:
        if suggestion_annotations:
            notes.append(
                "File notices are off. Recheck without --suggestion-annotations."
            )
        else:
            notes.append("File notices are on. Recheck with --suggestion-annotations.")
    return " ".join(notes) + " The rest of the starter matches. "


def _check_workflow(
    root: Path, *, action_sha: ActionSHA | None, suggestion_annotations: bool
) -> int:
    """Compare the starter without printing any part of the installed workflow."""
    name = WORKFLOW_PATH.as_posix()
    try:
        destination = _workflow_path(root, create_parents=False)
        before = destination.lstat()
    except FileNotFoundError:
        print(
            f"{name} is missing. Run git whatelse init-action without --check to create it.",
            file=sys.stderr,
        )
        return 1
    if not stat.S_ISREG(before.st_mode):
        raise WorkflowSetupError(
            destination, "expected a regular file without a symlink"
        )
    expected = workflow_text(
        action_sha=action_sha, suggestion_annotations=suggestion_annotations
    ).encode("utf-8")
    # Allow for a full SHA, file notices and CRLF even when checking the default.
    maximum = 2 * len(expected)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(destination, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise WorkflowSetupError(destination, "file changed while opening it")
        actual = stream.read(maximum + 1)
    normalized = actual.replace(b"\r\n", b"\n")
    if normalized != expected:
        detail = ""
        if len(actual) <= maximum:
            detail = _starter_difference(
                normalized,
                action_sha=action_sha,
                suggestion_annotations=suggestion_annotations,
            )
        print(
            f"{name} differs from the generated workflow. "
            f"{detail}"
            "Use --print with the same options to compare before editing it.",
            file=sys.stderr,
        )
        return 1
    print(f"{name} matches the generated workflow.")
    return 0


def install_workflow(
    root: Path,
    *,
    action_sha: ActionSHA | None = None,
    suggestion_annotations: bool = False,
) -> Path:
    """Create the starter exclusively without following destination symlinks."""
    destination = _workflow_path(root, create_parents=True)
    try:
        output = destination.open("xb")
    except FileExistsError as error:
        raise WorkflowSetupError(
            destination,
            "already exists. Use --check to verify it, --print to compare the "
            "generated workflow, or --print-step to add a step to existing CI.",
        ) from error
    try:
        with output:
            output.write(
                workflow_text(
                    action_sha=action_sha,
                    suggestion_annotations=suggestion_annotations,
                ).encode("utf-8")
            )
    except OSError:
        destination.unlink(missing_ok=True)
        raise
    return destination


def run(argv: Sequence[str]) -> int:
    """Handle setup independently of review flags and repository policy."""
    parser = argparse.ArgumentParser(
        prog="git whatelse init-action",
        description=(
            "Create .github/workflows/companion-files.yml in this Git working tree "
            "for the installed release, without overwriting an existing file."
        ),
        epilog="No network access is needed. Review and commit the file, then open or update a pull request.",
    )
    parser.add_argument(
        "--action-sha",
        type=_action_sha,
        metavar="SHA",
        help="pin Git Whatelse to a trusted full commit SHA instead of the installed release tag",
    )
    parser.add_argument(
        "--suggestion-annotations",
        action="store_true",
        help="add file-line notices for suggested companion files to the workflow or step",
    )
    preview = parser.add_mutually_exclusive_group()
    preview.add_argument(
        "--check",
        action="store_true",
        help="check the installed workflow without writing files. Exit 0 for a "
        "match, 1 if missing or different, or 2 on error",
    )
    preview.add_argument(
        "--print",
        action="store_true",
        dest="print_only",
        help="print the workflow without creating files; works outside a Git repository",
    )
    preview.add_argument(
        "--print-step",
        action="store_true",
        help="print a step for existing CI without creating files; keep your checkout and indent it under steps",
    )
    args = parser.parse_args(argv)
    if args.print_only or args.print_step:
        render = step_text if args.print_step else workflow_text
        sys.stdout.write(
            render(
                action_sha=args.action_sha,
                suggestion_annotations=args.suggestion_annotations,
            )
        )
        return 0
    try:
        repo = Repository.discover()
        if args.check:
            return _check_workflow(
                repo.root,
                action_sha=args.action_sha,
                suggestion_annotations=args.suggestion_annotations,
            )
        destination = install_workflow(
            repo.root,
            action_sha=args.action_sha,
            suggestion_annotations=args.suggestion_annotations,
        )
    except (GitError, OSError, WorkflowSetupError) as error:
        detail = str(error)
        print(
            f"git whatelse init-action: {detail if detail.isprintable() else ascii(detail)}",
            file=sys.stderr,
        )
        return 2
    print(f"Created {WORKFLOW_PATH.as_posix()} in {str(destination.parents[2])!a}.")
    print("Review and commit the workflow, then open or update a pull request.")
    print("Find the report in Actions > Check companion files > Summary.")
    return 0
