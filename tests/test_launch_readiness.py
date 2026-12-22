"""Keep launch-facing documentation, links, and repository templates in sync."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from whatelse import __version__

ROOT = Path(__file__).resolve().parents[1]
READMES = ("README.md", "README.ko.md")
REQUIRED_DOCS = (
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "docs/launch/LAUNCH_KIT.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/ISSUE_TEMPLATE/config.yml",
)


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class LaunchReadinessTests(unittest.TestCase):
    def test_readmes_expose_hero_quickstart_and_trust_signals(self) -> None:
        version = __version__
        wheel = f"git_whatelse-{version}-py3-none-any.whl"
        for guide in READMES:
            with self.subTest(guide=guide):
                text = read(guide)
                opening = "\n".join(text.splitlines()[:80])
                self.assertIn("docs/parser-history.png", opening)
                self.assertIn("https://cynkai.github.io/git-whatelse/", opening)
                self.assertIn("replay.html", opening)
                self.assertIn("actions/workflows/test.yml/badge.svg", text)
                self.assertIn("img.shields.io", text)
                self.assertTrue(
                    "## Quickstart" in opening or "## 빠른 시작" in opening
                )
                self.assertIn(f"releases/download/v{version}/{wheel}", text)
                self.assertIn(
                    f"releases/download/v{version}/git-whatelse.pyz", text
                )
                self.assertIn("git whatelse demo", text)
                self.assertIn("git whatelse --worktree", text)
                self.assertIn("CONTRIBUTING.md", text)
                self.assertIn("CHANGELOG.md", text)
                self.assertIn("SECURITY.md", text)
                self.assertIn("docs/launch/LAUNCH_KIT.md", text)

    def test_readme_release_links_and_action_versions_match_current_release(
        self,
    ) -> None:
        version = __version__
        expected_assets = {
            f"git_whatelse-{version}-py3-none-any.whl",
            "git-whatelse.pyz",
        }
        for guide in READMES:
            with self.subTest(guide=guide):
                text = read(guide)
                downloads = set(re.findall(r"releases/download/v([0-9.]+)/", text))
                self.assertEqual(downloads, {version})
                assets = set(
                    re.findall(r"releases/download/v[0-9.]+/([A-Za-z0-9_.-]+)", text)
                )
                self.assertEqual(assets, expected_assets)
                blob_versions = set(re.findall(r"/blob/v([0-9.]+)/", text))
                self.assertTrue(blob_versions)
                self.assertEqual(blob_versions, {version})
                action_versions = set(
                    re.findall(
                        r"uses:\s+cynkai/git-whatelse@v([0-9.]+)", text
                    )
                )
                if action_versions:
                    self.assertEqual(action_versions, {version})
                hook_versions = set(re.findall(r"rev:\s+v([0-9.]+)", text))
                if hook_versions:
                    self.assertEqual(hook_versions, {version})

    def test_release_links_in_launch_docs_use_current_version(self) -> None:
        version = __version__
        text = read("docs/launch/LAUNCH_KIT.md")
        downloads = set(re.findall(r"releases/download/v([0-9.]+)/", text))
        self.assertEqual(downloads, {version})
        self.assertIn(f"git_whatelse-{version}-py3-none-any.whl", text)

    def test_required_launch_documents_exist_with_key_content(self) -> None:
        for path in REQUIRED_DOCS:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), f"Missing {path}")
                self.assertTrue(read(path).strip(), f"Empty {path}")

        contributing = read("CONTRIBUTING.md")
        self.assertIn("python3 -m unittest discover -s tests -v", contributing)
        self.assertIn("Python 3.10", contributing)
        self.assertIn("Git 2.31", contributing)
        self.assertIn("CHANGELOG.md", contributing)

        changelog = read("CHANGELOG.md")
        self.assertIn("## Unreleased", changelog)
        self.assertIn(f"## [{__version__}]", changelog)
        self.assertIn("GitHub Releases", changelog)

        security = read("SECURITY.md")
        self.assertIn("Supported versions", security)
        self.assertIn("private", security.lower())

        code_of_conduct = read("CODE_OF_CONDUCT.md")
        self.assertIn("Contributor Covenant", code_of_conduct)
        self.assertIn("version 2.1", code_of_conduct)

        template = read(".github/PULL_REQUEST_TEMPLATE.md")
        self.assertIn("python3 -m unittest discover -s tests -v", template)
        self.assertIn("README.md", template)
        self.assertIn("secrets", template.lower())

    def test_issue_forms_are_valid_yaml_shaped_and_cover_bug_and_feature(self) -> None:
        bug = read(".github/ISSUE_TEMPLATE/bug_report.yml")
        feature = read(".github/ISSUE_TEMPLATE/feature_request.yml")
        config = read(".github/ISSUE_TEMPLATE/config.yml")

        self.assertIn("name: Bug report", bug)
        self.assertIn("type: textarea", bug)
        self.assertIn("validations:", bug)
        self.assertIn("required: true", bug)
        self.assertIn("SECURITY.md", bug)

        self.assertIn("name: Feature request", feature)
        self.assertIn("type: textarea", feature)
        self.assertIn("validations:", feature)
        self.assertIn("required: true", feature)

        self.assertIn("blank_issues_enabled: false", config)
        self.assertIn("contact_links:", config)
        self.assertIn("SECURITY.md", config)
        for path in (
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            ".github/ISSUE_TEMPLATE/config.yml",
        ):
            self.assertNotIn("\t", read(path), f"Tab in YAML file {path}")

    def test_launch_kit_covers_calendar_channels_and_verified_facts(self) -> None:
        kit = read("docs/launch/LAUNCH_KIT.md")
        version = __version__
        for required in (
            "## 1. Positioning",
            "## 2. Four-week launch calendar",
            "### Week 1",
            "### Week 2",
            "### Week 3",
            "### Week 4",
            "## 3. Headline options",
            "### Show HN",
            "### GeekNews",
            "### Reddit",
            "### X",
            "### LinkedIn",
            "### Product Hunt",
            "## 5. Demo GIF shot list",
            "## 6. Anticipated objections and FAQ",
            "## 7. Metrics and measurement",
            "## 8. Pre-launch checklist",
            "119/420",
            "204/420",
            "105/420",
            "420",
            version,
            "미검증",
        ):
            with self.subTest(required=required):
                self.assertIn(required, kit)

        self.assertIn("docs/parser-history.png", kit)
        self.assertIn("https://cynkai.github.io/git-whatelse/", kit)
        self.assertIn("https://github.com/cynkai/git-whatelse", kit)
        self.assertIn("https://github.com/marketplace/actions/git-whatelse", kit)
        self.assertIn("docs/benchmark.md", kit)

    def test_readme_hero_image_asset_exists(self) -> None:
        image = ROOT / "docs" / "parser-history.png"
        self.assertTrue(image.is_file())
        self.assertTrue(image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
