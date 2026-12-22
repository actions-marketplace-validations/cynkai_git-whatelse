# Contributing to Git Whatelse

Thanks for helping improve Git Whatelse. Bug reports, small reproductions of surprising recommendations, documentation fixes, and focused pull requests are all welcome.

## Before you start

- Search [existing issues](https://github.com/cynkai/git-whatelse/issues) first.
- For security issues, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
- For a change that needs design discussion, open an issue with a small example before writing a large patch.

## Development setup

Git Whatelse uses only the Python standard library at runtime. For local development you need:

- Python 3.10 or newer
- Git 2.31 or newer
- Node.js only if you change the browser demo scripts

Run the CLI directly from a checkout:

```sh
python3 git-whatelse demo
python3 git-whatelse --worktree
```

Build the standalone executable:

```sh
python3 scripts/build_zipapp.py dist/git-whatelse.pyz
python3 dist/git-whatelse.pyz demo
```

Build a wheel, when `uv` is available:

```sh
SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)" uv build --wheel --out-dir dist
```

Build and inspect the browser demo locally:

```sh
python3 -m scripts.build_demo_site dist/demo-site
python3 -m http.server --bind 127.0.0.1 --directory dist/demo-site
```

## Tests

Run the Python test suite before opening a pull request:

```sh
python3 -m unittest discover -s tests -v
```

The suite creates disposable Git repositories and checks the CLI, replay reports, Action workflow, pre-commit hook, browser demo data, and distribution files. It does not need network access.

If you change browser demo code, also run the JavaScript tests:

```sh
node --test tests/github-editor.test.mjs tests/replay.test.mjs
```

Add or update tests for new or changed behavior. When fixing a bug, a small temporary Git history that reproduces it is the most useful regression test.

## Pull requests

- Keep each pull request focused, and explain what changed, why, and how you verified it.
- Update `README.md` and `README.ko.md` when behavior or setup changes for users.
- Update `CHANGELOG.md` for user-visible changes under **Unreleased**, or note that no entry is needed.
- Update or add tests under `tests/`. Documentation-only changes are covered by `tests/test_launch_readiness.py`.
- Do not commit API keys, tokens, private repository data, or personal paths.
- Only report benchmark or recovery numbers that you measured. Link the reproduction command and label unverified claims clearly.
- Keep the package dependency-free; the CLI and tests rely on Python's standard library.

## Releases

The version lives in `whatelse/__init__.py`. The package metadata, CLI, Action examples, README install links, and demo use that version. Release tags use the `vX.Y.Z` form, and the test workflow verifies release artifacts when a tag starts with `v`. See the Development section in [README.md](README.md#development) for the release and demo deployment checks.

## Community

Be respectful and constructive in issues, reviews, and discussions. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
