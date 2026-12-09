from datetime import timedelta

from sqlalchemy import and_, func, or_

from app.models import Game

ACTIVE = ("queued", "running")
ANALYSIS_QUEUED_DEAD_AFTER = timedelta(hours=6)
ANALYSIS_RUNNING_DEAD_AFTER = timedelta(minutes=20)
TIMED_OUT = "analysis_timed_out"
DEAD = or_(
    and_(
        Game.analysis_status == "queued",
        Game.analysis_started_at < func.now() - ANALYSIS_QUEUED_DEAD_AFTER,
    ),
    and_(
        Game.analysis_status == "running",
        Game.analysis_started_at < func.now() - ANALYSIS_RUNNING_DEAD_AFTER,
    ),
)
