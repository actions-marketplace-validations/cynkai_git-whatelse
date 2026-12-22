# Changelog

All notable user-visible changes to Git Whatelse are recorded here. Older releases are available in [GitHub Releases](https://github.com/cynkai/git-whatelse/releases).

## Unreleased

- Launch readiness: README hero image, one-line quickstart, and trust badges in English and Korean.
- Added `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue forms, and a pull request template.
- Added `docs/launch/LAUNCH_KIT.md` with a four-week launch calendar, channel drafts, FAQ, and metrics.
- Added `tests/test_launch_readiness.py` to keep install links, version references, and launch documents in sync.

## [0.79.0] - 2026-12-15

### Added

- Browser replay guide at [cynkai.github.io/git-whatelse/replay.html](https://cynkai.github.io/git-whatelse/replay.html) covering all 420 benchmark trials with evidence, comparison modes, and reproduction commands.
- `git whatelse replay --examples` prints the latest hit and miss from a local replay, with paths, ranking or miss reason, and the frequency comparison.
- Saved replay and comparison reports record ranking settings, and tests cover replay guide data and navigation.

### Changed

- Marketplace quick start links to public trials and the v0.79.0 release.

## [0.78.0] - 2026-12-14

### Added

- Workflow setup can start from a public pull request URL: the browser resolves the source repository and branch, including forks, without a token.
- Committed reviews and policy comparisons link suggested files at the exact reviewed commit.

### Changed

- Narrow screens wrap the PR address example in the setup guide.

## [0.77.0] - 2026-12-14

### Added

- Browser workflow setup opens a prefilled GitHub editor for `.github/workflows/companion-files.yml`.
- Optional full commit pin and file notices in the editor, download, and terminal install commands.
- `git whatelse init-action --check` recognizes the PR-only Marketplace example and explains why it differs from the full starter.

## Earlier releases

See [GitHub Releases](https://github.com/cynkai/git-whatelse/releases) for v0.1.0 through v0.76.0 and their comparison links.
