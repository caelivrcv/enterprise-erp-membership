# Future boundaries and delivery order

Only modules with working behavior appear in navigation. These domains are design boundaries and remaining work, not stub packages or completed features.

| Domain | Integration points | Invariants still to implement |
| --- | --- | --- |
| Platform and branches | Organization membership, audit, settings, permissions | Branch-scoped access, custom roles, invitation acceptance, account lifecycle, settings history and retention |
| Extended HR | Existing employees, departments, positions and attendance | Effective-dated contracts/history, leave approvals, reporting chains, PII access rules, correction workflow and employee changes |
| Scheduling | Shift snapshots and attendance commands | Weekly schedules, holidays, DST ambiguity policy, schedule versioning, absence detection, breaks and supervisor-approved corrections |
| Payroll | Approved attendance, contracts, finance posting | Decimal rule engine/versioning, jurisdiction-specific calculations, period locking, immutable calculation snapshots, approval segregation, payslips, idempotent financial posting |
| Purchasing | Stock receipt command and movements | Suppliers, purchase orders, receiving tolerances, returns, inventory valuation, accounts payable and three-way matching |
| Advanced inventory and sales | Stock, order lines, reservations, payment ledger | Reservation expiry, transfers, fractional units, lots/serials, immutable price/tax snapshots, COGS, shipping, returns and customer accounts |
| Accounting | Immutable balanced journals and cumulative ledger | Financial periods/closing, posting dates, configurable posting maps, cost centers, AR/AP subledgers, reconciliations, statutory statements and multicurrency |
| Membership ecosystem | Plans, application state, history, card verification | Paid activation policy, renewal charges and term history, dependents, application rejection/cancellation, benefit eligibility, merchant-scoped verification and redemption limits |
| E-commerce | Existing product/order/reservation services | Public catalog, carts, customer ownership, checkout, membership pricing, coupons/promotions, shipping/tax and refund simulation |
| Payments and subscriptions | Existing idempotent simulated full payments and deposit postings | Payment intent lifecycle, partial settlement, refund ledger, recurring charges, dunning, reconciliation and event/outbox delivery |
| Loyalty and rewards | Membership eligibility, sales settlement and audit | Append-only points ledger, deterministic campaign eligibility, prize inventory, unique assignments, coupon redemption and reversal linkage |

No real-money gambling, paid games of chance, real payment processors, cloud dependencies or AI components are planned in this scope. Rewards should remain deterministic and auditable.

## Suggested delivery sequence

1. Harden the platform boundary: custom permission tests, RLS/runtime role investigation, rate limiting, invitations, password recovery, session administration, CI and backup/restore drills.
2. Extend HR with effective-dated contracts and approved attendance corrections; introduce schedule calendars before absence calculations.
3. Introduce fiscal periods, posting-date policies and configurable financial mappings before payroll or purchasing posting.
4. Add reservation expiry and stock costing, then purchasing and AR/AP. Preserve atomic stock/payment/posting transactions.
5. Add customer-owned checkout and refund simulation, with a dedicated payment ledger and outbox. Derive membership paid activation and renewal from confirmed payment events.
6. Add payroll calculation snapshots and approval/closing workflows, with independent jurisdictional rule verification.
7. Add benefits, dependents, merchant redemption and deterministic loyalty assignment through explicit ledgers.

Each increment should add a complete API/web vertical slice and tests for tenant references, command replays, invalid transitions, rollback and concurrent access. Avoid adding navigation items before a usable workflow exists.
