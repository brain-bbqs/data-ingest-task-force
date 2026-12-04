# CI

- **Container images** (`.github/workflows/container_images.yml`) are the main
  PR gate. A change-detection job first works out which registered images the
  changeset touches (`labs/kemere/**` for the kemere image, `dispatch/**` for
  the dandi image, plus the workflow file itself for all of them), so PR cost
  stays proportional to the change as labs are added. Each affected image is
  built fresh (no layer cache, so the unpinned environments are re-resolved)
  and its own test suite runs inside that exact build. Pull requests stop
  there. On a merge to main the same run then publishes the tested image
  itself to `ghcr.io/brain-bbqs/<image>` (`latest` + commit SHA tags), so
  nothing reaches GHCR without passing its suite. A manual `workflow_dispatch`
  builds, tests, and publishes every image regardless of changes, which is how
  to refresh the images without a code change. The `ContainerGate` job is the
  one stable check to require in branch protection. It passes when every
  affected image passed, including when no image was affected.
- **Python dev environment (daily tests)**
  (`.github/workflows/daily_tests.yml`) re-run the pip-installed
  (uncontainerized) suite from `.github/workflows/test.yml` at 12:00 UTC and
  email on failure. The dev environments are unpinned, so a dependency
  release alone can break them with no commit to trigger a CI run. Requires
  the `MAIL_USERNAME` and `MAIL_PASSWORD` repository secrets.

# Logo

`docs/assets/ash-logo.svg` is the EMBER flame resting in a crumbling heap of ash.
`docs/assets/make_ash_logo.py` generates it. The flame is not redrawn. The
script embeds the official PNG, `frontend/public/ember-logo.png` in
[aplbrain/bbqs-ember-web](https://github.com/aplbrain/bbqs-ember-web), so the
SVG is one self-contained file. To regenerate it from the repository root:

```bash
python docs/assets/make_ash_logo.py path/to/ember-logo.png -o docs/assets/ash-logo.svg
```

# Epigraph

`docs/assets/epigraph.svg` is the quote under the README title, drawn as
traced text. GitHub strips CSS from READMEs, so neither the typeface nor the
right-aligned attribution can be done in the README itself.
`docs/assets/make_epigraph.py` generates it from two font files. The committed
one is set in [EB Garamond](https://github.com/octaviopardo/EBGaramond12) (SIL
Open Font License), from the 400-weight italic and regular files of the
`@fontsource/eb-garamond` npm package, version 5.3.0. To regenerate it from the
repository root:

```bash
pip install fonttools uharfbuzz
python docs/assets/make_epigraph.py path/to/italic.woff path/to/regular.woff -o docs/assets/epigraph.svg
```
