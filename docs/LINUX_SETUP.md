# Linux development setup

This guide covers Python 3.12 installation, PostgreSQL configuration, migrations, development seeding, application startup and tests. Example paths, database names and URLs are placeholders to configure locally.

The application has been tested on Windows; Linux runtime execution remains unverified. Check package availability, native-library compatibility and browser operation on your Linux machine before relying on this setup.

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

With an already populated Linux uv cache, `uv sync --frozen --offline --extra test --extra quality` is another option. That editable-install route also needs cached build dependencies. A populated Windows cache does not establish Linux package availability.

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
read -r -s -p "Choose a local demo password: " ERP_DEMO_PASSWORD
printf '\n'
export ERP_DEMO_PASSWORD
python -m erp.seed --demo
# Repeating the seed does not change an existing demo organization.
python -m erp.seed --demo
python -m alembic current
python -m alembic check
python -m uvicorn erp.main:app --host 127.0.0.1 --port "$ERP_HTTP_PORT"
```

Choose 12–200 characters without surrounding whitespace and retain the password in your local password manager. Use the fictitious email identifiers under [Demo accounts](../README.md#demo-accounts) with this locally assigned value. To deliberately rotate the nine existing demo accounts and revoke their sessions, supply a new local value and run `python -m erp.seed --demo --reset-demo-passwords`. Repeat seeding without that flag is a no-op. Both operations require development mode; never seed or rotate accounts in production. Unset `ERP_DEMO_PASSWORD` when finished with seed, browser and API tools.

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

## Source distribution

Create source archives from a reviewed commit rather than copying the development directory:

```bash
git archive --format=zip --output=../enterprise-erp-membership-source.zip main
```

An archive includes tracked files, so review them first. Keep local `.env` files, passwords, virtual environments, runtime binaries, database data, caches, private keys, logs and test/browser output out of Git. Recreate Linux environments and database clusters locally. Preserve the [root MIT license](../LICENSE) and [third-party licenses and notices](../src/erp/static/vendor/README.md). A source archive excludes Git history; it does not erase earlier disclosures from the repository. See [the credential warning](../README.md#demo-accounts) before using an older checkout.
