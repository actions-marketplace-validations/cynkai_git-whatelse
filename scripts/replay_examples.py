"""Rebuild the public replay explorer from local clones of the benchmark projects.

Run python -m scripts.replay_examples --repos /path/to/clones --check from
this checkout. Clones are located by repository name under those directories.
Omit --check to update demo-site/replay.json. No checkout or fetch is needed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.benchmark import HISTORY, LOOKBACK, TRIALS

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "demo-site" / "replay.json"
PROJECTS = {
    "pypa/packaging": "1eb66ee0a5259a2f6ffb23735bf9a6757abc1e7b",
    "psf/requests": "3c7baaa05ab4aa49cc819ce3a819d260de19c157",
    "pallets/click": "08b803cf32ceb2ae6a772c62d5da42757a897d44",
    "pallets/jinja": "5ef70112a1ff19c05324ff889dd30405b1002044",
    "cli/cli": "88e8d7abc3e5b1429f05d6902e7da61b91f23f1b",
    "BurntSushi/ripgrep": "3e85c6c148fdce38a99ceeb9d2780dc7b03b4a4f",
    "prettier/prettier": "e881247bf79f12064ed11632d46240ccc9a51ebe",
}


def pair(evidence: dict | None) -> dict | None:
    if not evidence:
        return None
    suggestion = evidence["suggestion"]
    return {
        key: suggestion[key]
        for key in ("trigger", "together", "trigger_commits", "evidence")
    }


def trial(row: dict) -> dict:
    """Project one paired CLI detail row without dropping unsuccessful trials."""
    if (
        row["training_commits"] != LOOKBACK
        or row["baseline_frequency"] != row["variant_frequency"]
    ):
        raise ValueError(
            f"Unexpected training window or frequency ranking for {row['oid']}"
        )
    result = {
        "oid": row["oid"],
        "visible": row["visible"],
        "hidden": row["hidden"],
        "frequency": row["baseline_frequency"],
        "standard": row["baseline_suggestions"],
        "broader": row["variant_suggestions"],
        "status": row["baseline_hidden_status"],
        "broader_status": row["variant_hidden_status"],
        "pair": pair(row.get("baseline_hidden_evidence")),
    }
    # The broader ranking can select a different trigger in a multi-file change.
    broader = pair(row.get("variant_hidden_evidence"))
    if broader != result["pair"]:
        result["broader_pair"] = broader
    return result


def project(repo: str, revision: str, roots: list[Path]) -> dict:
    name = repo.split("/")[1]
    directory = next(
        (root / name for root in roots if (root / name / ".git").exists()), None
    )
    if directory is None:
        raise ValueError(
            f"Missing clone of {repo}. Supply its parent directory with --repos."
        )
    result = subprocess.check_output(
        [
            sys.executable,
            "-I",
            str(ROOT / "git-whatelse"),
            "replay",
            "--no-config",
            "--revision",
            revision,
            "--history",
            str(HISTORY),
            "--lookback",
            str(LOOKBACK),
            "--trials",
            str(TRIALS),
            "--compare",
            "broader",
            "--details",
            "--diagnose",
            "--json",
        ],
        cwd=directory,
        env=dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1"),
    )
    report = json.loads(result)
    if report["history_tip"] != revision or len(report["details"]) != TRIALS:
        raise ValueError(
            f"Expected {TRIALS} trials at {repo}@{revision}. Check clone depth."
        )
    return {
        "repo": repo,
        "revision": revision,
        "trials": [trial(row) for row in report["details"]],
    }


def encode(projects: list[dict]) -> bytes:
    """Keep each trial on its own line for small, reviewable snapshot diffs."""
    sections = []
    for data in projects:
        rows = ",\n".join(
            json.dumps(row, separators=(",", ":")) for row in data["trials"]
        )
        header = json.dumps({"repo": data["repo"], "revision": data["revision"]})
        sections.append(header[:-1] + ', "trials": [\n' + rows + "\n]}")
    return ("[\n" + ",\n".join(sections) + "\n]\n").encode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repos",
        nargs="+",
        required=True,
        type=Path,
        help="parent directories of clones",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the existing snapshot without writing",
    )
    args = parser.parse_args()
    try:
        projects = [project(repo, rev, args.repos) for repo, rev in PROJECTS.items()]
        content = encode(projects)
        if args.check:
            if content != SNAPSHOT.read_bytes().replace(b"\r\n", b"\n"):
                parser.error(
                    "The published replay snapshot differs from the pinned CLI results."
                )
        else:
            SNAPSHOT.write_bytes(content)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    trials = [row for data in projects for row in data["trials"]]
    for method in ("standard", "broader", "frequency"):
        hits = sum(row["hidden"] in row[method] for row in trials)
        count = sum(len(row[method]) for row in trials)
        print(f"{method}: {hits}/{len(trials)} hits with {count} suggestions")


if __name__ == "__main__":
    main()
