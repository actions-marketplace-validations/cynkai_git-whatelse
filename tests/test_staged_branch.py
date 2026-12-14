import subprocess
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from whatelse.analysis import Settings
from whatelse.demo import demo_environment, demo_repository
from whatelse.repository import GitError, Repository
from whatelse.review import collect_review, inspect_diff


class StagedBranchTests(unittest.TestCase):
    def setUp(self) -> None:
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = stack.enter_context(demo_repository())
        self.repo = Repository.discover(self.root, env=demo_environment())
        self.git("switch", "-qc", "topic")

    def git(self, *args: str) -> str:
        return subprocess.check_output(
            ["git", *args], cwd=self.root, env=demo_environment(), text=True
        ).strip()

    def test_preview_uses_merge_base_and_only_the_net_index_diff(self) -> None:
        tip = self.repo.head()
        self.git("commit", "-qm", "Change parser")
        head = self.repo.head()
        self.git("switch", "-q", "main")
        (self.root / "upstream").write_bytes(b"target only")
        self.git("add", "upstream")
        self.git("commit", "-qm", "Advance target")
        base = self.repo.head()
        self.git("switch", "-q", "topic")
        (self.root / "tests/test_parser.py").write_bytes(b"unstaged")
        (self.root / "untracked").write_bytes(b"untracked")

        review = inspect_diff(self.repo, Settings(), 100, "main", include_staged=True)
        self.assertEqual(review.scope, "branch+staged")
        self.assertEqual(review.review_base, base)
        self.assertEqual(review.reviewed_head, head)
        self.assertEqual(review.history_tip, tip)
        self.assertEqual(review.changed, ["src/parser.py"])
        self.assertEqual([s.path for s in review.suggestions], ["tests/test_parser.py"])

        self.git("add", "tests/test_parser.py")
        review = inspect_diff(self.repo, Settings(), 100, "main", include_staged=True)
        self.assertEqual(review.changed, ["src/parser.py", "tests/test_parser.py"])
        self.assertEqual(review.suggestions, [])
        self.git("restore", "--source=main", "--staged", "--", ".")
        snapshot = collect_review(self.repo, 100, "main", include_staged=True)
        self.assertEqual(snapshot.changed, {"upstream"})
        self.assertEqual(snapshot.candidates, self.repo.tree_paths("main"))
        self.assertEqual(
            collect_review(self.repo, 100, "main").changed, {"src/parser.py"}
        )

    def test_staged_revert_cancels_a_committed_change(self) -> None:
        self.git("commit", "-qm", "Change parser")
        self.git("restore", "--source=main", "--staged", "src/parser.py")
        for follow in (True, False):
            snapshot = collect_review(
                self.repo, 100, "main", include_staged=True, follow_renames=follow
            )
            self.assertEqual(snapshot.changed, set())
            self.assertEqual(snapshot.candidates, self.repo.tree_paths("main"))

    def test_staged_and_committed_moves_keep_intermediate_names(self) -> None:
        self.git("commit", "-qm", "Change parser")
        self.git("mv", "src/parser.py", "src/one.py")
        self.git("commit", "-qm", "Move parser")
        self.git("mv", "src/one.py", "src/two.py")
        snapshot = collect_review(
            self.repo, 100, "main", include_staged=True, follow_renames=True
        )
        self.assertEqual(snapshot.changed, {"src/parser.py", "src/two.py"})
        self.assertEqual(snapshot.candidates, self.repo.tracked())
        self.assertEqual(
            snapshot.previous_paths, {"src/two.py": ["src/one.py", "src/parser.py"]}
        )
        review = snapshot.review(Settings(), focus_patterns=("src/two.py",))
        self.assertEqual([s.path for s in review.suggestions], ["tests/test_parser.py"])

    def test_rename_window_matches_committing_the_staged_change(self) -> None:
        self.git("commit", "-qm", "Change parser")
        self.git("mv", "src/parser.py", "src/one.py")
        self.git("commit", "-qm", "Move parser")
        self.git("mv", "src/one.py", "src/two.py")

        def lineage(staged: bool) -> list[dict[str, list[str]] | None]:
            return [
                collect_review(
                    self.repo, limit, "main", include_staged=staged, follow_renames=True
                ).previous_paths
                for limit in (1, 2, 3)
            ]

        preview = lineage(True)
        self.assertEqual(preview, [{}, {}, {"src/two.py": ["src/one.py", "src/parser.py"]}])
        self.git("commit", "-qm", "Move again")
        self.assertEqual(lineage(False), preview)
        self.assertEqual(lineage(True), preview)

    def test_replaced_index_between_net_and_staged_rename_reads_is_rejected(self) -> None:
        self.git("mv", "src/parser.py", "src/one.py")
        self.git("commit", "-qm", "Move parser")
        self.git("mv", "src/one.py", "src/two.py")
        read = self.repo._staged_diff
        head = self.repo.head()

        def replace_index(options: tuple[str, ...], base_oid: str | None) -> bytes:
            data = read(options, base_oid)
            if base_oid != head:
                self.git("restore", "--staged", "--source=HEAD", "--", ".")
            return data

        with (
            patch.object(Repository, "_staged_diff", side_effect=replace_index),
            self.assertRaisesRegex(GitError, "Index changed"),
        ):
            collect_review(
                self.repo, 100, "main", include_staged=True, follow_renames=True
            )

    def test_intent_to_add_is_absent_from_changes_and_candidates(self) -> None:
        self.git("rm", "-q", "README.md")
        (self.root / "placeholder").write_bytes(b"ignored")
        self.git("add", "-N", "placeholder")
        (self.root / "empty").write_bytes(b"")
        self.git("add", "empty")
        for follow in (True, False):
            snapshot = collect_review(
                self.repo, 100, "main", include_staged=True, follow_renames=follow
            )
            self.assertEqual(snapshot.changed, {"src/parser.py", "README.md", "empty"})
            self.assertEqual(
                snapshot.candidates, {"src/parser.py", "tests/test_parser.py", "empty"}
            )

    def test_preview_leaves_index_objects_and_worktree_untouched(self) -> None:
        (self.root / "src/parser.py").write_bytes(b"unstaged")
        (self.root / ".git/info").mkdir(exist_ok=True)
        (self.root / ".git/info/attributes").write_text("* filter=demo diff=demo\n")
        self.git("config", "filter.demo.clean", "must-not-run")
        self.git("config", "filter.demo.process", "must-not-run")
        self.git("config", "filter.demo.required", "true")
        self.git("config", "diff.demo.textconv", "must-not-run")
        self.git("config", "diff.external", "must-not-run")
        index = self.root / ".git/index"
        objects = self.root / ".git/objects"
        before = index.read_bytes(), set(objects.rglob("*"))
        for follow in (True, False):
            snapshot = collect_review(
                self.repo, 100, "main", include_staged=True, follow_renames=follow
            )
            self.assertEqual(snapshot.changed, {"src/parser.py"})
        self.assertEqual((index.read_bytes(), set(objects.rglob("*"))), before)
        self.assertEqual((self.root / "src/parser.py").read_bytes(), b"unstaged")

    def test_unresolved_index_is_rejected(self) -> None:
        self.git("commit", "-qm", "Change parser")
        self.git("switch", "-q", "main")
        (self.root / "src/parser.py").write_bytes(b"conflicting change\n")
        self.git("commit", "-qam", "Replace parser")
        self.git("switch", "-q", "topic")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "main")
        self.assertTrue(self.git("ls-files", "--unmerged"))
        for follow in (True, False):
            with self.assertRaisesRegex(GitError, "unmerged"):
                collect_review(
                    self.repo, 100, "main", include_staged=True, follow_renames=follow
                )

    def test_moving_head_is_rejected(self) -> None:
        base = self.repo.head()
        self.git("commit", "-qm", "Change parser")
        with (
            patch.object(Repository, "head", side_effect=[self.repo.head(), base]),
            self.assertRaisesRegex(GitError, "HEAD changed"),
        ):
            collect_review(
                self.repo, 100, "main", include_staged=True, follow_renames=True
            )

    def test_preview_requires_base_without_explicit_head_or_worktree(self) -> None:
        for base, head, worktree in (
            (None, None, False),
            ("main", "HEAD", False),
            ("main", None, True),
        ):
            with self.assertRaisesRegex(GitError, "--include-staged"):
                collect_review(
                    self.repo,
                    100,
                    base,
                    head=head,
                    worktree=worktree,
                    include_staged=True,
                )

    def test_bare_repo_has_no_index_to_preview(self) -> None:
        self.git("clone", "--bare", "-q", ".", "bare")
        bare = Repository.discover(
            self.root / "bare", env=demo_environment(), allow_bare=True
        )
        with self.assertRaisesRegex(GitError, "working tree"):
            collect_review(bare, 100, "main", include_staged=True)
