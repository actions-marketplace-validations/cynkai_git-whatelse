"""Verify the browser demo receives the actual three CLI outcomes."""

import json
import re
import shlex
import subprocess
import sys
import unittest
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.build_demo_site import ROOT, build_site, release_commit
from whatelse import __version__
from whatelse.action_workflow import ActionSHA, step_text, workflow_text
from whatelse.demo import demo_environment, demo_repository


def textarea_value(html: str, field_id: str) -> str:
    field = re.search(
        rf'<textarea id="{re.escape(field_id)}"[^>]*>(.*?)</textarea>', html, re.DOTALL
    )
    assert field is not None, f"missing textarea {field_id}"
    return unescape(field.group(1))


class DemoSiteTests(unittest.TestCase):
    def test_replay_guide_runs_the_same_local_check_in_both_languages(self) -> None:
        with TemporaryDirectory() as temporary:
            site = Path(temporary) / "site"
            build_site(site)
            self.assertIn(
                "./replay.html", (site / "index.html").read_text(encoding="utf-8")
            )
            for asset in ("replay.json", "replay.mjs"):
                self.assertEqual(
                    (site / asset).read_bytes(),
                    (ROOT / "demo-site" / asset).read_bytes(),
                )
            page = (site / "replay.html").read_text(encoding="utf-8")
            self.assertNotIn("__GIT_WHATELSE_VERSION__", page)
            command = textarea_value(page, "replay-command")
            for guide in ("README.md", "README.ko.md"):
                self.assertIn(command, (ROOT / guide).read_text(encoding="utf-8"))
            args = shlex.split(command)
            self.assertEqual(
                args[:4],
                [
                    "uvx",
                    "--from",
                    (
                        f"https://github.com/cynkai/git-whatelse/releases/download/v{__version__}/"
                        f"git_whatelse-{__version__}-py3-none-any.whl"
                    ),
                    "git-whatelse",
                ],
            )
            with demo_repository() as repo:
                result = subprocess.check_output(
                    [sys.executable, "-I", str(ROOT / "git-whatelse"), *args[4:]],
                    cwd=repo,
                    env=demo_environment(),
                    encoding="utf-8",
                )
            self.assertIn("Frequency-only hits", result)
            self.assertIn("Most recent", result)

    def test_build_preserves_the_recommendation_and_both_omission_reasons(self) -> None:
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "site"
            build_site(output)
            html = (output / "index.html").read_text(encoding="utf-8")
            preview = (output / "parser-history.png").read_bytes()
            download = (output / "companion-files.yml").read_bytes()
            editor = (output / "github-editor.mjs").read_bytes()
            data = json.loads((output / "data.json").read_text(encoding="utf-8"))

        self.assertIn(
            f"releases/download/v{__version__}/git_whatelse-{__version__}-py3-none-any.whl",
            html,
        )
        self.assertEqual(
            textarea_value(html, "branch-review-command"),
            f"uvx --from https://github.com/cynkai/git-whatelse/releases/download/v{__version__}/"
            f"git_whatelse-{__version__}-py3-none-any.whl git-whatelse --base origin/HEAD",
        )
        self.assertIn('<div id="staged-options" hidden>', html)
        self.assertIn('id="branch-target" type="text" value="origin/HEAD"', html)
        self.assertIn('id="target-error" role="status"', html)
        self.assertNotIn("pin-action", html)
        self.assertNotIn("__GIT_WHATELSE_PINNED_SETUP__", html)
        self.assertIn('id="include-staged" type="checkbox"', html)
        self.assertIn("<noscript><p>Append <code>--include-staged</code>", html)
        self.assertIn(
            f'href="https://github.com/cynkai/git-whatelse/blob/v{__version__}/'
            'examples/companion-files.yml"',
            html,
        )
        for section in (
            "install-the-workflow-from-your-terminal",
            "use-in-a-pull-request",
            "see-a-pr-review",
        ):
            self.assertIn(
                f'href="https://github.com/cynkai/git-whatelse/blob/v{__version__}/'
                f'README.md#{section}"',
                html,
            )
        self.assertNotIn("__GIT_WHATELSE_VERSION__", html)
        self.assertNotIn("__GIT_WHATELSE_WORKFLOW__", html)
        source = (ROOT / "examples" / "companion-files.yml").read_text(encoding="utf-8")
        self.assertEqual(textarea_value(html, "quick-start-workflow"), source)
        self.assertIn('<a href="./companion-files.yml" download>', html)
        self.assertEqual(download, source.encode("utf-8"))
        self.assertIn(f"uses: cynkai/git-whatelse@v{__version__}\n", source)
        self.assertIn('<details id="workflow-source">', html)
        self.assertIn(
            '<label for="quick-start-workflow">Complete workflow YAML</label>', html
        )
        self.assertIn('<button id="copy-workflow" type="button" hidden>', html)
        self.assertEqual(editor, (ROOT / "demo-site/github-editor.mjs").read_bytes())
        self.assertIn('<script type="module" src="./github-editor.mjs"></script>', html)
        self.assertIn('<details id="github-editor">', html)
        self.assertIn('id="editor-fallback"', html)
        self.assertIn('id="editor-controls" class="guide-content" hidden', html)
        self.assertIn('id="github-branch" type="text" value="main"', html)
        self.assertIn('id="github-repo" type="text"', html)
        self.assertIn('id="pr-lookup" hidden', html)
        self.assertIn('id="lookup-pr"', html)
        self.assertIn('id="pr-status" role="status"', html)
        self.assertIn('id="pr-checks"', html)
        self.assertIn('id="editor-error" role="status"', html)
        self.assertIn(
            'id="open-github-editor" target="_blank" rel="noopener noreferrer" '
            'aria-disabled="true"', html,
        )
        for guide in ("README.md", "README.ko.md"):
            self.assertIn(
                "https://cynkai.github.io/git-whatelse/#github-editor",
                (ROOT / guide).read_text(encoding="utf-8"),
            )
        self.assertTrue(preview.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(data["tool_version"], __version__)
        scenarios = data["scenarios"]
        parser_only = scenarios["parser-only"]
        both = scenarios["parser-and-test"]
        strict = scenarios["higher-threshold"]
        self.assertEqual(parser_only["status"], "recommended")
        self.assertEqual(parser_only["changed"], ["src/parser.py"])
        self.assertEqual(parser_only["suggestion"]["path"], "tests/test_parser.py")
        self.assertEqual(
            (
                parser_only["suggestion"]["together"],
                parser_only["suggestion"]["trigger_commits"],
            ),
            (4, 5),
        )
        self.assertEqual(
            [entry["oid"] for entry in parser_only["evidence"]],
            parser_only["suggestion"]["evidence"],
        )
        self.assertTrue(all(entry["subject"] for entry in parser_only["evidence"]))
        self.assertEqual(both["status"], "already_changed")
        self.assertEqual(both["changed"], ["src/parser.py", "tests/test_parser.py"])
        self.assertIsNone(both["suggestion"])
        self.assertEqual(both["evidence"], [])
        self.assertEqual(strict["status"], "below_threshold")
        self.assertLess(strict["suggestion"]["confidence"], strict["min_confidence"])
        self.assertEqual(strict["evidence"], parser_only["evidence"])

    def test_pr_setup_fields_match_the_cli_in_a_repository_with_existing_ci(
        self,
    ) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "site"
            build_site(output)
            html = (output / "index.html").read_text(encoding="utf-8")
            command = shlex.split(textarea_value(html, "install-workflow-command"))
            self.assertEqual(
                command,
                [
                    "uvx",
                    "--from",
                    (
                        f"https://github.com/cynkai/git-whatelse/releases/download/v{__version__}/"
                        f"git_whatelse-{__version__}-py3-none-any.whl"
                    ),
                    "git-whatelse",
                    "init-action",
                ],
            )

            repo = root / "consumer"
            env = demo_environment()
            subprocess.run(
                ["git", "init", "-q", "--template=", repo], check=True, env=env
            )
            workflows = repo / ".github/workflows"
            workflows.mkdir(parents=True)
            existing = workflows / "ci.yml"
            existing.write_bytes(b"# project CI\n")
            cli = [sys.executable, "-I", str(ROOT / "git-whatelse"), *command[4:]]

            step = subprocess.check_output(
                [*cli, "--print-step"], cwd=repo, env=env, text=True
            )
            self.assertEqual(textarea_value(html, "existing-ci-step"), step)
            self.assertEqual(list(workflows.iterdir()), [existing])
            subprocess.run(cli, cwd=repo, env=env, check=True, capture_output=True)
            self.assertEqual(
                (workflows / "companion-files.yml").read_bytes(),
                (output / "companion-files.yml").read_bytes(),
            )
            self.assertEqual(existing.read_bytes(), b"# project CI\n")

    def test_file_notices_use_the_cli_templates_for_both_setup_paths(self) -> None:
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "site"
            build_site(output)
            html = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn('id="annotation-options" hidden', html)
            self.assertIn('id="show-annotations" type="checkbox"', html)
            self.assertIn(
                'href="./companion-files-annotated.yml" download="companion-files.yml"',
                html,
            )
            for name, flag in (("workflow", "--print"), ("step", "--print-step")):
                with self.subTest(name=name):
                    template = re.search(
                        rf'<template id="annotated-{name}">(.*?)</template>',
                        html,
                        re.DOTALL,
                    )
                    self.assertIsNotNone(template)
                    expected = subprocess.check_output(
                        [
                            sys.executable,
                            "-I",
                            str(ROOT / "git-whatelse"),
                            "init-action",
                            "--suggestion-annotations",
                            flag,
                        ],
                        cwd=temporary,
                        env=demo_environment(),
                        text=True,
                    )
                    self.assertEqual(unescape(template.group(1)), expected)
                    self.assertEqual(
                        expected.count("suggestion-annotations: 'true'"), 1
                    )
                    if name == "workflow":
                        self.assertEqual(
                            (output / "companion-files-annotated.yml").read_bytes(),
                            expected.encode("utf-8"),
                        )
            self.assertNotIn(
                "suggestion-annotations", textarea_value(html, "existing-ci-step")
            )
            self.assertNotIn(
                "suggestion-annotations", textarea_value(html, "quick-start-workflow")
            )

    def test_release_pin_requires_the_matching_checkout_and_tag(self) -> None:
        with demo_repository() as root:
            def git(*args: str) -> str:
                return subprocess.check_output(
                    ["git", *args], cwd=root, env=demo_environment(), text=True
                ).strip()

            tag = f"v{__version__}"
            with self.assertRaisesRegex(ValueError, "Fetch"):
                release_commit(root)
            git("tag", "-a", tag, "-m", "Annotated release")
            self.assertEqual(release_commit(root), git("rev-parse", "HEAD"))
            git("commit", "-qm", "Newer than the tag")
            with self.assertRaisesRegex(ValueError, "must match"):
                release_commit(root)

    def test_release_pin_has_matching_downloads_steps_and_fallbacks(self) -> None:
        sha = ActionSHA("abcdef0123" * 4)
        with (
            TemporaryDirectory() as temporary,
            patch("scripts.build_demo_site.release_commit", return_value=sha) as resolve,
        ):
            output = Path(temporary) / "site"
            build_site(output, pin_release=True)
            resolve.assert_called_once_with(ROOT)
            html = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'value="{sha}"', html)
            self.assertIn(f"/commit/{sha}", html)
            self.assertEqual(textarea_value(html, "quick-start-workflow"), workflow_text())
            for annotated in (False, True):
                variant = "pinned-annotated" if annotated else "pinned"
                name = f"companion-files-{variant}.yml"
                self.assertIn(f'href="./{name}" download="companion-files.yml"', html)
                expected = workflow_text(action_sha=sha, suggestion_annotations=annotated)
                self.assertEqual((output / name).read_bytes(), expected.encode())
                for part, content in (
                    ("workflow", expected),
                    ("step", step_text(action_sha=sha, suggestion_annotations=annotated)),
                ):
                    template = re.search(
                        rf'<template id="{variant}-{part}">(.*?)</template>', html, re.DOTALL
                    )
                    self.assertIsNotNone(template)
                    self.assertEqual(unescape(template.group(1)), content)

    def test_workflow_text_is_html_safe_and_preserved_verbatim(self) -> None:
        source = (
            "name: '<workflow> & review'\n"
            "run: echo '${{ inputs.base }}'\n"
            "# </textarea><script>alert('injected')</script>\n"
            "# __GIT_WHATELSE_VERSION__ __GIT_WHATELSE_WORKFLOW__ __GIT_WHATELSE_STEP__\n"
        )
        read_text = Path.read_text

        def read_source(path: Path, encoding: str | None = None) -> str:
            if path == ROOT / "examples" / "companion-files.yml":
                return source
            return read_text(path, encoding=encoding)

        with (
            TemporaryDirectory() as temporary,
            patch.object(Path, "read_text", autospec=True, side_effect=read_source),
        ):
            output = Path(temporary) / "site"
            build_site(output)
            html = (output / "index.html").read_text(encoding="utf-8")

        self.assertEqual(textarea_value(html, "quick-start-workflow"), source)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;workflow&gt; &amp; review", html)


if __name__ == "__main__":
    unittest.main()
