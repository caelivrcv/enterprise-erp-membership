# Enterprise ERP & Membership Ecosystem

Release **0.1.0** is a Python 3.12 modular monolith built with FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, Pydantic and Jinja2. Its REST API and server-rendered web interface share the same application services. Bootstrap and Swagger UI assets are included locally.

## Implemented components

- **Platform:** authentication and expiring sessions, organizations, tenant memberships, fixed roles, permission-aware navigation, dashboards and transactional audit history.
- **HR and attendance:** departments, positions, shifts, employee records, clock operations, attendance review, worked/late/overtime calculations and shift-rule snapshots.
- **Memberships:** plans, applications, approval, activation, suspension, reactivation, status history, digital QR cards and live public validity checks.
- **Commerce:** products, warehouses, stock receipts and movements, multi-line orders, concurrent stock reservations, unpaid cancellation, idempotent simulated payments and fulfillment.
- **Accounting:** a chart of accounts, balanced immutable journals, reversals, cumulative ledger/trial balance and automatic sales-related postings.

The web interface includes searchable paginated lists, forms, record details, timelines and workflow actions. Monetary values are integer USD cents; inventory quantities are whole units. Database constraints, row locks and transaction boundaries enforce business invariants.

## Repository structure

```text
src/erp/          application modules, API/web adapters, templates and web assets
migrations/       versioned PostgreSQL schema and invariant triggers
tests/            domain, API, web, isolation, concurrency and migration tests
scripts/          browser smoke-check tooling
requirements/     pinned, hashed runtime and optional tooling dependencies
pyproject.toml    project metadata, dependencies and tool configuration
uv.lock           locked dependency resolution
alembic.ini       migration configuration
LICENSE           license for original project code
```

## Current scope and limitations

This is a local development foundation with fictitious data, not a complete ERP or a production-hardened deployment. Development-only fixture initialization remains explicit in the application code. Payments are simulations; no real payment processor or cloud service is integrated.

- Tenant isolation uses application scoping and composite database relationships. PostgreSQL row-level security and a separate restricted runtime role are not configured; privileged direct SQL is outside that isolation boundary.
- Roles are fixed. Custom permissions, MFA, account recovery, login rate limiting and a session administration interface are not implemented.
- HR does not include payroll, leave management, weekly calendars or attendance correction workflows. Membership renewals, paid activation and offline card verification are not implemented.
- Commerce has no automatic reservation expiry, tax calculation, shipping, inventory costing, returns or refunds. Orders cannot be edited after creation, and paid orders cannot be cancelled.
- Accounting provides a cumulative trial balance, without fiscal-period closing, statutory statements, multicurrency or configurable posting mappings. A database owner can alter or disable schema guards.
- Production operations require deployment-specific TLS, supervision, backup/restore and security work. Linux runtime operation, production load and a broad browser compatibility matrix remain unverified.

## License

Original project code is licensed under the [MIT License](LICENSE), copyright (c) 2026 caelivrcv.

Third-party assets retain their own licenses: Bootstrap uses MIT and Swagger UI uses Apache 2.0. Preserve their [license files and attribution notices](src/erp/static/vendor/README.md) when redistributing the source or assets.
