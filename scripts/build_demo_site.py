"""Build the static browser demo from the CLI's disposable Git example."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path
from typing import TypedDict

from whatelse import __version__
from whatelse.action_workflow import ActionSHA, step_text, workflow_text
from whatelse.demo import demo_environment, demo_repository

ROOT = Path(__file__).resolve().parents[1]
TEST_PATH = "tests/test_parser.py"
VERSION_PLACEHOLDER = "__GIT_WHATELSE_VERSION__"
WORKFLOW_PLACEHOLDER = "__GIT_WHATELSE_WORKFLOW__"
STEP_PLACEHOLDER = "__GIT_WHATELSE_STEP__"
ANNOTATED_WORKFLOW = "__GIT_WHATELSE_ANNOTATED_WORKFLOW__"
ANNOTATED_STEP = "__GIT_WHATELSE_ANNOTATED_STEP__"
PINNED_SETUP = "__GIT_WHATELSE_PINNED_SETUP__"


class DemoPair(TypedDict):
    path: str
    trigger: str
    together: int
    trigger_commits: int
    confidence: float
    lift: float
    evidence: list[str]


class EvidenceCommit(TypedDict):
    oid: str
    subject: str


class Scenario(TypedDict):
    changed: list[str]
    eligible_commits: int
    min_confidence: float
    status: str
    suggestion: DemoPair | None
    evidence: list[EvidenceCommit]


def release_commit(root: Path) -> ActionSHA:
    """Supply a pin only for a checkout at the exact release tag."""
    tag = f"refs/tags/v{__version__}"
    try:
        revisions = subprocess.check_output(
            ["git", "rev-parse", "HEAD", f"{tag}^{{commit}}"],
            cwd=root,
            stderr=subprocess.PIPE,
            text=True,
        ).splitlines()
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Fetch {tag} before publishing the demo.") from error
    if len(revisions) != 2 or revisions[0] != revisions[1]:
        raise ValueError(f"HEAD must match {tag} before publishing the demo.")
    if not re.fullmatch(r"[0-9a-f]{40}", revisions[0]):
        raise ValueError("The release must resolve to a full GitHub commit SHA.")
    return ActionSHA(revisions[0])


def pinned_setup(output: Path, sha: ActionSHA) -> str:
    """Build both pin variants with the CLI renderer, including offline downloads."""
    controls = (ROOT / "scripts" / "pinned_setup.html").read_text(encoding="utf-8")
    controls = controls.replace("__SHA__", sha).replace("__SHORT_SHA__", sha[:12])
    for annotated in (False, True):
        variant = "pinned-annotated" if annotated else "pinned"
        workflow = workflow_text(action_sha=sha, suggestion_annotations=annotated)
        step = step_text(action_sha=sha, suggestion_annotations=annotated)
        (output / f"companion-files-{variant}.yml").write_bytes(workflow.encode("utf-8"))
        controls += f'<template id="{variant}-workflow">{escape(workflow)}</template>\n'
        controls += f'<template id="{variant}-step">{escape(step)}</template>\n'
    return controls


def build_site(output: Path, *, pin_release: bool = False) -> None:
    """Publish actual explanations for three variations of the staged change."""
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", __version__) is None:
        raise ValueError("The demo requires a three-part release version.")
    sha = release_commit(ROOT) if pin_release else None
    env = demo_environment()
    with demo_repository() as repo:

        def run(*command: str) -> str:
            return subprocess.check_output(command, cwd=repo, env=env, encoding="utf-8")

        def scenario(*flags: str) -> Scenario:
            explanation = json.loads(
                run(
                    sys.executable,
                    "-I",
                    str(ROOT / "git-whatelse"),
                    "explain",
                    TEST_PATH,
                    "--json",
                    *flags,
                )
            )
            suggestion = explanation["suggestion"]
            return {
                "changed": explanation["changed"],
                "eligible_commits": explanation["eligible_commits"],
                "min_confidence": explanation["settings"]["min_confidence"],
                "status": explanation["status"],
                "suggestion": suggestion,
                "evidence": [
                    {
                        "oid": oid,
                        "subject": run("git", "show", "-s", "--format=%s", oid).strip(),
                    }
                    for oid in suggestion["evidence"]
                ]
                if suggestion
                else [],
            }

        parser_only = scenario()
        higher_threshold = scenario("--min-confidence", "0.9")
        with (repo / TEST_PATH).open("ab") as tests:
            tests.write(b'\n\ndef test_enabled():\n    assert is_enabled("enabled")\n')
        run("git", "add", "--", TEST_PATH)
        parser_and_test = scenario()

    payload = {
        "tool_version": __version__,
        "scenarios": {
            "parser-only": parser_only,
            "parser-and-test": parser_and_test,
            "higher-threshold": higher_threshold,
        },
    }
    shutil.copytree(ROOT / "demo-site", output, dirs_exist_ok=True)
    replay = output / "replay.html"
    replay.write_text(
        replay.read_text(encoding="utf-8").replace(VERSION_PLACEHOLDER, __version__),
        encoding="utf-8",
    )
    workflow = (ROOT / "examples" / "companion-files.yml").read_text(encoding="utf-8")
    annotated = workflow_text(suggestion_annotations=True)
    index = output / "index.html"
    index.write_text(
        index.read_text(encoding="utf-8")
        .replace(VERSION_PLACEHOLDER, __version__)
        .replace(PINNED_SETUP, pinned_setup(output, sha) if sha else "")
        .replace(ANNOTATED_STEP, escape(step_text(suggestion_annotations=True)))
        .replace(ANNOTATED_WORKFLOW, escape(annotated))
        .replace(STEP_PLACEHOLDER, escape(step_text()))
        .replace(WORKFLOW_PLACEHOLDER, escape(workflow)),
        encoding="utf-8",
    )
    (output / "companion-files.yml").write_bytes(workflow.encode("utf-8"))
    (output / "companion-files-annotated.yml").write_bytes(annotated.encode("utf-8"))
    shutil.copyfile(ROOT / "docs" / "parser-history.png", output / "parser-history.png")
    (output / "data.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--pin-release",
        action="store_true",
        help="include commit-pinned setup options after verifying the local release tag",
    )
    args = parser.parse_args()
    build_site(args.output, pin_release=args.pin_release)
