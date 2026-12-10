# Architecture and implementation decisions

## Modular monolith

One deployable FastAPI process and one PostgreSQL database keep development and transaction reasoning straightforward. Five domain packages have explicit application services; the HTTP adapters call them, and Jinja templates only format already-authorized view data. Monetary arithmetic uses integer cents; quantities are integral units. There is no network call inside a business transaction.

```mermaid
flowchart LR
    Browser[Administrative and self-service web] --> Web[Jinja web adapters]
    Flutter[Future Flutter client] --> API[REST API v1]
    Web --> Services[Platform / HR / Membership / Commerce / Accounting services]
    API --> Services
    Services --> Rules[Pure attendance and journal rules]
    Services --> DB[(PostgreSQL)]
    DB --> Guards[Composite tenant keys / constraints / row locks / journal triggers]
```

The first implementation uses synchronous SQLAlchemy sessions with psycopg. FastAPI executes synchronous endpoints in its worker pool. This is simpler to audit than mixing async database and blocking template code. ORM persistence and application services are separate from controllers, while attendance arithmetic and journal validation have no FastAPI or SQLAlchemy dependency. A repository abstraction is deliberately deferred until it would replace a real dependency rather than add ceremonial indirection.

The domain packages are `platform`, `hr`, `memberships`, `commerce` and `accounting`. Payments are currently a subdomain inside commerce because they only settle basic sales orders. Extracting subscriptions later must preserve the payment ledger and idempotency contract. Shared resource metadata in `catalog.py` supports allowlisted reads and form construction; it does not implement state transitions. Validated contracts in `schemas.py` are shared by both adapters.

## Tenant and authorization boundary

- Users are global identities. Organization memberships supply a separate role per organization. A tenant administrator can attach an existing identity but cannot reset its password or overwrite its profile.
- The API organization ID and the web session's selected organization are checked against live organization membership on every request. A platform administrator has no implicit data-access bypass.
- Application services receive an immutable `Actor(user_id, org_id, role)`. They enforce command permissions; the API checks read permissions independently. Navigation is an affordance, never the authorization boundary.
- `scoped()` fetches by both ID and organization. Explicit foreign references are resolved in that tenant. Tenant-owned relationships use composite foreign keys `(org_id, foreign_id)` against unique `(org_id, id)` pairs. Employee/member account links require membership in the same organization.
- The self-service API and web pages return only records whose `user_id` matches the actor, with independent checks for clock-out and card access.
- This is application scoping plus database relationship enforcement, **not PostgreSQL row-level security**. Direct privileged SQL is outside this boundary. Adding RLS requires a dedicated runtime role, transaction-local tenant context and special handling for login, platform administration and public card verification; those changes need separate tests.

The fixed role permission sets are intentionally coarse for this first release. Custom roles, field-level permissions, branch scoping and delegated approvals remain future work.

## Transaction and audit boundary

Every request uses `Session.begin()` through a FastAPI dependency with function scope. The dependency commits **before the response is sent**. Any domain, validation, constraint or commit error rolls back the transaction. All related inventory, payment, journal and audit writes participate in that same transaction. Services flush to obtain IDs and detect constraints, but never commit.

Web forms use nested transactions/savepoints when catching a validation or integrity error so the page can be rendered with usable values and the outer session remains healthy. Deferred journal-balance triggers run at commit and are also protected by application validation. Operational audit events are append-only by database trigger. Rejected commands do not generate success events; transport/request logging is a separate concern.

No in-memory queue or external publisher is treated as reliable delivery. Before integrating email, external payment processors or financial exports, introduce a transactional outbox and idempotent consumers. Do not make slow external calls under stock or order locks.

## Authentication and browser behavior

Passwords use Argon2id. Sessions are random opaque tokens; only SHA-256 digests are stored in `login_sessions`. They expire server-side, can be revoked by logout and recheck user activity and organization roles on every request. API clients use the same sessions as bearer tokens. The browser uses an HttpOnly SameSite cookie plus a session-bound CSRF value for all mutations. Login has its own double-submit CSRF challenge.

No passwords, session tokens, card tokens or hashes are included in generic resource serialization. The public verification response discloses validity and expiry, not member identity. Templates autoescape content. CSP, no-store responses, no-referrer, nosniff and frame restrictions apply to application pages. Bootstrap and Swagger UI assets are vendored so normal use and documentation work without external services. A database URL (`ERP_DATABASE_URL` or `DATABASE_URL`) is required; production configuration also requires HTTPS and secure cookies.

Rate limiting, MFA, password reset, invitation acceptance, session administration and deployment hardening remain explicit limitations. Demo seeding requires both an explicit command flag and the development environment.

## Attendance

At clock-in, the service locks the employee, checks for an existing open session and snapshots the scheduled start, scheduled duration, break duration and grace period. A partial unique index independently prevents two open sessions for one tenant employee. The nearest scheduled start on the current, previous or next local day supports basic overnight shifts. There is no weekly calendar or absence inference.

The organization timezone is an IANA name. Instants are stored as PostgreSQL `timestamptz`; arithmetic converts to UTC, including across daylight-saving transitions. Forms display local time with a zone label. A clock-out cannot precede clock-in or exceed 24 elapsed hours.

`worked = max(0, elapsed whole minutes - fixed break minutes)`; lateness is the whole-minute delay against the scheduled start, reported in full when it exceeds grace; overtime is worked minutes beyond scheduled paid minutes. A short session still deducts the configured break, clamped at zero. This is an explicit first-release policy, not labor-law payroll logic. Shift changes do not rewrite past results. Status moves `open → pending → approved|rejected`; a supervisor cannot review their own attendance. Reopening/corrections are deferred.

## Membership credentials

Memberships move `pending → approved → active → suspended → active`. Initial activation snapshots expiry from the current plan term and generates a cryptographically random verification token. Suspension immediately invalidates verification. Reactivation is allowed only before expiry and rotates the token, permanently invalidating the previous code. Renewal is intentionally not represented by reactivation.

The token is stored alongside a lookup digest so authorized users can reopen their QR card. It grants **public validity lookup only**, not identity authentication or access. It is absent from generic API responses and appears only in the authorized card response/QR. Verification always checks live status and expiry; offline verification is not supported. Status history and audit events commit with each transition.

Plan prices are descriptive in this release. Membership activation is not connected to a membership charge, benefit ledger or subscription. Do not infer payment eligibility from a plan's price.

## Inventory, idempotency and sales

An order captures catalog prices and line quantities; it cannot be repriced or edited after creation. Multi-line reservations lock the order and stock rows in stable product-ID order. Availability is checked for **all** lines before any reservation is applied. `on_hand >= reserved >= 0` is also a database check. Orders move `draft → reserved → paid → confirmed`; unpaid draft/reserved orders may be cancelled. Reservation quantities are tracked by order lines, aggregate stock counters and append-only stock movements.

Command keys are unique within `(org_id, scope, key)`. A transaction-scoped PostgreSQL advisory lock serializes competing uses of the same key; a canonical payload fingerprint detects conflicting reuse. The stored result and audit events commit with the business effects. Stock row locks independently prevent different keys/orders from overselling. Reservation and receipt retries return the same resource's current state; immutable payment retries return the original result. Failed operations do not consume keys.

Successful full simulated payments post debit cash `1000`, credit customer deposits `2100`, then mark the order paid. Declines are recorded but do not post or change the reserved state. Confirmation consumes on-hand and reserved quantities, then debits deposits `2100` and credits sales revenue `4000`. Any missing posting configuration rolls back all effects. There are no real charges, card numbers or provider credentials. Only USD is supported.

Reservations do not expire automatically. Unpaid cancellation releases them. Paid cancellation, refund simulation, partial payments, stock costing and tax posting are not implemented; do not use accounting reversal alone as a sales return. Stock receipts represent local opening/basic receipt quantities, not purchasing or supplier accounting.

## Financial posting

Each posted journal has at least two positive one-sided lines and equal debit/credit totals. The application validates this, and deferred PostgreSQL constraint triggers validate it again at transaction commit, including direct SQL inserts. There is no externally visible draft journal state.

Database triggers prohibit updates/deletes to journals and lines. A journal records its insertion transaction ID; new lines may be appended only within that creating transaction. Later corrections create a new reversing journal with swapped sides. A unique tenant/reversal reference prevents repeated reversal; reversing a reversal is rejected. These guards protect normal DML, not a database owner who can alter the schema.

The cumulative ledger includes original entries and reversals. It is a basic trial balance, not fiscal-period accounting or statutory statements. Account codes `1000`, `2100`, and `4000` are the initial sales posting contract; configurable posting mappings will replace these fixed mappings before adding more financial domains.
