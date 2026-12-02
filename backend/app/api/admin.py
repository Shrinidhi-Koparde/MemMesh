"""Protected administrative routes enforcing server-side admin RBAC."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.database import get_db
from app.models import AuditLog, User
from app.schemas import RoleUpdateRequest, UserOut

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/users", response_model=list[UserOut])
def list_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    """List user accounts (admin only)."""
    users = db.scalars(
        select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: uuid.UUID,
    payload: RoleUpdateRequest,
    admin_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserOut:
    """Update a user's role (admin only)."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    prev_role = target.role
    target.role = payload.role
    db.add(
        AuditLog(
            actor_id=admin_user.user_id,
            action="admin.role_update",
            resource_type="user",
            resource_id=str(target.user_id),
            audit_metadata={"previous_role": prev_role, "new_role": payload.role},
        )
    )
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Inspect system audit logs (admin only)."""
    total = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    logs = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "log_id": str(item.log_id),
                "actor_id": str(item.actor_id) if item.actor_id else None,
                "action": item.action,
                "resource_type": item.resource_type,
                "resource_id": item.resource_id,
                "metadata": item.audit_metadata,
                "created_at": item.created_at.isoformat(),
            }
            for item in logs
        ],
    }
