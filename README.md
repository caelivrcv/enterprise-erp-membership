# Enterprise ERP & Membership Ecosystem

A runnable Python 3.12 modular monolith with FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, Pydantic, Jinja2, Bootstrap 5 and vanilla JavaScript. The API and administrative UI call the same application services. No Docker, cloud service, real payment processor or AI component is required.

This is release **0.1.0**, a foundation for a long-term product. It implements five connected slices; the wider ERP vision is tracked in [the roadmap](docs/ROADMAP.md), not presented as completed functionality.

Repository handoffs contain source and verified assets only. Local virtual environments, PostgreSQL binaries, databases and `.env` files are excluded. Machine-specific runtime notes below refer to the original development workspace.

## Implemented workflows

| Area | Working behavior |
| --- | --- |
| Platform | Login/logout, expiring server-side sessions, organization selection and creation, organization users and role assignment, permission-aware navigation, tenant-scoped dashboard, transactional audit history |
| HR and attendance | Departments, positions, shifts, employee registration, own attendance self-service, supervisor clock operations, worked/late/overtime calculations, review decisions and shift-rule snapshots |
| Memberships | Plans, member registration, approval, activation, suspension, reactivation, append-only status history, digital QR cards, live public verification and card revocation |
| Commercial | Products, warehouses, stock receipts and movements, multi-line sales orders, concurrent stock reservations, cancellation of unpaid orders, idempotent simulated payments and fulfillment confirmation |
| Finance | Chart of accounts, balanced posted journals, database-enforced immutability, reversals, cumulative general ledger/trial balance, payment-to-deposit and confirmation-to-revenue postings |

Forms, searchable paginated tables, details, timelines and workflow actions are available in the web UI. API schemas and commands are documented at `/docs`. Monetary values are **integer USD cents** and stock quantities are whole units.

## Linux setup without Docker

Use the supplied Python 3.12, an existing PostgreSQL server and the approved package mirror or a supplied Linux wheelhouse. No `sudo`, package-manager installation, systemd, Docker or public internet access is required by the procedure. PostgreSQL 17 is the tested database major version on Windows; direct Linux and mirror verification remain pending.

Before first seeding, supply `ERP_DEMO_PASSWORD` using the hidden prompt under [Demo accounts](#demo-accounts).

Read [the restricted Linux readiness audit](docs/ALIGNERR_LINUX_READINESS.md) for the compatibility matrix, non-root PostgreSQL initialization, blockers and complete commands. Run commands from the checkout root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
# PACKAGE_MIRROR_URL must identify your supplied, reachable package mirror.
: "${PACKAGE_MIRROR_URL:?Set the approved package mirror URL}"
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL='' \
  python -m pip install --index-url "$PACKAGE_MIRROR_URL" \
  --only-binary=:all: --require-hashes -r requirements/runtime.txt
# Set URLs for existing, separately named databases using your supplied credentials.
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/erp_dev'
export ERP_TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/erp_test'
export ERP_ENVIRONMENT=development
export ERP_BASE_URL=http://127.0.0.1:8000
python -m alembic upgrade head
python -m erp.seed --demo
python -m uvicorn erp.main:app --host 127.0.0.1 --port 8000
```

The requirements exports contain exact versions and hashes from `uv.lock`, with no public-index URLs. `test`, `quality` and `browser` dependency sets are separate; Playwright is not required to run pytest. Source execution through `PYTHONPATH` avoids an editable build or build-backend download. For a fully local wheelhouse, use `--no-index --find-links "$WHEELHOUSE"` instead of `--index-url`.

`ERP_DATABASE_URL` and plain `DATABASE_URL` are supported; the ERP name wins if both are set in the same source. Unqualified `postgres://` and `postgresql://` schemes normalize to psycopg. Environment variables override `.env`; URLs may also use a PostgreSQL Unix-socket directory. Passwords containing URL-reserved characters must be URL encoded. If changing the HTTP port, set `ERP_BASE_URL` to the same public origin so QR links resolve correctly. No application tables are created automatically on startup.

Editable installation requires the build dependencies to be supplied first:

```bash
python -m pip install -e '.[test,quality]'
```

Offline setup needs cached packages for the target platform. The lockfile does not contain those packages. Recreate the Python environment on Linux instead of copying a Windows environment. The complete offline commands remain in the Linux readiness guide.

## Windows setup

With Python 3.12 and a local PostgreSQL installation:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
# Use psql to create the erp role, erp_dev and erp_test, or configure supplied databases.
alembic upgrade head
erp-seed --demo
uvicorn erp.main:app --host 127.0.0.1 --port 8000
```

This workspace also has an ignored, portable development PostgreSQL installation under `.runtime/pgsql`, data under `.runtime/pgdata`, and `.env` configured for **port 55432**. Start it after a reboot with:

```powershell
& .\.runtime\pgsql\bin\pg_ctl.exe -D .runtime\pgdata -l .runtime\postgres.log -o '-p 55432 -h 127.0.0.1' start
# Run the app in a second terminal. Port 8000 was occupied during initial setup.
$env:ERP_BASE_URL = 'http://127.0.0.1:8010'
.\.venv\Scripts\python.exe -m uvicorn erp.main:app --host 127.0.0.1 --port 8010
# Stop the database when finished:
& .\.runtime\pgsql\bin\pg_ctl.exe -D .runtime\pgdata stop
```

The portable cluster was initialized with trust authentication and binds only to 127.0.0.1. It is disposable local development infrastructure; use password authentication for a normally installed server. Runtime binaries and databases are excluded from source control and are not required on Linux.

## Demo accounts

Run `erp-seed --demo` explicitly. It is allowed only when `ERP_ENVIRONMENT=development`, runs in one transaction and leaves an existing demo organization untouched on repeat. There are no automatic default accounts, startup seed hooks or production default database credentials.

Assign the initial demo password locally through `ERP_DEMO_PASSWORD` before the first seed. There is no built-in password, and the seeder never prints it. Choose 12–200 characters without surrounding whitespace and retain the value in your local password manager. The listed email addresses are fictitious account identifiers, not credentials by themselves.

Bash, using a hidden prompt rather than a shell-history literal:

```bash
read -r -s -p "Choose a local demo password: " ERP_DEMO_PASSWORD
printf '\n'
export ERP_DEMO_PASSWORD
python -m erp.seed --demo
```

PowerShell:

```powershell
$demoPassword = Read-Host 'Choose a local demo password' -AsSecureString
$env:ERP_DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', $demoPassword).Password
python -m erp.seed --demo
```

An existing demo is unchanged by a repeat seed. To replace a previously assigned password, explicitly run `python -m erp.seed --demo --reset-demo-passwords` with the new local value. This development-only command updates only the nine demo accounts and revokes their sessions; it does not reset business data. Existing databases are not silently rotated by this code change. Unset the environment value when you finish using seed/browser/API tools. See [the credential review](docs/CREDENTIAL_REVIEW.md).

The demo identities are:

| Email | Role |
| --- | --- |
| `platform@demo.example` | Platform administrator; explicit administrator membership in both demo organizations |
| `admin@demo.example` | Harbor organization administrator |
| `hr@demo.example` | HR manager |
| `supervisor@demo.example` | Attendance supervisor |
| `accountant@demo.example` | Accountant |
| `warehouse@demo.example` | Warehouse manager |
| `membership@demo.example` | Membership manager |
| `employee@demo.example` | Employee with attendance self-service |
| `member@demo.example` | Member/customer with a digital membership card |

The seed creates **Harbor Cooperative** and **Sierra Community**, independent records in each, employees, shifts, reviewed and pending attendance, active and pending members, products, inventory, and orders at draft/reserved/paid/confirmed stages. All identities and transactions are fictitious.

## Try the workflows

1. Sign in as `admin@demo.example`, select Harbor Cooperative and inspect the dashboard queues.
2. Open **Attendance**, clock in an employee, open the record, clock out and review it. The employee account can also clock itself in/out in **My workspace**; it cannot access administrative records or approve attendance.
3. Open **Members**, register a member, approve the application, activate the membership and open the digital card. Scan its QR code. Suspension immediately invalidates that code; reactivation generates a new one.
4. Open **Sales orders**, create an order with stocked products, reserve stock, simulate a successful payment and confirm the order. Inspect warehouse stock, journal entries and the general ledger. A declined payment leaves the order reserved; an unpaid cancellation releases stock.
5. Open **Journal entries**, post balanced debit/credit lines, then reverse the entry. Both the original and the reversal remain visible and immutable.
6. Sign in as `platform@demo.example` and switch organizations to inspect isolation. The platform flag does not bypass organization membership.

## Tests and checks

The suite uses **real PostgreSQL**, including multiple simultaneous connections. It does not substitute SQLite for row-locking tests.

```bash
pytest --cov=erp --cov-report=term-missing
ruff check src tests scripts migrations
ruff format --check src tests scripts migrations
alembic check
```

`ERP_TEST_DATABASE_URL` must point to a different database whose name ends in `_test`. The test harness migrates that database and truncates its application tables before each test. It refuses a URL matching the development database or lacking the suffix. **All contents of the selected test database are disposable.** Development seed data is never used by pytest.

The guard also rejects identical database names through different host spellings/ports, rejects URL query parameters that override the server/database identity, and checks `current_database()` before migrations. Supply both the development URL and test URL. Do not use pytest against a populated development database.

Coverage includes authentication, expired/inactive sessions, role enforcement, cross-tenant reads and writes, attendance and daylight-saving arithmetic, card activation and revocation, simultaneous stock reservations and payments, idempotency conflicts, posting/reversal invariants, database triggers, transaction rollback, malformed state transitions, CSRF, and API/web workflows.

Optional browser smoke check (a seeded development server must already be running, and `ERP_DEMO_PASSWORD` must be set to its locally assigned password):

```bash
python scripts/ui_smoke.py --base-url http://127.0.0.1:8000
# Defaults to installed Chrome. For a nonstandard location:
python scripts/ui_smoke.py --base-url http://127.0.0.1:8000 --executable-path "$CHROME_BIN"
```

Install the optional `browser` requirements only when browser automation is needed. No Chromium or OS-package download is required. The smoke check verifies desktop/mobile layouts, organization switching, logout, local Swagger UI, the line editor and live QR verification, and saves artifacts under ignored `test-results/ui/`. It blocks all non-local browser requests and reports attempted external origins; add `--fail-on-external-request` for strict auditing. This host's Chrome attempted antivirus-injected Kaspersky requests even though the application source and raw HTML contain none; the blocked-network workflows still passed. It does not change business records. See [verification notes](docs/VERIFICATION.md) and [the readiness audit](docs/ALIGNERR_LINUX_READINESS.md).

## Routes and API use

| Route | Purpose |
| --- | --- |
| `/login`, `/organizations` | Sign in and select a workspace |
| `/app` | Tenant dashboard |
| `/app/employees`, `/app/attendance` | People and attendance operations |
| `/app/plans`, `/app/members` | Membership operations |
| `/app/products`, `/app/stock`, `/app/orders` | Commercial operations |
| `/app/accounts`, `/app/journals`, `/app/ledger` | Financial foundation |
| `/app/users`, `/app/audit` | Access management and audit |
| `/self` | Separate employee/member self-service |
| `/docs`, `/openapi.json` | Offline OpenAPI UI and schema |
| `/health`, `/ready` | Process health and database readiness |
| `/verify/{opaque_token}` | Public live card verification |

Use `POST /api/v1/auth/login` with an email/password JSON body to obtain an opaque bearer token. Pass `Authorization: Bearer <token>` to subsequent requests. `GET /api/v1/auth/me` lists accessible organizations. Tenant routes use `/api/v1/orgs/{organization_id}/…`; IDs from another organization yield 404, while inaccessible organizations yield 403.

```bash
export ERP_DEMO_EMAIL='admin@demo.example'
# ERP_DEMO_PASSWORD must contain the password you assigned locally.
python -c 'import json,os,sys; json.dump({"email":os.environ["ERP_DEMO_EMAIL"],"password":os.environ["ERP_DEMO_PASSWORD"]},sys.stdout)' | \
  curl --fail --silent --show-error "$ERP_BASE_URL/api/v1/auth/login" \
  -H 'Content-Type: application/json' --data-binary @-
# Copy access_token and an organization ID returned by /api/v1/auth/me.
curl http://127.0.0.1:8000/api/v1/orgs/ORG_ID/products \
  -H "Authorization: Bearer $TOKEN"
```

List endpoints support `page`, `page_size` (1–100), literal substring `q`, allowlisted `sort`, `direction=asc|desc`, and `status` where applicable. Responses contain `items`, `total`, `page` and `page_size`. Details include `related` lines/history where relevant. Error responses use `{"error":{"code":"…","message":"…","fields":[],"request_id":"…"}}`.

Stock receipts, reservations and payments require an `Idempotency-Key` header (1–100 characters). Reusing a key within the same organization and command scope returns the same logical resource without applying effects again. Different input with the same key returns 409. Receipt/reservation retries return the resource's **current state**; payment results are immutable. Failed commands roll back their keys, allowing a corrected retry.

All timestamps include offsets. Self-service clock commands always use the server clock; supervisors may submit explicit historical timestamps through the API. Web forms use CSRF-protected server sessions. Bearer tokens are intended for API clients and future Flutter applications; they are never stored in browser local storage.

## Repository map

```text
src/erp/
  core/          configuration, errors, transaction/session plumbing
  platform/      identity, organization access, roles, audit, dashboard
  hr/            employee/shift models, attendance arithmetic and services
  memberships/   application lifecycle, history, live card validation
  commerce/      orders, inventory, idempotency and simulated payments
  accounting/    balanced journals, reversals and ledger
  http/          API adapters, web adapters, presentation, workflow dispatch
  templates/     escaped server-rendered pages
  static/        application CSS/JS and locally vendored assets
  catalog.py     explicit resource/read/form metadata
  schemas.py     validated command contracts
migrations/      versioned PostgreSQL schema and invariant triggers
tests/           domain, API, integration, concurrency and web tests
scripts/         optional browser smoke check
docs/            architecture, roadmap, limitations, verification
```

Read [architecture and invariants](docs/ARCHITECTURE.md), [known limitations](docs/LIMITATIONS.md) and [future boundaries](docs/ROADMAP.md) before extending the system. This local foundation is not a claim of production hardening, advanced payroll, full accounting, subscriptions or a complete storefront.

## License

Original project code is licensed under the [MIT License](LICENSE).
Third-party assets retain their included licenses and notices.
