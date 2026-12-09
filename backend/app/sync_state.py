from datetime import timedelta

from sqlalchemy import and_, func

from app.models import SyncJob

ACTIVE = ("queued", "running")
SYNC_DEAD_AFTER = timedelta(minutes=15)
TIMED_OUT = "sync_timed_out"
DEAD = and_(
    SyncJob.status.in_(ACTIVE), SyncJob.updated_at < func.now() - SYNC_DEAD_AFTER
)
