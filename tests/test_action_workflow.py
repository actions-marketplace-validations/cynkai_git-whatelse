import errno
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from unittest.mock import patch

from whatelse import __version__
from whatelse.action_workflow import WORKFLOW_PATH, install_workflow, workflow_text
from whatelse.demo import demo_environment, demo_repository

PROJECT = Path(__file__).resolve().parents[1]
ACTION_SHA = "ABCDEF0123456789" * 2 + "01234567"


def readme_workflow() -> str:
    readme = (PROJECT / "README.md").read_text(encoding="utf-8")
    return next(
        block.split("```", 1)[0]
        for block in readme.split("```yaml\n")[1:]
        if block.startswith("name: Check companion files\non: pull_request\n")
    )


def git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    env = demo_environment()
    env["PATH"] = str(PROJECT) + os.pathsep + env.get("PATH", "")
    env["GIT_CEILING_DIRECTORIES"] = str(Path(gettempdir()).resolve())
    command = ["git", *arguments]
    if os.name == "nt" and arguments[:1] == ("whatelse",):
        command = [sys.executable, "-I", str(PROJECT / "git-whatelse"), *arguments[1:]]
    return subprocess.run(
        command,
        cwd=root,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


class ActionWorkflowTests(unittest.TestCase):
    def test_step_preview_is_guarded_yaml_without_repository_or_writes(self) -> None:
        for sha in (None, ACTION_SHA):
            for annotations in (False, True):
                with (
                    self.subTest(sha=sha, annotations=annotations),
                    TemporaryDirectory() as temporary,
                ):
                    root = Path(temporary)
                    flags = [] if sha is None else ["--action-sha", sha]
                    if annotations:
                        flags.append("--suggestion-annotations")
                    expected = (
                        f"- uses: cynkai/git-whatelse@{sha.lower() if sha else f'v{__version__}'}\n"
                        "  id: whatelse\n"
                        "  if: github.event_name == 'pull_request' || github.event_name == 'merge_group'\n"
                        "  with:\n"
                        "    head: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}\n"
                        "    require-full-history: 'true'\n"
                        "    summary-notice: 'true'\n"
                    )
                    if annotations:
                        expected += "    suggestion-annotations: 'true'\n"

                    result = git(
                        root, "whatelse", "init-action", "--print-step", *flags
                    )

                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, expected)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(list(root.iterdir()), [])

    def test_preview_formats_are_mutually_exclusive_without_writes(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for first, second in (
                ("--print", "--print-step"),
                ("--check", "--print"),
                ("--check", "--print-step"),
            ):
                with self.subTest(first=first, second=second):
                    result = git(root, "whatelse", "init-action", first, second)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(first, result.stderr)
                    self.assertIn(second, result.stderr)
                    self.assertEqual(list(root.iterdir()), [])

    def test_annotations_preview_adds_only_the_opt_in_input(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)

            result = git(
                root, "whatelse", "init-action", "--print", "--suggestion-annotations"
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout,
                workflow_text() + "          suggestion-annotations: 'true'\n",
            )
            self.assertEqual(result.stderr, "")
            self.assertEqual(list(root.iterdir()), [])

    def test_print_outputs_only_workflow_without_a_repository(self) -> None:
        expected = (PROJECT / "examples/companion-files.yml").read_text(
            encoding="utf-8"
        )
        for flags in ((), ("--action-sha", ACTION_SHA)):
            with self.subTest(flags=flags), TemporaryDirectory() as temporary:
                root = Path(temporary)
                result = git(root, "whatelse", "init-action", "--print", *flags)
                selected = expected
                if flags:
                    selected = "\n".join(
                        "        uses: cynkai/git-whatelse@" + ACTION_SHA.lower()
                        if line.startswith("        uses: cynkai/git-whatelse@")
                        else line
                        for line in expected.split("\n")
                    )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, selected)
                self.assertEqual(result.stderr, "")
                self.assertEqual(list(root.iterdir()), [])

    def test_install_combines_sha_and_annotations_and_preserves_git_state(self) -> None:
        with demo_repository() as root:
            before_head = git(root, "rev-parse", "HEAD").stdout
            before_index = (root / ".git/index").read_bytes()
            result = git(
                root,
                "whatelse",
                "init-action",
                "--action-sha",
                ACTION_SHA,
                "--suggestion-annotations",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            generated = (root / WORKFLOW_PATH).read_text(encoding="utf-8")
            original = workflow_text()
            action_line = next(
                line for line in original.splitlines() if "cynkai/git-whatelse@" in line
            )
            self.assertEqual(
                generated,
                original.replace(
                    action_line,
                    "        uses: cynkai/git-whatelse@" + ACTION_SHA.lower(),
                )
                + "          suggestion-annotations: 'true'\n",
            )
            self.assertEqual(git(root, "rev-parse", "HEAD").stdout, before_head)
            self.assertEqual((root / ".git/index").read_bytes(), before_index)

    def test_invalid_sha_is_rejected_before_writing(self) -> None:
        invalid = (
            None,
            "",
            "v0.68.0",
            "a" * 39,
            "a" * 41,
            "g" * 40,
            "０" * 40,
            "a" * 40 + "\n",
            " " + "a" * 40,
        )
        for value in invalid:
            for mode in ((), ("--print",), ("--print-step",)):
                with self.subTest(case=(value, mode)), TemporaryDirectory() as temp:
                    root = Path(temp)
                    flags = ("--action-sha",) + (() if value is None else (value,))
                    result = git(root, "whatelse", "init-action", *mode, *flags)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("--action-sha", result.stderr)
                    self.assertFalse((root / ".github").exists())

    def test_print_preserves_an_existing_workflow(self) -> None:
        with demo_repository() as root:
            destination = root / WORKFLOW_PATH
            destination.parent.mkdir(parents=True)
            destination.write_bytes(b"# Customized workflow\n")
            result = git(
                root, "whatelse", "init-action", "--print", "--action-sha", ACTION_SHA
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("cynkai/git-whatelse@" + ACTION_SHA.lower(), result.stdout)
            self.assertEqual(destination.read_bytes(), b"# Customized workflow\n")

    def test_template_matches_downloadable_release_example(self) -> None:
        expected = (PROJECT / "examples/companion-files.yml").read_text(
            encoding="utf-8"
        )
        rendered = workflow_text().encode("utf-8")
        self.assertEqual(rendered, expected.encode("utf-8"))

    def test_init_action_creates_starter_in_an_unborn_repository(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(git(root, "init", "--template=").returncode, 0)

            result = git(root, "whatelse", "init-action")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / WORKFLOW_PATH).read_bytes(), workflow_text().encode()
            )
            self.assertFalse((root / ".git/index").exists())

    def test_init_action_uses_root_from_subdirectory_and_ignores_bad_policy(
        self,
    ) -> None:
        with demo_repository() as root:
            (root / ".whatelse.json").write_bytes(b"invalid policy")

            result = git(root / "src", "whatelse", "init-action")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / WORKFLOW_PATH).read_bytes(), workflow_text().encode()
            )
            self.assertFalse((root / "src/.github").exists())

    def test_init_action_preserves_head_index_and_existing_worktree_changes(
        self,
    ) -> None:
        with demo_repository() as root:
            before_head = git(root, "rev-parse", "HEAD").stdout
            before_index = (root / ".git/index").read_bytes()
            source = root / "src/parser.py"
            source.write_bytes(source.read_bytes() + b"\n# Unstaged work\n")
            before_source = source.read_bytes()

            result = git(root, "whatelse", "init-action")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(git(root, "rev-parse", "HEAD").stdout, before_head)
            self.assertEqual((root / ".git/index").read_bytes(), before_index)
            self.assertEqual(source.read_bytes(), before_source)

    def test_second_run_refuses_to_overwrite_the_existing_workflow(self) -> None:
        with demo_repository() as root:
            self.assertEqual(git(root, "whatelse", "init-action").returncode, 0)
            destination = root / WORKFLOW_PATH
            unchanged = git(root, "whatelse", "init-action")
            self.assertEqual(unchanged.returncode, 2)
            self.assertEqual(destination.read_bytes(), workflow_text().encode())
            destination.write_bytes(b"# Customized workflow\n")

            result = git(root, "whatelse", "init-action", "--action-sha", ACTION_SHA)

            self.assertEqual(result.returncode, 2)
            self.assertIn(destination.name, result.stderr)
            for option in ("--check", "--print", "--print-step"):
                self.assertIn(option, result.stderr)
            self.assertNotIn("remove", result.stderr)
            self.assertEqual(destination.read_bytes(), b"# Customized workflow\n")

    def test_check_missing_workflow_creates_no_files_or_directories(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(git(root, "init", "--template=").returncode, 0)
            for parent in (root, root / ".github", (root / WORKFLOW_PATH).parent):
                with self.subTest(parent=parent):
                    parent.mkdir(exist_ok=True)
                    before = list(parent.iterdir())
                    result = git(root, "whatelse", "init-action", "--check")
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("missing", result.stderr)
                    self.assertIn("without --check", result.stderr)
                    self.assertEqual(list(parent.iterdir()), before)
                    self.assertFalse((root / ".git/index").exists())

    def test_check_uses_selected_template_from_subdirectory_without_writes(
        self,
    ) -> None:
        with demo_repository() as root:
            before_index = (root / ".git/index").read_bytes()
            (root / ".whatelse.json").write_bytes(b"invalid policy")
            destination = root / WORKFLOW_PATH
            flags = ("--action-sha", ACTION_SHA, "--suggestion-annotations")
            install = git(root, "whatelse", "init-action", *flags)
            self.assertEqual(install.returncode, 0, install.stderr)
            original = destination.read_bytes()
            for data in (original, original.replace(b"\n", b"\r\n")):
                destination.write_bytes(data)
                before = destination.stat().st_mtime_ns
                result = git(root / "src", "whatelse", "init-action", "--check", *flags)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("matches", result.stdout)
                self.assertEqual(result.stderr, "")
                self.assertEqual(destination.read_bytes(), data)
                self.assertEqual(destination.stat().st_mtime_ns, before)
            for options in (flags[:2], flags[2:]):
                result = git(root, "whatelse", "init-action", "--check", *options)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("differs", result.stderr)
            self.assertEqual((root / ".git/index").read_bytes(), before_index)
            self.assertFalse((root / "src/.github").exists())

    def test_check_explains_only_the_settings_that_differ(self) -> None:
        tag = f"v{__version__}"
        old_tag = "v0.1.0"
        pin = ACTION_SHA.lower()
        pinned = ("--action-sha", ACTION_SHA)
        notices = ("--suggestion-annotations",)
        cases = (
            (old_tag, False, (), f"release tag differs. Expected {tag}.", ""),
            (tag, False, pinned, "Expected the SHA from --action-sha.", ""),
            (
                pin,
                False,
                ("--action-sha", "1" * 40),
                "different SHA from --action-sha.",
                "",
            ),
            (
                tag,
                True,
                (),
                "",
                "File notices are on. Recheck with --suggestion-annotations.",
            ),
            (
                pin,
                False,
                (*pinned, *notices),
                "",
                "File notices are off. Recheck without --suggestion-annotations.",
            ),
            (
                pin,
                True,
                (),
                f"pinned to a commit SHA. Expected release tag {tag}.",
                "File notices are on.",
            ),
            (
                old_tag,
                False,
                notices,
                f"release tag differs. Expected {tag}.",
                "File notices are off.",
            ),
        )
        with demo_repository() as root:
            path = install_workflow(root)
            index = root / ".git/index"
            original = index.read_bytes()
            for ref, annotated, options, ref_hint, notice_hint in cases:
                with self.subTest(ref=ref, annotated=annotated, options=options):
                    text = workflow_text(suggestion_annotations=annotated)
                    data = text.replace(tag, ref).replace("\n", "\r\n").encode()
                    path.write_bytes(data)
                    before = path.stat().st_mtime_ns
                    result = git(root, "whatelse", "init-action", "--check", *options)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("differs from the generated workflow", result.stderr)
                    self.assertIn("The rest of the starter matches.", result.stderr)
                    self.assertIn("--print with the same options", result.stderr)
                    if ref_hint:
                        self.assertIn(ref_hint, result.stderr)
                    else:
                        self.assertNotIn("Git Whatelse", result.stderr)
                    if notice_hint:
                        self.assertIn(notice_hint, result.stderr)
                    else:
                        self.assertNotIn("File notices", result.stderr)
                    self.assertNotIn(old_tag, result.stderr)
                    self.assertNotIn(pin, result.stderr)
                    self.assertNotIn("1" * 40, result.stderr)
                    self.assertEqual(path.read_bytes(), data)
                    self.assertEqual(path.stat().st_mtime_ns, before)
            self.assertEqual(index.read_bytes(), original)

    def test_check_recognizes_the_readme_and_marketplace_pr_only_workflow(self) -> None:
        snippet = readme_workflow()
        tag = f"v{__version__}"
        self.assertIn(f"uses: cynkai/git-whatelse@{tag}\n", snippet)
        annotated = snippet + "          suggestion-annotations: 'true'\n"
        with demo_repository() as root:
            path = install_workflow(root)
            index = root / ".git/index"
            original = index.read_bytes()
            for text in (
                snippet,
                snippet.removesuffix("\n"),
                snippet.replace(tag, "v0.1.0").replace("\n", "\r\n"),
                annotated,
                annotated.replace(tag, ACTION_SHA.lower()).removesuffix("\n"),
            ):
                with self.subTest(text=text):
                    data = text.encode()
                    path.write_bytes(data)
                    before = path.stat().st_mtime_ns
                    result = git(root, "whatelse", "init-action", "--check")
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("PR-only", result.stderr)
                    self.assertIn("merge queues and manual runs", result.stderr)
                    self.assertIn("--print", result.stderr)
                    self.assertNotIn("The rest of the starter matches.", result.stderr)
                    self.assertNotIn(ACTION_SHA.lower(), result.stderr)
                    self.assertNotIn("v0.1.0", result.stderr)
                    self.assertEqual(path.read_bytes(), data)
                    self.assertEqual(path.stat().st_mtime_ns, before)
            self.assertEqual(index.read_bytes(), original)

    def test_check_distinguishes_local_edits_without_printing_them(self) -> None:
        with demo_repository() as root:
            destination = install_workflow(root)
            original = destination.read_bytes()
            result = git(root, "whatelse", "init-action", "--check")
            self.assertEqual(result.returncode, 0, result.stderr)
            tag = f"v{__version__}".encode()
            older = original.replace(tag, b"v0.1.0")
            compact = readme_workflow().encode()
            for data in (
                original[:-1],
                original.replace(b"\n", b"\r"),
                b"private\xff\n",
                original.replace(b"\n", b"\r\n") + b"# private\n" * 10000,
                original.replace(tag, b"private"),
                original.replace(tag, b"v0.1.0-private"),
                original.replace(tag, b"a" * 39),
                original.replace(tag, b"\xff"),
                older.replace(b"contents: read", b"contents: write"),
                older + b"# private\n",
                older + b"          suggestion-annotations: 'true'\n" * 2,
                older.replace(b"\n", b"\r\n") + b"# private\n" * 10000,
                compact.replace(b"contents: read", b"contents: write"),
                compact.replace(b"on: pull_request", b"on: pull_request_target"),
                compact.replace(tag, b"private"),
                compact.replace(tag, b"a" * 39),
                compact + b"# private\n",
                compact + b"\n",
                compact + b"          suggestion-annotations: 'true'\n" * 2,
            ):
                with self.subTest(size=len(data)):
                    destination.write_bytes(data)
                    result = git(root, "whatelse", "init-action", "--check")
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(
                        result.stderr,
                        f"{WORKFLOW_PATH.as_posix()} differs from the generated workflow. "
                        "Use --print with the same options to compare before editing it.\n",
                    )
                    self.assertEqual(destination.read_bytes(), data)

    def test_check_rejects_a_directory_instead_of_a_workflow(self) -> None:
        with demo_repository() as root:
            destination = root / WORKFLOW_PATH
            destination.mkdir(parents=True)
            result = git(root, "whatelse", "init-action", "--check")
            self.assertEqual(result.returncode, 2)
            self.assertIn("regular file", result.stderr)
            self.assertEqual(list(destination.iterdir()), [])

    def test_help_works_without_a_repository_or_writing_files(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)

            result = git(root, "whatelse", "init-action", "--help")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("git whatelse init-action", result.stdout)
            self.assertEqual(list(root.iterdir()), [])

    def test_non_repository_fails_without_creating_directories(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)

            for flags in ((), ("--check",)):
                result = git(root, "whatelse", "init-action", *flags)
                self.assertEqual(result.returncode, 2)
                self.assertTrue(result.stderr)
                self.assertEqual(list(root.iterdir()), [])

    def test_bare_repository_fails_without_creating_workflow(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(git(root, "init", "--bare", "--template=").returncode, 0)

            result = git(root, "whatelse", "init-action")

            self.assertEqual(result.returncode, 2)
            self.assertFalse((root / ".github").exists())

    def test_rejects_review_flags_before_writing(self) -> None:
        with demo_repository() as root:
            result = git(root, "whatelse", "init-action", "--base", "HEAD")

            self.assertEqual(result.returncode, 2)
            self.assertFalse((root / ".github").exists())

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires Windows privileges")
    def test_workflow_symlink_is_preserved_without_touching_its_target(self) -> None:
        for target_exists in (True, False):
            with self.subTest(target_exists=target_exists), demo_repository() as root:
                destination = root / WORKFLOW_PATH
                destination.parent.mkdir(parents=True)
                target = root / "external.yml"
                if target_exists:
                    target.write_bytes(b"# Keep this file\n")
                destination.symlink_to(target)

                result = git(root, "whatelse", "init-action")
                check = git(root, "whatelse", "init-action", "--check")

                self.assertEqual(result.returncode, 2)
                self.assertEqual(check.returncode, 2)
                self.assertTrue(destination.is_symlink())
                self.assertEqual(target.exists(), target_exists)
                if target_exists:
                    self.assertEqual(target.read_bytes(), b"# Keep this file\n")

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires Windows privileges")
    def test_symlinked_directory_components_never_write_outside_repository(
        self,
    ) -> None:
        for component in (".github", ".github/workflows"):
            for target_exists in (True, False):
                with (
                    self.subTest(component=component, target_exists=target_exists),
                    demo_repository() as root,
                    TemporaryDirectory() as temporary,
                ):
                    outside = Path(temporary) / "target"
                    if target_exists:
                        outside.mkdir()
                    destination = root / component
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.symlink_to(outside, target_is_directory=True)

                    result = git(root, "whatelse", "init-action")
                    check = git(root, "whatelse", "init-action", "--check")

                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(check.returncode, 2)
                    self.assertIn(destination.name, result.stderr)
                    self.assertTrue(destination.is_symlink())
                    self.assertEqual(outside.exists(), target_exists)
                    if target_exists:
                        self.assertEqual(list(outside.iterdir()), [])

    def test_file_instead_of_workflow_directory_is_preserved(self) -> None:
        with demo_repository() as root:
            blocker = root / ".github"
            blocker.write_bytes(b"existing file")

            result = git(root, "whatelse", "init-action")
            check = git(root, "whatelse", "init-action", "--check")

            self.assertEqual(result.returncode, 2)
            self.assertEqual(check.returncode, 2)
            self.assertIn(blocker.name, result.stderr)
            self.assertEqual(blocker.read_bytes(), b"existing file")

    def test_failed_write_removes_only_the_new_partial_workflow(self) -> None:
        class FullDiskWriter(io.BufferedWriter):
            def write(self, data: bytes) -> int:
                super().write(data[:8])
                self.flush()
                raise OSError(errno.ENOSPC, "No space left on device")

        def open_on_full_disk(path: Path, mode: str) -> FullDiskWriter:
            return FullDiskWriter(io.FileIO(path, mode))

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            unrelated = root / "keep.txt"
            unrelated.write_bytes(b"existing work")

            with (
                patch(
                    "pathlib.Path.open", autospec=True, side_effect=open_on_full_disk
                ),
                self.assertRaises(OSError) as raised,
            ):
                install_workflow(root)

            self.assertEqual(raised.exception.errno, errno.ENOSPC)
            self.assertFalse((root / WORKFLOW_PATH).exists())
            self.assertEqual(unrelated.read_bytes(), b"existing work")
