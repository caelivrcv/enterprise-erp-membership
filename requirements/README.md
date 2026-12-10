# Dependency sets for local and offline installation

These files are generated from `uv.lock`. Each includes runtime dependencies plus the named optional extra, with exact versions, markers and SHA-256 hashes. They contain neither an index URL nor an editable local project requirement.

- `runtime.txt`: application and migrations, no test/browser tooling.
- `test.txt`: runtime plus pytest, coverage and HTTP test client; no Playwright.
- `quality.txt`: runtime plus Ruff.
- `browser.txt`: runtime plus Playwright; use installed Chrome, not a browser download.

The source checkout is run with `PYTHONPATH=src`, avoiding Hatchling/build isolation. The files do not bundle any wheels. Use a configured package index or platform-compatible wheelhouse; locked Linux wheel tags do not establish availability from a particular index. `--only-binary=:all:` prevents compilation; resolve missing wheels through a reviewed dependency/setup change rather than silently installing extra system packages.

See [the Linux setup and compatibility guide](../docs/ALIGNERR_LINUX_READINESS.md) for installation commands. To regenerate without changing versions (requires existing uv and cached resolution metadata):

```bash
uv lock --check --offline
uv export --locked --offline --no-dev --no-emit-project --no-header --no-annotate -o requirements/runtime.txt >/dev/null
uv export --locked --offline --no-dev --no-emit-project --no-header --no-annotate --extra test -o requirements/test.txt >/dev/null
uv export --locked --offline --no-dev --no-emit-project --no-header --no-annotate --extra quality -o requirements/quality.txt >/dev/null
uv export --locked --offline --no-dev --no-emit-project --no-header --no-annotate --extra browser -o requirements/browser.txt >/dev/null
```

Normal `pip install -e` additionally needs the build backend declared in `pyproject.toml` (Hatchling and its dependencies). That build toolchain is not part of these runtime exports. Do not assume an offline editable installation can fetch it.
