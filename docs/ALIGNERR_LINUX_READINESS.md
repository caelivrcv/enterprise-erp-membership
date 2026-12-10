# Alignerr Linux compatibility and repository readiness audit

Audit date: **10 December 2026**. Scope: the existing release 0.1.0 checkout; no ERP features, migration revisions or business-state rules were changed. No Docker, package-manager installation, public package download, NuGet, push, upload or ZIP creation was used for this audit.

Repository note: the Git findings below describe the checkout before its initial repository import. They are retained as historical audit evidence, not as a claim that Git metadata remains absent in a clone. The Linux environment blockers remain applicable.

## Assessment

**The source is prepared for a restricted Linux handoff, conditional on the supplied environment. Linux runtime readiness is not yet verified.** The original Windows claims were independently reproduced: 54 tests passed with 97% application statement coverage. After portability and destructive-test safety improvements, **70 tests passed with 97% application statement coverage** on real PostgreSQL.

A fresh Windows environment installed all 44 third-party packages needed for the combined runtime/test/quality/browser checks using only the existing uv cache, with networking disabled, hashes enforced and binary packages required. The project was then run directly from `src`, without installing the project or its build backend. This proves **Windows cache-based offline installation**, not installation from the unknown target mirror or availability of Linux wheels there.

The existing development data was preserved: before/after row counts and SHA-256 fingerprints matched for **24 non-session tables**, including the migration version table. Browser login/logout necessarily changes session rows, which were excluded. Existing application and PostgreSQL processes were not restarted; only a separate audit application was restarted.

## Environment compatibility matrix

| Requirement | Evidence / current status | Target Linux prerequisite |
| --- | --- | --- |
| Python 3.12 | Windows CPython 3.12.10 verified | Supplied 3.12 interpreter with usable venv/pip, or supplied uv/environment |
| Linux execution | No suitable local distribution; WSL lists only `docker-desktop` | Direct execution on the target remains required; Docker's internal distribution was not used |
| 4 cores / 16 GB / 200 GB | No target-sized performance/load benchmark | Resources do not establish throughput or concurrency guarantees |
| PostgreSQL | Local Windows PostgreSQL 17.2; actual locks, constraints and rollback tested | Supplied server/binaries, accessible credentials and separately named development/test databases |
| Manual PostgreSQL startup | Procedure below uses existing binaries and a user-owned cluster | Non-root user, writable directories, free unprivileged port/socket; no systemd requirement |
| Python package mirror | Target URL, credentials, package inventory, architecture and libc unknown | Every selected locked package must have a compatible, reachable wheel |
| Offline installation | Fresh Windows cache-only install passed | Linux mirror/wheelhouse installation remains unverified |
| Native extensions | Linux wheel tags are recorded in the lock metadata | Matching CPython 3.12/ABI, CPU architecture and libc; metadata is not a mirror availability test |
| Chrome | Installed Windows Chrome verified; no Chromium download | Existing Linux Chrome must launch headlessly with its OS libraries and normal sandbox support |
| Browser tooling | Optional Playwright 1.65.3 verified on Windows | Matching Playwright wheel must be supplied only if automation is needed |
| UI assets | Bootstrap 5.3.3 and Swagger UI 5.18.2 remain local | No CDN or font download needed for application UI/docs |
| Paths | Package-relative `pathlib` assets; static case-sensitive `erp` import-path audit passed | Run maintenance commands from the checkout root; writable output location for tests/screenshots |
| Ports | Existing app 8010 / PostgreSQL 55432; audit app used 8012 | Choose available ports and set the database URL and `ERP_BASE_URL` consistently |
| Git | `.git` is absent; `git status --short` fails | Tracked/untracked history cannot be certified until an actual repository is supplied/initialized by its owner |

## Issues discovered and changes made

| Finding | Minimum change |
| --- | --- |
| README required `sudo`, `apt` and `systemctl` | Replaced the Linux quickstart with supplied-package/source execution and linked this non-root procedure |
| All development tooling was bundled together | Added separate `test`, `quality` and `browser` extras; kept `dev` for compatibility |
| Public artifact URLs in `uv.lock` cannot establish mirror compatibility | Preserved locked versions; exported hashed, index-independent requirements for pip/mirrors/wheelhouses |
| Editable install may fetch unpinned build dependencies | Added a tested source-run procedure using `PYTHONPATH=src`; no Hatchling dependency for that path |
| Plain `DATABASE_URL` and common PostgreSQL URL schemes were unsupported | Added alias/normalization; environment-over-dotenv and ERP-name precedence are tested |
| Test guard compared literal host/port strings | Rejects equal development/test database names even through aliases; rejects database/service overrides and ambiguous host/port duplication; checks the actual connected database before migrations |
| Socket-only local servers need query-based socket/port parameters | Supported by the guard when unambiguous; URL validation is tested, actual Linux socket connectivity is not |
| Browser script defaulted to downloaded Chromium | Defaults to installed Chrome and supports an explicit executable path |
| Browser audit did not examine outgoing requests or switching/logout | Blocks all non-local requests, reports origins, and checks both organizations, logout and live QR verification |
| Ignore rules missed environment variants, keys, logs and tooling output | Expanded `.gitignore`; retained `.env.example`; no existing source/data was removed |
| No actual Git repository | Reported as a readiness limitation; no history or timestamps were fabricated |

Files changed: `pyproject.toml`, `uv.lock`, `src/erp/core/config.py`, `tests/conftest.py`, `.env.example`, `.gitignore`, `scripts/ui_smoke.py`, README and the small documentation cross-references. Added: `tests/db_safety.py`, `tests/test_portability.py`, `requirements/{runtime,test,quality,browser}.txt`, `requirements/README.md` and this report. No migration files or domain services were edited for this audit.

## Required and optional packages

The application directly requires FastAPI, Uvicorn, SQLAlchemy, Alembic, psycopg with its binary extra, Pydantic, pydantic-settings, Jinja2, python-multipart, Argon2, qrcode and tzdata. Transitive packages and exact hashes are in `uv.lock` and the exports.

| Dependency set | Contents | Export entries before platform markers |
| --- | --- | --- |
| `requirements/runtime.txt` | Application and migrations | 32 |
| `requirements/test.txt` | Runtime + pytest 9.2.0, pytest-cov 7.1.0, HTTPX 0.29.0, python-dotenv 1.2.4 | 42 |
| `requirements/quality.txt` | Runtime + Ruff 0.17.6 | 33 |
| `requirements/browser.txt` | Runtime + Playwright 1.65.3 | 33 |

These are combined sets; each includes runtime. Actual installed counts depend on markers. Pytest does not need Playwright or Chrome. Runtime needs neither pytest nor Ruff. `qrcode` produces SVG without Pillow or a system image library. `tzdata` supplies timezone data without requiring OS timezone-package installation.

Important native-wheel constraints:

- `psycopg-binary==3.3.10` supplies a platform-specific bundled libpq driver. Do not assume a Windows binary wheel works on Linux.
- `pydantic-core==2.50.5` needs a compatible wheel; building from source requires Rust, which this procedure does not install.
- `argon2-cffi-bindings==26.2.0`, `cffi==2.1.1`, `greenlet==3.5.6` and `MarkupSafe==3.0.4` have native components. The locked x86_64 glibc Argon2 wheel is tagged manylinux 2.26/2.28; the greenlet wheel is tagged 2.24/2.28. Target architecture/libc must be checked. Musllinux artifacts in metadata do not establish target compatibility.
- SQLAlchemy has both native and pure-Python wheel artifacts in the lock. Coverage, Ruff and Playwright also have platform-dependent artifacts, but are optional tooling.
- Normal project installation uses Hatchling/build isolation, which is not part of the runtime exports. The source-run path avoids that extra offline bootstrap requirement.

The pinned package versions were not upgraded during this audit. The broad version ranges in `pyproject.toml` are **not a tested downgrade matrix**. If the target mirror lacks a pinned package/wheel, stop and record the exact package/platform error. No older FastAPI, alternate driver or source-build workaround is certified here. In particular, the database dependency uses FastAPI's function-scoped dependency API, which a mirror's older FastAPI may lack.

## Restricted Linux initialization: exact steps

The following commands are the target procedure, **not a claim that they were executed on Linux**. Replace the checkout path and supplied mirror/connection values. Use a normal non-root account. Do not copy `.venv`, `.runtime` or the Windows cache into the VM.

### 1. Check supplied tools and create a local Python environment

```bash
cd /path/to/enterprise-erp-membership
python3.12 --version
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip --version
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
```

If venv/ensurepip/pip is absent, use the environment/installer supplied by the VM owner. There is no automatic apt/sudo/public-download fallback. `uv` is an alternative only if already supplied.

### 2. Install only from the supplied source

For an approved reachable package mirror:

```bash
: "${PACKAGE_MIRROR_URL:?Set the supplied package mirror URL}"
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL='' \
  python -m pip install --index-url "$PACKAGE_MIRROR_URL" \
  --only-binary=:all: --require-hashes -r requirements/test.txt -r requirements/quality.txt
```

For a supplied, platform-compatible wheelhouse with no package-index access:

```bash
: "${WHEELHOUSE:?Set the supplied Linux wheelhouse directory}"
python -m pip install --no-index --find-links "$WHEELHOUSE" \
  --only-binary=:all: --require-hashes -r requirements/test.txt -r requirements/quality.txt
```

Choose **one** installation source. For application-only use, substitute `requirements/runtime.txt`. Add `requirements/browser.txt` only for browser automation. Export files contain no direct URLs or index directives. The mirror must also serve its artifact URLs internally; metadata pointing at unreachable public artifacts is insufficient. Do not bypass hashes or add a public extra index. A repackaged wheel with a different hash needs explicit review/relocking, not an ignored hash mismatch.

An existing Linux uv cache can alternatively be used with `uv sync --frozen --offline --extra test --extra quality`; that path also needs cached build dependencies for editable installation. The wheelhouse/source-run procedure above avoids the build backend. No Linux cache or mirror was provided to this audit.

### 3. Use an existing server, or initialize a user-owned cluster

**Existing server:** obtain its actual host/socket, port, username and two separately named databases. A role need not be a system administrator, but must own or have the migration privileges for its application schema. If it cannot create databases, the VM owner must provide them. Do not reset the existing server or alter its authentication.

**Optional new local cluster:** only if the installed server binaries and a writable directory are available. `ERP_PG_BIN` is the directory containing `initdb`, `pg_ctl`, `psql`, `createdb` and `pg_isready` (for example `/usr/lib/postgresql/17/bin`, if that path actually exists):

```bash
: "${ERP_PG_BIN:?Set the existing PostgreSQL binary directory}"
test -x "$ERP_PG_BIN/initdb"
test -x "$ERP_PG_BIN/pg_ctl"
export ERP_PGDATA="$HOME/.local/share/enterprise-erp/pgdata"
export ERP_PGSOCKET="$HOME/.local/share/enterprise-erp/socket"
export ERP_PGPORT=55432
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
# First initialization only; if already present, use the existing databases.
"$ERP_PG_BIN/createdb" -h "$ERP_PGSOCKET" -p "$ERP_PGPORT" -U "$(id -un)" erp_dev
"$ERP_PG_BIN/createdb" -h "$ERP_PGSOCKET" -p "$ERP_PGPORT" -U "$(id -un)" erp_test
```

This uses peer authentication on a private Unix socket as the current OS/database user, with no password or sudo requirement. TCP password access is not configured by this procedure. `initdb` cannot run as root. If binaries, shared libraries, ownership, socket access or startup permissions are missing, those are environmental blockers; do not install system packages or reuse another populated cluster's data directory.

### 4. Configure connections and initialize the application

For the user-owned socket cluster above:

```bash
unset ERP_DATABASE_URL
export DATABASE_URL="postgresql+psycopg://$(id -un)@/erp_dev?host=$ERP_PGSOCKET&port=$ERP_PGPORT"
export ERP_TEST_DATABASE_URL="postgresql+psycopg://$(id -un)@/erp_test?host=$ERP_PGSOCKET&port=$ERP_PGPORT"
```

For a supplied TCP server, use its values instead:

```bash
unset ERP_DATABASE_URL
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:PORT/erp_dev'
export ERP_TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:PORT/erp_test'
```

URL-encode reserved characters in credentials/socket paths. `ERP_DATABASE_URL` remains supported; if both URL names exist in the same source, it takes precedence. Runtime environment values take precedence over `.env`. A `.env` file is optional for this source-run procedure; never transfer the local Windows `.env`.

```bash
export ERP_ENVIRONMENT=development
export ERP_HTTP_PORT=8000
export ERP_BASE_URL="http://127.0.0.1:$ERP_HTTP_PORT"
export ERP_COOKIE_SECURE=false
python -m alembic upgrade head
# Supply ERP_DEMO_PASSWORD locally as described in README before first seeding.
python -m erp.seed --demo
python -m erp.seed --demo
python -m alembic current
python -m alembic check
python -m uvicorn erp.main:app --host 127.0.0.1 --port "$ERP_HTTP_PORT"
```

The second seed call should report that demo data already exists and change no records. Use the fictitious account email addresses in README and the password assigned locally through ERP_DEMO_PASSWORD. No password is embedded in README. For another origin/port, update `ERP_BASE_URL` as well; it is embedded in QR verification links. The application itself requires only read access to its source/assets and a database connection. Tests, logs and screenshot output need a writable directory. These are local development commands, not a production credential/deployment policy.

### 5. Run PostgreSQL tests and repository checks

In a second terminal, activate the same environment, run from the checkout root and export the same URLs and `PYTHONPATH`:

```bash
python -m pytest --cov=erp --cov-report=term-missing -q
python -m ruff check src tests scripts migrations
python -m ruff format --check src tests scripts migrations
python -m compileall -q src tests scripts migrations
python -m alembic check
python -c 'from erp.main import app; print(app.title); print(len(app.openapi()["paths"]))'
```

The test database must end in `_test` and have a different **name**, even if servers or host spellings differ. It is disposable: the suite truncates application tables and includes migration downgrade/upgrade. Guards execute before migration/cleanup, including a live `current_database()` check. Do not point it at development data or run parallel pytest workers against the same test database. PostgreSQL is required; no SQLite substitution is used. The application and test URLs remain separate even though conftest redirects the test process's app connection internally.

After stopping/restarting the application, `alembic upgrade head` should be a no-op at `0002`; check `/health` and `/ready` again. Restarting a **shared PostgreSQL server** was not part of this audit. If operating your own cluster only, stop it when finished with `"$ERP_PG_BIN/pg_ctl" -D "$ERP_PGDATA" stop -m fast` and start it with the same command/options from step 3; never stop a supplied shared instance.

### 6. Verify with installed Chrome

If the optional browser package is available, install `requirements/browser.txt` from the same approved source using the flags in step 2. Then:

```bash
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL"
# For a nonstandard, supplied Chrome location:
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL" --executable-path "$CHROME_BIN"
# Strict external-request audit, where the host does not inject additional requests:
python scripts/ui_smoke.py --base-url "$ERP_BASE_URL" --fail-on-external-request
```

The default channel is installed Chrome. Do not run `playwright install`, `playwright install-deps`, `apt` or `sudo`. No browser sandbox-disabling flag was added. Missing Playwright wheels, missing Chrome or missing Chrome OS libraries are blockers for **browser automation**, not reasons to alter business behavior or substitute a downloaded browser.

All non-local requests are blocked. `network-audit.json` reports attempted origins without query strings/tokens. In this Windows host, the strict check failed because Chrome attempted 26 requests to `http://gc.kis.v2.scr.kaspersky-labs.com`; the application source and raw HTTP HTML response contained no such reference. The complete UI flow passed with those requests blocked. Host security settings were not changed. Consequently, this audit certifies the checked workflows with external requests blocked, not an entirely clean host/browser network trace.

## Checks actually executed

The following were executed on Windows, from `D:\Projects\enterprise-erp-membership`. Database URLs below were supplied through environment variables; credentials are not repeated here.

```powershell
.venv\Scripts\pytest.exe --cov=erp --cov-report=term-missing -q
$env:UV_CACHE_DIR = Join-Path (Get-Location) '.cache\uv'
uv lock --offline
uv lock --check --offline
# Each requirements file was exported with --locked --offline --no-emit-project,
# --no-header --no-annotate --no-dev and its optional --extra value (see requirements/README.md).
uv venv --offline --python .venv\Scripts\python.exe .runtime\audit-venv
uv pip install --offline --python .runtime\audit-venv\Scripts\python.exe `
  --only-binary=:all: --require-hashes `
  -r requirements/test.txt -r requirements/quality.txt -r requirements/browser.txt
uv pip check --python .runtime\audit-venv\Scripts\python.exe
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
# ERP_DATABASE_URL / ERP_TEST_DATABASE_URL selected only the new audit databases.
.runtime\audit-venv\Scripts\python.exe -m alembic upgrade head
.runtime\audit-venv\Scripts\python.exe -m erp.seed --demo
.runtime\audit-venv\Scripts\python.exe -m erp.seed --demo
.runtime\audit-venv\Scripts\python.exe -m alembic check
.runtime\audit-venv\Scripts\python.exe -m pytest --cov=erp --cov-report=term-missing -q
.runtime\audit-venv\Scripts\python.exe -m uvicorn erp.main:app --host 127.0.0.1 --port 8012
.runtime\audit-venv\Scripts\python.exe scripts/ui_smoke.py --base-url http://127.0.0.1:8012 --output test-results/readiness-fresh-ui
.venv\Scripts\ruff.exe check src tests scripts migrations
.venv\Scripts\ruff.exe format --check src tests scripts migrations
.venv\Scripts\python.exe -m compileall -q src tests scripts migrations
```

The new databases were `erp_readiness_20261210_dev` and `erp_readiness_20261210_test`, created empty without resetting any existing database. Both migration revisions ran. Repeat seeding was a no-op. The test suite's migration round-trip used only the audit test database. Schema checks reported no new upgrade operations. Source import produced 38 OpenAPI paths. A plain `DATABASE_URL` startup was checked against actual API organization IDs to prove it selected the fresh audit database rather than the Windows `.env` database. After an audit-app restart, migration remained `0002 (head)` and `/health`, `/ready`, `/docs` and `/openapi.json` returned 200.

All ten requested workflow areas are exercised by the passing PostgreSQL/API/web suite: authentication/switching, tenant read/write isolation, permissions, clock commands, attendance review/calculations, membership lifecycle/revocation, competing reservations, idempotent payments, order/financial posting, and balanced immutable journals/reversals. The browser additionally checked switching between both organizations, logout, dashboard and domain screens, local OpenAPI UI, rendered QR/live verification, line editing and 1440×1000 / 390×844 layouts.

One upstream Starlette warning remains: the installed HTTPX TestClient compatibility path is deprecated in favor of `httpx2`. It is visible and non-failing; no unverified dependency replacement was made. Coverage is statement coverage, not exhaustive branch/state-space testing or a load test.

## Repository cleanup and packaging checklist

This is a filesystem checkout without Git metadata. `git status --short` returned “not a git repository”; tracked/untracked lists, historical secret exposure and published commit contents therefore cannot be verified. No Git history was created.

Initial local artifact inventory, before the temporary audit environment: `.runtime` **877.73 MiB**, `.venv` **199.37 MiB**, `.cache` **194.69 MiB**, screenshots **0.82 MiB**. `.runtime` includes portable Windows PostgreSQL and a live local cluster; these are not Linux deliverables. The temporary audit app was stopped and its approximately 200 MiB virtual environment was removed after verification; the checked target path was confined to `.runtime/audit-venv`. Audit screenshots/reports and the separately named audit databases were retained locally for inspection. They are ignored, not legitimate source dependencies.

- [ ] Include only `src/erp`, migrations, tests, scripts, docs, requirements exports, `pyproject.toml`, `uv.lock`, `alembic.ini`, README, `.gitignore` and `.env.example`, excluding nested bytecode/caches.
- [ ] Exclude `.env` and `.env.*` except `.env.example`; create target configuration locally.
- [ ] Exclude `.venv`, `.runtime`, `.cache`, test/browser output, logs, coverage, bytecode, private keys and wheelhouse caches unless an explicitly approved offline dependency handoff is separately arranged.
- [ ] Do not treat `.gitignore` as protection for an ordinary directory copy; use the allowlist and inspect the selected files.
- [ ] If Git is later supplied, inspect `git status --short --untracked-files=all`, `git ls-files`, and `git ls-files -ci --exclude-standard` to find already-tracked ignored artifacts before committing.
- [ ] Recreate Linux Python environments and PostgreSQL data; do not transfer Windows binaries, virtual environments or a PostgreSQL data directory.
- [ ] Keep vendored Bootstrap/Swagger files and their licenses.
- [ ] Verify the supplied mirror's package files/platform tags/hashes on the actual VM before claiming offline reproducibility there.

No private-key candidate files or common AWS/GitHub/private-key secret patterns were found outside excluded local runtime/tooling directories. This was a bounded filesystem scan, not a historical secret audit. `.env` contains local development database credentials; it was not copied into source documentation or deleted. Documented demo credentials and test passwords are intentional fictitious fixtures, not production defaults. Local runtime/data artifacts were preserved because the existing environment uses them; no populated development database was reset.

## Remaining blockers and unverified work

1. **Target mirror/wheelhouse:** no URL, credentials, inventory or Linux wheels were provided. Actual Linux installation and hash-compatible artifact availability remain unverified; no public-index fallback was used.
2. **Linux host:** no permitted local Linux environment was available. Architecture, libc, venv availability, peer/socket authentication and actual non-root Linux PostgreSQL startup still need direct verification.
3. **Linux Chrome:** installed-Chrome automation and its system-library/sandbox compatibility must be run on the target. Windows host-injected external requests prevent a strict zero-attempt browser trace here.
4. **PostgreSQL restart:** application restart/reconnection was verified; a shared server/database restart was not performed. Migration history and development business data were preserved.
5. **Git provenance:** the folder is not a Git repository. Source selection is ready to review, but tracked/untracked/history cleanliness cannot be certified.
6. **Resource/performance:** no 4-core VM benchmark, long-running load test or production deployment/security certification is claimed.

The next acceptance step is to execute the target procedure with supplied packages and PostgreSQL, retain the resulting installation/test/browser output, and update this matrix with direct Linux evidence. Existing ERP limitations remain in [LIMITATIONS.md](LIMITATIONS.md); future business scope remains in [ROADMAP.md](ROADMAP.md).
