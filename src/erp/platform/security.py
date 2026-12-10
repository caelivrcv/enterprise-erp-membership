import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from erp.core.errors import DomainError, require
from erp.core.types import now
from erp.platform.models import AuditEvent, LoginSession, OrganizationUser, User

hasher = PasswordHasher()
_dummy_password_hash = hasher.hash(secrets.token_urlsafe(32))

ROLES = {
    "organization_admin": {
        "dashboard",
        "platform",
        "hr",
        "attendance",
        "memberships",
        "commerce",
        "accounting",
        "audit",
        "self",
    },
    "hr_manager": {"dashboard", "hr", "attendance", "self"},
    "attendance_supervisor": {"dashboard", "attendance", "self"},
    "accountant": {"dashboard", "accounting", "self"},
    "warehouse_manager": {"dashboard", "commerce", "self"},
    "membership_manager": {"dashboard", "memberships", "self"},
    "employee": {"self"},
    "member": {"self"},
}


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_password(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def login(db: Session, email: str, password: str, hours: int):
    user = db.scalar(select(User).where(User.email == email.lower()))
    # Verify one Argon2 hash on both hits and misses; never take an inexpensive miss path.
    encoded = user.password_hash if user else _dummy_password_hash
    valid = verify_password(encoded, password)
    require(
        bool(user and user.active and valid), "invalid_credentials", "Email or password is incorrect.", 401
    )
    token = secrets.token_urlsafe(48)
    session = LoginSession(
        token_hash=digest(token),
        user_id=user.id,
        csrf=secrets.token_urlsafe(32),
        expires_at=now() + timedelta(hours=hours),
    )
    db.add(session)
    db.flush()
    return token, session


@dataclass(frozen=True)
class Actor:
    user_id: str
    org_id: str
    role: str

    def allows(self, permission: str) -> bool:
        return permission in ROLES.get(self.role, set())

    def check(self, permission: str):
        require(self.allows(permission), "forbidden", "Your role cannot perform this operation.", 403)


def actor_for(db: Session, user: User, org_id: str) -> Actor:
    # Platform administrators still need explicit membership; there is no tenant bypass.
    member = db.scalar(
        select(OrganizationUser).where(OrganizationUser.org_id == org_id, OrganizationUser.user_id == user.id)
    )
    require(member is not None, "organization_access", "Organization access denied.", 403)
    return Actor(user.id, org_id, member.role)


def audit(db: Session, actor: Actor, action: str, entity_id: str, **details):
    db.add(
        AuditEvent(
            org_id=actor.org_id, actor_id=actor.user_id, action=action, entity_id=entity_id, details=details
        )
    )


def scoped(db: Session, model, actor: Actor, entity_id: str, lock: bool = False):
    query = select(model).where(model.id == entity_id, model.org_id == actor.org_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    entity = db.scalar(query)
    if entity is None:
        raise DomainError("not_found", "Record not found in this organization.", 404)
    return entity
