"""Audit logging service writing immutable governance records."""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.logging import request_id_ctx
from app.models import AuditLog


class AuditService:
    """Records security, consent, and data-mutation events to PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        actor_user_id: UUID | None = None,
        patient_id: UUID | None = None,
        resource_id: str | UUID | None = None,
        status: str = "success",
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
        commit: bool = True,
    ) -> AuditLog:
        """Persist an audit log entry."""
        entry = AuditLog(
            patient_id=patient_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            status=status,
            details=details or {},
            ip_address=ip_address,
            request_id=request_id_ctx.get(),
        )
        self._db.add(entry)
        if commit:
            self._db.commit()
            self._db.refresh(entry)
        return entry
