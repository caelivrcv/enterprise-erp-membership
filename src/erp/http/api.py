from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from erp import catalog
from erp import schemas as s
from erp.accounting import service as accounting
from erp.commerce import service as commerce
from erp.core.config import get_settings
from erp.hr import service as hr
from erp.http.dependencies import Authentication, Database, Tenant
from erp.memberships import service as memberships
from erp.platform import service as platform
from erp.platform.security import login, scoped

router = APIRouter(prefix="/api/v1")
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)]
ResourceName = StrEnum("ResourceName", {name: name for name in catalog.RESOURCES})


@router.post("/auth/login", tags=["Authentication"])
def sign_in(data: s.Login, db: Database):
    token, session = login(db, data.email, data.password, get_settings().session_hours)
    return {"access_token": token, "token_type": "bearer", "expires_at": session.expires_at}


@router.post("/auth/logout", tags=["Authentication"], status_code=204)
def sign_out(auth: Authentication, db: Database, response: Response):
    db.delete(auth.session)
    response.delete_cookie("erp_session")


@router.get("/auth/me", tags=["Authentication"])
def me(auth: Authentication, db: Database):
    return {
        "id": auth.user.id,
        "name": auth.user.name,
        "email": auth.user.email,
        "platform_admin": auth.user.platform_admin,
        "organizations": [catalog.serialize(x) for x in platform.organizations_for(db, auth.user.id)],
    }


@router.post("/organizations", tags=["Platform"], status_code=201)
def organization_create(data: s.OrganizationCreate, auth: Authentication, db: Database):
    return catalog.serialize(platform.create_organization(db, auth.user, data))


@router.get("/orgs/{org_id}/dashboard", tags=["Platform"])
def dashboard(actor: Tenant, db: Database):
    actor.check("dashboard")
    return platform.dashboard(db, actor)


@router.get("/orgs/{org_id}/ledger", tags=["Accounting"])
def ledger(actor: Tenant, db: Database):
    return {"items": accounting.ledger(db, actor)}


@router.post("/orgs/{org_id}/attendance/clock-in", tags=["HR and attendance"], status_code=201)
def clock_in(data: s.ClockIn, actor: Tenant, db: Database):
    return catalog.serialize(hr.clock_in(db, actor, data.employee_id, data.at))


@router.post("/orgs/{org_id}/attendance/{entity_id}/clock-out", tags=["HR and attendance"])
def clock_out(entity_id: str, data: s.ClockOut, actor: Tenant, db: Database):
    return catalog.serialize(hr.clock_out(db, actor, entity_id, data.at))


@router.post("/orgs/{org_id}/attendance/{entity_id}/review", tags=["HR and attendance"])
def review(entity_id: str, data: s.Review, actor: Tenant, db: Database):
    return catalog.serialize(hr.review(db, actor, entity_id, data.decision, data.note))


@router.post("/orgs/{org_id}/members/{entity_id}/transition", tags=["Memberships"])
def member_transition(entity_id: str, data: s.MemberTransition, actor: Tenant, db: Database):
    return catalog.serialize(memberships.transition(db, actor, entity_id, data.target))


@router.post("/orgs/{org_id}/stock/{entity_id}/receive", tags=["Commercial operations"])
def receive(entity_id: str, data: s.Receipt, key: Key, actor: Tenant, db: Database):
    return catalog.serialize(commerce.receive(db, actor, entity_id, data.quantity, key))


@router.post("/orgs/{org_id}/orders/{entity_id}/reserve", tags=["Commercial operations"])
def reserve(entity_id: str, key: Key, actor: Tenant, db: Database):
    return catalog.serialize(commerce.reserve(db, actor, entity_id, key))


@router.post("/orgs/{org_id}/orders/{entity_id}/payments", tags=["Commercial operations"], status_code=201)
def pay(entity_id: str, data: s.PaymentCreate, key: Key, actor: Tenant, db: Database):
    return catalog.serialize(commerce.pay(db, actor, entity_id, data.amount_cents, data.outcome, key))


@router.post("/orgs/{org_id}/orders/{entity_id}/confirm", tags=["Commercial operations"])
def confirm(entity_id: str, actor: Tenant, db: Database):
    return catalog.serialize(commerce.confirm(db, actor, entity_id))


@router.post("/orgs/{org_id}/orders/{entity_id}/cancel", tags=["Commercial operations"])
def cancel(entity_id: str, actor: Tenant, db: Database):
    return catalog.serialize(commerce.cancel(db, actor, entity_id))


@router.post("/orgs/{org_id}/journals/{entity_id}/reverse", tags=["Accounting"], status_code=201)
def reverse(entity_id: str, actor: Tenant, db: Database):
    return catalog.serialize(accounting.reverse(db, actor, entity_id))


@router.post("/orgs/{org_id}/users/{entity_id}/role", tags=["Platform"])
def change_role(entity_id: str, data: s.RoleUpdate, actor: Tenant, db: Database):
    return catalog.serialize(platform.change_role(db, actor, entity_id, data.role))


# Explicit typed create routes give each domain a concrete OpenAPI request schema.
def register_creates():
    for name, resource in catalog.RESOURCES.items():
        if resource.schema is None:
            continue

        def factory(resource_name, schema):
            def endpoint(data, actor: Tenant, db: Database):
                return catalog.serialize(catalog.create(db, actor, resource_name, data))

            endpoint.__annotations__["data"] = schema
            endpoint.__name__ = "create_" + resource_name
            return endpoint

        router.add_api_route(
            "/orgs/{org_id}/" + name,
            factory(name, resource.schema),
            methods=["POST"],
            status_code=201,
            tags=[resource.title],
        )


register_creates()


@router.get("/orgs/{org_id}/{resource}", tags=["Resource queries"])
def list_resource(
    resource: ResourceName,
    actor: Tenant,
    db: Database,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str, Query(max_length=100)] = "",
    sort: str = "id",
    direction: str = "asc",
    status: str | None = None,
):
    return catalog.listing(db, actor, resource.value, page, page_size, q, sort, direction, status)


@router.get("/orgs/{org_id}/{resource}/{entity_id}", tags=["Resource queries"])
def detail(resource: ResourceName, entity_id: str, actor: Tenant, db: Database):
    metadata = catalog.resource_for(actor, resource.value)
    entity = scoped(db, metadata.model, actor, entity_id)
    return {**catalog.serialize(entity), "related": catalog.related(db, actor, resource.value, entity_id)}
