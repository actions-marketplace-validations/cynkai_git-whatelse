## What changed

<!-- Describe the change and link related issues. -->

## Why

<!-- What problem does this solve, and why is this approach a good fit? -->

## How I verified

<!-- List the exact commands or checks you ran. -->

- [ ] `python3 -m unittest discover -s tests -v`
- [ ] `node --test tests/github-editor.test.mjs tests/replay.test.mjs` (if demo code changed)

## Checklist

- [ ] Tests cover new or changed behavior.
- [ ] `README.md` and `README.ko.md` are updated for user-visible changes.
- [ ] `CHANGELOG.md` is updated when a user-visible change should be recorded.
- [ ] No secrets, private repository data, or personal paths are committed.
- [ ] Any benchmark or recovery number is measured and includes a reproduction command.
