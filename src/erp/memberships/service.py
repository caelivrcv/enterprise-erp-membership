import secrets
from datetime import timedelta

from sqlalchemy import select

from erp.core.errors import require
from erp.core.types import now
from erp.memberships.models import Member, MembershipHistory, Plan
from erp.platform.security import audit, digest, scoped


def register(db, actor, data):
    actor.check("memberships")
    scoped(db, Plan, actor, data.plan_id)
    member = Member(org_id=actor.org_id, **data.model_dump())
    db.add(member)
    db.flush()
    db.add(
        MembershipHistory(
            org_id=actor.org_id,
            member_id=member.id,
            actor_id=actor.user_id,
            from_status=None,
            to_status="pending",
        )
    )
    audit(db, actor, "membership.registered", member.id)
    return member


def transition(db, actor, member_id, target):
    actor.check("memberships")
    member = scoped(db, Member, actor, member_id, lock=True)
    transitions = {
        "pending": {"approved"},
        "approved": {"active"},
        "active": {"suspended"},
        "suspended": {"active"},
    }
    require(
        target in transitions[member.status],
        "invalid_transition",
        "This membership transition is not allowed.",
    )
    before = member.status
    if target == "active":
        if before == "approved":
            plan = scoped(db, Plan, actor, member.plan_id)
            member.expires_at = now() + timedelta(days=plan.term_days)
        else:
            require(
                member.expires_at > now(),
                "membership_expired",
                "Expired memberships require renewal, which is not in this release.",
            )
        member.card_token = secrets.token_urlsafe(32)
        member.card_hash = digest(member.card_token)
    member.status = target
    db.add(
        MembershipHistory(
            org_id=actor.org_id,
            member_id=member.id,
            actor_id=actor.user_id,
            from_status=before,
            to_status=target,
        )
    )
    audit(db, actor, "membership." + target, member.id)
    return member


def verify(db, token):
    member = db.scalar(select(Member).where(Member.card_hash == digest(token)))
    valid = bool(member and member.status == "active" and member.expires_at and member.expires_at > now())
    # Public verification intentionally discloses no name, email, organization, or database ID.
    return {
        "valid": valid,
        "status": "valid" if valid else "invalid",
        "expires_at": member.expires_at if valid else None,
    }
