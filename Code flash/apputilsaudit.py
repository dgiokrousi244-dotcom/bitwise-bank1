from flask import request
from flask_jwt_extended import get_jwt_identity
from app.extensions import db
from app.models import AuditLog, Admin
from datetime import datetime

def log_audit(action, details, severity='medium', target_type=None, target_id=None):
    try:
        admin_id = get_jwt_identity()
        admin = Admin.query.get(admin_id)
        email = admin.email if admin else 'system'
        entry = AuditLog(
            timestamp=datetime.utcnow(), action=action, user_email=email,
            details=details, severity=severity, ip_address=request.remote_addr
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"[AUDIT ERROR] {e}")