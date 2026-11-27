"""
Audit log service for tamper-evident tracking of sensitive changes.

Why this is designed this way:
Records JSON before/after snapshots for price overrides, invoice postings,
credit notes, and dispatches inside the same transaction as the state change.
"""

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.billing import AuditLog


def log_audit(
    db: Session,
    *,
    table_name: str,
    record_id: int,
    action: str,
    user_id: int,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        table_name=table_name,
        record_id=record_id,
        action=action,
        before_json=json.dumps(before, default=str) if before is not None else None,
        after_json=json.dumps(after, default=str) if after is not None else None,
        user_id=user_id,
    )
    db.add(entry)
    db.flush()
    return entry
