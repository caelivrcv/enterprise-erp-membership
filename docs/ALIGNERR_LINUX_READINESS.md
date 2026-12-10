# Linux setup and compatibility notes

This guide describes local development with Python 3.12 and PostgreSQL, including offline installation and non-root database startup. It is independent of any hosting or evaluation service. Example paths, database names and URLs are placeholders to configure locally.

Historical verification was performed on Windows. The documented Linux procedure has not been executed on a Linux host; package availability, native-library compatibility and browser operation must be verified on the machine where the application will run. Editing this documentation does not establish a new runtime or external-scanner result.

## Prerequisites and compatibility

| Component | Requirement or verification boundary |
| --- | --- |
| Python | Python 3.12 with venv/pip, or an existing compatible environment |
| PostgreSQL | A running local server or existing server binaries; PostgreSQL 17 was used for the recorded checks |
| Database access | Separate development and disposable test databases, with migration privileges in their application schemas |
| Python packages | Compatible wheels from a configured package index, local wheelhouse or populated platform-compatible cache |
| Native packages | Match Python ABI, CPU architecture and libc; lockfile wheel tags do not prove availability from a particular index |
| Chrome | Optional for browser checks; use an installed browser with its required libraries and normal sandbox support |
| Filesystem | Readable source/assets and writable locations for the environment, test output and any user-owned database cluster |
| Resources | No workload-sized load benchmark has been performed; size the environment for the intended workload |

The application does not require Docker, a cloud account or runtime asset downloads. Bootstrap and Swagger UI are served from the repository. No system package manager, privileged service manager or browser download is invoked below. If a required tool is missing, arrange its installation through the machine's normal administration process before continuing.

## Dependency sets and native wheels

The hashed requirements are exported from `uv.lock` without index URLs or an editable project requirement. Each optional set includes runtime dependencies:

- `requirements/runtime.txt`: application and migrations.
- `requirements/test.txt`: runtime, pytest, coverage and HTTP test client; no Playwright.
- `requirements/quality.txt`: runtime and Ruff.
- `requirements/browser.txt`: runtime and Playwright; browser binaries are not included.

Source execution with `PYTHONPATH=src` avoids fetching Hatchling for an editable build. Normal editable installation still needs the build dependencies in `pyproject.toml`. Offline uv synchronization needs a compatible cache, including build dependencies; a lockfile alone does not supply packages.

Native wheel compatibility matters for psycopg-binary, pydantic-core, Argon2 bindings, cffi, greenlet and MarkupSafe. Optional tooling also has platform-specific packages. The locked x86_64 Argon2 wheel is tagged manylinux 2.26/2.28 and greenlet is tagged 2.24/2.28. Check architecture and libc instead of assuming Windows or musllinux artifacts can run on a glibc-based Linux system. Source builds may require additional compilers/libraries; binary-only installation deliberately fails if suitable wheels are unavailable.

The version ranges in `pyproject.toml` are not a tested downgrade matrix. Do not silently substitute older packages, disable hash checks or add an unapproved fallback index. The database adapter uses FastAPI's function-scoped dependency API. Incompatible packages require an explicitly reviewed dependency change.

## 1. Create a Python environment

Run maintenance commands from the checkout root. Use a normal non-root account and create an environment for this operating system; do not copy a Windows virtual environment or local runtime directory.

```bash
cd /path/to/enterprise-erp-membership
python3.12 --version
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip --version
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
```

## 2. Install from one configured package source

For a configured package index:

```bash
: "${PACKAGE_MIRROR_URL:?Set your package index URL}"
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL='' \
  python -m pip install --index-url "$PACKAGE_MIRROR_URL" \
  --only-binary=:all: --require-hashes -r requirements/test.txt -r requirements/quality.txt
```

For an existing Linux wheelhouse without index access:

```bash
: "${WHEELHOUSE:?Set your Linux wheelhouse directory}"
python -m pip install --no-index --find-links "$WHEELHOUSE" \
  --only-binary=:all: --require-hashes -r requirements/test.txt -r requirements/quality.txt
```

Choose one source. Substitute `requirements/runtime.txt` for application-only use, and add `requirements/browser.txt` only for browser automation. Index metadata must lead to reachable artifacts. A different wheel hash needs review and deliberate relocking, not an ignored mismatch.

With an already populated Linux uv cache, `uv sync --frozen --offline --extra test --extra quality` is another option. That editable-install route also needs cached build dependencies. Do not infer Linux installation success from the historical Windows cache-only check.

## 3. Configure PostgreSQL

### Existing server

Use its configured host or socket, port, role and two separately named databases. The role must have migration privileges in the application schema. If it cannot create databases, have the database administrator create them. Do not reset an existing server or alter its authentication for this setup.

### Optional user-owned local cluster

Use this only with existing PostgreSQL binaries and a directory you own. `ERP_PG_BIN` must contain `initdb`, `pg_ctl`, `psql`, `createdb` and `pg_isready`. Choose an unused local port in `ERP_PGPORT` before continuing.

```bash
: "${ERP_PG_BIN:?Set your PostgreSQL binary directory}"
: "${ERP_PGPORT:?Choose an unused local PostgreSQL port}"
test -x "$ERP_PG_BIN/initdb"
test -x "$ERP_PG_BIN/pg_ctl"
export ERP_PGDATA="$HOME/.local/share/enterprise-erp/pgdata"
export ERP_PGSOCKET="$HOME/.local/share/enterprise-erp/socket"
umask 077
mkdir -p "$ERP_PGSOCKET"
if [ ! -f "$ERP_PGDATA/PG_VERSION" ]; then
  "$ERP_PG_BIN/initdb" -D "$ERP_PGDATA" --username="$(id -un)" \
    --encoding=UTF8 --no-locale --auth-local=peer --auth-host=scram-sha-256
fi
if ! "$ERP_PG_BIN/pg_ctl" -D "$ERP_PGDATA" status >/dev/null 2>&1; then
  "$ERP_PG_BIN/pg_ctl" -D "$ERP_PGDATA" \
    -l "$HOME/.local/share/enterprise-erp/postgres.log" \
    -o "-h 127.0.0.1 -p $ERP_PGPORT -k $ERP_PGSOCKET" start
fi
"$ERP_PG_BIN/pg_isready" -h "$ERP_PGSOCKET" -p "$ERP_PGPORT" -U "$(id -un)"
# First initialization only; use existing databases if they are already present.
"$ERP_PG_BIN/createdb" -h "$ERP_PGSOCKET" -p "$ERP_PGPORT" -U "$(id -un)" erp_dev
"$ERP_PG_BIN/createdb" -h "$ERP_PGSOCKET" -p "$ERP_PGPORT" -U "$(id -un)" erp_test
```

This uses peer authentication on a user-owned Unix socket. It does not configure a TCP password. `initdb` cannot run as root. Keep socket/data directories private, never reuse another populated cluster's directory, and resolve missing binaries, libraries or permissions before proceeding.

For that socket cluster:

```bash
unset ERP_DATABASE_URL
export DATABASE_URL="postgresql+psycopg://$(id -un)@/erp_dev?host=$ERP_PGSOCKET&port=$ERP_PGPORT"
export ERP_TEST_DATABASE_URL="postgresql+psycopg://$(id -un)@/erp_test?host=$ERP_PGSOCKET&port=$ERP_PGPORT"
```

Alternatively, use your existing TCP server's values:

```bash
unset ERP_DATABASE_URL
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:PORT/erp_dev'
export ERP_TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:PORT/erp_test'
```

These are placeholders, not supplied credentials. URL-encode reserved characters. `ERP_DATABASE_URL` is also accepted and wins when both URL names exist in the same source; process environment values override `.env`. Create local configuration instead of transferring another machine's `.env`.

## 4. Migrate, seed and start development

Choose the HTTP port locally and set `ERP_BASE_URL` to the matching origin so QR links resolve correctly. The example uses the conventional development port. Production requires HTTPS and secure cookies; these settings are for loopback development only.

```bash
export ERP_ENVIRONMENT=development
export ERP_HTTP_PORT=8000
export ERP_BASE_URL="http://127.0.0.1:$ERP_HTTP_PORT"
export ERP_COOKIE_SECURE=false
python -m alembic upgrade head
# Supply ERP_DEMO_PASSWORD locally using README's hidden prompt before first seeding.
python -m erp.seed --demo
python -m erp.seed --demo
python -m alembic current
python -m alembic check
python -m uvicorn erp.main:app --host 127.0.0.1 --port "$ERP_HTTP_PORT"
```

Repeat seeding is a no-op. Use the fictitious email identifiers in README with the password assigned locally; no demo password is embedded here. The [credential review](CREDENTIAL_REVIEW.md) explains explicit development-only rotation and remaining historical exposure. Do not seed or rotate accounts in production.

The application needs read access to source/assets and database access. Test output and a user-owned database cluster need writable locations. To stop only a cluster you own, use `"$ERP_PG_BIN/pg_ctl" -D "$ERP_PGDATA" stop -m fast`. Never stop a shared server as part of these instructions.

## 5. Verify the setup

In another terminal, activate the environment and export the same connection variables and `PYTHONPATH`:

```bash
python -m pytest --cov=erp --cov-report=term-missing -q
python -m ruff check src tests scripts migrations
python -m ruff format --check src tests scripts migrations
python -m compileall -q src tests scripts migrations
python -m alembic check
python -c 'from erp.main import app; print(app.title); print(len(app.openapi()["paths"]))'
```

The test database is disposable: tests truncate application tables and include migration downgrade/upgrade. Its name must end in `_test` and differ from development, even if host spellings differ. Guards reject database/service overrides or ambiguous parameters and check `current_database()` before migrations. Do not use valuable data, bypass these guards, run parallel pytest workers against one test database or substitute SQLite for PostgreSQL transaction checks.

Check `/health` and `/ready` after startup. A repeat migration at the current head should make no schema changes. Restart only processes you own; database restart is a separate operational action, not implied by application restart checks.

## 6. Optional browser checks

Install `requirements/browser.txt` from the same configured source with the binary/hash flags above. Use installed Chrome without downloading browser binaries, installing system dependencies through Playwright or disabling its sandbox:

```bash
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL"
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL" --executable-path "$CHROME_BIN"
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL" --fail-on-external-request
```

These commands show default Chrome, an explicit executable, and strict external-request checking; choose the appropriate invocation. `ERP_DEMO_PASSWORD` must contain the locally assigned value. Non-local requests are blocked in every mode. Strict mode additionally fails on attempted external requests, including host-injected scripts. Reports contain origin summaries rather than query strings/tokens. Preserve that check and investigate an unexpected origin instead of suppressing it.

## Recorded verification and remaining limits

Historical Windows checks recorded 54 initial tests and then 70 portability checks, both with 97% application statement coverage. A fresh Windows environment installed 44 third-party packages from its cache with networking disabled, hashes enforced and binary packages required. This is Windows evidence, not proof of Linux package availability. The later credential correction recorded 76 passing tests and is detailed in [CREDENTIAL_REVIEW.md](CREDENTIAL_REVIEW.md).

Those checks covered real PostgreSQL concurrency/rollback, fresh and repeat migrations, seed behavior, source imports, application startup/restart, UI workflows and mobile layouts. Existing development business data was preserved. Strict browser checks encountered host-injected requests; successful workflows with those requests blocked do not establish a zero-attempt network trace. No Linux execution, specific package-index availability, workload benchmark or external upload-scanner acceptance is claimed. See [VERIFICATION.md](VERIFICATION.md) for the original record and [LIMITATIONS.md](LIMITATIONS.md) for application boundaries.

## Source packaging

Package reviewed source, migrations, tests, scripts, documentation, dependency files, the root license and required third-party assets/notices. Exclude `.env`, virtual environments, local runtimes, database data, caches, keys, logs, coverage and browser artifacts. Inspect tracked and untracked files; ignore rules do not remove already tracked material. Use a commit archive for a source-only handoff rather than copying a development directory. Git history requires separate credential review before public disclosure.

## Public documentation review

Before this edit, reported line 77 described placeholder substitution, non-root execution, environment portability and the boundary of Linux test evidence. It contained no credential values, real server endpoints, organization-specific configuration or proprietary instructions. The finding therefore appears to be a false positive for confidential material.

The guide does not need machine inventory, local audit database identifiers, personal checkout locations, selected troubleshooting ports, security-software identifiers or service-specific evaluation assumptions. Those details were replaced with generic instructions and explicit variables. Package integrity checks, PostgreSQL authentication, destructive-test isolation and verification caveats remain intact. The external scanner has not been rerun, and no acceptance result is asserted.
