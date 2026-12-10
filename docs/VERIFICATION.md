# Verification record

This is the original release verification record. Later portability results are summarized in [the Linux guide](ALIGNERR_LINUX_READINESS.md); subsequent credential regression results are in [CREDENTIAL_REVIEW.md](CREDENTIAL_REVIEW.md).

Verified on **10 December 2026**, using Windows, Python **3.12.10**, PostgreSQL **17.2**, SQLAlchemy **2.0.59** and FastAPI **0.166.0**. Linux setup is documented, but no Linux execution environment was available during this build.

## Automated behavior checks

`pytest --cov=erp --cov-report=term-missing -q`: **54 tests passed**, with **97% application statement coverage**. This is statement coverage, not a claim of exhaustive state-space or branch coverage. Tests use the isolated `erp_test` database; the development database retains its seed data.

The suite exercises:

- Authentication, logout, inactive and expired sessions, organization membership, platform access and role assignment.
- Cross-tenant list/detail/command isolation across every implemented slice, composite foreign-key rejection and self-service permissions.
- Attendance calculations, grace periods, breaks, overtime, daylight-saving elapsed time, shift snapshots, supervisor review and invalid transitions.
- Membership registration, approval/activation, actual SVG QR generation, live verification, expiry, suspension and token rotation.
- Simultaneous competing reservations using two PostgreSQL connections: exactly one succeeds when their combined demand exceeds stock.
- Simultaneous same-key payments: exactly one payment/journal is committed, and both callers receive the same payment ID.
- Conflicting key reuse, receipt replays, declined payments, unpaid cancellation, confirmed stock consumption and financial balances.
- Rollback of payment/key state when posting fails, and rollback of stock/order/audit movements when confirmation cannot post.
- Balanced posting, reversal, repeated/invalid reversal, direct DML immutability, late-line insertion and deferred balance constraints.
- Web forms and full attendance, membership, order and journal workflows; CSRF, validation errors, role navigation and local static assets.
- Development-only seeding, repeat seed behavior and unsafe configuration rejection.

One upstream Starlette warning reports that the installed `httpx` TestClient compatibility path is deprecated in favor of `httpx2`. It does not fail tests; retain visibility of that warning while updating the development dependency stack.

## Migrations and static checks

- `alembic upgrade head` applied both revisions to a fresh development database.
- A test downgrades the disposable test database to base, upgrades it back to `0002`, and runs `alembic check`.
- `alembic check` against the development database reported **no new upgrade operations**.
- `ruff check src tests scripts migrations` passed.
- `ruff format --check src tests scripts migrations` passed.
- `python -m compileall -q src tests scripts` passed.
- Repeating `python -m erp.seed --demo` reported that the organization already exists and changed no records.

## Running application and browser checks

Local Uvicorn startup and PostgreSQL-backed readiness were verified on Windows. HTTP and database ports were configured locally. `/health` and `/ready` returned 200; this does not establish Linux runtime verification.

The browser smoke check passed against the configured local application in an isolated headless Chrome context. Its current invocation is `python scripts/ui_smoke.py --base-url "$ERP_BASE_URL" --channel chrome`, with the locally assigned demo password supplied through the environment. It verified login/organization selection, representative administrative screens, the order-line editor, a rendered membership QR image, local Swagger UI, mobile navigation and no page-level horizontal overflow on the checked routes. Desktop viewport: **1440×1000**; mobile viewport: **390×844**. No JavaScript page errors were recorded.

The generated screenshots under `test-results/ui/` were visually inspected, including desktop/mobile dashboards, the order form and the membership card. Wide tables scroll within their own containers. A mobile overflow from an absolutely positioned accessible label was found and corrected.

These checks verify the implemented initial release. They do not substitute for load tests, a cross-browser matrix, Linux CI, production security review or domain-specific financial/payroll certification.
