# Contributing

## Setup

```
uv run poe setup
```

This installs Python 3.11 and the dev tools into `.venv` and activates the git hooks.

## Workflow

- Trunk-based: branch from `main`, keep branches short-lived, open a PR into `main`.
- [Conventional Commits](https://www.conventionalcommits.org/): `feat(core): add waterfall layout`.
  Allowed types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert.
  A commit-msg hook checks this.
- `uv run poe check` must pass; CI runs exactly that on Ubuntu and Windows with Python 3.11 and 3.13.
- UI strings: English and German in `src/librecharts/core/messages.py`, then `uv run poe locales`.
  Other languages are translated through Weblate or by hand: [docs/translating.md](docs/translating.md).
- Which docs a change must touch is listed in [AGENTS.md](AGENTS.md#keep-the-docs-in-sync).

## Testing

| Kind | Where | Needs LibreOffice | Runs in `check` |
|---|---|---|---|
| Unit tests for `core/` (layout, scaling, models) | `tests/core/` | no | yes |
| Packaging tests (`.oxt` contents) | `tests/test_build_oxt.py` | no | yes |
| Translations (complete, placeholders, packaged menu titles) | `tests/test_locales.py` | no | yes |
| `lo/store.py` with fake UNO objects | `tests/test_lo_store.py` | no | yes |
| UNO integration (menu, shapes, undo, ODP/PPTX round trip) | `tests/lo/` | yes | no (`uv run poe test-lo`) |

- Do not mock code from this repo. Fake UNO objects only at the `lo/` boundary.
- `core/` has a 90 % coverage gate.
- `test-lo` ([scripts/test_lo.py](scripts/test_lo.py)) builds the `.oxt` and runs each
  `tests/lo/test_*.py` module in its own `soffice --headless` with a fresh throwaway profile, under
  LibreOffice's own Python (plain `test_*(ctx)` functions, no pytest there). A crash of LibreOffice
  only fails its own module, also one after the last test (LibreOffice then ends with an error code).
  Set `LIBREOFFICE_PROGRAM` if LibreOffice is not found.
- CI job `integration` runs `test-lo` on Ubuntu against LibreOffice **25.8.7**, the minimum version
  (official packages, extracted, checksum pinned in the workflow). On macOS, `test-lo` finds
  LibreOffice in `/Applications` and its bundled Python; a macOS CI job is still to be added. On failure the first error is
  shown as an annotation on the run page. Clipboard tests and tests needing visible documents are
  skipped on headless Linux (they abort LibreOffice there) and run on Windows only.
- Close documents with `helpers.close(ctx, doc)`, never `doc.close(True)`: LibreOffice crashes when a
  shape's last reference goes away while its document closes
  ([ADR 0050](docs/adr/0050-shapes-and-closing-documents.md)).
- When LibreOffice crashes in the CI job, the job prints the Python stack of the extension code that
  was running (`PYTHONFAULTHANDLER`) and, from the core dump, a `gdb` backtrace of every LibreOffice
  thread; the crashing thread also appears as an annotation on the run page.
- The release workflow runs `check` only; `test-lo` is run locally before a tag.

## Releases

Tags and releases are created by the maintainer only. A `v*` tag starts the release workflow; it
runs `check`, builds the package and creates the GitHub release. It does not run `test-lo` (see the
known issue above), so run it locally before tagging.

1. Set the version in `pyproject.toml`, turn `## [Unreleased]` in
   [CHANGELOG.md](CHANGELOG.md) into `## [<version>] - <date>`, and update
   `extension/description/release-notes_{en,de}.txt` (and the translated release notes, if any).
2. `uv run poe check` and `uv run poe test-lo` must pass locally.
3. `uv run poe build` writes `dist/LibreCharts-<version>.oxt`; check it by hand if the release is
   important.
4. Commit, tag `v<version>` and push the tag.
5. The release workflow creates the GitHub release with the `.oxt`, its SHA256 and the changelog
   section. Check the run and the release.
6. Upload the same `.oxt` to [extensions.libreoffice.org](https://extensions.libreoffice.org/)
   with the maintainer account. The site takes the version from `description.xml`.
