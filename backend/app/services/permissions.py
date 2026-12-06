from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal
from app.db.models import Customer, CustomerAssignment, PermissionPolicy, Role, User


class PermissionDenied(Exception):
    pass


def has_permission(db: Session, user: User, permission: str, *, scope_type: str = "organization", scope_id: str | None = None) -> bool:
    if permission == "user.admin":
        return user.role == Role.EXECUTIVE
    if permission.startswith("whatsapp."):
        return user.role == Role.EXECUTIVE
    if user.role == Role.EXECUTIVE:
        return True
    if user.role == Role.EXECUTIVE_ASSISTANT:
        wanted_scope_id = scope_id or user.organization_id
        return db.scalar(select(exists().where(
            PermissionPolicy.user_id == user.id,
            PermissionPolicy.permission_key == permission,
            PermissionPolicy.scope_type == scope_type,
            PermissionPolicy.scope_id == wanted_scope_id,
            PermissionPolicy.is_allowed.is_(True),
        ))) is True
    if user.role == Role.SALES_DIRECTOR:
        return bool(user.department_id) and permission in {
            "crm.read", "crm.activity.read", "crm.activity.prepare", "crm.activity.approve",
            "crm.opportunity.read", "crm.task.read", "reports.read", "knowledge.read", "reminder.read",
            "reminder.prepare", "reminder.approve", "voice.transcribe", "voice.synthesize",
            "erp.read", "mail.read",
            "mail.send.prepare", "mail.send.approve", "crm.task.prepare", "crm.task.create.approve",
            "location.read", "vehicle.read", "shipment.read", "mdm.read",
        }
    if user.role == Role.SALES_REPRESENTATIVE:
        return permission in {
            "crm.read", "crm.activity.read", "crm.activity.prepare", "crm.activity.approve",
            "crm.opportunity.read", "crm.task.read", "conversation.own", "erp.read", "mail.read",
            "reports.read", "knowledge.read", "reminder.read", "reminder.prepare", "reminder.approve",
            "voice.transcribe", "voice.synthesize",
            "mail.send.prepare", "mail.send.approve", "crm.task.prepare", "crm.task.create.approve",
            "location.read", "shipment.read",
        }
    return False


def can_access_customer(db: Session, user: User, customer: Customer, permission: str = "crm.read") -> bool:
    if customer.organization_id != user.organization_id or not has_permission(db, user, permission):
        return False
    if user.role == Role.EXECUTIVE:
        return True
    if user.role == Role.EXECUTIVE_ASSISTANT:
        return True  # explicit organization-scoped grant is checked by has_permission
    if user.role == Role.SALES_DIRECTOR:
        statement = select(CustomerAssignment.id).join(User, User.id == CustomerAssignment.user_id).where(
            CustomerAssignment.customer_id == customer.id,
            User.department_id == user.department_id,
            User.organization_id == user.organization_id,
        ).limit(1)
        return db.scalar(statement) is not None
    return db.scalar(select(exists().where(
        CustomerAssignment.customer_id == customer.id,
        CustomerAssignment.user_id == user.id,
    ))) is True


def can_access_email_account(db: Session, user: User, account) -> bool:
    from app.db.models import EmailAccount
    if not isinstance(account, EmailAccount) or account.organization_id != user.organization_id or not has_permission(db, user, "mail.read"):
        return False
    if user.role in {Role.EXECUTIVE, Role.EXECUTIVE_ASSISTANT}:
        return True
    owner = db.get(User, account.owner_id)
    if user.role == Role.SALES_DIRECTOR:
        return bool(owner and owner.organization_id == user.organization_id and owner.department_id == user.department_id)
    return bool(owner and owner.id == user.id)


def visible_customers(db: Session, user: User, permission: str = "crm.read"):
    query = select(Customer).where(Customer.organization_id == user.organization_id)
    if not has_permission(db, user, permission):
        return query.where(False)
    if user.role == Role.SALES_REPRESENTATIVE:
        query = query.where(exists(select(1).where(
            CustomerAssignment.customer_id == Customer.id,
            CustomerAssignment.user_id == user.id,
        )))
    elif user.role == Role.SALES_DIRECTOR:
        query = query.where(exists(select(1).select_from(CustomerAssignment).join(
            User, User.id == CustomerAssignment.user_id
        ).where(CustomerAssignment.customer_id == Customer.id,
                User.organization_id == user.organization_id,
                User.department_id == user.department_id)))
    # Assistant visibility is granted explicitly by permission policy, not role implication.
    return query


def visible_activity_query(db: Session, user: User, customer_id: str):
    from app.db.models import CRMActivity

    query = select(CRMActivity).where(
        CRMActivity.organization_id == user.organization_id,
        CRMActivity.customer_id == customer_id,
    )
    if not has_permission(db, user, "crm.activity.read"):
        return query.where(False)
    if user.role == Role.SALES_REPRESENTATIVE:
        query = query.where(CRMActivity.owner_id == user.id)
    elif user.role == Role.SALES_DIRECTOR:
        query = query.join(User, User.id == CRMActivity.owner_id).where(
            User.organization_id == user.organization_id,
            User.department_id == user.department_id,
        )
    return query


def require_permission(db: Session, principal: AuthPrincipal, permission: str) -> None:
    if not has_permission(db, principal.user, permission):
        raise PermissionDenied("Bu işlem için yetkiniz yok.")
