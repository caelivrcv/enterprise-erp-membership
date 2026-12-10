import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from erp.core.db import get_db
from erp.core.errors import require
from erp.core.types import now
from erp.platform.models import LoginSession, User
from erp.platform.security import Actor, actor_for, digest

Database = Annotated[Session, Depends(get_db, scope="function")]
bearer = HTTPBearer(auto_error=False)


@dataclass
class Auth:
    user: User
    session: LoginSession
    bearer: bool


def authenticated(
    request: Request,
    db: Database,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    token = credentials.credentials if credentials else request.cookies.get("erp_session")
    session = db.get(LoginSession, digest(token)) if token else None
    require(
        session is not None and session.expires_at > now(),
        "unauthenticated",
        "Please sign in to continue.",
        401,
    )
    user = db.get(User, session.user_id)
    require(user is not None and user.active, "unauthenticated", "Your account is inactive.", 401)
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not credentials:
        csrf = request.headers.get("x-csrf-token") or getattr(request.state, "csrf", "")
        require(
            secrets.compare_digest(csrf, session.csrf),
            "csrf",
            "This form expired. Reload the page and try again.",
            403,
        )
    return Auth(user, session, bool(credentials))


Authentication = Annotated[Auth, Depends(authenticated)]


def tenant_actor(org_id: str, auth: Authentication, db: Database):
    return actor_for(db, auth.user, org_id)


Tenant = Annotated[Actor, Depends(tenant_actor)]


async def read_web_form(request: Request):
    if request.method == "POST":
        form = await request.form()
        request.state.raw_form = form
        request.state.csrf = str(form.get("csrf", ""))
        request.state.form = {k: str(v) for k, v in form.items() if k != "csrf"}


def web_actor(auth: Authentication, db: Database):
    require(auth.session.org_id is not None, "select_organization", "Choose an organization first.", 409)
    return actor_for(db, auth.user, auth.session.org_id)


WebTenant = Annotated[Actor, Depends(web_actor)]
