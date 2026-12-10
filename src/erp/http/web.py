import io
import secrets
from typing import Annotated

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from erp import catalog
from erp import schemas as s
from erp.accounting.service import ledger
from erp.core.config import get_settings
from erp.core.errors import DomainError, require
from erp.hr.models import Attendance, Employee
from erp.hr.service import clock_in, clock_out
from erp.http.dependencies import Authentication, Database, WebTenant, read_web_form
from erp.http.presentation import templates
from erp.http.workflows import ACTION_SCHEMAS, actions, execute
from erp.memberships.models import Member
from erp.memberships.service import verify
from erp.platform.models import AuditEvent, Organization, OrganizationUser, User
from erp.platform.security import actor_for, login, scoped
from erp.platform.service import create_organization, dashboard, organizations_for

router = APIRouter(dependencies=[Depends(read_web_form)])


def render(request, template, db=None, actor=None, auth=None, status=200, **context):
    common = {
        "request": request,
        "actor": actor,
        "auth": auth,
        "resources": catalog.RESOURCES,
        "title": "Enterprise ERP",
        "labels": {},
        "timezone": "UTC",
    }
    if db is not None and actor:
        organization = db.get(Organization, actor.org_id)
        common.update(
            organization=organization, timezone=organization.timezone, labels=catalog.labels_for(db, actor)
        )
    return templates.TemplateResponse(
        request=request, name=template, context={**common, **context}, status_code=status
    )


def fields_for(db, actor, schema, values=None):
    if schema is None:
        return []
    values = values or {}
    properties = schema.model_json_schema()["properties"]
    required = schema.model_json_schema().get("required", [])
    references = {
        "department_id": "departments",
        "position_id": "positions",
        "shift_id": "shifts",
        "employee_id": "employees",
        "plan_id": "plans",
        "product_id": "products",
        "warehouse_id": "warehouses",
        "account_id": "accounts",
    }
    fields = []
    for name, prop in properties.items():
        if name in {"lines", "at"}:
            continue
        shape = prop.get("anyOf", [prop])[0]
        field = {
            "name": name,
            "label": name.replace("_id", "").replace("_", " ").capitalize(),
            "required": name in required,
            "value": values.get(name, prop.get("default", "")),
            "type": "text",
            "min": shape.get("minimum"),
            "max": shape.get("maximum"),
            "maxlength": shape.get("maxLength", 254),
            "minlength": shape.get("minLength", 0),
        }
        if shape.get("type") == "integer":
            field["type"] = "number"
        if shape.get("format") == "time":
            field["type"] = "time"
        if name == "password":
            field["type"] = "password"
            field["value"] = ""
        if name == "email":
            field["type"] = "email"
        if "enum" in shape:
            field["options"] = [(x, x.replace("_", " ").capitalize()) for x in shape["enum"]]
        if name in references:
            model = catalog.RESOURCES[references[name]].model
            field["options"] = [
                (x.id, getattr(x, "name", x.id))
                for x in db.scalars(select(model).where(model.org_id == actor.org_id)).all()
            ]
        if name == "user_id":
            field["options"] = [
                (x.id, x.name + " (" + x.email + ")")
                for x in db.scalars(
                    select(User)
                    .join(OrganizationUser, User.id == OrganizationUser.user_id)
                    .where(OrganizationUser.org_id == actor.org_id)
                ).all()
            ]
        if name.endswith("_cents"):
            field["help"] = "Enter whole cents. Example: 2500 = $25.00."
        fields.append(field)
    return fields


def error_messages(exc):
    if isinstance(exc, ValidationError):
        return [" / ".join(map(str, e["loc"])) + ": " + e["msg"] for e in exc.errors()]
    if isinstance(exc, IntegrityError):
        return [
            "This record conflicts with an existing record or an organization assignment. Check the values and try again."
        ]
    return [exc.message]


def form_context(db, actor, schema, name, values=None, errors=None):
    options = {}
    if name == "orders":
        options["products"] = db.scalars(
            select(catalog.Product).where(catalog.Product.org_id == actor.org_id)
        ).all()
    if name == "journals":
        options["accounts"] = db.scalars(
            select(catalog.Account).where(catalog.Account.org_id == actor.org_id)
        ).all()
    return {
        "fields": fields_for(db, actor, schema, values),
        "form_kind": name,
        "values": values or {},
        "errors": errors or [],
        "options": options,
        "command_key": (values or {}).get("command_key", secrets.token_urlsafe(24)),
    }


@router.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app", status_code=303)


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request):
    csrf = secrets.token_urlsafe(32)
    response = render(request, "login.html", csrf=csrf, errors=[])
    response.set_cookie(
        "erp_login_csrf",
        csrf,
        httponly=True,
        samesite="strict",
        secure=get_settings().cookie_secure,
        max_age=1800,
    )
    return response


@router.post("/login", include_in_schema=False)
def login_submit(request: Request, db: Database):
    form = request.state.form
    csrf = request.cookies.get("erp_login_csrf", "")
    require(
        bool(csrf) and secrets.compare_digest(csrf, request.state.csrf),
        "csrf",
        "Reload the sign-in page and try again.",
        403,
    )
    try:
        data = s.Login.model_validate(form)
        token, session = login(db, data.email, data.password, get_settings().session_hours)
    except (DomainError, ValidationError) as exc:
        return render(request, "login.html", csrf=csrf, errors=error_messages(exc), status=401)
    response = RedirectResponse("/organizations", status_code=303)
    response.set_cookie(
        "erp_session",
        token,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        max_age=get_settings().session_hours * 3600,
    )
    response.delete_cookie("erp_login_csrf")
    return response


@router.post("/logout", include_in_schema=False)
def logout(auth: Authentication, db: Database):
    db.delete(auth.session)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("erp_session")
    return response


@router.get("/organizations", response_class=HTMLResponse, include_in_schema=False)
def organization_page(request: Request, auth: Authentication, db: Database):
    return render(
        request, "organizations.html", auth=auth, organizations=organizations_for(db, auth.user.id), errors=[]
    )


@router.post("/organizations/select", include_in_schema=False)
def organization_select(request: Request, auth: Authentication, db: Database):
    selection = s.OrgSelection.model_validate(request.state.form)
    actor = actor_for(db, auth.user, str(selection.org_id))
    auth.session.org_id = actor.org_id
    return RedirectResponse("/app" if actor.allows("dashboard") else "/self", status_code=303)


@router.get("/organizations/new", include_in_schema=False)
def organization_new(request: Request, auth: Authentication):
    require(auth.user.platform_admin, "forbidden", "Platform administrator access required.", 403)
    return render(
        request,
        "form.html",
        auth=auth,
        title="Create organization",
        fields=fields_for(None, None, s.OrganizationCreate),
        form_kind="organization",
        values={},
        options={},
        errors=[],
    )


@router.post("/organizations/new", include_in_schema=False)
def organization_save(request: Request, auth: Authentication, db: Database):
    try:
        with db.begin_nested():
            data = s.OrganizationCreate.model_validate(request.state.form)
            organization = create_organization(db, auth.user, data)
            db.flush()
    except (ValidationError, DomainError, IntegrityError) as exc:
        return render(
            request,
            "form.html",
            auth=auth,
            title="Create organization",
            fields=fields_for(None, None, s.OrganizationCreate, request.state.form),
            form_kind="organization",
            values=request.state.form,
            options={},
            errors=error_messages(exc),
            status=422,
        )
    auth.session.org_id = organization.id
    return RedirectResponse("/app", status_code=303)


@router.get("/app", response_class=HTMLResponse, include_in_schema=False)
def dashboard_page(request: Request, auth: Authentication, actor: WebTenant, db: Database):
    if not actor.allows("dashboard"):
        return RedirectResponse("/self", status_code=303)
    return render(
        request, "dashboard.html", db, actor, auth, title="Operations overview", data=dashboard(db, actor)
    )


@router.get("/app/ledger", response_class=HTMLResponse, include_in_schema=False)
def ledger_page(request: Request, auth: Authentication, actor: WebTenant, db: Database):
    rows = ledger(db, actor)
    return render(
        request,
        "ledger.html",
        db,
        actor,
        auth,
        title="General ledger",
        rows=rows,
        debit=sum(x["debit_cents"] for x in rows),
        credit=sum(x["credit_cents"] for x in rows),
    )


@router.get("/app/attendance/clock-in", include_in_schema=False)
def clock_page(request: Request, auth: Authentication, actor: WebTenant, db: Database):
    actor.check("attendance")
    return render(
        request,
        "form.html",
        db,
        actor,
        auth,
        title="Clock in employee",
        submit="Clock in",
        **form_context(db, actor, s.ClockIn, "clock-in"),
    )


@router.post("/app/attendance/clock-in", include_in_schema=False)
def clock_save(request: Request, auth: Authentication, actor: WebTenant, db: Database):
    actor.check("attendance")
    try:
        with db.begin_nested():
            data = s.ClockIn.model_validate(request.state.form)
            record = clock_in(db, actor, data.employee_id)
            db.flush()
    except (DomainError, ValidationError, IntegrityError) as exc:
        return render(
            request,
            "form.html",
            db,
            actor,
            auth,
            title="Clock in employee",
            submit="Clock in",
            status=422,
            **form_context(db, actor, s.ClockIn, "clock-in", request.state.form, error_messages(exc)),
        )
    return RedirectResponse("/app/attendance/" + record.id, status_code=303)


@router.get("/app/{name}/new", include_in_schema=False)
def create_page(name: str, request: Request, auth: Authentication, actor: WebTenant, db: Database):
    resource = catalog.resource_for(actor, name)
    require(resource.schema is not None, "not_found", "This resource is created through a workflow.", 404)
    return render(
        request,
        "form.html",
        db,
        actor,
        auth,
        title="Create " + resource.title.lower(),
        **form_context(db, actor, resource.schema, name),
    )


@router.post("/app/{name}/new", include_in_schema=False)
def create_submit(name: str, request: Request, auth: Authentication, actor: WebTenant, db: Database):
    resource = catalog.resource_for(actor, name)
    require(resource.schema is not None, "not_found", "This resource is created through a workflow.", 404)
    form = request.state.raw_form
    values = dict(request.state.form)
    values.pop("command_key", None)
    if name == "orders":
        require(
            len(form.getlist("line_product_id")) == len(form.getlist("line_quantity")),
            "validation",
            "Each order line needs a product and quantity.",
            422,
        )
        values = {k: v for k, v in values.items() if not k.startswith("line_")}
        values["lines"] = [
            {"product_id": p, "quantity": q}
            for p, q in zip(form.getlist("line_product_id"), form.getlist("line_quantity"), strict=True)
        ]
    if name == "journals":
        require(
            len(form.getlist("line_account_id"))
            == len(form.getlist("line_debit_cents"))
            == len(form.getlist("line_credit_cents")),
            "validation",
            "Each journal line needs an account, debit and credit.",
            422,
        )
        values = {k: v for k, v in values.items() if not k.startswith("line_")}
        values["lines"] = [
            {"account_id": a, "debit_cents": d, "credit_cents": c}
            for a, d, c in zip(
                form.getlist("line_account_id"),
                form.getlist("line_debit_cents"),
                form.getlist("line_credit_cents"),
                strict=True,
            )
        ]
    try:
        with db.begin_nested():
            data = resource.schema.model_validate(values)
            entity = catalog.create(db, actor, name, data)
            db.flush()
    except (ValidationError, DomainError, IntegrityError) as exc:
        return render(
            request,
            "form.html",
            db,
            actor,
            auth,
            title="Create " + resource.title.lower(),
            status=422,
            **form_context(db, actor, resource.schema, name, values, error_messages(exc)),
        )
    return RedirectResponse(f"/app/{name}/{entity.id}", status_code=303)


@router.get("/app/{name}/{entity_id}/actions/{action}", include_in_schema=False)
def action_page(
    name: str,
    entity_id: str,
    action: str,
    request: Request,
    auth: Authentication,
    actor: WebTenant,
    db: Database,
):
    resource = catalog.resource_for(actor, name)
    entity = scoped(db, resource.model, actor, entity_id)
    available = dict(actions(name, entity, actor))
    require(action in available, "invalid_transition", "This action is not available for the current state.")
    initial = {"amount_cents": entity.total_cents} if action == "pay" else {}
    return render(
        request,
        "form.html",
        db,
        actor,
        auth,
        title=available[action],
        submit=available[action],
        **form_context(db, actor, ACTION_SCHEMAS.get(action), action, initial),
    )


@router.post("/app/{name}/{entity_id}/actions/{action}", include_in_schema=False)
def action_submit(
    name: str,
    entity_id: str,
    action: str,
    request: Request,
    auth: Authentication,
    actor: WebTenant,
    db: Database,
):
    resource = catalog.resource_for(actor, name)
    scoped(db, resource.model, actor, entity_id)
    values = dict(request.state.form)
    key = values.pop("command_key", "")
    schema = ACTION_SCHEMAS.get(action)
    try:
        with db.begin_nested():
            data = schema.model_validate(values) if schema else None
            execute(db, actor, name, entity_id, action, data, key)
            db.flush()
    except (ValidationError, DomainError, IntegrityError) as exc:
        return render(
            request,
            "form.html",
            db,
            actor,
            auth,
            title=action.replace("-", " ").capitalize(),
            status=422,
            **form_context(db, actor, schema, action, {**values, "command_key": key}, error_messages(exc)),
        )
    return RedirectResponse(f"/app/{name}/{entity_id}?saved=1", status_code=303)


@router.get("/app/{name}", response_class=HTMLResponse, include_in_schema=False)
def list_page(
    name: str,
    request: Request,
    auth: Authentication,
    actor: WebTenant,
    db: Database,
    page: Annotated[int, Query(ge=1)] = 1,
    q: Annotated[str, Query(max_length=100)] = "",
    sort: str = "id",
    direction: str = "asc",
    status: str | None = None,
):
    resource = catalog.resource_for(actor, name)
    return render(
        request,
        "list.html",
        db,
        actor,
        auth,
        title=resource.title,
        name=name,
        resource=resource,
        result=catalog.listing(
            db, actor, name, page=page, q=q, sort=sort, direction=direction, status=status
        ),
    )


@router.get("/app/{name}/{entity_id}", response_class=HTMLResponse, include_in_schema=False)
def detail_page(
    name: str, entity_id: str, request: Request, auth: Authentication, actor: WebTenant, db: Database
):
    resource = catalog.resource_for(actor, name)
    entity = scoped(db, resource.model, actor, entity_id)
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.org_id == actor.org_id, AuditEvent.entity_id == entity_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(30)
    ).all()
    return render(
        request,
        "detail.html",
        db,
        actor,
        auth,
        title=resource.title,
        name=name,
        resource=resource,
        entity=catalog.serialize(entity),
        related=catalog.related(db, actor, name, entity_id),
        actions=actions(name, entity, actor),
        events=events,
    )


def own_records(db, actor):
    employee = db.scalar(
        select(Employee).where(Employee.org_id == actor.org_id, Employee.user_id == actor.user_id)
    )
    member = db.scalar(select(Member).where(Member.org_id == actor.org_id, Member.user_id == actor.user_id))
    attendance = (
        db.scalars(
            select(Attendance)
            .where(Attendance.org_id == actor.org_id, Attendance.employee_id == employee.id)
            .order_by(Attendance.clock_in.desc())
            .limit(20)
        ).all()
        if employee
        else []
    )
    return employee, member, attendance


@router.get("/self", response_class=HTMLResponse, include_in_schema=False)
def self_page(request: Request, auth: Authentication, actor: WebTenant, db: Database):
    employee, member, attendance = own_records(db, actor)
    return render(
        request,
        "self.html",
        db,
        actor,
        auth,
        title="My workspace",
        employee=employee,
        member=member,
        attendance=attendance,
    )


@router.post("/self/clock-in", include_in_schema=False)
def self_clock_in(auth: Authentication, actor: WebTenant, db: Database):
    employee, _, _ = own_records(db, actor)
    require(employee is not None, "not_found", "Your account has no employee record.", 404)
    clock_in(db, actor, employee.id)
    return RedirectResponse("/self", status_code=303)


@router.post("/self/clock-out/{entity_id}", include_in_schema=False)
def self_clock_out(entity_id: str, auth: Authentication, actor: WebTenant, db: Database):
    employee, _, _ = own_records(db, actor)
    record = scoped(db, Attendance, actor, entity_id)
    require(
        employee is not None and employee.id == record.employee_id,
        "forbidden",
        "This is not your attendance session.",
        403,
    )
    clock_out(db, actor, entity_id)
    return RedirectResponse("/self", status_code=303)


@router.get("/api/v1/orgs/{org_id}/self", tags=["Self-service"])
def self_api(org_id: str, auth: Authentication, db: Database):
    actor = actor_for(db, auth.user, org_id)
    employee, member, attendance = own_records(db, actor)
    return {
        "employee": catalog.serialize(employee) if employee else None,
        "member": catalog.serialize(member) if member else None,
        "attendance": [catalog.serialize(x) for x in attendance],
    }


def card_access(db, actor, entity_id):
    member = scoped(db, Member, actor, entity_id)
    require(
        actor.allows("memberships") or member.user_id == actor.user_id,
        "forbidden",
        "You cannot view this card.",
        403,
    )
    require(
        member.card_token is not None and verify(db, member.card_token)["valid"],
        "card_unavailable",
        "An active, unexpired membership is required.",
    )
    return member


@router.get("/cards/{entity_id}", response_class=HTMLResponse, include_in_schema=False)
def card_page(entity_id: str, request: Request, auth: Authentication, actor: WebTenant, db: Database):
    member = card_access(db, actor, entity_id)
    return render(request, "card.html", db, actor, auth, title="Digital membership card", member=member)


@router.get("/api/v1/orgs/{org_id}/members/{entity_id}/card", tags=["Memberships"])
def card_api(org_id: str, entity_id: str, auth: Authentication, db: Database):
    actor = actor_for(db, auth.user, org_id)
    member = card_access(db, actor, entity_id)
    return {
        "member_id": member.id,
        "expires_at": member.expires_at,
        "verification_url": get_settings().base_url + "/verify/" + member.card_token,
        "qr_url": f"/api/v1/orgs/{org_id}/members/{entity_id}/card.svg",
    }


@router.get("/api/v1/orgs/{org_id}/members/{entity_id}/card.svg", tags=["Memberships"])
def card_svg(org_id: str, entity_id: str, auth: Authentication, db: Database):
    actor = actor_for(db, auth.user, org_id)
    member = card_access(db, actor, entity_id)
    image = qrcode.make(
        get_settings().base_url + "/verify/" + member.card_token, image_factory=qrcode.image.svg.SvgPathImage
    )
    output = io.BytesIO()
    image.save(output)
    return Response(output.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/api/v1/cards/{token}/verify", tags=["Public verification"])
def verify_api(token: str, db: Database):
    return verify(db, token)


@router.get("/verify/{token}", response_class=HTMLResponse, include_in_schema=False)
def verify_page(token: str, request: Request, db: Database):
    return render(request, "verify.html", result=verify(db, token))
