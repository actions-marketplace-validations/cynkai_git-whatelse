"""Render a review as Markdown with optional file and evidence links."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from urllib.parse import quote

from .analysis import BROADER_RANKING_LABELS, BroaderRanking
from .review import Review


class MarkdownError(ValueError):
    """A Markdown report contains an invalid repository URL or evidence ID."""


@dataclass(frozen=True, slots=True)
class ReviewMarkdownOptions:
    """Policy details that a review report states, as render_review_markdown takes them."""

    policy_source: str | None = None
    exclude_suggestions: tuple[str, ...] = ()
    include_suggestions: tuple[str, ...] = ()
    broader_ranking: BroaderRanking | None = None


def write_markdown(markdown: str) -> None:
    """Write UTF-8 Markdown even when the terminal uses another encoding."""
    stream = getattr(sys.stdout, "buffer", None)
    if stream is None:
        sys.stdout.write(markdown)
    else:
        stream.write(markdown.encode("utf-8"))


def code(value: str) -> str:
    """Escape punctuation as entities so paths cannot form Markdown or HTML."""
    visible = value if value.isprintable() else ascii(value)
    content = "".join(
        char if char.isalnum() or char == " " else f"&#{ord(char)};" for char in visible
    )
    return f"<code>{content}</code>"


def table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    """Build a table from trusted or already escaped Markdown cells."""
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def normalize_repository_url(url: str) -> str:
    """Parse an HTTPS repository URL suitable for linking evidence commits."""
    host_label = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    matched = re.fullmatch(
        rf"https://(?P<host>{host_label}(?:\.{host_label})*\.?)"
        r"(?::(?P<port>[0-9]+))?/(?P<owner>[A-Za-z0-9_.-]+)/"
        r"(?P<repo>[A-Za-z0-9_.-]+)/?",
        url,
        flags=re.IGNORECASE,
    )
    if matched is None:
        raise MarkdownError(
            "Expected an HTTPS repository URL ending in /owner/repository."
        )
    host = matched["host"]
    owner, repository = matched["owner"], matched["repo"]
    if host.removesuffix(".").lower() == "github.com" and repository.lower().endswith(
        ".git"
    ):
        repository = repository[:-4]
        if repository.lower().endswith(".git"):
            raise MarkdownError(
                "GitHub repository URLs can end in a single .git suffix."
            )
    if owner in (".", "..") or repository in ("", ".", ".."):
        raise MarkdownError("Repository URL must name an owner and repository.")
    port = matched["port"]
    if port is not None and (len(port) > 5 or not 1 <= int(port) <= 65535):
        raise MarkdownError("Repository URL port must be between 1 and 65535.")
    authority = host if port is None else f"{host}:{port}"
    return f"https://{authority}/{owner}/{repository}"


def _validated_commit(oid: str) -> str:
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid):
        raise MarkdownError("CLI returned an invalid evidence commit ID.")
    return oid


def commit_reference(oid: str, url: str | None) -> str:
    """Render a full commit ID or link it using an already normalized URL."""
    _validated_commit(oid)
    return code(oid) if url is None else f"[{oid[:12]}]({url}/commit/{oid})"


def history_tip_line(
    scope: str, tip: str | None, format_tip: Callable[[str], str] = str
) -> str:
    """Describe the commit that anchors the history used for review."""
    if tip is None:
        return "History tip unavailable."
    branch = scope in ("branch", "branch+staged")
    label = "History tip (merge base)" if branch else "History tip"
    return f"{label} {format_tip(tip)}."


def review_revision_lines(
    scope: str,
    history_tip: str | None,
    reviewed_head: str | None,
    format_oid: Callable[[str], str] = str,
    *,
    review_base: str | None = None,
) -> list[str]:
    """Describe the training anchor and the commits selected for branch review."""
    lines = [history_tip_line(scope, history_tip, format_oid)]
    if review_base is not None and review_base != history_tip:
        lines.append(f"Comparison base {format_oid(review_base)}.")
    if scope == "branch+staged":
        if reviewed_head is not None:
            lines.append(f"Branch head before staged changes {format_oid(reviewed_head)}.")
        lines.append(
            "Preview includes staged changes. Unstaged edits and untracked files are excluded."
        )
    elif reviewed_head is not None:
        lines.append(f"Reviewed head {format_oid(reviewed_head)}.")
    return lines


def empty_suggestions_line(review: Review) -> str:
    """Distinguish a missing evidence window from a review with no matches."""
    if review.changed and review.focus_paths != [] and review.eligible_commits == 0:
        if review.history_tip is None:
            return "No commits yet. Companion suggestions need evidence from earlier commits."
        return (
            "No commits in the review window qualified as historical evidence. "
            "Check the history window and maximum files per commit."
        )
    if review.empty_reason == "unseen_in_history":
        return (
            "None of the selected paths appeared in the eligible history. "
            "For older files, check the history window and any earlier names."
        )
    if review.empty_reason == "no_cochanges":
        return (
            "No other tracked file outside this change appeared alongside the "
            "selected paths in the eligible history."
        )
    if review.empty_reason == "filtered":
        return (
            "Suggestion filters removed every tracked companion outside this change. "
            "Check the inclusion and exclusion patterns."
        )
    if review.empty_reason == "below_threshold":
        return (
            "No companion files matched the review thresholds. "
            "At least one file changed alongside a selected path and passed the path filters."
        )
    return "No companion files matched the review settings."


def empty_review_hint(
    review: Review, format_command: Callable[[str], str] = str
) -> str | None:
    """Keep the explanation in the same branch or index scope as the review."""
    if (
        review.scope not in ("branch", "branch+staged")
        or not review.changed
        or review.suggestions
        or review.eligible_commits == 0
        or review.focus_paths == []
        or review.review_base is None
        or review.reviewed_head is None
    ):
        return None
    staged = review.scope == "branch+staged"
    target = "--include-staged" if staged else f"--head {review.reviewed_head}"
    command = f"git whatelse explain --base {review.review_base} {target} -- PATH"
    checkout = (
        "Run in the same checkout before changing HEAD or the index."
        if staged
        else "Run in a local checkout with these commits available."
    )
    return (
        f"To investigate an expected file, run {format_command(command)}. "
        "Replace PATH with its repository-relative path and reapply review "
        f"options before {format_command('--')}. {checkout}"
    )


def _file_reference(path: str, blob_url: str | None) -> str:
    """Keep malformed paths from a relayed review out of link destinations."""
    label = code(path)
    if (
        blob_url is None
        or "\0" in path
        or any(part in ("", ".", "..") for part in path.split("/"))
    ):
        return label
    try:
        encoded = quote(path, errors="surrogateescape")
    except UnicodeEncodeError:
        return label
    return f"[{label}]({blob_url}/{encoded})"


def suggestion_lines(
    review: Review, url: str | None, *, numbered: bool = False
) -> list[str]:
    """Render ranked evidence using an already normalized repository URL."""
    blob_url = None
    if url and review.scope == "branch" and review.reviewed_head is not None:
        blob_url = f"{url}/blob/{_validated_commit(review.reviewed_head)}"
    lines: list[str] = []
    for position, item in enumerate(review.suggestions, 1):
        evidence = [commit_reference(oid, url) for oid in item.evidence]
        marker = f"{position}." if numbered else "-"
        companion = _file_reference(item.path, blob_url)
        lines.extend(
            [
                f"{marker} {companion} changed with {code(item.trigger)} in "
                f"{item.together}/{item.trigger_commits} commits "
                f"({item.confidence:.0%}), {item.lift:.2f}× baseline."
                + (" Broader suggestion." if item.broader else ""),
                f"  Evidence {' · '.join(evidence)}",
                "",
            ]
        )
    return lines


def render_review_markdown(
    review: Review,
    url: str | None = None,
    *,
    policy_source: str | None = None,
    exclude_suggestions: tuple[str, ...] = (),
    include_suggestions: tuple[str, ...] = (),
    broader_ranking: BroaderRanking | None = None,
) -> str:
    """Render paths, co-change evidence and the scope of an existing review.

    Pass the broader ranking only when broader suggestions are on.
    """
    if url is not None:
        url = normalize_repository_url(url)
    noun = "path" if len(review.changed) == 1 else "paths"
    scope = {"staged": "staged", "worktree": "working-tree"}.get(
        review.scope, "changed"
    )
    lines = [
        "### Git Whatelse",
        "",
        (
            f"{len(review.changed)} {scope} {noun} · "
            f"{review.eligible_commits} eligible historical commits"
        ),
        "",
    ]
    for line in review_revision_lines(
        review.scope,
        review.history_tip,
        review.reviewed_head,
        lambda oid: commit_reference(oid, url),
        review_base=review.review_base,
    ):
        lines.extend([line, ""])
    if policy_source is not None:
        lines.extend([f"Settings from {code(policy_source)}.", ""])
    if include_suggestions:
        noun = "pattern" if len(include_suggestions) == 1 else "patterns"
        lines.extend(
            [f"Including suggestions matching {len(include_suggestions)} {noun}.", ""]
        )
    if exclude_suggestions:
        noun = "pattern" if len(exclude_suggestions) == 1 else "patterns"
        lines.extend(
            [f"Excluding suggestions matching {len(exclude_suggestions)} {noun}.", ""]
        )
    if broader_ranking is not None:
        label = BROADER_RANKING_LABELS[broader_ranking]
        lines.extend([f"Broader suggestions are ranked by {label}.", ""])
    if review.focus_patterns:
        count = len(review.focus_paths or [])
        noun = "path" if count == 1 else "paths"
        patterns = ", ".join(code(pattern) for pattern in review.focus_patterns)
        lines.extend(
            [f"Focus patterns {patterns} · {count} matching changed {noun}.", ""]
        )
    if not review.changed:
        messages = {
            "staged": "No staged changes.",
            "worktree": (
                "No changes in the working tree. To review committed changes, "
                f"use {code('--base REF')} with your pull request's target branch as REF."
            ),
            "branch": "No changes since the merge base. Check the base and head.",
            "branch+staged": "No net changes between the merge base and the index.",
        }
        lines.append(messages.get(review.scope, "No changed paths."))
    elif review.focus_patterns and not review.focus_paths:
        lines.append("No changed paths match the focus patterns.")
    elif not review.suggestions:
        lines.append(empty_suggestions_line(review))
        if hint := empty_review_hint(review, code):
            lines.extend(["", hint])
    lines.extend(suggestion_lines(review, url))
    if review.shallow:
        lines.append("Shallow clone. The available history limits the evidence.")
    for path, previous in sorted((review.previous_paths or {}).items()):
        if previous:
            earlier = ", ".join(code(name) for name in previous)
            lines.append(f"Earlier paths for {code(path)} included {earlier}.")
    return "\n".join(lines) + "\n"
